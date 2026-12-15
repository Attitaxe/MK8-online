//! Reproduce a crash at startup without writing to the player's saves or original game log.
use crate::romfs_mods;
use mk8_manifest::{load, save, Installation, Result};
use serde::{Deserialize, Serialize};
use std::{
    fs,
    io::{self, Read, Seek, SeekFrom, Write},
    path::{Path, PathBuf},
    process::{Child, Command},
    time::{Duration, Instant, SystemTime},
};

#[derive(Serialize, Deserialize)]
pub struct Notice {
    pub mods: Vec<String>,
    confirmed: bool,
    disabled: bool,
}

impl Notice {
    pub fn pending(mods: Vec<String>) -> Self {
        Self {
            mods,
            confirmed: false,
            disabled: false,
        }
    }
}

#[derive(Serialize, Deserialize)]
pub struct Request {
    pub local: PathBuf,
    pub install: Installation,
    pub candidate: bool,
    pub username: String,
    #[serde(default)]
    pub browser_language: String,
    pub nextendo: bool,
    pub mods: Vec<String>,
}

pub struct Job {
    child: Child,
    folder: PathBuf,
    mods: Vec<String>,
}

impl Job {
    pub fn start(root: &Path, request: &Request) -> Result<Self> {
        let nonce = u64::from_le_bytes(mk8_transport::random::<8>());
        let folder = request.local.join(format!(".mod-diagnosis-{nonce:016x}"));
        fs::create_dir(&folder).map_err(|e| e.to_string())?;
        let result = (|| {
            let input = folder.join("request.json");
            save(&input, request)?;
            let mut command = Command::new(std::env::current_exe().map_err(|e| e.to_string())?);
            command.arg("--diagnose-mod-crash").arg(input);
            let child = mk8_build_manager::supervisor::spawn(
                &command,
                root,
                &request.local,
                &folder.join("diagnosis.log"),
            )?;
            Ok(Self {
                child,
                folder: folder.clone(),
                mods: request.mods.clone(),
            })
        })();
        if result.is_err() {
            let _ = fs::remove_dir_all(&folder);
        }
        result
    }

    pub fn poll(&mut self) -> Option<Notice> {
        let exit = self.child.try_wait().ok().flatten()?;
        let notice = exit
            .success()
            .then(|| load(&self.folder.join("result.json")).ok())
            .flatten();
        let _ = fs::remove_dir_all(&self.folder);
        Some(notice.unwrap_or_else(|| Notice::pending(std::mem::take(&mut self.mods))))
    }
}

pub fn crashed_since(local: &Path, started: SystemTime) -> Vec<String> {
    let marker = romfs_mods::folder(local).join(".crashed");
    if fs::symlink_metadata(marker)
        .and_then(|meta| meta.modified())
        .is_ok_and(|time| time >= started)
    {
        return romfs_mods::list(local).map_or_else(|_| Vec::new(), |list| list.crashed);
    }
    Vec::new()
}

pub fn run(input: &Path) -> Result<()> {
    let request: Request = load(input)?;
    let folder = input.parent().ok_or("Pasta de diagnóstico ausente.")?;
    let crashed = romfs_mods::list(&request.local)
        .map_err(|e| e.to_string())?
        .crashed;
    if crashed != request.mods || crashed.is_empty() {
        return Err("Os mods sinalizados mudaram após a falha.".into());
    }
    let result = attempt(&request, folder);
    let (mods, confirmed) = match result {
        Ok(Some(mods)) => (mods, true),
        Ok(None) => (crashed, false),
        Err(error) => {
            eprintln!("{error}");
            (crashed, false)
        }
    };
    save(
        &folder.join("result.json"),
        &Notice {
            disabled: romfs_mods::disable_after_crash(&request.local, &mods).is_ok(),
            mods,
            confirmed,
        },
    )
}

fn attempt(request: &Request, scratch: &Path) -> Result<Option<Vec<String>>> {
    let Some(original) = signature(&log_tail(&request.local.join("game.log"))?) else {
        return Ok(None);
    };
    if request.candidate {
        mk8_installer::validate_candidate(&request.install, &request.local)?;
    } else {
        mk8_installer::validate_installation(&request.install, &request.local)?;
    }
    let source = romfs_mods::checked_folder(&request.local, false)?;
    let mods = romfs_mods::folder(scratch);
    fs::create_dir_all(&mods).map_err(|e| e.to_string())?;
    for id in &request.mods {
        let path = source.join(id);
        if romfs_mods::is_link(&path.symlink_metadata().map_err(|e| e.to_string())?) {
            return Ok(None);
        }
        fs::create_dir(mods.join(id)).map_err(|e| e.to_string())?;
        link_assets(&path.join("romfs"), &mods.join(id).join("romfs"))
            .map_err(|e| e.to_string())?;
    }
    match fs::copy(
        request.local.join("user-no-mii/mk8d.ini"),
        scratch.join("user-no-mii/mk8d.ini"),
    ) {
        Ok(_) => (),
        Err(e) if e.kind() == io::ErrorKind::NotFound => (),
        Err(e) => return Err(e.to_string()),
    }
    crate::graphics::configure(&request.local, (&request.install).into())?;
    crate::fonts::configure(&request.local)?;
    crate::game_settings::configure_menu(scratch, (&request.install).into())?;
    #[cfg(target_os = "linux")]
    crate::fsr::configure(&request.local)?;
    let language = crate::language::effective(&request.local, &request.browser_language);
    std::env::set_var("MK8_UI_LANGUAGE", &language);
    std::env::set_var("MK8_SETTINGS_LANGUAGE", &language);
    let mut tries = 0;
    let deadline = Instant::now() + Duration::from_secs(100);
    Ok(isolate(&request.mods, |enabled| {
        tries += 1;
        if tries > 14 || Instant::now() >= deadline {
            return None;
        }
        match probe(request, scratch, enabled, &original, deadline) {
            Ok(outcome) => outcome,
            Err(error) => {
                eprintln!("{error}");
                None
            }
        }
    }))
}

fn link_assets(from: &Path, to: &Path) -> io::Result<()> {
    let meta = from.symlink_metadata()?;
    if romfs_mods::is_link(&meta) {
        return Err(io::Error::other("Link no mod RomFS."));
    }
    if meta.is_dir() {
        fs::create_dir(to)?;
        for item in fs::read_dir(from)? {
            let item = item?;
            link_assets(&item.path(), &to.join(item.file_name()))?;
        }
    } else if meta.is_file() {
        fs::hard_link(from, to)?;
    } else {
        return Err(io::Error::other("Arquivo especial no mod RomFS."));
    }
    Ok(())
}

/// Some(true) reproduces the original failure, Some(false) reaches the title checkpoint.
fn probe(
    request: &Request,
    scratch: &Path,
    enabled: &[String],
    original: &str,
    deadline: Instant,
) -> Result<Option<bool>> {
    let shot = scratch.join("title.png");
    let mods = romfs_mods::folder(scratch);
    let marker = mods.join(".crashed");
    for path in [&shot, &marker] {
        if path.exists() {
            fs::remove_file(path).map_err(|e| e.to_string())?;
        }
    }
    let mut ini = fs::File::create(mods.join("mods.ini")).map_err(|e| e.to_string())?;
    for id in &request.mods {
        writeln!(ini, "{id}={}", u8::from(enabled.contains(id))).map_err(|e| e.to_string())?;
    }
    drop(ini);
    let mut child = mk8_installer::launch_mod_probe(
        &request.install,
        &request.local,
        scratch,
        &request.username,
        request.nextendo,
    )?;
    let deadline = deadline.min(Instant::now() + Duration::from_secs(30));
    let exit = loop {
        match child.try_wait() {
            Ok(Some(exit)) => break exit,
            Ok(None) if Instant::now() < deadline => std::thread::sleep(Duration::from_millis(100)),
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                return Ok(None);
            }
        }
    };
    if exit.success() && shot.is_file() {
        return Ok(Some(false));
    }
    let observed = signature(&log_tail(&scratch.join("game.log"))?);
    Ok((!exit.success() && observed.as_deref() == Some(original)).then_some(true))
}

fn log_tail(path: &Path) -> Result<String> {
    let mut file = fs::File::open(path).map_err(|e| e.to_string())?;
    let size = file.metadata().map_err(|e| e.to_string())?.len();
    file.seek(SeekFrom::Start(size.saturating_sub(32_000)))
        .map_err(|e| e.to_string())?;
    let mut bytes = Vec::new();
    file.take(32_000)
        .read_to_end(&mut bytes)
        .map_err(|e| e.to_string())?;
    Ok(String::from_utf8_lossy(&bytes).into_owned())
}

fn signature(log: &str) -> Option<String> {
    let mut lines = log.lines();
    let mut result = None;
    while let Some(line) = lines.next() {
        if let Some(kind) = line
            .strip_prefix("*** ")
            .and_then(|line| line.split_once(" accessing "))
        {
            let location = lines
                .next()
                .and_then(|pc| pc.trim().strip_prefix("host pc "))
                .and_then(|pc| pc.split_once(" ("))
                .and_then(|(_, symbol)| symbol.strip_suffix(')'))
                .filter(|symbol| *symbol != "?")?;
            result = Some(format!("{} {location}", kind.0));
        } else if line.starts_with("FATAL: ") && line.len() <= 400 {
            result = Some(line.to_owned());
        }
    }
    result
}

fn isolate(all: &[String], mut test: impl FnMut(&[String]) -> Option<bool>) -> Option<Vec<String>> {
    if !test(all)? || test(&[])? {
        return None;
    }
    let mut remaining = all.to_vec();
    loop {
        let mut failing = remaining.clone();
        let mut divisions = 2;
        while failing.len() > 1 {
            let size = failing.len().div_ceil(divisions);
            let mut reduced = None;
            for start in (0..failing.len()).step_by(size) {
                let end = (start + size).min(failing.len());
                let rest: Vec<_> = failing[..start]
                    .iter()
                    .chain(&failing[end..])
                    .cloned()
                    .collect();
                if test(&rest)? {
                    reduced = Some(rest);
                    break;
                }
            }
            if let Some(rest) = reduced {
                failing = rest;
                divisions = 2;
            } else if divisions >= failing.len() {
                break;
            } else {
                divisions = (divisions * 2).min(failing.len());
            }
        }
        remaining.retain(|id| !failing.contains(id));
        if !test(&remaining)? {
            return Some(
                all.iter()
                    .filter(|id| !remaining.contains(id))
                    .cloned()
                    .collect(),
            );
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn isolates_independent_mods_and_conflicts_and_requires_a_clean_control() {
        let mods = ["good", "standalone", "left", "right"].map(str::to_owned);
        let result = isolate(&mods, |ids| {
            let has = |id: &str| ids.iter().any(|item| item == id);
            Some(has("standalone") || (has("left") && has("right")))
        });
        assert_eq!(result.as_deref(), Some(&mods[1..]));
        assert_eq!(isolate(&mods, |_| Some(true)), None);
        assert_eq!(isolate(&mods, |_| Some(false)), None);
        assert_eq!(
            isolate(&mods, |ids| (ids.len() == mods.len()).then_some(true)),
            None
        );
    }

    #[test]
    fn ignores_relocated_host_addresses_when_matching_a_guest_crash() {
        let first = "*** exception c0000005 accessing 0x90\n  host pc 123 (f_70008bab3c+24a)\n";
        let second = "*** exception c0000005 accessing 0x90\n  host pc 456 (f_70008bab3c+24a)\n";
        assert_eq!(
            signature(first).as_deref(),
            Some("exception c0000005 f_70008bab3c+24a")
        );
        assert_eq!(signature(first), signature(second));
    }
}
