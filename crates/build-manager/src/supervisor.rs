//! A separate process owns task lifetime and locks, independently of the launcher window.
use crate::acquire_operation;
use mk8_manifest::Result;
use serde::{Deserialize, Serialize};
use std::{
    ffi::OsString,
    fs,
    io::{BufRead, Write},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
};

#[derive(Serialize, Deserialize)]
pub struct Task {
    pub root: PathBuf,
    pub local: PathBuf,
    pub log: PathBuf,
    pub parent: u32,
    pub program: OsString,
    pub args: Vec<OsString>,
    pub cwd: Option<PathBuf>,
    pub env: Vec<(OsString, Option<OsString>)>,
}

pub fn spawn(command: &Command, root: &Path, local: &Path, log: &Path) -> Result<Child> {
    let task = Task {
        root: root.into(),
        local: local.into(),
        log: log.into(),
        parent: std::process::id(),
        program: command.get_program().into(),
        args: command.get_args().map(Into::into).collect(),
        cwd: command.get_current_dir().map(Into::into),
        env: command
            .get_envs()
            .map(|(k, v)| (k.into(), v.map(Into::into)))
            .collect(),
    };
    spawn_request("--task-supervisor", &task)
}

pub fn spawn_request(mode: &str, request: &impl Serialize) -> Result<Child> {
    spawn_with_reply(mode, request, |reply| (reply == "READY").then_some(()))
        .map(|(child, ())| child)
}

/// Starts the game supervisor. `notice` receives a line worth keeping in the launch log (Windows: the game was started
/// directly while Steam's overlay is in the launcher, so it will be in the game too).
pub fn spawn_game(
    request: &impl Serialize,
    #[cfg_attr(not(windows), allow(unused_variables))] notice: impl FnOnce(&str),
) -> Result<(GameProcess, u32)> {
    #[cfg(windows)]
    {
        let mut spawner = SPAWNER.lock().unwrap_or_else(|e| e.into_inner());
        if let Some(active) = spawner.as_mut() {
            let program = std::env::current_exe().map_err(|e| e.to_string())?;
            let input = serde_json::to_string(request).map_err(|e| e.to_string())?;
            match active.spawn(&program, &["--game-supervisor".into()], &input) {
                Ok((mut process, reply)) => {
                    return match game_reply(&reply) {
                        Some(pid) => Ok((process, pid)),
                        None => {
                            let _ = process.wait();
                            Err(format!("Não foi possível iniciar a operação: {reply}"))
                        }
                    };
                }
                // The spawner keeps serving: the next launch uses it again.
                Err(SpawnFailure::NotStarted(why)) => {
                    return Err(format!("Não foi possível iniciar a operação: {why}"));
                }
                // A game supervisor may be running that this launcher cannot hold: starting another could give two.
                Err(SpawnFailure::Lost(why)) => {
                    *spawner = None;
                    return Err(format!("Não foi possível iniciar a operação: {why}"));
                }
                // The spawner lives as long as the launcher; if it is gone, start the game directly.
                Err(SpawnFailure::Gone(why)) => {
                    *spawner = None;
                    if steam_overlay_loaded() {
                        notice(&format!(
                            "game spawner gone ({why}); starting the game directly, with Steam's overlay \
                             (Steam Input may hide controllers)"
                        ));
                    }
                }
            }
        } else if steam_overlay_loaded() {
            notice(
                "no game spawner; starting the game directly, with Steam's overlay (Steam Input may hide \
                 controllers)",
            );
        }
    }
    spawn_with_reply("--game-supervisor", request, game_reply)
        .map(|(child, pid)| (GameProcess::Child(child), pid))
}

/// Whether Steam's overlay is in this process; the processes it starts then get it too.
#[cfg(windows)]
fn steam_overlay_loaded() -> bool {
    let name: Vec<u16> = "gameoverlayrenderer64.dll\0".encode_utf16().collect();
    !unsafe { windows_sys::Win32::System::LibraryLoader::GetModuleHandleW(name.as_ptr()) }.is_null()
}

fn game_reply(reply: &str) -> Option<u32> {
    reply
        .strip_prefix("READY ")?
        .parse::<u32>()
        .ok()
        .filter(|pid| *pid != 0)
}

/// The game supervisor: a child of the launcher, or (Windows) a process the spawner started for it.
pub enum GameProcess {
    Child(Child),
    #[cfg(windows)]
    Spawned(windows::Process),
}

impl From<Child> for GameProcess {
    fn from(child: Child) -> Self {
        Self::Child(child)
    }
}

impl GameProcess {
    pub fn id(&self) -> u32 {
        match self {
            Self::Child(child) => child.id(),
            #[cfg(windows)]
            Self::Spawned(process) => process.id,
        }
    }

    pub fn try_wait(&mut self) -> std::io::Result<Option<std::process::ExitStatus>> {
        match self {
            Self::Child(child) => child.try_wait(),
            #[cfg(windows)]
            Self::Spawned(process) => process.wait_for(0),
        }
    }

    pub fn wait(&mut self) -> std::io::Result<std::process::ExitStatus> {
        match self {
            Self::Child(child) => child.wait(),
            #[cfg(windows)]
            Self::Spawned(process) => process
                .wait_for(windows_sys::Win32::System::Threading::INFINITE)
                .map(|status| status.expect("an infinite wait ends with the exit")),
        }
    }

    pub fn kill(&mut self) -> std::io::Result<()> {
        match self {
            Self::Child(child) => child.kill(),
            #[cfg(windows)]
            Self::Spawned(process) => process.kill(),
        }
    }
}

/// (Windows) Starts the game supervisor from a process that has no Steam overlay in it.
///
/// For Steam rooms and invites the launcher calls SteamAPI_Init, which loads Steam's overlay
/// (GameOverlayRenderer64.dll) into the launcher. The overlay hooks process creation and injects itself into every
/// process the launcher starts from then on (taking the Steam variables out of the child's environment does not
/// prevent it), and in the game Steam Input then hides the physical controllers: RawInput, XInput, GameInput and SDL
/// list none. The spawner is started before anything can initialise Steam, so the processes it starts run without the
/// overlay and see every controller. When Steam itself started the launcher (a non-Steam shortcut, perhaps with a
/// Steam Input layout), the spawner carries Steam's overlay like the launcher, and the game behaves as before.
#[cfg(windows)]
static SPAWNER: std::sync::Mutex<Option<Spawner>> = std::sync::Mutex::new(None);

/// The launcher argument that runs `run_spawner`.
pub const SPAWNER_MODE: &str = "--game-spawner";

/// Starts the spawner (`run_spawner` in a second launcher process). Call it before anything initialises Steam.
#[cfg(windows)]
pub fn start_spawner() -> Result<()> {
    let mut cmd = Command::new(std::env::current_exe().map_err(|e| e.to_string())?);
    cmd.arg(SPAWNER_MODE);
    let spawner = Spawner::start(cmd)?;
    *SPAWNER.lock().unwrap_or_else(|e| e.into_inner()) = Some(spawner);
    Ok(())
}

#[derive(Serialize, Deserialize)]
struct SpawnRequest {
    program: PathBuf,
    args: Vec<OsString>,
    /// One line for the new process's standard input.
    input: String,
}

#[derive(Serialize, Deserialize)]
struct SpawnReply {
    /// 0 when the process could not be started; `reply` then says why.
    pid: u32,
    /// The first line the process wrote.
    reply: String,
}

#[cfg(windows)]
struct Spawner {
    _process: Option<Child>,
    input: Box<dyn Write + Send>,
    output: Box<dyn BufRead + Send>,
}

#[cfg(windows)]
impl Spawner {
    fn start(mut cmd: Command) -> Result<Self> {
        use std::os::windows::process::CommandExt;
        cmd.stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null())
            .creation_flags(0x08000000);
        let mut process = cmd.spawn().map_err(|e| format!("spawner: {e}"))?;
        let input = process.stdin.take().ok_or("spawner: no input")?;
        let output = std::io::BufReader::new(process.stdout.take().ok_or("spawner: no output")?);
        Ok(Self {
            _process: Some(process),
            input: Box::new(input),
            output: Box::new(output),
        })
    }

    /// Starts `program`, gives it `input` and returns it with the first line it wrote.
    fn spawn(
        &mut self,
        program: &Path,
        args: &[OsString],
        input: &str,
    ) -> std::result::Result<(GameProcess, String), SpawnFailure> {
        let request = SpawnRequest {
            program: program.into(),
            args: args.to_vec(),
            input: input.into(),
        };
        let gone = |error: std::io::Error| SpawnFailure::Gone(error.to_string());
        serde_json::to_writer(&mut self.input, &request).map_err(|e| gone(e.into()))?;
        self.input.write_all(b"\n").map_err(gone)?;
        self.input.flush().map_err(gone)?;
        let mut line = String::new();
        if self.output.read_line(&mut line).map_err(gone)? == 0 {
            return Err(gone(std::io::ErrorKind::UnexpectedEof.into()));
        }
        let reply: SpawnReply =
            serde_json::from_str(&line).map_err(|e| SpawnFailure::Lost(format!("spawner: {e}")))?;
        if reply.pid == 0 {
            return Err(SpawnFailure::NotStarted(reply.reply));
        }
        // The spawner keeps its handle to the process until this answer, so the id cannot name another one yet.
        // If this launcher cannot hold the process, the spawner ends it instead of leaving it unwatched.
        let process = windows::Process::open(reply.pid);
        let answer: &[u8] = if process.is_ok() { b"\n" } else { b"kill\n" };
        let answered = self
            .input
            .write_all(answer)
            .and_then(|()| self.input.flush());
        match (process, answered) {
            (Ok(process), Ok(())) => Ok((GameProcess::Spawned(process), reply.reply)),
            // (Held by this launcher: the supervisor still ends with it.)
            (Ok(process), Err(_)) => Ok((GameProcess::Spawned(process), reply.reply)),
            (Err(error), Ok(())) => Err(SpawnFailure::NotStarted(format!(
                "open process {}: {error}",
                reply.pid
            ))),
            (Err(error), Err(_)) => Err(SpawnFailure::Lost(format!(
                "open process {}: {error}",
                reply.pid
            ))),
        }
    }
}

/// Why the spawner gave no game supervisor.
#[cfg(windows)]
#[derive(Debug)]
enum SpawnFailure {
    /// The spawner is gone (pipe closed, process ended) before it started anything: the game may start directly.
    Gone(String),
    /// Nothing is running (the program could not start, or was ended at once); the spawner keeps serving.
    NotStarted(String),
    /// The spawner may have left a process running that this launcher cannot hold, or its answers no longer make
    /// sense: neither it nor a direct start may be used for this launch.
    Lost(String),
}

/// The spawner process: for each request line, starts the program, passes the input line, answers with its id and
/// first output line, and keeps its handle until the launcher has opened its own (ending the process if the launcher
/// cannot). Ends when the launcher closes the pipe (the launcher exited).
pub fn run_spawner(mut requests: impl BufRead, mut answers: impl Write) -> Result<i32> {
    let mut line = String::new();
    loop {
        line.clear();
        if requests.read_line(&mut line).map_err(|e| e.to_string())? == 0 {
            return Ok(0);
        }
        let request: SpawnRequest = serde_json::from_str(&line).map_err(|e| e.to_string())?;
        let mut cmd = Command::new(&request.program);
        cmd.args(&request.args)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x08000000);
        }
        let started = cmd.spawn().and_then(|mut child| {
            let mut input = child.stdin.take().ok_or(std::io::ErrorKind::BrokenPipe)?;
            let output = child.stdout.take().ok_or(std::io::ErrorKind::BrokenPipe)?;
            // (a process that exits at once must not make this fail: its answer explains why)
            let _ = writeln!(input, "{}", request.input);
            drop(input);
            let mut first = String::new();
            let _ = std::io::BufReader::new(output).read_line(&mut first);
            Ok((child, first.trim().to_owned()))
        });
        let (child, reply) = match started {
            Ok((child, reply)) => (Some(child), reply),
            Err(error) => (None, format!("start {:?}: {error}", request.program)),
        };
        let answer = SpawnReply {
            pid: child.as_ref().map_or(0, Child::id),
            reply,
        };
        serde_json::to_writer(&mut answers, &answer).map_err(|e| e.to_string())?;
        answers.write_all(b"\n").map_err(|e| e.to_string())?;
        answers.flush().map_err(|e| e.to_string())?;
        if let Some(mut child) = child {
            line.clear();
            requests.read_line(&mut line).map_err(|e| e.to_string())?;
            // The launcher could not open its own handle: nothing would watch the process.
            if line.trim() == "kill" {
                let _ = child.kill();
                let _ = child.wait();
            }
        }
    }
}

fn spawn_with_reply<T>(
    mode: &str,
    request: &impl Serialize,
    parse_reply: impl FnOnce(&str) -> Option<T>,
) -> Result<(Child, T)> {
    let mut cmd = Command::new(std::env::current_exe().map_err(|e| e.to_string())?);
    cmd.arg(mode)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000);
    }
    #[cfg(target_os = "linux")]
    if mode == "--task-supervisor" {
        crate::isolate_process_group(&mut cmd);
    }
    let mut child = cmd.spawn().map_err(|e| {
        let cwd = std::env::current_dir()
            .map_or_else(|_| "<unavailable>".into(), |p| p.display().to_string());
        format!(
            "spawn supervisor (executable={:?}, cwd={cwd:?}): {e}",
            cmd.get_program()
        )
    })?;
    let result = (|| {
        let mut input = child.stdin.take().ok_or("Supervisor sem entrada")?;
        serde_json::to_writer(&mut input, request).map_err(|e| e.to_string())?;
        input.write_all(b"\n").map_err(|e| e.to_string())?;
        drop(input);
        let mut reply = String::new();
        std::io::BufReader::new(child.stdout.take().ok_or("Supervisor sem resposta")?)
            .read_line(&mut reply)
            .map_err(|e| e.to_string())?;
        let reply = reply.trim();
        parse_reply(reply).ok_or_else(|| reply.to_owned())
    })();
    match result {
        Ok(reply) => Ok((child, reply)),
        Err(error) => {
            let _ = child.wait();
            Err(format!("Não foi possível iniciar a operação: {error}"))
        }
    }
}

pub fn read_request<T: serde::de::DeserializeOwned>() -> Result<T> {
    let mut line = String::new();
    std::io::stdin()
        .lock()
        .read_line(&mut line)
        .map_err(|e| e.to_string())?;
    serde_json::from_str(&line).map_err(|e| e.to_string())
}

pub fn ready() -> Result<()> {
    send_reply(format_args!("READY"))
}

pub fn game_ready(pid: u32) -> Result<()> {
    send_reply(format_args!("READY {pid}"))
}

fn send_reply(reply: std::fmt::Arguments<'_>) -> Result<()> {
    writeln!(std::io::stdout(), "{reply}").map_err(|e| e.to_string())?;
    std::io::stdout().flush().map_err(|e| e.to_string())
}

pub fn run_task() -> Result<i32> {
    let task: Task = read_request()?;
    #[cfg(target_os = "linux")]
    if unsafe { libc::getppid() } as u32 != task.parent {
        return Err("O launcher do processo já foi fechado.".into());
    }
    #[cfg(windows)]
    let lifetime = windows::Lifetime::new(task.parent)?;
    let _guards = acquire_operation(&task.root, &task.local)?;
    let log = fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(&task.log)
        .map_err(|e| e.to_string())?;
    let mut cmd = Command::new(task.program);
    cmd.args(task.args)
        .stdin(Stdio::null())
        .stdout(log.try_clone().map_err(|e| e.to_string())?)
        .stderr(log);
    if let Some(cwd) = task.cwd {
        cmd.current_dir(cwd);
    }
    for (key, value) in task.env {
        if let Some(value) = value {
            cmd.env(key, value);
        } else {
            cmd.env_remove(key);
        }
    }
    // Tool children must not inherit another Python installation or user site packages.
    // Keep script-directory imports available (unlike Python -I).
    let python_vars: Vec<_> = std::env::vars_os()
        .map(|(name, _)| name)
        .chain(cmd.get_envs().map(|(name, _)| name.to_os_string()))
        .filter(|name| {
            name.to_string_lossy()
                .to_ascii_uppercase()
                .starts_with("PYTHON")
        })
        .collect();
    for name in python_vars {
        cmd.env_remove(name);
    }
    cmd.env("PYTHONNOUSERSITE", "1")
        .env("PYTHONUTF8", "1")
        .env("PYTHONIOENCODING", "utf-8");
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000);
        lifetime.check_parent()?;
    }
    let mut child = cmd.spawn().map_err(|e| e.to_string())?;
    // A broken handshake means the launcher disappeared; the job closes on process exit.
    #[cfg(target_os = "linux")]
    if let Err(error) = ready() {
        if unsafe { libc::getpgrp() } == std::process::id() as libc::pid_t {
            unsafe { libc::killpg(libc::getpgrp(), libc::SIGKILL) };
        }
        return Err(error);
    }
    #[cfg(not(target_os = "linux"))]
    ready()?;
    loop {
        if let Some(exit) = child.try_wait().map_err(|e| e.to_string())? {
            return Ok(exit.code().unwrap_or(1));
        }
        #[cfg(windows)]
        lifetime.check_parent()?;
        #[cfg(target_os = "linux")]
        if unsafe { libc::getppid() } as u32 != task.parent
            && unsafe { libc::getpgrp() } == std::process::id() as libc::pid_t
        {
            unsafe { libc::killpg(libc::getpgrp(), libc::SIGKILL) };
        }
        std::thread::sleep(std::time::Duration::from_millis(50));
    }
}

#[cfg(windows)]
mod windows {
    use super::Result;
    use windows_sys::Win32::{
        Foundation::*,
        System::{JobObjects::*, Threading::*},
    };
    pub struct Lifetime {
        parent: HANDLE,
    }
    impl Lifetime {
        pub fn new(pid: u32) -> Result<Self> {
            unsafe {
                let parent = OpenProcess(PROCESS_SYNCHRONIZE, 0, pid);
                if parent.is_null() {
                    return Err(std::io::Error::last_os_error().to_string());
                }
                let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
                if job.is_null() {
                    CloseHandle(parent);
                    return Err(std::io::Error::last_os_error().to_string());
                }
                let mut limits: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
                limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
                if SetInformationJobObject(
                    job,
                    JobObjectExtendedLimitInformation,
                    (&limits as *const _) as _,
                    std::mem::size_of_val(&limits) as u32,
                ) == 0
                    || AssignProcessToJobObject(job, GetCurrentProcess()) == 0
                {
                    let error = std::io::Error::last_os_error().to_string();
                    CloseHandle(job);
                    CloseHandle(parent);
                    return Err(error);
                }
                // Intentionally retained until process exit: closing it here would kill this supervisor too.
                Ok(Self { parent })
            }
        }
        pub fn check_parent(&self) -> Result<()> {
            if unsafe { WaitForSingleObject(self.parent, 0) } != WAIT_TIMEOUT {
                return Err("Launcher encerrado; interrompendo ferramentas.".into());
            }
            Ok(())
        }
    }
    impl Drop for Lifetime {
        fn drop(&mut self) {
            unsafe {
                CloseHandle(self.parent);
            }
        }
    }

    /// A process the spawner started, held by handle (std's `Child` only covers processes this one started).
    pub struct Process {
        handle: std::os::windows::io::OwnedHandle,
        pub id: u32,
    }

    impl Process {
        pub fn open(id: u32) -> std::io::Result<Self> {
            use std::os::windows::io::FromRawHandle;
            let access =
                PROCESS_SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_TERMINATE;
            let handle = unsafe { OpenProcess(access, 0, id) };
            if handle.is_null() {
                return Err(std::io::Error::last_os_error());
            }
            Ok(Self {
                handle: unsafe { std::os::windows::io::OwnedHandle::from_raw_handle(handle) },
                id,
            })
        }

        fn raw(&self) -> HANDLE {
            use std::os::windows::io::AsRawHandle;
            self.handle.as_raw_handle()
        }

        /// The exit status once the process has ended, waiting up to `milliseconds` for it.
        pub fn wait_for(
            &self,
            milliseconds: u32,
        ) -> std::io::Result<Option<std::process::ExitStatus>> {
            use std::os::windows::process::ExitStatusExt;
            match unsafe { WaitForSingleObject(self.raw(), milliseconds) } {
                WAIT_OBJECT_0 => {
                    let mut code = 0;
                    if unsafe { GetExitCodeProcess(self.raw(), &mut code) } == 0 {
                        return Err(std::io::Error::last_os_error());
                    }
                    Ok(Some(std::process::ExitStatus::from_raw(code)))
                }
                WAIT_TIMEOUT => Ok(None),
                _ => Err(std::io::Error::last_os_error()),
            }
        }

        pub fn kill(&self) -> std::io::Result<()> {
            if unsafe { TerminateProcess(self.raw(), 1) } == 0 {
                return Err(std::io::Error::last_os_error());
            }
            Ok(())
        }
    }
}

#[cfg(all(test, windows))]
mod tests {
    use super::*;

    #[test]
    fn spawner_starts_the_game_supervisor_and_hands_over_its_exit() {
        let (requests, request_writer) = std::io::pipe().unwrap();
        let (answer_reader, answers) = std::io::pipe().unwrap();
        let server =
            std::thread::spawn(move || run_spawner(std::io::BufReader::new(requests), answers));
        let mut spawner = Spawner {
            _process: None,
            input: Box::new(request_writer),
            output: Box::new(std::io::BufReader::new(answer_reader)),
        };
        // Answers the way the game supervisor does (READY <game pid>), then exits with a known code.
        let shell = Path::new("cmd.exe");
        let script = "set /p request= & call echo READY %request% & exit 7";
        let (mut process, reply) = spawner
            .spawn(shell, &["/C".into(), script.into()], "4242")
            .unwrap();
        assert_eq!(reply, "READY 4242");
        assert_eq!(game_reply(&reply), Some(4242));
        assert_ne!(process.id(), 0);
        assert_eq!(process.wait().unwrap().code(), Some(7));
        assert_eq!(process.try_wait().unwrap().unwrap().code(), Some(7));

        // A program that cannot start is reported, and the spawner keeps serving.
        let missing = Path::new("mk8-no-such-program.exe");
        assert!(matches!(
            spawner.spawn(missing, &[], ""),
            Err(SpawnFailure::NotStarted(_))
        ));
        let (mut process, reply) = spawner
            .spawn(shell, &["/C".into(), "echo READY 1 & exit 0".into()], "")
            .unwrap();
        assert_eq!(reply, "READY 1");
        assert!(process.wait().unwrap().success());

        // The launcher closing its end ends the spawner.
        drop(spawner);
        assert_eq!(server.join().unwrap().unwrap(), 0);
    }

    #[test]
    fn spawner_ends_a_process_the_launcher_cannot_hold() {
        let (requests, mut request_writer) = std::io::pipe().unwrap();
        let (answer_reader, answers) = std::io::pipe().unwrap();
        let server =
            std::thread::spawn(move || run_spawner(std::io::BufReader::new(requests), answers));
        let mut answers = std::io::BufReader::new(answer_reader);
        let request = SpawnRequest {
            // (runs for a minute unless ended; its first line is blank)
            program: "ping.exe".into(),
            args: vec!["-n".into(), "60".into(), "127.0.0.1".into()],
            input: String::new(),
        };
        writeln!(
            request_writer,
            "{}",
            serde_json::to_string(&request).unwrap()
        )
        .unwrap();
        let mut line = String::new();
        answers.read_line(&mut line).unwrap();
        let reply: SpawnReply = serde_json::from_str(&line).unwrap();
        assert_ne!(reply.pid, 0);
        let process = windows::Process::open(reply.pid).unwrap();
        assert!(process.wait_for(0).unwrap().is_none());
        // What the launcher answers when its own OpenProcess fails.
        request_writer.write_all(b"kill\n").unwrap();
        assert!(process.wait_for(10_000).unwrap().is_some());
        drop(request_writer);
        assert_eq!(server.join().unwrap().unwrap(), 0);
    }

    #[test]
    fn spawner_failures_say_whether_the_game_may_start_directly() {
        let spawner = |answers: &str| Spawner {
            _process: None,
            input: Box::new(std::io::sink()),
            output: Box::new(std::io::Cursor::new(answers.as_bytes().to_vec())),
        };
        let shell = Path::new("cmd.exe");
        // Gone before answering: nothing started, a direct start is safe.
        assert!(matches!(
            spawner("").spawn(shell, &[], ""),
            Err(SpawnFailure::Gone(_))
        ));
        // An answer that makes no sense: a process may be running, so no direct start.
        assert!(matches!(
            spawner("READY 1\n").spawn(shell, &[], ""),
            Err(SpawnFailure::Lost(_))
        ));
        // Could not start: reported, and the spawner stays.
        assert!(matches!(
            spawner("{\"pid\":0,\"reply\":\"start: not found\"}\n").spawn(shell, &[], ""),
            Err(SpawnFailure::NotStarted(why)) if why == "start: not found"
        ));
    }
}
