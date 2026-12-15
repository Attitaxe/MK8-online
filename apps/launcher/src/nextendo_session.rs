//! Owns the private refresh-token slot and the launcher-only account queries.
use mk8_manifest::{verify, Installation, Result};
use serde_json::{json, Value};
use std::{
    io::{BufRead, BufReader},
    path::Path,
    process::{Child, Command, Stdio},
    sync::mpsc::{self, Receiver},
    time::{Duration, Instant},
};

struct Slot {
    name: String,
    #[cfg(windows)]
    owner: std::os::windows::io::OwnedHandle,
    _profile_lock: std::fs::File,
    #[cfg(target_os = "linux")]
    owner: std::fs::File,
}

pub fn credential_target(local: &Path) -> String {
    use sha2::{Digest, Sha256};
    #[cfg(target_os = "linux")]
    use std::os::unix::ffi::OsStrExt;
    #[cfg(windows)]
    use std::os::windows::ffi::OsStrExt;
    let mut hash = Sha256::new();
    #[cfg(windows)]
    for unit in local.as_os_str().encode_wide() {
        hash.update(unit.to_le_bytes());
    }
    #[cfg(target_os = "linux")]
    hash.update(local.as_os_str().as_bytes());
    format!("MK8-online/Nextendo/v1/{:x}", hash.finalize())
}

fn lock_profile(local: &Path) -> Result<std::fs::File> {
    let lock = std::fs::OpenOptions::new()
        .create(true)
        .truncate(false)
        .read(true)
        .write(true)
        .open(local.join(".nextendo-session.lock"))
        .map_err(|error| error.to_string())?;
    lock.try_lock()
        .map_err(|error| format!("Outra instância está usando esta sessão Nextendo: {error}"))?;
    Ok(lock)
}

#[cfg(windows)]
fn forget_saved_account(_install: Option<&Installation>, local: &Path) -> Result<()> {
    use windows_sys::Win32::{
        Foundation::ERROR_NOT_FOUND,
        Security::Credentials::{CredDeleteA, CRED_TYPE_GENERIC},
    };
    if mk8_installer::nextendo_test_configured() {
        return Ok(());
    }
    let target = std::ffi::CString::new(credential_target(local)).expect("ASCII credential target");
    if unsafe { CredDeleteA(target.as_ptr().cast(), CRED_TYPE_GENERIC, 0) } == 0 {
        let error = std::io::Error::last_os_error();
        if error.raw_os_error() != Some(ERROR_NOT_FOUND as i32) {
            return Err(format!(
                "Não foi possível apagar a credencial do Nextendo: {error}"
            ));
        }
    }
    Ok(())
}

#[cfg(target_os = "linux")]
fn forget_saved_account(install: Option<&Installation>, local: &Path) -> Result<()> {
    if mk8_installer::nextendo_test_configured() {
        return Ok(());
    }
    let install = install
        .filter(|game| game.nextendo_launcher_supported)
        .ok_or("Prepare o jogo para remover o login salvo do Nextendo no Linux.")?;
    verify(&install.executable)?;
    // The existing status command lets older runtimes keep their in-memory-only logout.
    let status = Command::new(&install.executable.path)
        .arg("--nextendo-launcher-status")
        .current_dir(local)
        .env("MK8_NEXTENDO_TEST", "1")
        .env("MK8_NEXTENDO_CREDENTIAL", credential_target(local))
        .env("MK8_NEXTENDO_FORGET_SAVED", "1")
        .env_remove("MK8_NEXTENDO_SESSION")
        .env_remove("RECOMP_NEXTENDO_API")
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .map_err(|error| error.to_string())?;
    if !status.success() {
        return Err("Não foi possível remover o login do Nextendo. Desbloqueie o chaveiro e tente novamente.".into());
    }
    Ok(())
}

impl Slot {
    #[cfg(windows)]
    fn create(local: &Path) -> Result<Self> {
        use std::os::windows::io::{FromRawHandle, OwnedHandle};
        use windows_sys::Win32::{
            Foundation::{GetLastError, ERROR_ALREADY_EXISTS, INVALID_HANDLE_VALUE},
            System::Memory::{CreateFileMappingW, PAGE_READWRITE},
        };
        let profile_lock = lock_profile(local)?;
        let id = u128::from_le_bytes(mk8_transport::random());
        let name = format!(r"Local\MK8-Nextendo-{id:032x}");
        let wide: Vec<_> = name.encode_utf16().chain([0]).collect();
        let handle = unsafe {
            CreateFileMappingW(
                INVALID_HANDLE_VALUE,
                std::ptr::null(),
                PAGE_READWRITE,
                0,
                600,
                wide.as_ptr(),
            )
        };
        if handle.is_null() {
            return Err(std::io::Error::last_os_error().to_string());
        }
        let existed = unsafe { GetLastError() == ERROR_ALREADY_EXISTS };
        let owner = unsafe { OwnedHandle::from_raw_handle(handle) };
        if existed {
            return Err("Não foi possível criar a sessão privada do Nextendo.".into());
        }
        Ok(Self {
            name,
            owner,
            _profile_lock: profile_lock,
        })
    }

    #[cfg(target_os = "linux")]
    fn create(local: &Path) -> Result<Self> {
        use std::os::fd::FromRawFd;
        let profile_lock = lock_profile(local)?;
        let fd = unsafe { libc::memfd_create(c"mk8-nextendo".as_ptr(), libc::MFD_CLOEXEC) };
        if fd < 0 {
            return Err(std::io::Error::last_os_error().to_string());
        }
        let owner = unsafe { std::fs::File::from_raw_fd(fd) };
        if unsafe { libc::fchmod(fd, 0o600) } != 0 {
            return Err(std::io::Error::last_os_error().to_string());
        }
        owner.set_len(600).map_err(|e| e.to_string())?;
        Ok(Self {
            name: format!("/proc/{}/fd/{fd}", std::process::id()),
            owner,
            _profile_lock: profile_lock,
        })
    }

    #[cfg(windows)]
    fn has_account(&self) -> bool {
        use std::os::windows::io::AsRawHandle;
        use windows_sys::Win32::System::Memory::{MapViewOfFile, UnmapViewOfFile, FILE_MAP_READ};
        let view = unsafe { MapViewOfFile(self.owner.as_raw_handle(), FILE_MAP_READ, 0, 0, 1) };
        if view.Value.is_null() {
            return false;
        }
        let present = unsafe { view.Value.cast::<u8>().read_volatile() != 0 };
        unsafe { UnmapViewOfFile(view) };
        present
    }

    #[cfg(target_os = "linux")]
    fn has_account(&self) -> bool {
        use std::os::unix::fs::FileExt;
        let mut byte = [0];
        self.owner.read_at(&mut byte, 0).is_ok() && byte[0] != 0
    }
}

struct Job {
    child: Child,
    result: Receiver<Option<Value>>,
    login: bool,
    _operation: Vec<mk8_build_manager::ResourceGuard>,
}

#[derive(Default)]
pub struct Session {
    slot: Option<Slot>,
    job: Option<Job>,
    account: Option<Value>,
    checked: Option<Instant>,
    login_failed: bool,
}

impl Session {
    pub fn name(&mut self, local: &Path) -> Result<Option<String>> {
        if self.slot.is_none() {
            self.slot = Some(Slot::create(local)?);
        }
        Ok(self.slot.as_ref().map(|slot| slot.name.clone()))
    }

    fn poll(&mut self) {
        let Some(job) = &mut self.job else { return };
        let Some(status) = job.child.try_wait().ok().flatten() else {
            return;
        };
        let output = match job.result.try_recv() {
            Ok(output) => output,
            Err(mpsc::TryRecvError::Empty) => return,
            Err(mpsc::TryRecvError::Disconnected) => None,
        };
        self.checked = Some(Instant::now());
        self.login_failed = job.login && (!status.success() || output.is_none());
        self.account = if status.success() { output } else { None };
        self.job = None;
    }

    pub fn busy(&mut self) -> bool {
        self.poll();
        self.job.is_some()
    }

    pub fn start(
        &mut self,
        install: &Installation,
        root: &Path,
        local: &Path,
        login: bool,
    ) -> Result<()> {
        if self.busy() {
            return Err("Aguarde a consulta ao Nextendo.".into());
        }
        if !install.nextendo_launcher_supported {
            return Err("Atualize a build para entrar no Nextendo pelo launcher.".into());
        }
        verify(&install.executable)?;
        let operation = mk8_build_manager::acquire_operation(root, local)?;
        let name = self.name(local)?.ok_or("Sessão privada indisponível.")?;
        let mut command = Command::new(&install.executable.path);
        command
            .arg(if login {
                "--nextendo-launcher-login"
            } else {
                "--nextendo-launcher-status"
            })
            .current_dir(local)
            .env("MK8_NEXTENDO_TEST", "1")
            .env("MK8_NEXTENDO_SESSION", name)
            .env_remove("MK8_NEXTENDO_CREDENTIAL")
            .env_remove("MK8_NEXTENDO_FORGET_SAVED")
            .env_remove("RECOMP_NEXTENDO_API")
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::null());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            command.creation_flags(0x08000000);
        }
        if !mk8_installer::nextendo_test_configured() {
            command.env("MK8_NEXTENDO_CREDENTIAL", credential_target(local));
        }
        let mut child = command.spawn().map_err(|e| e.to_string())?;
        let pipe = child.stdout.take().expect("configured child pipe");
        let (send, result) = mpsc::channel();
        std::thread::spawn(move || {
            let data = BufReader::new(pipe)
                .lines()
                .map_while(std::result::Result::ok)
                .find_map(|line| {
                    let json = line.strip_prefix("MK8 Nextendo snapshot ")?;
                    serde_json::from_str(json).ok()
                });
            let _ = send.send(data);
        });
        self.login_failed = false;
        self.job = Some(Job {
            child,
            result,
            login,
            _operation: operation,
        });
        Ok(())
    }

    pub fn snapshot(
        &mut self,
        install: Option<&Installation>,
        root: &Path,
        local: &Path,
        can_refresh: bool,
    ) -> Value {
        self.poll();
        let supported = install.is_some_and(|game| game.nextendo_launcher_supported);
        let signed_in = self.slot.as_ref().is_some_and(Slot::has_account);
        let restore = self.account.is_none() && mk8_installer::nextendo_trusted(local);
        let needs_refresh = self
            .checked
            .is_none_or(|when| when.elapsed() >= Duration::from_secs(30));
        if install
            .filter(|_| {
                supported
                    && (signed_in || restore)
                    && can_refresh
                    && self.job.is_none()
                    && needs_refresh
            })
            .is_some_and(|game| self.start(game, root, local, false).is_err())
        {
            self.checked = Some(Instant::now());
            self.account = None;
        }
        let account = self.account.as_ref().filter(|_| signed_in);
        json!({
            "supported": supported,
            "signed_in": signed_in,
            "signing_in": self.job.as_ref().is_some_and(|job| job.login),
            "login_failed": self.login_failed,
            "can_change": can_refresh,
            "username": account.and_then(|value| value["username"].as_str()).unwrap_or(""),
            "players": account.and_then(|value| value["players"].as_u64()),
            "rooms": account.and_then(|value| value["rooms"].as_array()),
            "stale": !can_refresh && needs_refresh && account.is_some()
        })
    }

    fn stop_job(&mut self) {
        if let Some(mut job) = self.job.take() {
            let _ = job.child.kill();
            let _ = job.child.wait();
        }
    }

    pub fn sign_out(
        &mut self,
        install: Option<&Installation>,
        root: &Path,
        local: &Path,
    ) -> Result<()> {
        self.stop_job();
        let _operation = mk8_build_manager::acquire_operation(root, local)?;
        self.name(local)?;
        forget_saved_account(install, local)?;
        self.slot = None;
        self.account = None;
        self.checked = None;
        self.login_failed = false;
        Ok(())
    }
}

impl Drop for Session {
    fn drop(&mut self) {
        self.stop_job();
    }
}
