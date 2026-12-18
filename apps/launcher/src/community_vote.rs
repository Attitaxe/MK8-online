//! The community vote on the default online server (Infinity or Rustendo).
//!
//! The vote itself happens in Discord, on the community bot's poll message (github.com/tbarnavon/mk8-online-bot,
//! `polls` in its config.yml): one vote per Discord account, final once cast, with comments in a thread under it. The
//! launcher only explains the two servers and links there; it sends nothing. It keeps, in
//! `local/community-vote.json`, how many online games were started on each server (the vote is offered at startup
//! after the first one), when "Not now" was pressed, whether the player already opened the poll, and which launcher
//! version's online test notice was read.

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

/// The MK8-online community server.
pub const INVITE: &str = "https://discord.gg/Ge6uuhhd7s";
/// The channel of the poll message (#dev-chat; the bot's `polls[].channelId` when set).
pub const POLL: &str = "https://discord.com/channels/1572323494446891122/1572325631100981459";
/// "Not now" hides the vote prompt at startup for this long.
const SNOOZE: Duration = Duration::from_secs(3 * 24 * 3600);

#[derive(Serialize, Deserialize, Default, Clone, Copy, PartialEq, Debug)]
pub struct Played {
    #[serde(default)]
    pub infinity: u32,
    #[serde(default)]
    pub rustendo: u32,
}

#[derive(Serialize, Deserialize, Default, Clone)]
struct Saved {
    #[serde(default)]
    played: Played,
    #[serde(default)]
    snoozed_until: u64,
    /// The player opened the poll in Discord: no more prompts at startup.
    #[serde(default)]
    opened: bool,
    /// The launcher version whose online test notice the player has read.
    #[serde(default)]
    notice_seen: String,
}

#[derive(Clone)]
pub struct Vote(Arc<Inner>);

struct Inner {
    file: PathBuf,
    saved: Mutex<Saved>,
    /// The notice opens at startup for each new launcher version: not in the tests' `--headless` launcher (where it
    /// would cover the page), unless `MK8_STARTUP_NOTICE=1` asks for it.
    notice: bool,
}

fn now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |d| d.as_secs())
}

impl Vote {
    pub fn new(local: &Path) -> Self {
        let notice = std::env::var_os("MK8_STARTUP_NOTICE").map_or_else(
            || !std::env::args().any(|a| a == "--headless" || a == "--no-browser"),
            |value| value == "1",
        );
        Self::with(local, notice)
    }

    fn with(local: &Path, notice: bool) -> Self {
        let file = local.join("community-vote.json");
        // (a file from the launcher that sent votes itself keeps its counts; the rest is ignored)
        let saved: Saved = std::fs::read_to_string(&file)
            .ok()
            .and_then(|text| serde_json::from_str(&text).ok())
            .unwrap_or_default();
        Self(Arc::new(Inner {
            file,
            saved: Mutex::new(saved),
            notice,
        }))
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

    pub fn status(&self) -> Value {
        let saved = self.0.saved.lock().unwrap().clone();
        let played = saved.played.infinity + saved.played.rustendo > 0;
        json!({
            "played": saved.played,
            // Offered at startup after the first online game, until the poll is opened.
            "prompt": played && !saved.opened && saved.snoozed_until <= now(),
            "opened": saved.opened,
            // The online test notice, once per launcher version.
            "notice": self.0.notice && saved.notice_seen != crate::update::CURRENT,
            "invite": INVITE,
            "poll": POLL,
        })
    }

    /// The player went to the poll in Discord.
    pub fn opened(&self) {
        self.0.saved.lock().unwrap().opened = true;
        self.save();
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
}

#[cfg(test)]
mod tests {
    use super::*;

    fn folder(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("mk8-vote-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn the_online_notice_opens_once_per_launcher_version() {
        let dir = folder("notice");
        let vote = Vote::with(&dir, true);
        assert_eq!(vote.status()["notice"], true);
        vote.notice_seen();
        assert_eq!(vote.status()["notice"], false);
        // Kept for the next start; a new version shows it again.
        let again = Vote::with(&dir, true);
        assert_eq!(again.status()["notice"], false);
        again.0.saved.lock().unwrap().notice_seen = "0.0.1".into();
        assert_eq!(again.status()["notice"], true);
        // The tests' launcher never shows it.
        assert_eq!(Vote::with(&dir, false).status()["notice"], false);
    }

    #[test]
    fn the_vote_is_offered_after_an_online_game_until_the_poll_is_opened() {
        let dir = folder("prompt");
        let vote = Vote::with(&dir, false);
        assert_eq!(vote.status()["prompt"], false);
        vote.played("rustendo");
        vote.played("nextendo"); // (not a server on the ballot)
        assert_eq!(vote.status()["prompt"], true);
        assert_eq!(
            vote.status()["played"],
            json!({"infinity": 0, "rustendo": 1})
        );
        vote.snooze();
        assert_eq!(vote.status()["prompt"], false);
        vote.0.saved.lock().unwrap().snoozed_until = 0;
        vote.opened();
        let again = Vote::with(&dir, false);
        assert_eq!(again.status()["prompt"], false);
        assert_eq!(again.status()["opened"], true);
        assert!(again.status()["poll"]
            .as_str()
            .unwrap()
            .starts_with("https://discord.com/channels/"));
    }

    #[test]
    fn a_file_from_the_launcher_that_sent_votes_keeps_its_counts() {
        let dir = folder("older");
        std::fs::write(
            dir.join("community-vote.json"),
            r#"{"install_id":"00112233445566778899aabbccddeeff","played":{"infinity":3,"rustendo":0},"ballot":null,"pending":false,"snoozed_until":0}"#,
        )
        .unwrap();
        let vote = Vote::with(&dir, false);
        assert_eq!(vote.status()["played"]["infinity"], 3);
        assert_eq!(vote.status()["prompt"], true);
    }
}
