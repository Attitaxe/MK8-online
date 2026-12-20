//! Rustendo online play (https://rustendo.network). The player signs in once through the browser (OAuth with PKCE,
//! answered on this computer); each game then asks Rustendo for a game token, the certificates its servers use and the
//! player's friends, and plays on Rustendo's game server like on an Infinity server with its own NAT check servers
//! (the runtime side: toolchain/rustendo.py).
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    ffi::OsString,
    fs,
    io::{Read, Write},
    net::{SocketAddr, TcpListener, ToSocketAddrs},
    path::{Path, PathBuf},
    sync::{
        atomic::{AtomicU64, Ordering},
        Arc, Mutex, PoisonError,
    },
    time::{Duration, Instant},
};

type Result<T> = std::result::Result<T, String>;

const API: &str = "https://rustendo.network";
/// MK8-online's application on rustendo.network.
const CLIENT_ID: &str = "bcb847327fb6d12c";
/// Rustendo's public game server (TLS on 443, first NAT check) and second NAT check server: DNS only, not proxied.
const GAME_SERVER: &str = "edge.srv1.rustendo.network";
const NAT_SERVER: &str = "nncs.srv2.rustendo.network";
/// The redirect registered for the application: the browser comes back here.
const CALLBACK_PORT: u16 = 47823;
const SCOPES: &str = "identity game friends";
/// Mario Kart 8 Deluxe, as Rustendo names the game a friend plays.
const TITLE: &str = "0100152000022000";
const SIGN_IN_TIME: Duration = Duration::from_secs(600);
/// The most friends the game shows.
const MAX_FRIENDS: usize = 300;

/// Where Rustendo is. `MK8_RUSTENDO_API=http://127.0.0.1:<port>` tests against a Rustendo on this computer; its game
/// server and NAT check servers are then 127.0.0.1:443 and 127.0.0.2 (MK8_RUSTENDO_SERVER, MK8_RUSTENDO_NAT) and its
/// application `mk8-online` (MK8_RUSTENDO_CLIENT).
struct Target {
    api: String,
    client: String,
    server: String,
    nat: String,
}

impl Target {
    fn get() -> Self {
        let local = std::env::var("MK8_RUSTENDO_API").ok().filter(|url| {
            url.strip_prefix("http://127.0.0.1:")
                .is_some_and(|port| port.parse::<u16>().is_ok())
        });
        let or = |key: &str, default: &str| std::env::var(key).unwrap_or_else(|_| default.into());
        match local {
            Some(api) => Self {
                api,
                client: or("MK8_RUSTENDO_CLIENT", "mk8-online"),
                server: or("MK8_RUSTENDO_SERVER", "127.0.0.1:443"),
                nat: or("MK8_RUSTENDO_NAT", "127.0.0.2"),
            },
            None => Self {
                api: API.into(),
                client: CLIENT_ID.into(),
                server: format!("{GAME_SERVER}:443"),
                nat: NAT_SERVER.into(),
            },
        }
    }

    fn redirect() -> String {
        format!("http://127.0.0.1:{CALLBACK_PORT}/callback")
    }
}

#[derive(Serialize, Deserialize, Clone)]
struct Saved {
    name: String,
    refresh: String,
}

/// How long a game Rustendo gave waits to be started.
const READY_FOR: std::time::Duration = std::time::Duration::from_secs(60);

#[derive(Default)]
struct State {
    /// Signing in now: the page to open again.
    url: Option<String>,
    error: Option<String>,
    name: Option<String>,
    /// Asking Rustendo for a game ([`Rustendo::play`]).
    connecting: bool,
    /// A game Rustendo gave, for the launcher to start ([`Rustendo::take_ready`]), and when.
    ready: Option<(Session, std::time::Instant)>,
}

struct Inner {
    file: PathBuf,
    state: Mutex<State>,
    /// The sign-in running (a newer one or a cancel ends it).
    attempt: AtomicU64,
}

#[derive(Clone)]
pub struct Rustendo(Arc<Inner>);

/// What one game needs from Rustendo (handed to the game's supervisor, see [`Files`]).
#[derive(Serialize, Deserialize, Clone)]
pub struct Session {
    server: String,
    nat: String,
    token: String,
    certificates: String,
    friends: String,
    /// The signed-in name, for the in-game menu.
    player: String,
}

fn form(fields: &[(&str, &str)]) -> String {
    let encode = |text: &str| {
        text.bytes()
            .map(|b| match b {
                b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => {
                    (b as char).to_string()
                }
                _ => format!("%{b:02X}"),
            })
            .collect::<String>()
    };
    fields
        .iter()
        .map(|(k, v)| format!("{k}={}", encode(v)))
        .collect::<Vec<_>>()
        .join("&")
}

fn random() -> String {
    let mut bytes = [0u8; 32];
    rand::RngCore::fill_bytes(&mut rand::thread_rng(), &mut bytes);
    base64url(&bytes)
}

fn base64url(data: &[u8]) -> String {
    const ABC: &[u8] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    data.chunks(3)
        .flat_map(|c| {
            let n = c
                .iter()
                .enumerate()
                .fold(0u32, |n, (i, b)| n | u32::from(*b) << (16 - 8 * i));
            (0..=c.len()).map(move |i| ABC[(n >> (18 - 6 * i) & 63) as usize] as char)
        })
        .collect()
}

/// A friend line for the game (runtime/mk8/net/infinity_friends.h): id, state (0 offline, 1 online, 2 playing
/// online), whether in this game, what their game shows (`-`: nothing), name.
// shortcut: no friend's room reaches the game (`-`), so joining a friend from the list does not work yet; pass the
// game's shown presence through Rustendo's /api/presence when it carries it.
fn friend_lines(body: &Value) -> String {
    let Some(list) = body["friends"].as_array() else {
        return String::new();
    };
    list.iter()
        .take(MAX_FRIENDS)
        .filter_map(|f| {
            let pid = f["pid"].as_u64()?;
            let name = f["username"].as_str()?;
            let name_ok =
                !name.is_empty() && name.len() <= 32 && name.bytes().all(|c| c.is_ascii_graphic());
            if !name_ok {
                return None;
            }
            let state = f["presence"]["status"].as_u64().unwrap_or(0).min(2);
            let here = f["presence"]["app_id"].as_str() == Some(TITLE);
            Some(format!("{pid} {state} {} - {name}\n", u8::from(here)))
        })
        .collect()
}

/// The first IPv4 address of `host[:port]`.
fn ipv4(host: &str, port: u16) -> Result<SocketAddr> {
    let target = if host.contains(':') {
        host.to_owned()
    } else {
        format!("{host}:{port}")
    };
    target
        .to_socket_addrs()
        .map_err(|e| format!("Rustendo ({host}): {e}"))?
        .find(SocketAddr::is_ipv4)
        .ok_or_else(|| format!("Rustendo ({host}): sem endereço IPv4."))
}

impl Inner {
    fn state(&self) -> std::sync::MutexGuard<'_, State> {
        self.state.lock().unwrap_or_else(PoisonError::into_inner)
    }

    fn saved(&self) -> Option<Saved> {
        let text = crate::infinity::read_private(&self.file)?;
        serde_json::from_str(&text).ok()
    }

    fn save(&self, saved: &Saved) -> Result<()> {
        crate::infinity::write_private(
            &self.file,
            &json!({"name": saved.name, "refresh": saved.refresh}).to_string(),
        )
        .ok_or_else(|| "Não foi possível salvar a conta do Rustendo.".to_owned())
    }

    /// The token endpoint's answer, or its status (0: no answer) and what to tell the player.
    fn token_call(
        &self,
        target: &Target,
        fields: &[(&str, &str)],
    ) -> std::result::Result<Value, (u16, String)> {
        let url = format!("{}/api/oauth/token", target.api);
        let answer = crate::infinity::request_form(&url, &form(fields));
        match answer.status {
            200 => Ok(answer.body),
            0 => Err((0, "O Rustendo não respondeu.".into())),
            code @ (400 | 401) => {
                Err((code, "A entrada no Rustendo expirou: entre de novo.".into()))
            }
            code => Err((
                code,
                format!("O Rustendo não aceitou a entrada agora ({code}). Tente de novo."),
            )),
        }
    }

    /// Waits for the browser to come back with the code, then keeps the account.
    fn sign_in(&self, attempt: u64, listener: TcpListener, verifier: String, state: String) {
        let target = Target::get();
        let ends = Instant::now() + SIGN_IN_TIME;
        let code = loop {
            if self.attempt.load(Ordering::SeqCst) != attempt {
                return;
            }
            if Instant::now() > ends {
                return self.end(attempt, Some("A entrada no Rustendo expirou.".into()));
            }
            let Ok((mut stream, _)) = listener.accept() else {
                std::thread::sleep(Duration::from_millis(200));
                continue;
            };
            let _ = stream.set_nonblocking(false);
            let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
            let mut request = [0u8; 4096];
            let n = stream.read(&mut request).unwrap_or(0);
            let line = String::from_utf8_lossy(&request[..n]);
            let path = line.split_whitespace().nth(1).unwrap_or("");
            let Some(query) = path.strip_prefix("/callback?") else {
                let _ = stream.write_all(
                    b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n",
                );
                continue;
            };
            let field = |key: &str| {
                query
                    .split('&')
                    .find_map(|pair| pair.strip_prefix(&format!("{key}=")))
                    .unwrap_or("")
                    .to_owned()
            };
            let mine = field("state") == state;
            let (status, page) = if mine {
                (
                    "200 OK",
                    "MK8-online: you can close this tab and go back to the launcher.",
                )
            } else {
                ("400 Bad Request", "MK8-online: this sign-in page is out of date. Sign in again from the launcher.")
            };
            let _ = stream.write_all(
                format!("HTTP/1.1 {status}\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{page}", page.len())
                    .as_bytes(),
            );
            if !mine {
                continue; // not this sign-in's page
            }
            match field("code") {
                code if !code.is_empty() => break code,
                _ => return self.end(attempt, Some("A entrada no Rustendo foi cancelada.".into())),
            }
        };
        drop(listener);
        let redirect = Target::redirect();
        let tokens = self.token_call(
            &target,
            &[
                ("grant_type", "authorization_code"),
                ("client_id", &target.client),
                ("redirect_uri", &redirect),
                ("code", &code),
                ("code_verifier", &verifier),
            ],
        );
        let finished = tokens.map_err(|(_, error)| error).and_then(|tokens| {
            let access = tokens["access_token"].as_str().unwrap_or("");
            let refresh = tokens["refresh_token"].as_str().unwrap_or("");
            let me = crate::infinity::request_get(&format!("{}/api/me", target.api), access);
            let name = me.body["username"]
                .as_str()
                .or(me.body["account"]["username"].as_str())
                .unwrap_or("")
                .to_owned();
            if refresh.is_empty() || name.is_empty() {
                return Err("O Rustendo deu uma resposta inesperada.".into());
            }
            let saved = Saved {
                name,
                refresh: refresh.into(),
            };
            self.save(&saved).map(|()| saved.name)
        });
        if self.attempt.load(Ordering::SeqCst) != attempt {
            return;
        }
        match finished {
            Ok(name) => {
                self.state().name = Some(name);
                self.end(attempt, None);
            }
            Err(error) => self.end(attempt, Some(error)),
        }
    }

    fn end(&self, attempt: u64, error: Option<String>) {
        if self.attempt.load(Ordering::SeqCst) == attempt {
            let mut state = self.state();
            state.url = None;
            state.error = error;
        }
    }
}

impl Rustendo {
    pub fn new(local: &Path) -> Self {
        let inner = Inner {
            file: local.join("rustendo-account.dat"),
            state: Mutex::default(),
            attempt: AtomicU64::new(0),
        };
        inner.state().name = inner.saved().map(|s| s.name);
        Self(Arc::new(inner))
    }

    pub fn status(&self) -> Value {
        let state = self.0.state();
        json!({
            "signed_in": state.name.is_some(),
            "name": state.name,
            "signing_in": state.url.is_some(),
            "url": state.url,
            "error": state.error,
            "connecting": state.connecting,
            "register": format!("{API}/register"),
        })
    }

    /// Opens Rustendo's sign-in page; the browser comes back to this computer.
    pub fn login(&self, open: bool) -> Result<()> {
        let target = Target::get();
        let listener = TcpListener::bind(("127.0.0.1", CALLBACK_PORT))
            .map_err(|_| format!("A porta {CALLBACK_PORT} deste computador está em uso: feche o que a usa e tente de novo."))?;
        listener.set_nonblocking(true).map_err(|e| e.to_string())?;
        let verifier = random();
        let challenge = base64url(&Sha256::digest(verifier.as_bytes()));
        let state = random();
        let url = format!(
            "{}/api/oauth/authorize?{}",
            target.api,
            form(&[
                ("response_type", "code"),
                ("client_id", &target.client),
                ("redirect_uri", &Target::redirect()),
                ("scope", SCOPES),
                ("state", &state),
                ("code_challenge", &challenge),
                ("code_challenge_method", "S256"),
            ])
        );
        let attempt = self.0.attempt.fetch_add(1, Ordering::SeqCst) + 1;
        {
            let mut s = self.0.state();
            s.url = Some(url.clone());
            s.error = None;
        }
        if open {
            let _ = crate::server::open_url(&url);
        }
        let inner = self.0.clone();
        std::thread::spawn(move || inner.sign_in(attempt, listener, verifier, state));
        Ok(())
    }

    pub fn cancel(&self) {
        self.0.attempt.fetch_add(1, Ordering::SeqCst);
        self.0.state().url = None;
    }

    pub fn reopen(&self) -> Result<()> {
        let url = self
            .0
            .state()
            .url
            .clone()
            .ok_or("Nenhuma entrada em andamento.")?;
        crate::server::open_url(&url).map_err(|e| e.to_string())
    }

    pub fn logout(&self) -> Result<()> {
        self.cancel();
        match fs::remove_file(&self.0.file) {
            Err(e) if e.kind() != std::io::ErrorKind::NotFound => return Err(e.to_string()),
            _ => (),
        }
        let mut state = self.0.state();
        state.name = None;
        state.error = None;
        state.ready = None;
        Ok(())
    }

    /// Asks Rustendo for a game away from the launcher's API (a slow Rustendo takes a while); the game starts once
    /// [`Self::take_ready`] gives it.
    pub fn play(&self) {
        {
            let mut state = self.0.state();
            if state.connecting {
                return;
            }
            state.connecting = true;
            state.error = None;
            state.ready = None;
        }
        let rustendo = self.clone();
        std::thread::spawn(move || {
            let session = rustendo.session();
            let mut state = rustendo.0.state();
            state.connecting = false;
            match session {
                Ok(session) if state.name.is_some() => {
                    state.ready = Some((session, std::time::Instant::now()))
                }
                Ok(_) => (), // signed out meanwhile
                Err(error) => state.error = Some(error),
            }
        });
    }

    /// The game Rustendo gave, once. One nobody started within [`READY_FOR`] is dropped: its NEX token may have
    /// expired, and starting the game long after the click would surprise the player.
    pub fn take_ready(&self) -> Option<Session> {
        let mut state = self.0.state();
        let (session, at) = state.ready.take()?;
        if at.elapsed() > READY_FOR {
            state.error = Some("A conexão com o Rustendo expirou. Tente de novo.".into());
            return None;
        }
        Some(session)
    }

    /// The game could not start.
    pub fn fail(&self, error: String) {
        self.0.state().error = Some(error);
    }

    /// Everything one game needs, asked of Rustendo now. Signs out when Rustendo no longer takes the sign-in.
    fn session(&self) -> Result<Session> {
        let target = Target::get();
        let saved = self.0.saved().ok_or("Entre no Rustendo na aba Online.")?;
        let tokens = self.0.token_call(
            &target,
            &[
                ("grant_type", "refresh_token"),
                ("client_id", &target.client),
                ("refresh_token", &saved.refresh),
            ],
        );
        let tokens = match tokens {
            Ok(tokens) => tokens,
            Err((status, error)) => {
                // Only a refused sign-in signs out; an outage (429, 5xx, no answer) keeps the account.
                if matches!(status, 400 | 401) {
                    let _ = self.logout();
                }
                return Err(error);
            }
        };
        let access = tokens["access_token"].as_str().unwrap_or("");
        // Refresh tokens are used once: keep the new one. Without it the saved one no longer works either.
        if let Some(refresh) = tokens["refresh_token"].as_str() {
            let kept = self.0.save(&Saved {
                name: saved.name.clone(),
                refresh: refresh.into(),
            });
            if kept.is_err() {
                let _ = self.logout();
                return Err(
                    "Não foi possível salvar a nova entrada do Rustendo: entre de novo.".into(),
                );
            }
        }
        let nex = crate::infinity::request_get(&format!("{}/api/nex-token", target.api), access);
        if nex.status == 403 {
            return Err("O Rustendo recusou o jogo online desta conta: confirme o e-mail em rustendo.network.".into());
        }
        let token = nex.body["nex_token"].as_str().filter(|_| nex.status == 200);
        if token.is_some_and(|token| !crate::infinity::usable_ticket(token)) {
            return Err("O Rustendo deu um acesso ao jogo online que o jogo não aceita. Atualize o MK8-online.".into());
        }
        let config = crate::infinity::request_get(
            &format!("{}/api/developers/network-config?game=mk8dx", target.api),
            access,
        );
        let certificates = config.body["ca_pem"]
            .as_str()
            .filter(|_| config.status == 200);
        let (Some(token), Some(certificates)) = (token, certificates) else {
            return Err("O Rustendo não deu o acesso ao jogo online. Tente de novo.".into());
        };
        let friends = crate::infinity::request_get(&format!("{}/api/friends", target.api), access);
        let server = ipv4(&target.server, 443)?;
        let nat = ipv4(&target.nat, 10025)?;
        Ok(Session {
            server: server.to_string(),
            nat: nat.ip().to_string(),
            token: token.into(),
            certificates: certificates.into(),
            friends: friend_lines(&friends.body),
            player: self.0.state().name.clone().unwrap_or_default(),
        })
    }
}

/// What the in-game menu reads of the session (runtime/mk8/ui/menu_infinity.h): the player's name, and that Rustendo
/// does not list rooms. Without it the menu would wait for rooms forever and show no account name.
fn status_lines(player: &str) -> String {
    let player: String = player
        .chars()
        .filter(|c| !c.is_control())
        .take(32)
        .collect();
    let player = if player.is_empty() {
        "-".into()
    } else {
        player
    };
    format!("player\t{player}\nunlisted\n")
}

/// The files one game reads, in `<local>/rustendo-session`, removed when the game ends.
pub struct Files {
    folder: PathBuf,
    environment: Vec<(&'static str, OsString)>,
}

impl Files {
    pub fn new(session: &Session, local: &Path) -> Result<Self> {
        let folder = local.join("rustendo-session");
        let _ = fs::remove_dir_all(&folder); // left by a launcher that was ended
        let path = |name: &str| folder.join(name);
        let written = fs::create_dir_all(&folder)
            .and_then(|()| fs::write(path("ticket"), &session.token))
            .and_then(|()| fs::write(path("ca.pem"), &session.certificates))
            .and_then(|()| fs::write(path("friends"), &session.friends))
            .and_then(|()| fs::write(path("shown"), ""))
            .and_then(|()| fs::write(path("status"), status_lines(&session.player)));
        if let Err(error) = written {
            let _ = fs::remove_dir_all(&folder);
            return Err(error.to_string());
        }
        let environment = vec![
            ("RECOMP_NET_BACKEND", "infinity".into()),
            ("RECOMP_INFINITY_SERVER", session.server.clone().into()),
            ("RECOMP_INFINITY_NAME", OsString::new()),
            ("RECOMP_RUSTENDO_NAT", session.nat.clone().into()),
            ("RECOMP_NET_TLS_CA", path("ca.pem").into()),
            ("RECOMP_NET_ID_TOKEN_FILE", path("ticket").into()),
            ("RECOMP_INFINITY_FRIENDS", path("friends").into()),
            ("RECOMP_INFINITY_SHOWN", path("shown").into()),
            ("RECOMP_INFINITY_STATUS", path("status").into()),
        ];
        Ok(Self {
            folder,
            environment,
        })
    }

    /// How the game is told of the server.
    pub fn environment(&self) -> &[(&'static str, OsString)] {
        &self.environment
    }
}

impl Drop for Files {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.folder);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_menu_status_names_the_player_and_lists_no_rooms() {
        assert_eq!(status_lines("Ana"), "player\tAna\nunlisted\n");
        assert_eq!(status_lines("A\tna\n"), "player\tAna\nunlisted\n");
        assert_eq!(status_lines(""), "player\t-\nunlisted\n");
    }

    #[test]
    fn pkce_challenge_is_base64url_sha256() {
        // RFC 7636 appendix B.
        let verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk";
        assert_eq!(
            base64url(&Sha256::digest(verifier)),
            "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
        );
        assert_ne!(random(), random());
    }

    #[test]
    fn friends_the_game_reads() {
        let body = json!({"friends": [
            {"pid": 1000001, "username": "Ana", "presence": {"status": 2, "app_id": TITLE}},
            {"pid": 1000002, "username": "Bia", "presence": {"status": 1, "app_id": "0100abc"}},
            {"pid": 1000003, "username": "bad name", "presence": {"status": 0}},
            {"pid": 1000004, "username": "Cai"},
        ]});
        assert_eq!(
            friend_lines(&body),
            "1000001 2 1 - Ana\n1000002 1 0 - Bia\n1000004 0 0 - Cai\n"
        );
    }

    #[test]
    fn checks_the_game_ticket() {
        assert!(crate::infinity::usable_ticket("abc.DEF-1_2"));
        assert!(!crate::infinity::usable_ticket(""));
        assert!(!crate::infinity::usable_ticket("a b"));
        // Rustendo's longer JWT and base64 tokens are taken; beyond what the runtime reads, not.
        assert!(crate::infinity::usable_ticket(&format!(
            "{}.{}+/=",
            "a".repeat(600),
            "b".repeat(400)
        )));
        assert!(!crate::infinity::usable_ticket(&"a".repeat(2048)));
        assert!(!crate::infinity::usable_ticket("a\"b"));
    }

    #[test]
    fn form_encodes_fields() {
        assert_eq!(
            form(&[("a", "b c"), ("r", "http://x/y?z=1")]),
            "a=b%20c&r=http%3A%2F%2Fx%2Fy%3Fz%3D1"
        );
    }
}
