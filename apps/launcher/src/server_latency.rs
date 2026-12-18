//! Which online server answers faster from this computer: Infinity's official server (São Paulo, Brazil) or
//! Rustendo's (Falkenstein, Germany). The launcher measures it in the background and suggests one; both stay open.
//!
//! The time to open a TCP connection to each game server is about one round trip. Both addresses are the game servers
//! themselves, not behind a CDN, so the time is the distance to the server. A race connects the players directly, so
//! this says how fast rooms are found and joined, and roughly where the player is.
//!
//! Which suggestion the player was last told about is kept in `local/server-advice.json`, so the notification is shown
//! again only when the suggestion changes.

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::net::{SocketAddr, TcpStream, ToSocketAddrs};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

/// The game servers, as their own sites and the Infinity directory give them.
const INFINITY: &str = "deluxekartmp.infinitymp.dev:443";
const RUSTENDO: &str = "edge.srv1.rustendo.network:443";
/// Connections per server; the fastest counts (the others can wait on Wi-Fi or another download).
const TRIES: usize = 3;
const TIMEOUT: Duration = Duration::from_secs(3);
/// Measured again after this long, when the launcher asks.
const FRESH: Duration = Duration::from_secs(30 * 60);
/// Closer than this (or than 20% of the faster time) and the two count as the same.
const SAME_MS: u32 = 25;

#[derive(Default)]
struct State {
    measuring: bool,
    measured: Option<Instant>,
    infinity: Option<u32>,
    rustendo: Option<u32>,
}

#[derive(Serialize, Deserialize, Default)]
struct Saved {
    /// The suggestion the player was last notified about.
    #[serde(default)]
    advised: String,
}

#[derive(Clone)]
pub struct Latency(Arc<Inner>);

struct Inner {
    file: PathBuf,
    infinity: String,
    rustendo: String,
    state: Mutex<State>,
}

/// A test address from the environment: only this computer.
fn local_override(variable: &str, official: &str) -> String {
    std::env::var(variable)
        .ok()
        .filter(|address| {
            address
                .strip_prefix("127.0.0.1:")
                .is_some_and(|port| port.parse::<u16>().is_ok())
        })
        .unwrap_or_else(|| official.to_owned())
}

/// The fastest of [`TRIES`] connections to `address`, in milliseconds; `None` when it does not answer.
fn round_trip(address: &str) -> Option<u32> {
    let target: SocketAddr = address
        .to_socket_addrs()
        .ok()?
        .min_by_key(|a| !a.is_ipv4())?;
    (0..TRIES)
        .filter_map(|_| {
            let start = Instant::now();
            TcpStream::connect_timeout(&target, TIMEOUT)
                .ok()
                .map(|_| start.elapsed())
        })
        .min()
        .map(|time| u32::try_from(time.as_millis()).unwrap_or(u32::MAX).max(1))
}

/// The suggested server: "infinity", "rustendo", "both" (about the same), or `None` (neither answered).
fn best(infinity: Option<u32>, rustendo: Option<u32>) -> Option<&'static str> {
    match (infinity, rustendo) {
        (Some(i), Some(r)) => {
            let margin = SAME_MS.max(i.min(r) / 5);
            Some(if i.abs_diff(r) <= margin {
                "both"
            } else if i < r {
                "infinity"
            } else {
                "rustendo"
            })
        }
        (Some(_), None) => Some("infinity"),
        (None, Some(_)) => Some("rustendo"),
        (None, None) => None,
    }
}

impl Latency {
    pub fn new(local: &Path) -> Self {
        Self::with(
            local,
            local_override("MK8_LATENCY_INFINITY", INFINITY),
            local_override("MK8_LATENCY_RUSTENDO", RUSTENDO),
        )
    }

    fn with(local: &Path, infinity: String, rustendo: String) -> Self {
        Self(Arc::new(Inner {
            file: local.join("server-advice.json"),
            infinity,
            rustendo,
            state: Mutex::new(State::default()),
        }))
    }

    fn saved(&self) -> Saved {
        std::fs::read_to_string(&self.0.file)
            .ok()
            .and_then(|text| serde_json::from_str(&text).ok())
            .unwrap_or_default()
    }

    /// Measures in the background when there is no recent measurement.
    fn refresh(&self) {
        {
            let mut state = self.0.state.lock().unwrap();
            if state.measuring || state.measured.is_some_and(|at| at.elapsed() < FRESH) {
                return;
            }
            state.measuring = true;
        }
        let latency = self.clone();
        std::thread::spawn(move || {
            let (infinity, rustendo) = std::thread::scope(|scope| {
                let i = scope.spawn(|| round_trip(&latency.0.infinity));
                let r = scope.spawn(|| round_trip(&latency.0.rustendo));
                (i.join().ok().flatten(), r.join().ok().flatten())
            });
            let mut state = latency.0.state.lock().unwrap();
            *state = State {
                measuring: false,
                measured: Some(Instant::now()),
                infinity,
                rustendo,
            };
        });
    }

    /// The last measurement, and a new one when it is old.
    pub fn status(&self) -> Value {
        self.refresh();
        let state = self.0.state.lock().unwrap();
        let best = best(state.infinity, state.rustendo);
        json!({
            "measuring": state.measuring,
            "measured": state.measured.is_some(),
            "infinity_ms": state.infinity,
            "rustendo_ms": state.rustendo,
            "best": best,
            // Notify only about a suggestion the player has not been told about yet.
            "new": best.is_some_and(|best| self.saved().advised != best),
        })
    }

    /// The player was told about this suggestion.
    pub fn advised(&self, best: &str) -> Result<(), String> {
        if !matches!(best, "infinity" | "rustendo" | "both") {
            return Err("Servidor inválido.".into());
        }
        let text = serde_json::to_string(&Saved {
            advised: best.to_owned(),
        })
        .map_err(|e| e.to_string())?;
        if let Some(parent) = self.0.file.parent() {
            let _ = std::fs::create_dir_all(parent);
        }
        std::fs::write(&self.0.file, text).map_err(|e| e.to_string())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::net::TcpListener;

    #[test]
    fn the_faster_server_is_suggested_unless_both_are_close() {
        assert_eq!(best(Some(30), Some(220)), Some("infinity"));
        assert_eq!(best(Some(240), Some(35)), Some("rustendo"));
        // Within 25 ms, or within 20% of the faster one: about the same.
        assert_eq!(best(Some(100), Some(120)), Some("both"));
        assert_eq!(best(Some(200), Some(238)), Some("both"));
        assert_eq!(best(Some(200), Some(260)), Some("infinity"));
        assert_eq!(best(None, Some(90)), Some("rustendo"));
        assert_eq!(best(Some(90), None), Some("infinity"));
        assert_eq!(best(None, None), None);
    }

    #[test]
    fn measures_in_the_background_and_remembers_the_notification() {
        let dir = std::env::temp_dir().join(format!("mk8-latency-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        let listener = TcpListener::bind("127.0.0.1:0").unwrap();
        let open = listener.local_addr().unwrap().to_string();
        // A port nobody listens on: refused at once.
        let closed = TcpListener::bind("127.0.0.1:0")
            .unwrap()
            .local_addr()
            .unwrap()
            .to_string();
        let latency = Latency::with(&dir, open, closed);
        let first = latency.status();
        assert_eq!(first["measured"], false);
        let deadline = Instant::now() + Duration::from_secs(10);
        let status = loop {
            let status = latency.status();
            if status["measured"] == true {
                break status;
            }
            assert!(Instant::now() < deadline);
            std::thread::sleep(Duration::from_millis(20));
        };
        assert!(status["infinity_ms"].as_u64().is_some());
        assert_eq!(status["rustendo_ms"], Value::Null);
        assert_eq!(status["best"], "infinity");
        assert_eq!(status["new"], true);
        latency.advised("infinity").unwrap();
        assert_eq!(latency.status()["new"], false);
        assert!(latency.advised("nextendo").is_err());
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn only_this_computer_replaces_the_servers() {
        assert_eq!(local_override("MK8_LATENCY_TEST_UNSET", INFINITY), INFINITY);
        std::env::set_var("MK8_LATENCY_TEST_REMOTE", "203.0.113.9:443");
        assert_eq!(
            local_override("MK8_LATENCY_TEST_REMOTE", RUSTENDO),
            RUSTENDO
        );
        std::env::set_var("MK8_LATENCY_TEST_LOCAL", "127.0.0.1:4000");
        assert_eq!(
            local_override("MK8_LATENCY_TEST_LOCAL", RUSTENDO),
            "127.0.0.1:4000"
        );
    }
}
