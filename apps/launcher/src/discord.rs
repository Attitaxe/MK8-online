//! Optional Discord desktop RPC. Only the per-game supervisor owns this connection.
#[cfg(test)]
use crate::discord_race::{test_race, Race};
use crate::discord_race::{Feed, Presence};
use serde_json::{json, Value};
use std::io::{self, Read, Write};
use std::time::Instant;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

fn application_id(value: Option<&str>) -> Option<u64> {
    let id = value?.parse::<u64>().ok()?;
    (id != 0).then_some(id)
}

/// The project's public Discord application ("MK8 Online"): its name, icon and art assets are what Discord shows.
/// An application ID is public (it is sent to Discord in the clear); it is not a token or secret.
const DEFAULT_APPLICATION_ID: u64 = 1572322889800351754;
/// The Rich Presence art asset uploaded to that application (Developer Portal → Rich Presence → Art Assets).
const LARGE_IMAGE: &str = "mk8_online_logo";

fn chosen_id(value: Option<&str>) -> Option<u64> {
    // MK8_DISCORD_APP_ID replaces the default (a fork's own application); an invalid value or 0 turns it off
    match value {
        Some(value) => application_id(Some(value)),
        None => Some(DEFAULT_APPLICATION_ID),
    }
}

pub fn configured_id() -> Option<u64> {
    chosen_id(std::env::var("MK8_DISCORD_APP_ID").ok().as_deref())
}

/// Online rooms hold 12 racers; Discord shows the party as "(5 of 12)" after the state.
const ONLINE_SEATS: u8 = 12;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Room {
    Friendroom,
    Worldwide,
}

impl Room {
    fn label(self) -> &'static str {
        match self {
            Room::Friendroom => "Friendroom",
            Room::Worldwide => "Worldwide",
        }
    }
}

fn party(data: &mut Value, humans: Option<u8>) {
    if let Some(n) = humans {
        data["party"] = json!({"size":[n, ONLINE_SEATS]});
    }
}

/// Menu: the logo. Lobby: the room and its party. Race: the course picture with
/// the cup icon, the course on the first line and mode (and room) on the second.
fn activity(pid: u32, start: u64, presence: Option<Presence>, room: Option<Room>) -> Value {
    let mut packet = json!({
        "cmd":"SET_ACTIVITY", "nonce":pid.to_string(),
        "args":{"pid":pid,"activity":{
            "details":"In menu",
            "timestamps":{"start":start},
            "assets":{"large_image":LARGE_IMAGE,"large_text":"MK8 Online"}
        }}
    });
    let data = &mut packet["args"]["activity"];
    match presence {
        None | Some(Presence::Menu) => {}
        Some(Presence::Friendroom(n) | Presence::Worldwide(n)) => {
            let room = match presence {
                Some(Presence::Friendroom(_)) => Room::Friendroom,
                _ => Room::Worldwide,
            };
            data["details"] = json!(room.label());
            data["state"] = json!("In the lobby");
            party(data, n);
        }
        Some(Presence::Racing(race)) => {
            data["details"] = json!(race.course);
            // Battle courses have no cup: keep the project logo as the small image.
            let (small, small_text) = race
                .cup
                .map_or((LARGE_IMAGE, "MK8 Online"), |cup| (cup.image, cup.name));
            data["assets"] = json!({
                "large_image":race.image, "large_text":race.course,
                "small_image":small, "small_text":small_text
            });
            match (room, race.humans) {
                (Some(room), humans) => {
                    data["state"] = json!(format!("{} · {}", room.label(), race.mode));
                    party(data, humans);
                }
                (None, Some(n @ 2..)) => {
                    data["state"] = json!(format!("{} · {n} players", race.mode));
                }
                (None, _) => data["state"] = json!(race.mode),
            }
        }
    }
    packet
}

/// On by default: players show in Discord unless they turn it off (Settings → Launcher settings), which saves
/// `false`. A choice file that is not a plain small file is never followed, and turns the presence off.
pub fn enabled(local: &std::path::Path) -> bool {
    let path = local.join("discord-presence.json");
    if crate::debug_options::plain(&path).is_err() {
        return false;
    }
    match path.metadata() {
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => true,
        Ok(meta) if meta.is_file() && meta.len() <= 32 => {
            mk8_manifest::load::<bool>(&path).unwrap_or(true)
        }
        _ => false,
    }
}

pub fn save(local: &std::path::Path, enabled: bool) -> mk8_manifest::Result<()> {
    let path = local.join("discord-presence.json");
    crate::debug_options::plain(&path)?;
    crate::debug_options::plain(&path.with_extension("json.new"))?;
    mk8_manifest::save(&path, &enabled)
}

pub fn start(pid: u32, local: &std::path::Path, id: u64) {
    let path = local.join("game.log");
    let Ok(start) = SystemTime::now().duration_since(UNIX_EPOCH) else {
        return;
    };
    // The supervisor exits immediately after game.wait(), closing IPC even on a crash.
    // Never block the game on a stalled desktop client or a failed thread spawn.
    let _ = std::thread::Builder::new()
        .name("discord-rpc".into())
        .spawn(move || loop {
            if let Some(mut stream) = (0..10).find_map(connect) {
                let mut log = std::fs::File::open(&path).ok();
                let mut feed = Feed::default();
                // Reconnects wait for a fresh heartbeat, never replay an old race.
                if let Some(file) = &mut log {
                    use std::io::{Seek, SeekFrom};
                    feed = Feed::from_offset(file.seek(SeekFrom::End(0)).unwrap_or_default());
                }
                let _ = session(
                    &mut stream,
                    id,
                    pid,
                    start.as_secs(),
                    Instant::now,
                    readable,
                    || feed.poll(log.as_mut()?, Instant::now()).ok().flatten(),
                );
            }
            std::thread::sleep(Duration::from_secs(15));
        });
}

#[cfg(windows)]
fn connect(index: u8) -> Option<std::fs::File> {
    use std::os::windows::fs::OpenOptionsExt;
    std::fs::OpenOptions::new()
        .read(true)
        .write(true)
        .security_qos_flags(0) // SECURITY_ANONYMOUS
        .open(format!(r"\\.\pipe\discord-ipc-{index}"))
        .ok()
}

#[cfg(unix)]
fn connect(index: u8) -> Option<std::os::unix::net::UnixStream> {
    let dir = ["XDG_RUNTIME_DIR", "TMPDIR", "TMP", "TEMP"]
        .into_iter()
        .filter_map(std::env::var_os)
        .find(|path| !path.is_empty())
        .unwrap_or_else(|| "/tmp".into());
    socket_paths(std::path::Path::new(&dir), index)
        .into_iter()
        .find_map(|path| std::os::unix::net::UnixStream::connect(path).ok())
}

#[cfg(any(unix, test))]
fn socket_paths(dir: &std::path::Path, index: u8) -> [std::path::PathBuf; 3] {
    let name = format!("discord-ipc-{index}");
    [
        dir.join(&name),
        dir.join("app/com.discordapp.Discord").join(&name),
        dir.join("snap.discord").join(name),
    ]
}

fn send(out: &mut impl Write, opcode: u32, data: &[u8]) -> io::Result<()> {
    let mut packet = Vec::with_capacity(8 + data.len());
    packet.extend(opcode.to_le_bytes());
    packet.extend((data.len() as u32).to_le_bytes());
    packet.extend(data);
    out.write_all(&packet)
}

// Discord can stay silent indefinitely after READY. Poll without consuming
// partial frames so a change of course never depends on a Discord ping.
#[cfg(windows)]
fn readable(stream: &std::fs::File) -> io::Result<bool> {
    use std::os::windows::io::AsRawHandle;
    use std::ptr::null_mut;
    let mut available = 0;
    // SAFETY: stream owns the pipe and available is writable for this call.
    let ok = unsafe {
        windows_sys::Win32::System::Pipes::PeekNamedPipe(
            stream.as_raw_handle(),
            null_mut(),
            0,
            null_mut(),
            &mut available,
            null_mut(),
        )
    };
    if ok == 0 {
        return Err(io::Error::last_os_error());
    }
    Ok(available >= 8)
}

#[cfg(unix)]
fn readable(stream: &std::os::unix::net::UnixStream) -> io::Result<bool> {
    use std::os::fd::AsRawFd;
    let mut fd = libc::pollfd {
        fd: stream.as_raw_fd(),
        events: libc::POLLIN,
        revents: 0,
    };
    // SAFETY: one valid descriptor borrowed for the duration of poll.
    match unsafe { libc::poll(&mut fd, 1, 0) } {
        -1 => Err(io::Error::last_os_error()),
        n => Ok(n > 0),
    }
}

// The game can pass through a loading screen between a race and its lobby.
// Keep return checks running through loading and the following race.
#[derive(Default)]
struct RosterSchedule {
    displayed: Option<Presence>,
    after_race: bool,
    checks: Option<(Instant, bool)>,
    awaiting_initial: bool,
    /// The room of the last lobby, so its races show as online. The menu clears it.
    room: Option<Room>,
}

impl RosterSchedule {
    fn check_due(&mut self, now: Instant) -> bool {
        let Some((entered, first_done)) = self.checks else {
            return false;
        };
        let elapsed = now.duration_since(entered);
        if elapsed >= Duration::from_secs(30) {
            self.checks = None;
            true
        } else if !first_done && elapsed >= Duration::from_secs(15) {
            self.checks = Some((entered, true));
            true
        } else {
            false
        }
    }

    fn sample(&mut self, current: Presence, now: Instant) -> Presence {
        use Presence::{Friendroom, Menu, Racing, Worldwide};
        let previous = self.displayed;
        let due = self.check_due(now);
        match current {
            Menu => self.room = None,
            Friendroom(_) => self.room = Some(Room::Friendroom),
            Worldwide(_) => self.room = Some(Room::Worldwide),
            Racing(_) => {}
        }
        let status = match current {
            Menu => Menu,
            Racing(race) => {
                self.after_race = true;
                match previous {
                    Some(Racing(last)) if last.mode == race.mode && last.course == race.course => {
                        // A pending lobby check can land after the race starts.
                        if due && race.humans.is_some() {
                            current
                        } else {
                            Racing(last)
                        }
                    }
                    _ => current,
                }
            }
            Friendroom(n) | Worldwide(n) => {
                let same_room = matches!(
                    (previous, current),
                    (Some(Friendroom(_)), Friendroom(_)) | (Some(Worldwide(_)), Worldwide(_))
                );
                if self.after_race {
                    self.after_race = false;
                    self.awaiting_initial = false;
                    self.checks = Some((now, false));
                    match current {
                        Friendroom(_) => Friendroom(None),
                        _ => Worldwide(None),
                    }
                } else if !same_room {
                    self.checks = None;
                    self.awaiting_initial = n.is_none();
                    current
                } else if (due || self.awaiting_initial) && n.is_some() {
                    self.awaiting_initial = false;
                    current
                } else {
                    previous.unwrap_or(current)
                }
            }
        };
        self.displayed = Some(status);
        status
    }
}

fn session<S: Read + Write>(
    stream: &mut S,
    id: u64,
    pid: u32,
    start: u64,
    mut now: impl FnMut() -> Instant,
    mut readable: impl FnMut(&S) -> io::Result<bool>,
    mut current: impl FnMut() -> Option<Presence>,
) -> io::Result<()> {
    let handshake = json!({"v":1, "client_id":id.to_string()});
    send(stream, 0, &serde_json::to_vec(&handshake)?)?;
    let mut ready = false;
    let mut roster = RosterSchedule::default();
    let mut next = now();
    loop {
        if ready && now() >= next {
            // Mode selection and loading have no active Top page. Keep the
            // menu activity until a room or race is positively identified.
            let at = now();
            let previous = roster.displayed;
            let status = roster.sample(current().unwrap_or(Presence::Menu), at);
            if previous != Some(status) {
                send(
                    stream,
                    1,
                    &serde_json::to_vec(&activity(pid, start, Some(status), roster.room))?,
                )?;
                next = at + Duration::from_secs(4);
            } else {
                next = now() + Duration::from_secs(1);
            }
        }
        if !readable(stream)? {
            std::thread::sleep(Duration::from_millis(250));
            continue;
        }
        let mut header = [0; 8];
        stream.read_exact(&mut header)?;
        let opcode = u32::from_le_bytes(header[..4].try_into().unwrap());
        let size = u32::from_le_bytes(header[4..].try_into().unwrap()) as usize;
        if size > 64 * 1024 {
            return Err(io::ErrorKind::InvalidData.into());
        }
        let mut body = vec![0; size];
        stream.read_exact(&mut body)?;
        match opcode {
            1 => {
                let reply: Value = serde_json::from_slice(&body)?;
                if reply["evt"] == "ERROR" {
                    return Ok(());
                }
                ready |= reply["evt"] == "READY";
            }
            2 => return Ok(()),
            3 => send(stream, 4, &body)?,
            _ => {}
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn socket_candidates_preserve_index_and_prefer_native() {
        let dir = std::path::Path::new("runtime");
        assert_eq!(
            socket_paths(dir, 7),
            [
                dir.join("discord-ipc-7"),
                dir.join("app/com.discordapp.Discord/discord-ipc-7"),
                dir.join("snap.discord/discord-ipc-7"),
            ]
        );
    }

    #[derive(Default)]
    struct Client {
        input: io::Cursor<Vec<u8>>,
        output: Vec<u8>,
    }
    impl Read for Client {
        fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
            self.input.read(buf)
        }
    }
    impl Write for Client {
        fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
            self.output.write(buf)
        }
        fn flush(&mut self) -> io::Result<()> {
            Ok(())
        }
    }

    #[test]
    fn requires_explicit_nonzero_id() {
        for value in [None, Some(""), Some("token"), Some("0"), Some("-1")] {
            assert_eq!(application_id(value), None);
        }
        assert_eq!(application_id(Some("123")), Some(123));
    }

    #[test]
    fn project_application_is_the_default_and_the_variable_replaces_it() {
        assert_eq!(chosen_id(None), Some(DEFAULT_APPLICATION_ID));
        assert_eq!(chosen_id(Some("123")), Some(123));
        for off in ["", "0", "token"] {
            assert_eq!(chosen_id(Some(off)), None);
        }
    }

    #[test]
    fn ready_publishes_once_and_handles_ping() {
        let mut client = Client::default();
        for _ in 0..2 {
            send(client.input.get_mut(), 1, br#"{"evt":"READY"}"#).unwrap();
        }
        send(client.input.get_mut(), 3, b"ping").unwrap();
        send(client.input.get_mut(), 2, b"{}").unwrap();
        session(
            &mut client,
            123,
            42,
            100,
            Instant::now,
            |_| Ok(true),
            || None,
        )
        .unwrap();
        let mut expected = vec![];
        send(
            &mut expected,
            0,
            &serde_json::to_vec(&json!({"v":1,"client_id":"123"})).unwrap(),
        )
        .unwrap();
        send(
            &mut expected,
            1,
            &serde_json::to_vec(&json!({
                "cmd":"SET_ACTIVITY","nonce":"42","args":{"pid":42,"activity":{
                    "details":"In menu","timestamps":{"start":100},
                    "assets":{"large_image":"mk8_online_logo","large_text":"MK8 Online"}
                }}
            }))
            .unwrap(),
        )
        .unwrap();
        expected.extend_from_slice(b"\x04\0\0\0\x04\0\0\0ping");
        assert_eq!(client.output, expected);
    }

    #[test]
    fn only_scheduled_checks_change_an_ongoing_race_count() {
        use Presence::{Friendroom, Menu, Racing, Worldwide};
        let start = Instant::now();
        let at = |seconds| start + Duration::from_secs(seconds);
        let race = test_race("1", 28, Some(5));
        for lobby in [Friendroom as fn(Option<u8>) -> Presence, Worldwide] {
            let mut schedule = RosterSchedule::default();
            assert_eq!(schedule.sample(lobby(Some(5)), at(0)), lobby(Some(5)));
            assert_eq!(schedule.sample(Racing(race), at(2)), Racing(race));
            let changed = Racing(Race {
                humans: Some(4),
                ..race
            });
            assert_eq!(schedule.sample(changed, at(200)), Racing(race));
            assert_eq!(schedule.sample(Menu, at(201)), Menu);
            assert_eq!(schedule.sample(lobby(Some(4)), at(205)), lobby(None));
            assert_eq!(schedule.sample(lobby(Some(3)), at(219)), lobby(None));
            assert_eq!(schedule.sample(lobby(Some(3)), at(220)), lobby(Some(3)));
            assert_eq!(schedule.sample(lobby(Some(6)), at(234)), lobby(Some(3)));
            assert_eq!(schedule.sample(lobby(Some(7)), at(235)), lobby(Some(7)));
            assert_eq!(schedule.sample(lobby(Some(8)), at(400)), lobby(Some(7)));
            assert_eq!(schedule.sample(changed, at(401)), changed);
            assert_eq!(schedule.sample(lobby(Some(4)), at(402)), lobby(None));
            assert_eq!(schedule.sample(Racing(race), at(410)), Racing(race));
            assert_eq!(schedule.sample(changed, at(417)), changed);
            assert_eq!(schedule.checks, Some((at(402), true)));
            assert_eq!(schedule.sample(Racing(race), at(431)), changed);
            assert_eq!(schedule.sample(Racing(race), at(432)), Racing(race));
            assert_eq!(schedule.sample(changed, at(433)), Racing(race));
            assert_eq!(schedule.checks, None);
            let next = Racing(test_race("1", 27, Some(6)));
            assert_eq!(schedule.sample(next, at(434)), next);
        }
    }

    #[test]
    fn pending_check_can_fill_a_missing_start_count() {
        use Presence::{Racing, Worldwide};
        let mut schedule = RosterSchedule::default();
        let start = Instant::now();
        let race = test_race("1", 28, None);
        let known = Racing(Race {
            humans: Some(4),
            ..race
        });
        schedule.sample(known, start);
        schedule.sample(Worldwide(Some(4)), start);
        schedule.sample(Racing(race), start + Duration::from_secs(14));
        assert_eq!(
            schedule.sample(known, start + Duration::from_secs(15)),
            known
        );
        assert_eq!(
            schedule.sample(Racing(race), start + Duration::from_secs(30)),
            known
        );
    }

    #[test]
    fn mode_selection_keeps_menu_until_lobby_or_race_without_a_ping() {
        let mut client = Client::default();
        send(client.input.get_mut(), 1, br#"{"evt":"READY"}"#).unwrap();
        send(client.input.get_mut(), 2, b"{}").unwrap();
        let race = test_race("0", 27, Some(1));
        let mut samples = [
            Some(Presence::Menu),
            None,
            Some(Presence::Friendroom(Some(2))),
            Some(Presence::Racing(race)),
            Some(Presence::Racing(race)),
            None,
        ]
        .into_iter();
        let mut tick = Instant::now();
        let mut calls = 0;
        session(
            &mut client,
            1,
            42,
            100,
            || {
                tick += Duration::from_secs(5);
                tick
            },
            |_| {
                calls += 1;
                Ok(calls == 1 || calls == 7)
            },
            || samples.next().unwrap(),
        )
        .unwrap();
        let mut expected = vec![];
        send(
            &mut expected,
            0,
            &serde_json::to_vec(&json!({"v":1,"client_id":"1"})).unwrap(),
        )
        .unwrap();
        let friends = Some(Room::Friendroom);
        for (sample, room) in [
            (Some(Presence::Menu), None),
            (Some(Presence::Friendroom(Some(2))), friends),
            (Some(Presence::Racing(race)), friends),
            (Some(Presence::Menu), None),
        ] {
            send(
                &mut expected,
                1,
                &serde_json::to_vec(&activity(42, 100, sample, room)).unwrap(),
            )
            .unwrap();
        }
        assert_eq!(client.output, expected);
    }

    #[test]
    fn race_shows_course_picture_cup_and_mode() {
        let race = test_race("0", 27, Some(1));
        let a = activity(42, 100, Some(Presence::Racing(race)), None);
        let data = &a["args"]["activity"];
        assert_eq!(data["details"], "Mario Kart Stadium");
        assert_eq!(data["state"], "Grand Prix");
        assert_eq!(data["timestamps"]["start"], 100);
        assert_eq!(
            data["assets"],
            json!({
                "large_image":"course_gu_firstcircuit", "large_text":"Mario Kart Stadium",
                "small_image":"cup_mushroom", "small_text":"Mushroom Cup"
            })
        );
        assert!(data.get("party").is_none());
        // Offline split screen names the local players; one player or an unknown count adds nothing.
        let local = activity(
            42,
            100,
            Some(Presence::Racing(test_race("1", 28, Some(3)))),
            None,
        );
        assert_eq!(local["args"]["activity"]["state"], "VS Race · 3 players");
        let unknown = activity(
            42,
            100,
            Some(Presence::Racing(test_race("1", 28, None))),
            None,
        );
        assert_eq!(unknown["args"]["activity"]["state"], "VS Race");
        // Battle courses have no cup, so the logo stays as the small image.
        let battle = activity(
            42,
            100,
            Some(Presence::Racing(test_race("3", 72, Some(1)))),
            None,
        );
        let assets = &battle["args"]["activity"]["assets"];
        assert_eq!(assets["large_image"], "course_bu_battlestudium");
        assert_eq!(assets["small_image"], LARGE_IMAGE);
    }

    #[test]
    fn online_race_names_the_room_and_shows_the_party() {
        let race = test_race("1", 28, Some(5));
        for (room, state) in [
            (Room::Worldwide, "Worldwide · VS Race"),
            (Room::Friendroom, "Friendroom · VS Race"),
        ] {
            let a = activity(42, 100, Some(Presence::Racing(race)), Some(room));
            let data = &a["args"]["activity"];
            assert_eq!(data["details"], "Water Park");
            assert_eq!(data["state"], state);
            assert_eq!(data["party"]["size"], json!([5, 12]));
        }
        let unknown = test_race("1", 28, None);
        let a = activity(
            42,
            100,
            Some(Presence::Racing(unknown)),
            Some(Room::Worldwide),
        );
        assert!(a["args"]["activity"].get("party").is_none());
    }

    #[test]
    fn lobby_shows_room_and_party() {
        for (status, label, size) in [
            (Presence::Friendroom(Some(1)), "Friendroom", Some(1)),
            (Presence::Worldwide(Some(12)), "Worldwide", Some(12)),
            (Presence::Worldwide(None), "Worldwide", None),
        ] {
            let packet = activity(42, 100, Some(status), None);
            let data = &packet["args"]["activity"];
            assert_eq!(data["details"], label);
            assert_eq!(data["state"], "In the lobby");
            assert_eq!(data["assets"]["large_image"], LARGE_IMAGE);
            match size {
                Some(n) => assert_eq!(data["party"]["size"], json!([n, 12])),
                None => assert!(data.get("party").is_none()),
            }
        }
    }

    #[test]
    fn menu_shows_only_the_logo() {
        let packet = activity(42, 100, Some(Presence::Menu), Some(Room::Worldwide));
        let data = &packet["args"]["activity"];
        assert_eq!(data["details"], "In menu");
        assert!(data.get("state").is_none());
        assert!(data.get("party").is_none());
        assert_eq!(
            data["assets"],
            json!({"large_image":LARGE_IMAGE,"large_text":"MK8 Online"})
        );
    }

    #[test]
    fn lobbies_set_and_the_menu_clears_the_room() {
        use Presence::{Friendroom, Menu, Racing, Worldwide};
        let start = Instant::now();
        let mut schedule = RosterSchedule::default();
        schedule.sample(Worldwide(Some(3)), start);
        schedule.sample(Racing(test_race("1", 28, Some(3))), start);
        assert_eq!(schedule.room, Some(Room::Worldwide));
        schedule.sample(Friendroom(Some(2)), start);
        assert_eq!(schedule.room, Some(Room::Friendroom));
        schedule.sample(Menu, start);
        schedule.sample(Racing(test_race("0", 27, Some(1))), start);
        assert_eq!(schedule.room, None);
    }

    #[test]
    fn rejects_oversized_frame_before_reading_payload() {
        let mut client = Client::default();
        client
            .input
            .get_mut()
            .extend_from_slice(b"\x01\0\0\0\xff\xff\xff\xff");
        assert_eq!(
            session(&mut client, 1, 2, 3, Instant::now, |_| Ok(true), || None)
                .unwrap_err()
                .kind(),
            io::ErrorKind::InvalidData
        );
    }
}
