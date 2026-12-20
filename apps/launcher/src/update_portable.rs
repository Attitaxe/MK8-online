//! Updates the Windows portable ZIP in place.
//!
//! The verified ZIP is extracted into `portable/update-<nonce>/package` beside the data, on the same volume as
//! the executable. A copy of the running launcher (`helper.exe` beside it) does the swap, so the code that
//! downloaded the update also installs it, whatever the new version understands: it waits for this launcher
//! to exit, replaces the package files one by one and keeps each previous file as `<name>.mk8-old` until the new
//! launcher has started. If a file cannot be replaced, or the new launcher closes while opening, every file is
//! put back and the previous launcher opens again. `portable.txt` and `portable/` (saves, settings and
//! builds) are never touched.
use super::{download_package, Release};
use mk8_manifest::Result;
use std::{
    fs, io,
    path::{Path, PathBuf},
    process::{Child, Command},
    time::{Duration, Instant},
};

pub const HANDOFF: &str = "--portable-update-handoff";
/// Files of the portable ZIP that an update replaces. `portable.txt` is the player's marker and stays.
const PACKAGE: [&str; 4] = [
    "Launcher.exe",
    "LICENSE",
    "README.txt",
    "recomplauncher.json",
];
const MARKER: &str = "portable.txt";
const STAGE_PREFIX: &str = "update-";
const HELPER: &str = "helper.exe";
const OLD: &str = "mk8-old";
const NEW: &str = "mk8-new";

fn invalid(detail: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, detail)
}

fn nonce() -> String {
    mk8_transport::random::<8>()
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect()
}

fn with_suffix(path: &Path, suffix: &str) -> PathBuf {
    let mut name = path.file_name().unwrap_or_default().to_os_string();
    name.push(".");
    name.push(suffix);
    path.with_file_name(name)
}

fn regular_file(path: &Path) -> io::Result<bool> {
    match fs::symlink_metadata(path) {
        Ok(meta) => {
            use std::os::windows::fs::MetadataExt;
            Ok(meta.is_file() && meta.file_attributes() & 0x400 == 0)
        }
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(false),
        Err(e) => Err(e),
    }
}

/// The folder of the running portable launcher (with `portable.txt` beside `Launcher.exe`).
fn package_dir() -> io::Result<PathBuf> {
    let exe = std::env::current_exe()?.canonicalize()?;
    let dir = exe
        .parent()
        .ok_or_else(|| invalid("Pasta do launcher ausente."))?;
    if !regular_file(&dir.join(MARKER))? {
        return Err(invalid("Esta cópia não é a portátil (falta portable.txt)."));
    }
    Ok(strip_verbatim(dir))
}

/// `\\?\C:\x` → `C:\x`: child processes and messages get the ordinary spelling.
fn strip_verbatim(path: &Path) -> PathBuf {
    let text = path.to_string_lossy();
    match text.strip_prefix(r"\\?\UNC\") {
        Some(unc) => PathBuf::from(format!(r"\\{unc}")),
        None => PathBuf::from(text.trim_start_matches(r"\\?\").to_string()),
    }
}

/// The extracted ZIP may hold only the package files and the marker, all regular files at the top level.
fn validate_stage(stage: &Path) -> io::Result<()> {
    for entry in fs::read_dir(stage)? {
        let entry = entry?;
        let name = entry.file_name();
        let name = name.to_string_lossy();
        if !(PACKAGE.contains(&name.as_ref()) || name == MARKER) || !regular_file(&entry.path())? {
            return Err(invalid(
                "O ZIP portátil contém um arquivo inesperado. A cópia atual foi mantida.",
            ));
        }
    }
    if !regular_file(&stage.join("Launcher.exe"))? {
        return Err(invalid("O ZIP portátil não contém o Launcher.exe."));
    }
    Ok(())
}

/// `archive` sits beside `stage` and is named relative to it: Windows' tar reads its arguments in the ANSI
/// code page, so a folder outside it (Cyrillic or CJK on a Western Windows) could not be opened, while the
/// working directory reaches it in Unicode.
fn extract(archive: &Path, stage: &Path) -> io::Result<()> {
    let name = archive
        .file_name()
        .filter(|_| archive.parent().is_some() && archive.parent() == stage.parent())
        .ok_or_else(|| invalid("O ZIP portátil deve estar na pasta da atualização."))?;
    use std::os::windows::process::CommandExt;
    let tar =
        Path::new(&std::env::var_os("SystemRoot").ok_or_else(|| invalid("SystemRoot ausente."))?)
            .join("System32/tar.exe");
    // (-m: see main.rs extract_payload; Windows' bsdtar refuses absolute and ".." paths)
    let output = Command::new(tar)
        .arg("-xmf")
        .arg(Path::new("..").join(name))
        .current_dir(stage)
        .creation_flags(0x0800_0000)
        .output()?;
    if !output.status.success() {
        return Err(io::Error::other(format!(
            "Não foi possível abrir o ZIP portátil: {}",
            String::from_utf8_lossy(&output.stderr).trim()
        )));
    }
    Ok(())
}

/// Downloads, verifies and unpacks the new portable ZIP, then starts the helper that swaps the files once
/// this launcher exits. The caller exits right after answering.
pub fn start(local: &Path, release: &Release, expected: &str, headless: bool) -> Result<PathBuf> {
    prepare(local, release, expected, headless)
        .map_err(|e| format!("Falha ao preparar a atualização portátil: {e}"))
}

fn prepare(local: &Path, release: &Release, expected: &str, headless: bool) -> io::Result<PathBuf> {
    let dir = package_dir()?;
    let home = dir.join("portable");
    fs::create_dir_all(&home)?;
    let archive = download_package(local, release, expected).map_err(io::Error::other)?;
    let stage = home.join(format!("{STAGE_PREFIX}{}", nonce()));
    fs::create_dir(&stage)?;
    let started = (|| {
        let package = stage.join("package");
        fs::create_dir(&package)?;
        let staged = stage.join("package.zip");
        if fs::rename(&archive, &staged).is_err() {
            fs::copy(&archive, &staged)?;
        }
        extract(&staged, &package)?;
        fs::remove_file(&staged)?;
        validate_stage(&package)?;
        let helper = stage.join(HELPER);
        fs::copy(std::env::current_exe()?, &helper)?;
        let mut helper = Command::new(helper);
        helper
            .arg(HANDOFF)
            .arg(std::process::id().to_string())
            .arg(&dir)
            .arg(&stage)
            .arg(local)
            .current_dir(&stage);
        if headless {
            helper.arg("--headless");
        }
        helper.spawn().map(drop)
    })();
    if let Err(error) = started {
        let _ = fs::remove_dir_all(&stage);
        return Err(error);
    }
    let _ = fs::remove_file(&archive);
    Ok(dir.join("Launcher.exe"))
}

pub fn is_handoff(args: &[String]) -> bool {
    args.get(1).is_some_and(|value| value == HANDOFF)
}

/// The helper's part: a copy of the launcher that downloaded the update.
pub fn run_handoff(args: &[String]) -> Result<()> {
    handoff(args).map_err(|e| format!("Falha na atualização portátil: {e}"))
}

struct Handoff {
    pid: u32,
    dir: PathBuf,
    stage: PathBuf,
    data: PathBuf,
    headless: bool,
}

fn parse(args: &[String]) -> io::Result<Handoff> {
    let (args, headless) = match args.split_last() {
        Some((last, rest)) if last == "--headless" => (rest, true),
        _ => (args, false),
    };
    let [_, flag, pid, dir, stage, data] = args else {
        return Err(invalid("Argumentos de atualização inválidos."));
    };
    if flag != HANDOFF {
        return Err(invalid("Argumentos de atualização inválidos."));
    }
    let pid = pid
        .parse()
        .map_err(|_| invalid("Processo de atualização inválido."))?;
    let (dir, stage, data) = (
        PathBuf::from(dir),
        PathBuf::from(stage),
        PathBuf::from(data),
    );
    // The stage must be one this launcher made: portable/update-<nonce> beside the marker.
    let made_here = stage.parent() == Some(&dir.join("portable"))
        && stage
            .file_name()
            .and_then(|n| n.to_str())
            .and_then(|n| n.strip_prefix(STAGE_PREFIX))
            .is_some_and(|id| id.len() == 16 && id.bytes().all(|b| b.is_ascii_hexdigit()));
    if !dir.is_absolute() || !made_here || !data.is_absolute() {
        return Err(invalid("Pastas de atualização inválidas."));
    }
    Ok(Handoff {
        pid,
        dir,
        stage,
        data,
        headless,
    })
}

fn wait_for_exit(pid: u32, timeout: Duration) -> io::Result<()> {
    use windows_sys::Win32::{
        Foundation::{CloseHandle, WAIT_OBJECT_0},
        System::Threading::{OpenProcess, WaitForSingleObject, PROCESS_SYNCHRONIZE},
    };
    let handle = unsafe { OpenProcess(PROCESS_SYNCHRONIZE, 0, pid) };
    if handle.is_null() {
        // Already gone (or never ours to wait on): the files are checked again below.
        return Ok(());
    }
    let waited = unsafe { WaitForSingleObject(handle, timeout.as_millis() as u32) };
    unsafe { CloseHandle(handle) };
    if waited != WAIT_OBJECT_0 {
        return Err(invalid(
            "O launcher anterior não fechou. Feche-o e tente atualizar de novo.",
        ));
    }
    Ok(())
}

/// Antivirus scanners and the closing launcher may hold a file for a moment.
fn retry<T>(mut step: impl FnMut() -> io::Result<T>) -> io::Result<T> {
    let deadline = Instant::now() + Duration::from_secs(30);
    loop {
        match step() {
            Err(error)
                if matches!(error.raw_os_error(), Some(5 | 32 | 33))
                    && Instant::now() < deadline =>
            {
                std::thread::sleep(Duration::from_millis(250))
            }
            result => return result,
        }
    }
}

/// One replaced file: where the previous one was kept, if there was one.
struct Swapped {
    target: PathBuf,
    backup: Option<PathBuf>,
}

/// Copies every package file of `stage` (the extracted ZIP) over `dir`, keeping the previous files as `.mk8-old`.
/// On failure, everything already replaced is put back.
fn swap(stage: &Path, dir: &Path) -> io::Result<Vec<Swapped>> {
    let mut done: Vec<Swapped> = Vec::new();
    let result = (|| {
        for name in PACKAGE {
            let source = stage.join(name);
            if !regular_file(&source)? {
                continue;
            }
            let target = dir.join(name);
            let fresh = with_suffix(&target, NEW);
            let _ = fs::remove_file(&fresh);
            fs::copy(&source, &fresh)?;
            // (FlushFileBuffers needs write access)
            fs::OpenOptions::new()
                .write(true)
                .open(&fresh)?
                .sync_all()?;
            let backup = if regular_file(&target)? {
                let backup = with_suffix(&target, OLD);
                if regular_file(&backup)? {
                    retry(|| fs::remove_file(&backup))?;
                }
                retry(|| fs::rename(&target, &backup))?;
                Some(backup)
            } else {
                None
            };
            done.push(Swapped {
                target: target.clone(),
                backup,
            });
            retry(|| fs::rename(&fresh, &target))?;
        }
        Ok(())
    })();
    if let Err(error) = result {
        restore(&done);
        for name in PACKAGE {
            let _ = fs::remove_file(with_suffix(&dir.join(name), NEW));
        }
        return Err(error);
    }
    Ok(done)
}

fn restore(done: &[Swapped]) {
    for swapped in done.iter().rev() {
        match &swapped.backup {
            Some(backup) => {
                let _ = retry(|| fs::rename(backup, &swapped.target));
            }
            None => {
                let _ = retry(|| fs::remove_file(&swapped.target));
            }
        }
    }
}

fn launch(job: &Handoff) -> io::Result<Child> {
    let mut cmd = Command::new(job.dir.join("Launcher.exe"));
    cmd.current_dir(&job.dir);
    if job.headless {
        cmd.arg("--headless");
    }
    cmd.spawn()
}

/// The new launcher has opened when it writes its own PID in `launcher.json`, or is still running after a
/// generous wait (a first start unpacks this version's files before the server starts).
fn opened(child: &mut Child, data: &Path) -> io::Result<bool> {
    let deadline = Instant::now() + Duration::from_secs(90);
    loop {
        if let Some(status) = child.try_wait()? {
            return Ok(status.success());
        }
        let announced = fs::read_to_string(data.join("launcher.json"))
            .ok()
            .and_then(|text| serde_json::from_str::<serde_json::Value>(&text).ok())
            .is_some_and(|info| info["pid"].as_u64() == Some(child.id() as u64));
        if announced || Instant::now() >= deadline {
            return Ok(true);
        }
        std::thread::sleep(Duration::from_millis(200));
    }
}

fn handoff(args: &[String]) -> io::Result<()> {
    let job = parse(args)?;
    if !regular_file(&job.dir.join(MARKER))? {
        return Err(invalid("A pasta portátil não foi encontrada."));
    }
    let package = job.stage.join("package");
    validate_stage(&package)?;
    wait_for_exit(job.pid, Duration::from_secs(60))?;
    let done = match swap(&package, &job.dir) {
        Ok(done) => done,
        Err(error) => {
            let _ = launch(&job);
            return Err(io::Error::other(format!(
                "{error}. A versão anterior foi mantida."
            )));
        }
    };
    let mut child = match launch(&job) {
        Ok(child) => child,
        Err(error) => {
            restore(&done);
            let _ = launch(&job);
            return Err(io::Error::other(format!(
                "O novo launcher não abriu ({error}). A versão anterior foi restaurada."
            )));
        }
    };
    if !opened(&mut child, &job.data)? {
        restore(&done);
        let _ = launch(&job);
        return Err(invalid(
            "O novo launcher fechou durante a abertura. A versão anterior foi restaurada.",
        ));
    }
    for swapped in &done {
        if let Some(backup) = &swapped.backup {
            let _ = retry(|| fs::remove_file(backup));
        }
    }
    Ok(())
}

/// Removes the extracted ZIP a finished update leaves behind. Its helper may still be running from there;
/// its executable then stays until the next start. The `.mk8-old` copies are the helper's to remove, so a
/// failed start can still be rolled back.
pub fn tidy() {
    let Ok(dir) = package_dir() else {
        return;
    };
    let home = dir.join("portable");
    for entry in fs::read_dir(&home).into_iter().flatten().flatten() {
        let name = entry.file_name();
        let stage = name
            .to_str()
            .and_then(|n| n.strip_prefix(STAGE_PREFIX))
            .is_some_and(|id| id.len() == 16 && id.bytes().all(|b| b.is_ascii_hexdigit()));
        if stage
            && crate::managed::no_link(&entry.path()).is_ok()
            && entry.file_type().is_ok_and(|t| t.is_dir())
        {
            let _ = fs::remove_dir_all(entry.path());
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn temp(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!(
            "mk8-portable-update-{name}-{}-{}",
            std::process::id(),
            nonce()
        ));
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    /// (see extract) The ZIP sits in the update folder, named relative to it, so a portable copy in a folder
    /// outside the ANSI code page still updates.
    #[test]
    fn extract_works_in_a_folder_outside_the_ansi_code_page() {
        let stage = temp("Пользователь-日本");
        let package = stage.join("package");
        fs::create_dir(&package).unwrap();
        let archive = stage.join("package.zip");
        fs::write(&archive, crate::tests::zip_1980("Launcher.exe", b"new")).unwrap();
        extract(&archive, &package).unwrap();
        assert_eq!(fs::read(package.join("Launcher.exe")).unwrap(), b"new");
        let elsewhere = temp("elsewhere").join("package.zip");
        fs::copy(&archive, &elsewhere).unwrap();
        assert!(extract(&elsewhere, &package).is_err());
        fs::remove_dir_all(elsewhere.parent().unwrap()).unwrap();
        fs::remove_dir_all(stage).unwrap();
    }

    #[test]
    fn stage_accepts_only_the_package_files() {
        let stage = temp("stage");
        fs::write(stage.join("Launcher.exe"), b"new").unwrap();
        fs::write(stage.join("portable.txt"), b"marker").unwrap();
        fs::write(stage.join("README.txt"), b"readme").unwrap();
        validate_stage(&stage).unwrap();
        fs::write(stage.join("evil.dll"), b"x").unwrap();
        assert!(validate_stage(&stage).is_err());
        fs::remove_file(stage.join("evil.dll")).unwrap();
        fs::create_dir(stage.join("LICENSE")).unwrap();
        assert!(validate_stage(&stage).is_err());
        fs::remove_dir(stage.join("LICENSE")).unwrap();
        fs::remove_file(stage.join("Launcher.exe")).unwrap();
        assert!(validate_stage(&stage).is_err());
        fs::remove_dir_all(stage).unwrap();
    }

    #[test]
    fn swap_replaces_package_files_and_keeps_the_player_data() {
        let dir = temp("swap");
        let stage = dir.join("portable").join("update-0123456789abcdef");
        fs::create_dir_all(dir.join("portable/data")).unwrap();
        fs::create_dir_all(&stage).unwrap();
        fs::write(dir.join("Launcher.exe"), b"old").unwrap();
        fs::write(dir.join("portable.txt"), b"mine").unwrap();
        fs::write(dir.join("portable/data/save.dat"), b"save").unwrap();
        fs::write(stage.join("Launcher.exe"), b"new").unwrap();
        fs::write(stage.join("portable.txt"), b"theirs").unwrap();
        fs::write(stage.join("LICENSE"), b"gpl").unwrap();
        let done = swap(&stage, &dir).unwrap();
        assert_eq!(fs::read(dir.join("Launcher.exe")).unwrap(), b"new");
        assert_eq!(fs::read(dir.join("LICENSE")).unwrap(), b"gpl");
        assert_eq!(fs::read(dir.join("Launcher.exe.mk8-old")).unwrap(), b"old");
        assert_eq!(fs::read(dir.join("portable.txt")).unwrap(), b"mine");
        assert_eq!(
            fs::read(dir.join("portable/data/save.dat")).unwrap(),
            b"save"
        );
        // A failed start puts the previous files back and removes the ones that did not exist.
        restore(&done);
        assert_eq!(fs::read(dir.join("Launcher.exe")).unwrap(), b"old");
        assert!(!dir.join("LICENSE").exists());
        assert!(!dir.join("Launcher.exe.mk8-old").exists());
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn swap_rolls_back_when_a_file_cannot_be_replaced() {
        let dir = temp("rollback");
        let stage = dir.join("portable").join("update-0123456789abcdef");
        fs::create_dir_all(&stage).unwrap();
        fs::write(dir.join("Launcher.exe"), b"old").unwrap();
        fs::write(stage.join("Launcher.exe"), b"new").unwrap();
        fs::write(stage.join("README.txt"), b"readme").unwrap();
        // README.txt's new copy cannot be written (a folder holds its name).
        fs::create_dir(dir.join("README.txt.mk8-new")).unwrap();
        assert!(swap(&stage, &dir).is_err());
        assert_eq!(fs::read(dir.join("Launcher.exe")).unwrap(), b"old");
        assert!(!dir.join("README.txt").exists());
        assert!(!dir.join("Launcher.exe.mk8-new").exists());
        assert!(!dir.join("Launcher.exe.mk8-old").exists());
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn handoff_arguments_name_a_stage_this_launcher_made() {
        let args = |stage: &str| -> Vec<String> {
            [
                "Launcher.exe",
                HANDOFF,
                "42",
                r"C:\MK8",
                stage,
                r"C:\MK8\portable\data",
            ]
            .map(str::to_owned)
            .to_vec()
        };
        let ok = parse(&args(r"C:\MK8\portable\update-0123456789abcdef")).unwrap();
        assert_eq!((ok.pid, ok.headless), (42, false));
        let mut headless = args(r"C:\MK8\portable\update-0123456789abcdef");
        headless.push("--headless".into());
        assert!(parse(&headless).unwrap().headless);
        for bad in [
            r"C:\MK8\portable\data",
            r"C:\MK8\update-0123456789abcdef",
            r"C:\Other\portable\update-0123456789abcdef",
            r"C:\MK8\portable\update-xyz",
        ] {
            assert!(parse(&args(bad)).is_err(), "{bad}");
        }
        assert!(parse(&args(r"C:\MK8\portable\update-0123456789abcdef")[..5]).is_err());
    }
}
