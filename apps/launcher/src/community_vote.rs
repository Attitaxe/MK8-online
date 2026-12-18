//! The community vote on the default online server (Infinity or Rustendo), and the feedback that goes with it.
//!
//! A vote is accepted only from a launcher that started at least one online game, on either server. The launcher
//! keeps a random installation id in `local/community-vote.json`; only its SHA-256 leaves the computer, so the
//! community bot can count one vote per installation (a new vote replaces the old one) without knowing who voted.
//! Nothing is sent before the player presses Send. A vote that could not be delivered is kept and sent again later.

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

type Result<T> = std::result::Result<T, String>;

/// Where votes go: the MK8-online community bot (github.com/tbarnavon/mk8-online-bot, `poll` feature). Empty until
/// the bot's address is published; `MK8_VOTE_URL` overrides it (tests, a staging bot).
const VOTE_URL: &str = "";
/// The servers on the ballot. "both" keeps the two as options for the player.
pub const SERVERS: [&str; 3] = ["infinity", "rustendo", "both"];
/// Where the player plays from. The bot shows the count by region.
pub const REGIONS: [&str; 7] = ["sa", "na", "eu", "asia", "oceania", "africa", "other"];
/// Longest feedback, in characters.
pub const FEEDBACK_MAX: usize = 1000;
/// "Not now" hides the vote prompt at startup for this long.
const SNOOZE: Duration = Duration::from_secs(3 * 24 * 3600);
/// A vote that could not be delivered is tried again at most this often.
const RETRY: Duration = Duration::from_secs(10 * 60);

#[derive(Serialize, Deserialize, Default, Clone, Copy, PartialEq, Debug)]
pub struct Played {
    #[serde(default)]
    pub infinity: u32,
    #[serde(default)]
    pub rustendo: u32,
}

#[derive(Serialize, Deserialize, Clone, PartialEq, Debug)]
pub struct Ballot {
    pub server: String,
    pub region: String,
    /// 1 to 5, only for a server this launcher played on.
    #[serde(default)]
    pub rating_infinity: Option<u8>,
    #[serde(default)]
    pub rating_rustendo: Option<u8>,
    #[serde(default)]
    pub feedback: String,
    /// The launcher's language when voting (pt-BR, en or es).
    #[serde(default)]
    pub language: String,
    /// Seconds since the Unix epoch.
    pub at: u64,
}

#[derive(Serialize, Deserialize, Default, Clone)]
struct Saved {
    #[serde(default)]
    install_id: String,
    #[serde(default)]
    played: Played,
    #[serde(default)]
    ballot: Option<Ballot>,
    /// The ballot has not reached the bot yet.
    #[serde(default)]
    pending: bool,
    #[serde(default)]
    snoozed_until: u64,
    /// The launcher version whose online test notice the player has read.
    #[serde(default)]
    notice_seen: String,
}

#[derive(Default)]
struct Delivery {
    sending: bool,
    last_try: Option<std::time::Instant>,
    error: Option<String>,
}

#[derive(Clone)]
pub struct Vote(Arc<Inner>);

struct Inner {
    file: PathBuf,
    saved: Mutex<Saved>,
    delivery: Mutex<Delivery>,
    url: String,
    /// The notice opens at startup for each new launcher version: not in the tests' `--headless` launcher (where it
    /// would cover the page), unless `MK8_STARTUP_NOTICE=1` asks for it.
    notice: bool,
}

fn now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |d| d.as_secs())
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

/// What leaves the computer instead of the installation id.
fn voter(install_id: &str) -> String {
    hex(&Sha256::digest(
        format!("mk8-online-vote:{install_id}").as_bytes(),
    ))
}

/// Feedback as the bot gets it: no control characters, trimmed, at most [`FEEDBACK_MAX`] characters.
fn clean_feedback(text: &str) -> String {
    let text: String = text
        .chars()
        .map(|c| if c == '\n' || !c.is_control() { c } else { ' ' })
        .collect();
    text.trim().chars().take(FEEDBACK_MAX).collect()
}

impl Vote {
    pub fn new(local: &Path) -> Self {
        Self::with_url(
            local,
            std::env::var("MK8_VOTE_URL").unwrap_or_else(|_| VOTE_URL.to_owned()),
        )
    }

    fn with_url(local: &Path, url: String) -> Self {
        let file = local.join("community-vote.json");
        let mut saved: Saved = std::fs::read_to_string(&file)
            .ok()
            .and_then(|text| serde_json::from_str(&text).ok())
            .unwrap_or_default();
        if saved.install_id.len() != 32 || !saved.install_id.bytes().all(|b| b.is_ascii_hexdigit())
        {
            let mut bytes = [0u8; 16];
            rand::RngCore::fill_bytes(&mut rand::thread_rng(), &mut bytes);
            saved.install_id = hex(&bytes);
        }
        let vote = Self(Arc::new(Inner {
            file,
            saved: Mutex::new(saved),
            delivery: Mutex::default(),
            url: url.trim().to_owned(),
            notice: std::env::var_os("MK8_STARTUP_NOTICE").map_or_else(
                || !std::env::args().any(|a| a == "--headless" || a == "--no-browser"),
                |value| value == "1",
            ),
        }));
        vote.save();
        vote
    }

    fn save(&self) {
        let saved = self.0.saved.lock().unwrap().clone();
        let Ok(text) = serde_json::to_string_pretty(&saved) else {
            return;
        };
        if let Some(parent) = self.0.file.parent() {
            let _ = std::fs::create_dir_all(parent);
        }
        let temporary = self.0.file.with_extension("json.tmp");
        if std::fs::write(&temporary, text).is_ok() {
            let _ = std::fs::rename(&temporary, &self.0.file);
        }
    }

    /// An online game started on `server` ("infinity" or "rustendo").
    pub fn played(&self, server: &str) {
        {
            let mut saved = self.0.saved.lock().unwrap();
            let count = match server {
                "infinity" => &mut saved.played.infinity,
                "rustendo" => &mut saved.played.rustendo,
                _ => return,
            };
            *count = count.saturating_add(1);
        }
        self.save();
    }

    /// The page's view: whether to ask at startup, whether a vote is accepted, and the last vote.
    pub fn status(&self) -> Value {
        self.retry();
        let saved = self.0.saved.lock().unwrap().clone();
        let delivery = self.0.delivery.lock().unwrap();
        let eligible = saved.played.infinity + saved.played.rustendo > 0;
        json!({
            "eligible": eligible,
            "played": saved.played,
            "ballot": saved.ballot,
            "pending": saved.pending,
            "sending": delivery.sending,
            "error": delivery.error,
            "open": !self.0.url.is_empty(),
            // Asked at startup only once the player can vote; before that the Online tab shows the vote.
            "prompt": eligible && saved.ballot.is_none() && saved.snoozed_until <= now(),
            // The online test notice, once per launcher version.
            "notice": self.0.notice && saved.notice_seen != crate::update::CURRENT,
            "servers": SERVERS,
            "regions": REGIONS,
            "feedback_max": FEEDBACK_MAX,
        })
    }

    /// The player read this version's online test notice.
    pub fn notice_seen(&self) {
        self.0.saved.lock().unwrap().notice_seen = crate::update::CURRENT.to_owned();
        self.save();
    }

    /// "Not now": no prompt at startup for a few days. The vote stays open from the Online tab.
    pub fn snooze(&self) {
        self.0.saved.lock().unwrap().snoozed_until = now() + SNOOZE.as_secs();
        self.save();
    }

    /// Checks and keeps a vote, then sends it away from the launcher's API.
    pub fn cast(&self, body: &Value) -> Result<()> {
        let pick = |key: &str, allowed: &[&str]| -> Result<String> {
            body[key]
                .as_str()
                .filter(|value| allowed.contains(value))
                .map(str::to_owned)
                .ok_or_else(|| "Escolha uma opção em cada pergunta.".to_owned())
        };
        let server = pick("server", &SERVERS)?;
        let region = pick("region", &REGIONS)?;
        let played = self.0.saved.lock().unwrap().played;
        if played.infinity + played.rustendo == 0 {
            return Err(
                "Jogue ao menos uma partida online no Infinity ou no Rustendo antes de votar."
                    .into(),
            );
        }
        let rating = |key: &str, count: u32| -> Result<Option<u8>> {
            match &body[key] {
                Value::Null => Ok(None),
                value => match value.as_u64() {
                    Some(n @ 1..=5) if count > 0 => Ok(Some(n as u8)),
                    Some(1..=5) => {
                        Err("Só dá para avaliar um servidor em que você já jogou.".into())
                    }
                    _ => Err("A nota vai de 1 a 5.".into()),
                },
            }
        };
        let ballot = Ballot {
            server,
            region,
            rating_infinity: rating("rating_infinity", played.infinity)?,
            rating_rustendo: rating("rating_rustendo", played.rustendo)?,
            feedback: clean_feedback(body["feedback"].as_str().unwrap_or("")),
            language: pick("language", &["pt-BR", "en", "es"]).unwrap_or_else(|_| "en".into()),
            at: now(),
        };
        {
            let mut saved = self.0.saved.lock().unwrap();
            saved.ballot = Some(ballot);
            saved.pending = true;
        }
        self.save();
        self.0.delivery.lock().unwrap().error = None;
        self.deliver();
        Ok(())
    }

    /// Sends a kept vote again, at most every [`RETRY`].
    fn retry(&self) {
        let due = {
            let delivery = self.0.delivery.lock().unwrap();
            !delivery.sending && delivery.last_try.is_none_or(|at| at.elapsed() >= RETRY)
        };
        if due && self.0.saved.lock().unwrap().pending {
            self.deliver();
        }
    }

    fn payload(&self) -> Option<Value> {
        let saved = self.0.saved.lock().unwrap();
        let ballot = saved.ballot.as_ref()?;
        Some(json!({
            "v": 1,
            "voter": voter(&saved.install_id),
            "server": ballot.server,
            "region": ballot.region,
            "played": saved.played,
            "ratings": {"infinity": ballot.rating_infinity, "rustendo": ballot.rating_rustendo},
            "feedback": ballot.feedback,
            "launcher": env!("CARGO_PKG_VERSION"),
            "language": ballot.language,
            "os": std::env::consts::OS,
        }))
    }

    fn deliver(&self) {
        if self.0.url.is_empty() {
            return; // Kept until the vote opens.
        }
        {
            let mut delivery = self.0.delivery.lock().unwrap();
            if delivery.sending {
                return;
            }
            delivery.sending = true;
            delivery.last_try = Some(std::time::Instant::now());
        }
        let vote = self.clone();
        std::thread::spawn(move || {
            let ballot = vote.0.saved.lock().unwrap().ballot.clone();
            let result = match vote.payload() {
                Some(payload) => {
                    let answer = crate::infinity::request_json(&vote.0.url, &payload);
                    match answer.status {
                        200..=299 => Ok(()),
                        0 => Err("O bot da comunidade não respondeu. O voto fica salvo e será enviado de novo.".to_owned()),
                        429 => Err("Muitos votos deste endereço agora. O voto fica salvo e será enviado de novo.".to_owned()),
                        code => Err(format!("O bot da comunidade recusou o voto ({code}).")),
                    }
                }
                None => Ok(()),
            };
            // A vote cast while this one was on its way stays pending, and goes next.
            let newer = {
                let mut saved = vote.0.saved.lock().unwrap();
                if result.is_ok() && saved.ballot == ballot {
                    saved.pending = false;
                }
                saved.pending
            };
            vote.save();
            let ok = result.is_ok();
            {
                let mut delivery = vote.0.delivery.lock().unwrap();
                delivery.sending = false;
                delivery.error = result.err();
            }
            if ok && newer {
                vote.deliver();
            }
        });
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{Read, Write};
    use std::net::TcpListener;

    fn folder(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("mk8-vote-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn the_online_notice_opens_once_per_launcher_version() {
        let dir = folder("notice");
        let vote = Vote::with_url(&dir, String::new());
        vote.0.saved.lock().unwrap().notice_seen.clear();
        let shown = vote.0.notice;
        assert_eq!(vote.status()["notice"], shown);
        vote.notice_seen();
        assert_eq!(vote.status()["notice"], false);
        // Kept for the next start; a new version shows it again.
        let again = Vote::with_url(&dir, String::new());
        assert_eq!(again.status()["notice"], false);
        again.0.saved.lock().unwrap().notice_seen = "0.0.1".into();
        assert_eq!(again.status()["notice"], again.0.notice);
    }

    #[test]
    fn a_vote_needs_an_online_game_and_valid_choices() {
        let dir = folder("rules");
        let vote = Vote::with_url(&dir, String::new());
        let ballot = json!({"server": "infinity", "region": "sa", "feedback": "ok"});
        assert!(vote.cast(&ballot).unwrap_err().contains("Jogue ao menos"));
        assert_eq!(vote.status()["eligible"], false);
        vote.played("rustendo");
        assert!(vote
            .cast(&json!({"server": "nextendo", "region": "sa"}))
            .is_err());
        assert!(vote
            .cast(&json!({"server": "infinity", "region": "mars"}))
            .is_err());
        // Infinity was not played here: no rating for it.
        assert!(vote
            .cast(&json!({"server": "infinity", "region": "sa", "rating_infinity": 4}))
            .is_err());
        assert!(vote
            .cast(&json!({"server": "both", "region": "eu", "rating_rustendo": 6}))
            .is_err());
        vote.cast(&json!({"server": "both", "region": "eu", "rating_rustendo": 5, "feedback": " a\u{0007}b \n"}))
            .unwrap();
        let status = vote.status();
        assert_eq!(status["ballot"]["server"], "both");
        assert_eq!(status["ballot"]["feedback"], "a b");
        assert_eq!(status["pending"], true, "no address yet: kept");
        assert_eq!(status["prompt"], false);
        // The installation id and the vote survive a restart; the id never changes.
        let id = vote.0.saved.lock().unwrap().install_id.clone();
        let again = Vote::with_url(&dir, String::new());
        assert_eq!(again.0.saved.lock().unwrap().install_id, id);
        assert_eq!(again.status()["played"]["rustendo"], 1);
        assert_eq!(again.status()["ballot"]["region"], "eu");
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn not_now_hides_the_prompt() {
        let dir = folder("snooze");
        let vote = Vote::with_url(&dir, String::new());
        assert_eq!(vote.status()["prompt"], false, "not before an online game");
        vote.played("infinity");
        assert_eq!(vote.status()["prompt"], true);
        vote.snooze();
        assert_eq!(vote.status()["prompt"], false);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn feedback_is_bounded_and_the_voter_is_a_hash() {
        assert_eq!(
            clean_feedback(&"x".repeat(5000)).chars().count(),
            FEEDBACK_MAX
        );
        let id = "0123456789abcdef0123456789abcdef";
        let hashed = voter(id);
        assert_eq!(hashed.len(), 64);
        assert!(!hashed.contains(id));
        assert_eq!(hashed, voter(id));
    }

    #[test]
    fn the_vote_reaches_the_bot_once() {
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!(
            "http://127.0.0.1:{}/v1/vote",
            listener.local_addr().unwrap().port()
        );
        let server = std::thread::spawn(move || {
            let (mut stream, _) = listener.accept().unwrap();
            stream
                .set_read_timeout(Some(Duration::from_secs(5)))
                .unwrap();
            let mut data = Vec::new();
            let mut buffer = [0u8; 4096];
            loop {
                let n = stream.read(&mut buffer).unwrap_or(0);
                data.extend_from_slice(&buffer[..n]);
                let text = String::from_utf8_lossy(&data);
                if let Some(head) = text.find("\r\n\r\n") {
                    let length = text[..head]
                        .lines()
                        .find_map(|line| {
                            line.to_ascii_lowercase()
                                .strip_prefix("content-length:")
                                .map(|v| v.trim().parse::<usize>().unwrap())
                        })
                        .unwrap_or(0);
                    if data.len() >= head + 4 + length {
                        break;
                    }
                }
                if n == 0 {
                    break;
                }
            }
            stream
                .write_all(b"HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n")
                .unwrap();
            String::from_utf8(data).unwrap()
        });
        let dir = folder("deliver");
        let vote = Vote::with_url(&dir, url);
        vote.played("infinity");
        vote.cast(
            &json!({"server": "infinity", "region": "sa", "rating_infinity": 4, "feedback": "Bom"}),
        )
        .unwrap();
        let request = server.join().unwrap();
        let body: Value =
            serde_json::from_str(&request[request.find("\r\n\r\n").unwrap() + 4..]).unwrap();
        assert_eq!(body["server"], "infinity");
        assert_eq!(body["ratings"]["infinity"], 4);
        assert_eq!(body["played"]["infinity"], 1);
        assert_eq!(body["voter"].as_str().unwrap().len(), 64);
        assert!(!request.contains(&vote.0.saved.lock().unwrap().install_id));
        for _ in 0..100 {
            if vote.status()["pending"] == false {
                break;
            }
            std::thread::sleep(Duration::from_millis(50));
        }
        assert_eq!(vote.status()["pending"], false);
        let _ = std::fs::remove_dir_all(&dir);
    }
}
