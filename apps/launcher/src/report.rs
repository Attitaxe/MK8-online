//! Diagnostic reports: one zip with the logs a developer needs to look into a problem.
//!
//! The report holds the tail of each log, the build manifests and a summary of the launcher state.
//! It never includes saves, game files or keys. The user profile path and the account name are replaced
//! in text. Optional game screenshots are unredacted. Reports stay local until the user sends them.
use mk8_manifest::Result;
use serde_json::{json, Value};
use std::{
    fs,
    io::{Read, Seek, SeekFrom, Write},
    path::{Path, PathBuf},
    process::Command,
    thread,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

/// Largest tail of a single file copied into a report.
const TAIL: u64 = 4 << 20;
/// Reports kept in `reports/`; older ones are removed when a new one is written.
const KEEP: usize = 20;

pub fn record_launch_failure(local: &Path, executable: &Path, error: &str) {
    let path = local.join("launch.log");
    if crate::debug_options::plain(&path).is_ok() {
        let error: String = error.chars().take(4096).collect();
        let _ = fs::write(
            path,
            redact(&format!(
                "[launch] latest failed attempt (unix time {})\n[launch] requested runtime={executable:?}\n[launch] {error}\n",
                stamp()
            )),
        );
    }
}

/// A launch that worked but may misbehave (for example, the game started with Steam's overlay).
pub fn record_launch_notice(local: &Path, notice: &str) {
    let path = local.join("launch.log");
    if crate::debug_options::plain(&path).is_ok() {
        let _ = fs::write(
            path,
            redact(&format!(
                "[launch] notice (unix time {})\n[launch] {notice}\n",
                stamp()
            )),
        );
    }
}

/// Ask the live runtime for a bounded scheduler snapshot before archiving game.log.
pub fn capture_hang(local: &Path) -> &'static str {
    let signal = local.join("hang-request");
    let log = local.join("game.log");
    if crate::debug_options::plain(&signal).is_err() || crate::debug_options::plain(&log).is_err() {
        return "unavailable";
    }
    let Ok(mut log) = fs::File::open(log) else {
        return "unavailable";
    };
    let Ok(start) = log.seek(SeekFrom::End(0)) else {
        return "unavailable";
    };
    let nonce = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let nonce = format!("{nonce:032x}");
    let Ok(mut request) = fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&signal)
    else {
        return "unavailable";
    };
    let sent = request.write_all(nonce.as_bytes()).is_ok();
    drop(request);
    let result = if sent {
        wait_for_hang_snapshot(&mut log, start, &nonce, Duration::from_millis(900))
    } else {
        "unavailable"
    };
    let _ = fs::remove_file(signal);
    result
}

fn wait_for_hang_snapshot(
    log: &mut fs::File,
    start: u64,
    nonce: &str,
    timeout: Duration,
) -> &'static str {
    let deadline = Instant::now() + timeout;
    let complete = format!("[hang] {nonce} complete");
    let busy = format!("[hang] {nonce} scheduler busy");
    loop {
        let Ok(end) = log.seek(SeekFrom::End(0)) else {
            return "unavailable";
        };
        // Only inspect new output and cap each read, including when the game is very chatty.
        let from = start.max(end.saturating_sub(32 << 10));
        let mut bytes = Vec::new();
        if log.seek(SeekFrom::Start(from)).is_err()
            || log.take(32 << 10).read_to_end(&mut bytes).is_err()
        {
            return "unavailable";
        }
        for line in String::from_utf8_lossy(&bytes).lines() {
            if line.ends_with(&complete) {
                return "captured";
            }
            if line.ends_with(&busy) {
                return "scheduler_busy";
            }
        }
        let remaining = deadline.saturating_duration_since(Instant::now());
        if remaining.is_zero() {
            return "timed_out";
        }
        thread::sleep(remaining.min(Duration::from_millis(30)));
    }
}

pub fn folder(local: &Path) -> PathBuf {
    local.join("reports")
}

pub fn github_issue_url(title: &str, body: &str) -> Result<tauri::Url> {
    if title.trim().is_empty() || title.chars().count() > 120 {
        return Err("Informe um título de até 120 caracteres.".into());
    }
    let mut url = tauri::Url::parse("https://github.com/Vnnc1/MK8-online/issues/new")
        .map_err(|e| e.to_string())?;
    url.query_pairs_mut()
        .append_pair("title", title)
        .append_pair("body", body);
    if url.as_str().len() > 7000 {
        return Err("Relato longo: copie o texto e cole na Issue.".into());
    }
    Ok(url)
}

/// Only the report remembered by this launcher session can be downloaded.
pub fn download(local: &Path, last: Option<&str>) -> Result<Vec<u8>> {
    const LIMIT: u64 = 64 << 20;
    let path = Path::new(last.ok_or("Gere um relatório antes de baixar o ZIP.")?);
    let name = path.file_name().and_then(|n| n.to_str()).unwrap_or("");
    if path.parent() != Some(folder(local).as_path()) || !report_name(name) {
        return Err("Caminho de relatório inválido.".into());
    }
    crate::debug_options::plain(path)?;
    let file = fs::File::open(path).map_err(|e| e.to_string())?;
    let meta = file.metadata().map_err(|e| e.to_string())?;
    if !meta.is_file() || meta.len() > LIMIT {
        return Err("Relatório excede o limite de download (64 MiB).".into());
    }
    let mut bytes = Vec::new();
    file.take(LIMIT + 1)
        .read_to_end(&mut bytes)
        .map_err(|e| e.to_string())?;
    if bytes.len() as u64 > LIMIT {
        return Err("Relatório excede o limite de download (64 MiB).".into());
    }
    Ok(bytes)
}

/// Removes the user's profile path and account name from text that leaves the machine.
/// The home folder as reports show it: `%USERPROFILE%` on Windows, `$HOME` elsewhere (a Linux report
/// used to keep `/home/<name>`).
#[cfg(windows)]
const HOME: (&str, &str) = ("USERPROFILE", "%USERPROFILE%");
#[cfg(not(windows))]
const HOME: (&str, &str) = ("HOME", "$HOME");

pub fn redact(text: &str) -> String {
    let mut out = text.to_owned();
    if let Some(profile) = std::env::var_os(HOME.0).and_then(|p| p.into_string().ok()) {
        for form in [
            profile.clone(),
            profile.replace('\\', "/"),
            profile.replace('\\', "\\\\"),
        ] {
            if form.len() > 3 {
                out = replace_ignore_case(&out, &form, HOME.1);
            }
        }
    }
    if let Ok(user) = std::env::var(if cfg!(windows) { "USERNAME" } else { "USER" }) {
        if user.chars().count() >= 3 {
            out = replace_ignore_case(&out, &user, "<user>");
        }
    }
    out
}

fn replace_ignore_case(text: &str, needle: &str, with: &str) -> String {
    let lower = text.to_lowercase();
    let pattern = needle.to_lowercase();
    if lower.len() != text.len() || pattern.is_empty() {
        return text.replace(needle, with); // (case folding changed byte offsets: exact match only)
    }
    let mut out = String::with_capacity(text.len());
    let mut last = 0;
    for (at, _) in lower.match_indices(&pattern) {
        out.push_str(&text[last..at]);
        out.push_str(with);
        last = at + pattern.len();
    }
    out.push_str(&text[last..]);
    out
}

fn report_name(name: &str) -> bool {
    name.strip_prefix("mk8-report-")
        .and_then(|n| n.strip_suffix(".zip"))
        .is_some_and(digits)
}

fn digits(s: &str) -> bool {
    !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit())
}

fn redact_values(value: &mut Value, clean: &impl Fn(&str) -> String) {
    match value {
        Value::String(text) => *text = clean(text),
        Value::Array(items) => items.iter_mut().for_each(|item| redact_values(item, clean)),
        Value::Object(map) => map.values_mut().for_each(|item| redact_values(item, clean)),
        _ => {}
    }
}

fn tail(path: &Path, keep_start: bool) -> Option<String> {
    crate::debug_options::plain(path).ok()?;
    if !path.is_file() {
        return None;
    }
    let mut file = fs::File::open(path).ok()?;
    let size = file.metadata().ok()?.len();
    if keep_start && size > TAIL {
        // Keep device and initialization details even when traces fill the report budget.
        const START: u64 = 64 << 10;
        let mut bytes = Vec::new();
        (&mut file).take(START).read_to_end(&mut bytes).ok()?;
        bytes.extend_from_slice(format!("\n[report: omitted {} bytes]\n", size - TAIL).as_bytes());
        file.seek(SeekFrom::Start(size - TAIL + START)).ok()?;
        file.take(TAIL - START).read_to_end(&mut bytes).ok()?;
        return Some(String::from_utf8_lossy(&bytes).into_owned());
    }
    file.seek(SeekFrom::Start(size.saturating_sub(TAIL))).ok()?;
    let mut bytes = Vec::new();
    file.take(TAIL).read_to_end(&mut bytes).ok()?;
    let mut text = String::from_utf8_lossy(&bytes).into_owned();
    if size > TAIL {
        text.insert_str(0, &format!("[report: last {TAIL} of {size} bytes]\n"));
    }
    Some(text)
}

fn stamp() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |d| d.as_secs())
}

/// Previous game logs kept by `mk8_installer::rotate_game_log`, newest first.
fn previous_game_logs(local: &Path, count: usize) -> Vec<PathBuf> {
    let dir = local.join("logs");
    if crate::debug_options::plain(&dir).is_err() {
        return Vec::new();
    }
    let mut logs: Vec<PathBuf> = fs::read_dir(dir)
        .map(|dir| dir.filter_map(|e| e.ok().map(|e| e.path())).collect())
        .unwrap_or_default();
    logs.retain(|p| {
        p.file_name()
            .and_then(|n| n.to_str())
            .and_then(|n| n.strip_prefix("game-")?.strip_suffix(".log"))
            .is_some_and(|n| {
                n.split_once('-')
                    .map_or_else(|| digits(n), |(t, i)| digits(t) && digits(i))
            })
            && crate::debug_options::plain(p).is_ok()
            && p.is_file()
    });
    logs.sort_by_key(|p| std::cmp::Reverse(fs::metadata(p).and_then(|m| m.modified()).ok()));
    logs.truncate(count);
    logs
}

/// Returns the ZIP path and the number of screenshots actually written.
pub fn create(
    local: &Path,
    runtime: Option<&Path>,
    reason: &str,
    summary: Value,
    incidents: Option<&crate::debug_options::Incidents>,
    include_images: bool,
) -> Result<(PathBuf, usize)> {
    let reports = folder(local);
    crate::debug_options::plain(&reports)?;
    fs::create_dir_all(&reports).map_err(|e| e.to_string())?;
    let name = format!(
        "mk8-report-{}",
        SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map_err(|e| e.to_string())?
            .as_micros()
    );
    let stage = reports.join(format!("{name}.partial"));
    fs::create_dir(&stage).map_err(|e| format!("{}: {e}", stage.display()))?;
    let result = fill(
        local,
        runtime,
        &stage,
        reason,
        summary,
        incidents,
        include_images,
    )
    .and_then(|files| {
        let zip = reports.join(format!("{name}.zip"));
        let mut cmd = crate::archive_command()?;
        cmd.arg("-a")
            .arg("-c")
            .arg("-f")
            .arg(&zip)
            .arg("-C")
            .arg(&stage)
            .args(&files);
        let output = cmd.output();
        #[cfg(target_os = "linux")]
        let output = output.or_else(|error| {
            if error.kind() != std::io::ErrorKind::NotFound {
                return Err(error);
            }
            // Ubuntu can generate a setup report before libarchive-tools is installed.
            Command::new("python3")
                .args(["-I", "-m", "zipfile", "-c"])
                .arg(std::path::absolute(&zip)?)
                .args(&files)
                .current_dir(&stage)
                .output()
        });
        let output = output.map_err(|e| e.to_string())?;
        if !output.status.success() {
            return Err(format!(
                "Falha ao compactar o relatório: {}",
                String::from_utf8_lossy(&output.stderr)
            ));
        }
        Ok((zip, files.iter().filter(|f| f.ends_with(".png")).count()))
    });
    // (the staging folder was created above by this call: nothing else lives in it)
    let _ = fs::remove_dir_all(&stage);
    if result.is_ok() {
        prune(&reports);
    }
    result
}

// Never follow links or attach an incomplete readback while the game is still writing.
fn incident_image(path: &Path) -> Option<Vec<u8>> {
    const LIMIT: u64 = 10 << 20;
    crate::debug_options::plain(path).ok()?;
    if !path.is_file() {
        return None;
    }
    let mut bytes = Vec::new();
    fs::File::open(path)
        .ok()?
        .take(LIMIT + 1)
        .read_to_end(&mut bytes)
        .ok()?;
    (bytes.len() <= LIMIT as usize
        && bytes.starts_with(b"\x89PNG\r\n\x1a\n")
        && bytes.ends_with(b"\0\0\0\0IEND\xaeB\x60\x82"))
    .then_some(bytes)
}

fn fill(
    local: &Path,
    runtime: Option<&Path>,
    stage: &Path,
    reason: &str,
    summary: Value,
    incidents: Option<&crate::debug_options::Incidents>,
    include_images: bool,
) -> Result<Vec<String>> {
    let mut files = Vec::new();
    let mut sources: Vec<(String, PathBuf)> = vec![
        ("game.log".into(), local.join("game.log")),
        ("launch.log".into(), local.join("launch.log")),
        ("build.log".into(), local.join("build.log")),
        ("setup.log".into(), local.join("setup.log")),
        ("ctgp.log".into(), local.join("ctgp.log")),
        (
            "fsr.log".into(),
            crate::fsr::data_dir().join(crate::fsr::install::BUILD_LOG),
        ),
        ("dlc.log".into(), local.join("dlc.log")),
        ("candidate.json".into(), local.join("candidate.json")),
        ("config.json".into(), local.join("config.json")),
        ("vulkan-check.log".into(), local.join("vulkan-check.log")),
        ("mk8d.ini".into(), local.join("user-no-mii/mk8d.ini")),
    ];
    for (i, path) in previous_game_logs(local, 3).into_iter().enumerate() {
        sources.push((format!("previous-game-{}.log", i + 1), path));
    }
    // Windows runtime redirects output beside its executable; launcher stdout can be empty.
    if let Some(runtime) = runtime {
        for name in [
            "mk8drecomp.log",
            "mk8drecomp.previous.log",
            "mk8drecomp.previous2.log",
            "mk8drecomp.previous3.log",
        ] {
            sources.push((name.into(), runtime.join(name)));
        }
    }
    let mut included = Vec::new();
    if let Some(session) = incidents {
        let hitch = session.dir.join("hitch.log");
        if hitch.is_file() && crate::debug_options::plain(&hitch).is_ok() {
            sources.push(("hitch.log".into(), hitch));
        }
        for i in 1..=3 {
            let log = format!("incident-{i}.log");
            let path = session.dir.join(&log);
            if !path.is_file() || crate::debug_options::plain(&path).is_err() {
                continue;
            }
            sources.push((log, path));
            if include_images && session.capture.screenshots {
                let name = format!("incident-{i}.png");
                if let Some(bytes) = incident_image(&session.dir.join(&name)) {
                    fs::write(stage.join(&name), bytes).map_err(|e| e.to_string())?;
                    included.push(name.clone());
                    files.push(name);
                }
            }
        }
    }
    for (name, path) in sources {
        let keep_start = summary.get("debug").is_some()
            && matches!(name.as_str(), "game.log" | "mk8drecomp.log");
        if let Some(text) = tail(&path, keep_start) {
            let text = if name.ends_with(".json") {
                let Ok(mut value) = serde_json::from_str::<Value>(&text) else {
                    continue;
                };
                redact_values(&mut value, &redact);
                value.to_string()
            } else {
                redact(&text)
            };
            fs::write(stage.join(&name), text).map_err(|e| e.to_string())?;
            included.push(name.clone());
            files.push(name);
        }
    }
    let mut info = json!({
        "reason": reason,
        "created_unix": stamp(),
        "launcher_version": env!("MK8_LAUNCHER_VERSION"),
        "os": std::env::consts::OS,
        "arch": std::env::consts::ARCH,
        "windows": windows_version(),
        "files": included,
        "launcher": summary,
    });
    redact_values(&mut info, &redact);
    let text = serde_json::to_string_pretty(&info).map_err(|e| e.to_string())?;
    fs::write(stage.join("report.json"), text).map_err(|e| e.to_string())?;
    files.insert(0, "report.json".into());
    Ok(files)
}

fn windows_version() -> String {
    let mut cmd = Command::new("cmd");
    cmd.args(["/C", "ver"]);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000);
    }
    cmd.output()
        .map(|o| String::from_utf8_lossy(&o.stdout).trim().to_owned())
        .unwrap_or_default()
}

fn prune(reports: &Path) {
    let mut zips: Vec<PathBuf> = fs::read_dir(reports)
        .map(|dir| dir.filter_map(|e| e.ok().map(|e| e.path())).collect())
        .unwrap_or_default();
    zips.retain(|p| {
        p.file_name()
            .and_then(|n| n.to_str())
            .is_some_and(report_name)
            && crate::debug_options::plain(p).is_ok()
            && p.is_file()
    });
    zips.sort_by_key(|p| fs::metadata(p).and_then(|m| m.modified()).ok());
    let excess = zips.len().saturating_sub(KEEP);
    for path in zips.into_iter().take(excess) {
        let _ = fs::remove_file(path);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn incident_files_are_session_scoped_and_images_require_consent() {
        let local = std::env::temp_dir().join(format!("mk8-incidents-{}", std::process::id()));
        fs::create_dir_all(&local).unwrap();
        let mut session = crate::debug_options::Incidents::new(&local, false).unwrap();
        fs::write(session.dir.join("incident-1.log"), "marker").unwrap();
        let hitch = session.dir.join("hitch.log");
        fs::write(&hitch, "trigger=frame_gap").unwrap();
        let image = session.dir.join("incident-1.png");
        let png = b"\x89PNG\r\n\x1a\n\0\0\0\0IEND\xaeB\x60\x82";
        fs::write(&image, png).unwrap();
        let stage = local.join("stage");
        fs::create_dir(&stage).unwrap();
        let collect = |s: &crate::debug_options::Incidents| {
            fill(&local, None, &stage, "manual", json!({}), Some(s), true).unwrap()
        };
        let files = collect(&session);
        assert!(files.iter().any(|f| f == "incident-1.log"));
        assert!(files.iter().any(|f| f == "hitch.log"));
        assert!(!files.iter().any(|f| f.ends_with(".png")));
        session.capture.screenshots = true;
        let logs_only = fill(
            &local,
            None,
            &stage,
            "manual",
            json!({}),
            Some(&session),
            false,
        )
        .unwrap();
        assert!(logs_only.iter().any(|f| f == "incident-1.log"));
        assert!(!logs_only.iter().any(|f| f.ends_with(".png")));
        fs::write(&image, &png[..8]).unwrap();
        assert!(!collect(&session).iter().any(|f| f.ends_with(".png")));
        fs::write(&image, png).unwrap();
        assert!(collect(&session).iter().any(|f| f == "incident-1.png"));
        drop(session);
        assert!(!image.exists());
        assert!(!hitch.exists());
        fs::remove_dir_all(local).unwrap();
    }

    #[test]
    fn oversized_debug_log_keeps_startup_and_tail() {
        let path = std::env::temp_dir().join(format!("mk8-head-tail-{}.log", std::process::id()));
        fs::write(&path, format!("startup{}crash", "x".repeat(TAIL as usize))).unwrap();
        let text = tail(&path, true).unwrap();
        assert!(text.starts_with("startup") && text.ends_with("crash"));
        assert!(text.contains("[report: omitted 12 bytes]"));
        assert!(!tail(&path, false).unwrap().contains("startup"));
        fs::remove_file(path).unwrap();
    }

    #[test]
    fn report_scope_and_structured_redaction() {
        let root = std::env::temp_dir().join(format!("mk8-scope-{}", std::process::id()));
        let logs = root.join("logs");
        fs::create_dir_all(&logs).unwrap();
        for name in ["game-11-2.log", "private.txt", "game-notes.log"] {
            fs::write(logs.join(name), "fixture").unwrap();
        }
        #[cfg(unix)]
        std::os::unix::fs::symlink(logs.join("private.txt"), logs.join("game-22.log")).unwrap();
        assert_eq!(previous_game_logs(&root, 3), [logs.join("game-11-2.log")]);
        fs::write(root.join("keep.zip"), "mine").unwrap();
        for i in 0..=KEEP {
            fs::write(root.join(format!("mk8-report-{i}.zip")), "").unwrap();
        }
        prune(&root);
        assert!(root.join("keep.zip").exists());
        assert_eq!(fs::read_dir(&root).unwrap().count(), KEEP + 2);
        let mut data = json!({"true": [true,"true"]});
        redact_values(&mut data, &|s| s.replace("true", "<user>"));
        assert_eq!(data, json!({"true":[true,"<user>"]}));
        fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn github_draft_keeps_destination_and_encodes_user_text() {
        let title = "Controle & Mii? #1";
        let body = "Erro\nhttps://example.com/?a=b&x=y";
        let url = github_issue_url(title, body).unwrap();
        assert_eq!(url.host_str(), Some("github.com"));
        assert_eq!(url.path(), "/Vnnc1/MK8-online/issues/new");
        let fields: Vec<_> = url.query_pairs().collect();
        assert_eq!(fields.len(), 2);
        assert_eq!(fields[0].1, title);
        assert_eq!(fields[1].1, body);
        assert!(github_issue_url("  ", "").is_err());
        assert!(github_issue_url(&"x".repeat(121), "").is_err());
        assert!(github_issue_url("Teste", &"á".repeat(2000)).is_err());
    }

    #[test]
    fn redaction_hides_profile_path_and_account() {
        let profile = std::env::var(HOME.0).unwrap_or_default();
        if profile.len() <= 3 {
            return;
        }
        let text = format!(
            "loaded {profile}\\game and {}",
            profile.replace('\\', "/").to_uppercase()
        );
        let clean = redact(&text);
        assert!(!clean.to_lowercase().contains(&profile.to_lowercase()));
        assert!(clean.contains(&format!("{}\\game", HOME.1)));
    }

    #[test]
    fn live_report_waits_for_the_matching_snapshot_and_removes_its_request() {
        let local = std::env::temp_dir().join(format!("mk8-hang-report-{}", std::process::id()));
        fs::create_dir_all(&local).unwrap();
        let log = local.join("game.log");
        let signal = local.join("hang-request");
        fs::write(&log, "[hang] unrelated complete\n").unwrap();
        let worker = thread::spawn(move || {
            let deadline = Instant::now() + Duration::from_secs(2);
            let token = loop {
                if let Ok(text) = fs::read_to_string(&signal) {
                    if text.len() == 32 {
                        break text;
                    }
                }
                assert!(Instant::now() < deadline, "missing snapshot request");
                thread::sleep(Duration::from_millis(5));
            };
            let mut out = fs::OpenOptions::new().append(true).open(log).unwrap();
            writeln!(out, "   1.250 [hang] {token} complete").unwrap();
        });
        assert_eq!(capture_hang(&local), "captured");
        worker.join().unwrap();
        assert!(!local.join("hang-request").exists());
        let mut log = fs::File::open(local.join("game.log")).unwrap();
        let end = log.metadata().unwrap().len();
        assert_eq!(
            wait_for_hang_snapshot(&mut log, end, "unrelated", Duration::ZERO),
            "timed_out"
        );
        fs::remove_dir_all(local).unwrap();
    }

    #[test]
    fn report_contains_logs_and_summary_but_no_saves() {
        let local = std::env::temp_dir().join(format!("mk8-report-{}", std::process::id()));
        fs::create_dir_all(local.join("user-no-mii/save")).unwrap();
        fs::write(local.join("game.log"), "FATAL: test crash\n").unwrap();
        let profile = std::env::var(HOME.0).unwrap();
        fs::write(
            local.join("dlc.log"),
            format!("ValueError: invalid DLC in {profile}\\Downloads\n"),
        )
        .unwrap();
        fs::write(local.join("ctgp.log"), "ctgp").unwrap();
        fs::write(local.join("prod.keys"), "private key fixture").unwrap();
        fs::write(local.join("vulkan-check.log"), "DLL dependency failed\n").unwrap();
        record_launch_failure(
            &local,
            &Path::new(&profile).join("test/mk8drecomp"),
            "prepare CTGP settings menu: run layout helper (executable=python, cwd=Launcher): error 2",
        );
        fs::write(local.join("user-no-mii/save/save_0"), "private save").unwrap();
        let runtime = local.join("builds/test/host-optimized");
        fs::create_dir_all(&runtime).unwrap();
        fs::write(local.join("game.log"), "").unwrap();
        fs::write(runtime.join("mk8drecomp.log"), "FATAL: runtime crash\n").unwrap();
        fs::write(
            runtime.join("mk8drecomp.previous.log"),
            "previous session\n",
        )
        .unwrap();
        fs::write(runtime.join("private-save.bin"), "never include").unwrap();
        let (zip, images) = create(
            &local,
            Some(&runtime),
            "test",
            json!({"build":"idle"}),
            None,
            true,
        )
        .unwrap();
        assert_eq!(images, 0);
        assert!(zip.is_file());
        assert_eq!(
            download(&local, zip.to_str()).unwrap(),
            fs::read(&zip).unwrap()
        );
        assert!(download(&local, None).is_err());
        assert!(download(&local, local.join("game.log").to_str()).is_err());
        assert!(download(&local, folder(&local).join("../game.log").to_str()).is_err());
        let listing = crate::archive_command()
            .unwrap()
            .arg("-tf")
            .arg(&zip)
            .output()
            .unwrap();
        let names = String::from_utf8_lossy(&listing.stdout);
        assert!(names.contains("report.json") && names.contains("game.log"));
        assert!(names.contains("vulkan-check.log"));
        assert!(names.contains("launch.log"));
        assert!(names.contains("ctgp.log"));
        let launch = fs::read_to_string(local.join("launch.log")).unwrap();
        assert!(launch.contains("mk8drecomp") && launch.contains("layout helper"));
        assert!(!launch.to_lowercase().contains(&profile.to_lowercase()));
        assert!(names.contains("mk8drecomp.log"));
        assert!(names.contains("mk8drecomp.previous.log"));
        assert!(!names.contains("private-save.bin"));
        assert!(!names.contains("save_0"));
        assert!(!names.contains("prod.keys"));
        let dlc = crate::archive_command()
            .unwrap()
            .arg("-xOf")
            .arg(&zip)
            .arg("dlc.log")
            .output()
            .unwrap();
        assert!(dlc.status.success());
        assert_eq!(
            String::from_utf8_lossy(&dlc.stdout),
            format!("ValueError: invalid DLC in {}\\Downloads\n", HOME.1)
        );
        let content = crate::archive_command()
            .unwrap()
            .args(["-xOf"])
            .arg(&zip)
            .arg("mk8drecomp.log")
            .output()
            .unwrap();
        assert!(content.status.success());
        assert_eq!(
            String::from_utf8_lossy(&content.stdout),
            "FATAL: runtime crash\n"
        );
        assert!(!folder(&local)
            .join(format!(
                "{}.partial",
                zip.file_stem().unwrap().to_string_lossy()
            ))
            .exists());
        fs::remove_dir_all(local).unwrap();
    }

    #[test]
    fn report_download_rejects_oversized_files() {
        let local = std::env::temp_dir().join(format!("mk8-report-limit-{}", std::process::id()));
        fs::create_dir_all(folder(&local)).unwrap();
        let path = folder(&local).join("mk8-report-1.zip");
        let file = fs::File::create(&path).unwrap();
        file.set_len((64 << 20) + 1).unwrap();
        drop(file);
        assert!(download(&local, path.to_str())
            .unwrap_err()
            .contains("64 MiB"));
        fs::remove_file(path).unwrap();
        fs::remove_dir(folder(&local)).unwrap();
        fs::remove_dir(local).unwrap();
    }
}
