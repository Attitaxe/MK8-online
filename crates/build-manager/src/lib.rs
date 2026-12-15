use mk8_manifest::Result;
pub mod messages;
pub mod supervisor;
use serde::Serialize;
use std::{
    fs,
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    time::{Instant, SystemTime, UNIX_EPOCH},
};

#[derive(Clone, Serialize)]
pub struct Status {
    pub state: String,
    pub detail: String,
    pub pid: Option<u32>,
    /// 0-100, estimated from the build log's stage lines (`progress`).
    pub percent: f64,
    /// The stage in plain words, for the progress screen.
    pub phase: String,
    /// When the running or last build started (Unix milliseconds): the page counts the elapsed time from it.
    pub started_ms: Option<u64>,
    /// Seconds the last build took, once it ended.
    pub duration_s: Option<f64>,
}
pub struct Manager {
    child: Option<Child>,
    status: Status,
    log: Option<PathBuf>,
    started: Option<Instant>,
    language: String,
}
impl Default for Manager {
    fn default() -> Self {
        Self {
            child: None,
            status: Status {
                state: "idle".into(),
                detail: "Nenhuma preparação em andamento.".into(),
                pid: None,
                percent: 0.0,
                phase: String::new(),
                started_ms: None,
                duration_s: None,
            },
            log: None,
            started: None,
            language: "en".into(),
        }
    }
}

/// Where a build is, from its log: (percent, phase). Shares measured on a first build from packages (1218 s:
/// import and translation 261 s, native compilation 660 s, linking and game data 297 s): import 0-8 %
/// (skipped when reused), runtime adaptation 8-9 %, translation of the game modules to C 9-21 %
/// (`<module>: progress done/total`), native compilation 21-75 % (`Compilação nativa: i/n unidades`),
/// linking 75-90 % (a line per module, then the runtime libraries), game data 90-100 %.
pub fn progress(log: &str) -> (f64, String) {
    const TRANSLATE: &str = "Traduzindo o código do jogo";
    const COMPILE: &str = "Compilando para o seu PC";
    const LINK: &str = "Ligando o jogo";
    let mut percent: f64 = 0.0;
    let mut phase = "Iniciando".to_string();
    let mut modules: Vec<(String, f64)> = Vec::new();
    let mut runtime_update = false;
    let fraction = |text: &str| -> Option<(f64, f64)> {
        let (a, b) = text.split_whitespace().next()?.split_once('/')?;
        Some((a.parse().ok()?, b.parse::<f64>().ok()?.max(1.0)))
    };
    for line in log.lines() {
        let canonical;
        let line = line.trim();
        let line = if [
            "Step:",
            "Paso:",
            "Full preparation:",
            "Full build:",
            "Preparación completa:",
            "Compilación completa:",
            "Import:",
            "Importación:",
            "4.0.1 import",
            "Importación de 4.0.1",
            "C generation",
            "Generación de C",
            "Native compilation",
            "Compilación nativa",
            "Linking module",
            "Enlazando módulo",
            "Dependency:",
            "Dependencia:",
            "Experimental build",
            "Compilación experimental",
            "Runtime and linking:",
            "Runtime y enlazado:",
            "Runtime updated",
            "Runtime actualizado",
        ]
        .iter()
        .any(|prefix| line.starts_with(prefix))
        {
            canonical = messages::source(line);
            canonical.as_str()
        } else {
            line
        };
        let mut set = |p: f64, name: &str| {
            percent = percent.max(p);
            phase = name.into();
        };
        if line.starts_with("Etapa: verificar compatibilidade da biblioteca do jogo") {
            set(8.0, "Verificando a biblioteca do jogo");
        } else if line.starts_with("Etapa: atualizar apenas o runtime") {
            runtime_update = true;
            set(10.0, "Atualizando apenas o runtime");
        } else if let Some(rest) = line
            .strip_prefix("Runtime x86_64-")
            .filter(|_| runtime_update)
        {
            if let Some((done, total)) =
                rest.split_once(": ").and_then(|(_, value)| fraction(value))
            {
                set(
                    10.0 + 75.0 * (done / total).min(1.0),
                    "Atualizando apenas o runtime",
                );
            }
        } else if line.starts_with("Preparação completa:") {
            runtime_update = false;
            phase = "Preparando a build completa".into();
        } else if line.starts_with("Importação: reconstruindo") {
            set(1.0, "Lendo os pacotes do jogo");
        } else if line.starts_with("Importação: aplicando") {
            set(3.0, "Extraindo e verificando os arquivos do jogo");
        } else if line.starts_with("Importação 4.0.1 verificada")
            || line.starts_with("Importação: reaproveitando")
        {
            set(8.0, "Arquivos do jogo verificados");
        } else if line.starts_with("Etapa: validar e adaptar runtime") {
            set(8.5, "Preparando o motor do jogo");
        } else if line.starts_with("Etapa: traduzir") {
            set(9.0, TRANSLATE);
        } else if let Some((module, rest)) = line.split_once(": progress ") {
            if let Some((done, total)) = fraction(rest) {
                let value = (done / total).min(1.0);
                match modules.iter_mut().find(|(m, _)| m == module) {
                    Some(entry) => entry.1 = entry.1.max(value),
                    None => modules.push((module.to_string(), value)),
                }
                let all = modules.iter().map(|(_, f)| f).sum::<f64>() / modules.len().max(3) as f64;
                set(9.0 + 12.0 * all, TRANSLATE);
            }
        } else if let Some((module, _)) = line.split_once(": wrote ") {
            match modules.iter_mut().find(|(m, _)| m == module) {
                Some(entry) => entry.1 = 1.0,
                None => modules.push((module.to_string(), 1.0)),
            }
        } else if line.starts_with("Geração C concluída") {
            set(21.0, COMPILE);
        } else if let Some(rest) = line.strip_prefix("Compilação nativa: ") {
            let share = fraction(rest).map_or(0.0, |(i, n)| (i / n).min(1.0));
            set(21.0 + 54.0 * share, COMPILE);
        } else if line.starts_with("Compilação nativa concluída") {
            set(75.0, LINK);
        } else if let Some(module) = line.strip_prefix("Ligando módulo ") {
            let step = match module.trim_end_matches('.') {
                "sdk" => 77.0,
                "subsdk0" => 80.0,
                _ => 83.0,
            };
            set(step, LINK);
        } else if line.starts_with("Dependência:") {
            set(88.0, "Copiando as bibliotecas do motor");
        } else if line.starts_with("Etapa: preparar os dados do jogo") {
            set(90.0, "Preparando os dados do jogo");
        } else if line.starts_with("Build experimental integrada")
            || line.starts_with("Runtime e ligação:")
            || line.starts_with("Runtime atualizado; biblioteca do jogo preservada.")
        {
            set(100.0, "Concluído");
        }
    }
    (percent.min(100.0), phase)
}

fn now_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis() as u64)
        .unwrap_or(0)
}

pub struct ResourceGuard(fs::File);

impl Drop for ResourceGuard {
    fn drop(&mut self) {
        let _ = self.0.unlock();
    }
}

pub fn acquire_operation(root: &Path, local: &Path) -> Result<Vec<ResourceGuard>> {
    acquire_resources(root, local, false)
}

pub fn acquire_game(root: &Path, local: &Path) -> Result<Vec<ResourceGuard>> {
    let mut guards = acquire_resources(root, local, true)?;
    // Same file as the Python CLI's byte lock: refuse direct rebuilds while saves/game data are in use.
    let file = fs::OpenOptions::new()
        .create(true)
        .truncate(false)
        .read(true)
        .write(true)
        .open(local.join(".build.lock"))
        .map_err(|e| e.to_string())?;
    file.try_lock()
        .map_err(|e| lock_message(e, "Preparação em andamento nesta pasta"))?;
    guards.push(ResourceGuard(file));
    Ok(guards)
}

fn acquire_resources(root: &Path, local: &Path, game: bool) -> Result<Vec<ResourceGuard>> {
    let mut guards = Vec::new();
    let mut paths = vec![root.join("local"), local.to_path_buf()];
    if let Some(shared) = std::env::var_os("MK8_NATIVE_TOOLS") {
        paths.push(PathBuf::from(shared));
    }
    for path in &mut paths {
        fs::create_dir_all(&*path).map_err(|e| e.to_string())?;
        *path = fs::canonicalize(&*path).map_err(|e| e.to_string())?;
    }
    paths.sort();
    paths.dedup();
    let data = fs::canonicalize(local).map_err(|e| e.to_string())?;
    for path in paths {
        let file = fs::OpenOptions::new()
            .create(true)
            .truncate(false)
            .read(true)
            .write(true)
            .open(path.join(".launcher-operation.lock"))
            .map_err(|e| e.to_string())?;
        let result = if game && path != data {
            file.try_lock_shared()
        } else {
            file.try_lock()
        };
        result.map_err(busy_message)?;
        guards.push(ResourceGuard(file));
    }
    Ok(guards)
}

/// (#321) A held lock is the common case: the game is still open, often started by another launcher window or
/// left running after this one closed. The system's "would block" text only confused that; other errors keep it.
pub const BUSY: &str = "Os dados do jogo estão em uso. Feche o jogo, inclusive se ele foi aberto por outra janela do launcher, ou aguarde a operação em andamento e tente de novo.";

fn busy_message(error: fs::TryLockError) -> String {
    lock_message(
        error,
        "Outra instância está usando dados ou ferramentas. Feche o jogo ou aguarde a operação",
    )
}

/// A file lock that could not be taken, for the player: a held lock is BUSY (no "would block" text, #321);
/// another error keeps its cause after `context`.
pub fn lock_message(error: fs::TryLockError, context: &str) -> String {
    match error {
        fs::TryLockError::WouldBlock => BUSY.into(),
        fs::TryLockError::Error(e) => format!("{context}: {e}"),
    }
}

/// Start Linux operations in their own process group so cancellation includes tool children.
#[cfg(target_os = "linux")]
pub fn isolate_process_group(command: &mut Command) {
    use std::os::unix::process::CommandExt;
    command.process_group(0);
}

/// Keep ownership with the caller until termination has been confirmed.
pub fn terminate_tree(child: &mut Child) -> Result<()> {
    #[cfg(windows)]
    {
        terminate_tree_with(child, "taskkill")
    }
    #[cfg(target_os = "linux")]
    {
        if child.try_wait().map_err(|e| e.to_string())?.is_none()
            && unsafe { libc::killpg(child.id() as libc::pid_t, libc::SIGKILL) } != 0
        {
            let error = std::io::Error::last_os_error();
            if error.raw_os_error() != Some(libc::ESRCH) {
                return Err(error.to_string());
            }
        }
        child.wait().map_err(|e| e.to_string())?;
        Ok(())
    }
    #[cfg(not(any(windows, target_os = "linux")))]
    {
        child.kill().map_err(|e| e.to_string())?;
        child.wait().map_err(|e| e.to_string())?;
        Ok(())
    }
}

#[cfg(windows)]
fn terminate_tree_with(child: &mut Child, program: &str) -> Result<()> {
    use std::os::windows::process::CommandExt;
    let output = Command::new(program)
        .args(["/PID", &child.id().to_string(), "/T", "/F"])
        .creation_flags(0x08000000)
        .output()
        .map_err(|e| format!("Falha ao iniciar cancelamento: {e}"))?;
    if !output.status.success() && child.try_wait().map_err(|e| e.to_string())?.is_none() {
        return Err("Não foi possível cancelar a árvore de processos.".into());
    }
    child.wait().map_err(|e| e.to_string())?;
    Ok(())
}

const INTERRUPTED: &str =
    "Preparação interrompida. Consulte o log; ao tentar de novo, as etapas concluídas são reaproveitadas.";

/// What the player sees when the preparation fails. A package integrity failure is shown as is. Otherwise the
/// reason toolchain/build.py prints last (its error) goes in the message, so a report or a screenshot of Easy Setup
/// says why (#312), not only that it stopped. A failed tool step ("... returned non-zero exit status 1") is
/// explained by the last exception that tool printed before it.
fn failure_detail(log: &str) -> String {
    let log = messages::source(log);
    if let Some(line) = log
        .lines()
        .rev()
        .find(|line| line.starts_with("Falha de integridade no pacote "))
    {
        return line.into();
    }
    let lines: Vec<&str> = log
        .lines()
        .map(str::trim)
        .filter(|line| {
            !line.is_empty() && !line.starts_with("Etapa:") && !line.starts_with("progress ")
        })
        .collect();
    let Some(last) = lines.last() else {
        return INTERRUPTED.into();
    };
    let mut reason = last.to_string();
    if last.contains("returned non-zero exit status") {
        if let Some(cause) = lines
            .iter()
            .rev()
            .skip(1)
            .take(40)
            .find(|line| is_exception(line))
        {
            reason = cause.to_string();
        }
    }
    let reason: String = reason.chars().take(300).collect();
    let reason = reason.trim_end_matches('.');
    format!("Preparação interrompida: {reason}. Consulte o log; ao tentar de novo, as etapas concluídas são reaproveitadas.")
}

/// A Python exception line: "ValueError: ...", "MemoryError", "subprocess.CalledProcessError: ...".
fn is_exception(line: &str) -> bool {
    let name = line.split(':').next().unwrap_or("");
    let name = name.rsplit('.').next().unwrap_or("");
    !name.is_empty()
        && !name.contains(' ')
        && (name.ends_with("Error") || name.ends_with("Exception") || name == "KeyboardInterrupt")
}

impl Manager {
    pub fn poll(&mut self) -> Status {
        if self.child.is_some() {
            if let Some(log) = self.log.as_ref().and_then(|p| fs::read(p).ok()) {
                let (percent, phase) = progress(&String::from_utf8_lossy(&log));
                self.status.percent = percent.min(99.0);
                self.status.phase = phase;
            }
        }
        if let Some(child) = self.child.as_mut() {
            match child.try_wait() {
                Ok(Some(exit)) => {
                    let ok = exit.success();
                    self.status.state = if ok { "candidate" } else { "failed" }.into();
                    self.status.detail = if ok {
                        "Build do jogo pronta. Teste solo disponível.".into()
                    } else {
                        // O processo já saiu e terminou de escrever o diagnóstico.
                        let log = self
                            .log
                            .as_ref()
                            .and_then(|path| fs::read(path).ok())
                            .unwrap_or_default();
                        failure_detail(&String::from_utf8_lossy(&log))
                    };
                    self.status.pid = None;
                    if ok {
                        self.status.percent = 100.0;
                        self.status.phase = "Concluído".into();
                    }
                    self.status.duration_s = self.started.map(|t| t.elapsed().as_secs_f64());
                    self.child = None;
                }
                Err(e) => {
                    self.status.detail = e.to_string();
                }
                _ => {}
            }
        }
        let mut status = self.status.clone();
        status.detail = messages::translate(&self.language, &status.detail);
        status.phase = messages::translate(&self.language, &status.phase);
        status
    }
    pub fn start(
        &mut self,
        root: &Path,
        config: &Path,
        local: &Path,
        prefer_runtime_update: bool,
        language: &str,
    ) -> Result<()> {
        self.poll();
        if self.child.is_some() {
            return Err("Já existe uma preparação em andamento.".into());
        }
        self.language = messages::language(language).into();
        fs::create_dir_all(local).map_err(|e| e.to_string())?;
        let guards = acquire_operation(root, local)?;
        let log_path = local.join("build.log");
        let log = fs::File::create(&log_path).map_err(|e| e.to_string())?;
        let python = root.join(if cfg!(windows) {
            "local/python/Scripts/python.exe"
        } else {
            "local/python/bin/python"
        });
        let mut cmd = if python.is_file() {
            Command::new(python)
        } else {
            Command::new("python")
        };
        cmd.env("PYTHONUTF8", "1")
            .env("PYTHONIOENCODING", "utf-8")
            .env("MK8_TOOL_LANGUAGE", &self.language);
        cmd.arg("-u")
            .arg(root.join("toolchain/build.py"))
            .arg("--config")
            .arg(config)
            .arg("--local")
            .arg(local)
            .current_dir(root)
            .stdin(Stdio::null())
            .stdout(Stdio::from(log.try_clone().map_err(|e| e.to_string())?))
            .stderr(Stdio::from(log));
        if prefer_runtime_update {
            cmd.arg("--prefer-runtime-update");
        }
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x08000000);
        }
        drop(guards);
        let child = supervisor::spawn(&cmd, root, local, &log_path)?;
        self.status = Status {
            state: "running".into(),
            detail: "Preparando o jogo.".into(),
            pid: Some(child.id()),
            percent: 0.0,
            phase: "Iniciando".into(),
            started_ms: Some(now_ms()),
            duration_s: None,
        };
        self.child = Some(child);
        self.log = Some(log_path);
        self.started = Some(Instant::now());
        Ok(())
    }
    pub fn record_start(&mut self, result: Result<()>) {
        if let Err(detail) = result {
            if self.child.is_some() {
                self.status.detail = detail;
                return;
            }
            self.status = Status {
                state: "failed".into(),
                detail,
                ..Status {
                    pid: None,
                    ..self.status.clone()
                }
            };
        }
    }

    pub fn cancel(&mut self) -> Result<()> {
        if let Some(child) = self.child.as_mut() {
            terminate_tree(child)?;
            self.child = None;
            self.status.state = "cancelled".into();
            self.status.detail = "Cancelado. Etapas concluídas serão reutilizadas.".into();
            self.status.pid = None;
            self.status.duration_s = self.started.map(|t| t.elapsed().as_secs_f64());
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::progress;

    #[test]
    fn failed_import_surfaces_the_package_message_from_the_log() {
        for message in [
            "Falha de integridade no pacote do jogo base. Extraia uma nova cópia do seu console e selecione o pacote em Arquivos do jogo.",
            "Falha de integridade no pacote da atualização 4.0.1. Extraia uma nova cópia do seu console e selecione o pacote em Arquivos do jogo.",
        ] {
            let log = format!("Importação: reconstruindo os arquivos NCA dos pacotes.\r\n{message}\r\nHash do conteúdo diverge do perfil 4.0.1.\r\n");
            assert_eq!(super::failure_detail(&log), message);
        }
        // build.py's last line (its error) is the reason
        assert_eq!(
            super::failure_detail("Etapa: compilar.\r\nFalha no compilador\r\n"),
            "Preparação interrompida: Falha no compilador. Consulte o log; ao tentar de novo, as etapas concluídas são reaproveitadas."
        );
        // a failed tool step is explained by the exception that tool printed (#312: "Translating game code")
        let log = "Etapa: traduzir AArch64 para C e preparar runtime em paralelo.\n\
                   Traceback (most recent call last):\n  File \"gen.py\", line 9, in <module>\n\
                   MemoryError\n\
                   Command '['python', 'generate.py']' returned non-zero exit status 1.\n";
        assert!(super::failure_detail(log).starts_with("Preparação interrompida: MemoryError. "));
        // nothing but progress: the generic message
        for log in [
            "",
            "Etapa: preparar os dados do jogo.\n",
            "progress 0.31 Translating game code\n",
        ] {
            assert_eq!(super::failure_detail(log), super::INTERRUPTED);
        }
        let long = "x".repeat(1000);
        assert!(super::failure_detail(&long).chars().count() < 450);
    }

    #[test]
    fn localized_logs_keep_progress_and_integrity_failures() {
        let stages = [
            "Importação: reconstruindo os arquivos NCA dos pacotes.",
            "Importação: aplicando atualização e extraindo arquivos com verificação de integridade.",
            "Importação 4.0.1 verificada.",
            "Etapa: validar e adaptar runtime",
            "Etapa: traduzir AArch64 para C e preparar runtime em paralelo.",
            "Geração C concluída em 2 s. Compilando código nativo.",
            "Compilação nativa: 20/40 unidades",
            "Compilação nativa concluída em 2 s.",
            "Ligando módulo sdk...",
            "Dependência: libgcc",
            "Etapa: preparar os dados do jogo.",
            "Runtime e ligação: 2 s. Preparação total: 6 s.",
            "Etapa: atualizar apenas o runtime.",
            "Runtime x86_64-windows-gnu: 2/4 unidades",
            "Preparação completa: Recibo da biblioteca ausente ou incompatível.",
        ];
        for code in ["en", "es", "pt-BR", "unsupported"] {
            for line in stages {
                let translated = super::messages::translate(code, line);
                assert_eq!(
                    progress(&translated),
                    progress(line),
                    "{code}: {translated}"
                );
            }
            let raw = "Falha de integridade no pacote do jogo base. O conteúdo reconvertido não corresponde ao MK8 4.0.1 (Instalar.nca difere do 4.0.1). Extraia uma nova cópia do seu console e selecione o pacote em Arquivos do jogo.";
            assert_eq!(
                super::failure_detail(&super::messages::translate(code, raw)),
                raw
            );
            assert_eq!(
                super::failure_detail(&super::messages::translate(
                    code,
                    "Etapa: preparar os dados do jogo."
                )),
                super::INTERRUPTED
            );
        }
    }

    #[test]
    fn operation_locks_conflict_and_release_without_touching_data() {
        let base = std::env::temp_dir().join(format!("mk8-operation-{}", std::process::id()));
        let root = base.join("app");
        let local = base.join("data");
        std::fs::create_dir_all(&local).unwrap();
        std::fs::write(local.join("config.json"), b"preserve").unwrap();
        let guard = super::acquire_operation(&root, &local).unwrap();
        assert!(super::acquire_operation(&root, &base.join("other-data")).is_err());
        // (#321) a held lock says what to close, not the system's "would block" text
        let busy = super::acquire_operation(&base.join("other-app"), &local)
            .err()
            .unwrap();
        assert_eq!(busy, super::BUSY);
        assert_eq!(
            std::fs::read(local.join("config.json")).unwrap(),
            b"preserve"
        );
        let duplicate = guard[0].0.try_clone().unwrap();
        drop(guard);
        assert!(super::acquire_operation(&root, &local).is_ok());
        drop(duplicate);
    }

    #[test]
    fn games_share_tools_but_never_the_same_save_directory() {
        let base = std::env::temp_dir().join(format!("mk8-game-lock-{}", std::process::id()));
        let root = base.join("app");
        let first = super::acquire_game(&root, &base.join("one")).unwrap();
        let second = super::acquire_game(&root, &base.join("two")).unwrap();
        assert!(super::acquire_game(&root, &base.join("one")).is_err());
        assert!(super::acquire_operation(&root, &base.join("three")).is_err());
        drop(first);
        assert!(super::acquire_game(&root, &base.join("one")).is_ok());
        drop(second);
        assert!(super::acquire_operation(&root, &base.join("three")).is_ok());
    }

    #[cfg(windows)]
    #[test]
    fn cancellation_failure_keeps_child_available_for_retry() {
        use std::os::windows::process::CommandExt;
        let mut child = std::process::Command::new("powershell.exe")
            .args([
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "Start-Sleep -Seconds 60",
            ])
            .creation_flags(0x08000000)
            .spawn()
            .unwrap();
        let failed = super::terminate_tree_with(&mut child, "mk8-missing-cancel-command.exe");
        let alive = child.try_wait().unwrap().is_none();
        super::terminate_tree(&mut child).unwrap();
        assert!(failed.is_err());
        assert!(alive);
        assert!(child.try_wait().unwrap().is_some());
    }

    #[test]
    fn progress_follows_the_build_stages() {
        assert_eq!(progress("").0, 0.0);
        let import = "Importação: reconstruindo os arquivos NCA dos pacotes.\nImportação: aplicando atualização\n";
        let (p, phase) = progress(import);
        assert_eq!(p, 3.0);
        assert!(phase.starts_with("Extraindo"));
        let mut log = String::from(import);
        log += "Importação 4.0.1 verificada.\nMK8: verificando entradas e runtime.\nEtapa: validar e adaptar runtime\n";
        log += "Etapa: traduzir AArch64 para C e preparar runtime Windows em paralelo.\nRuntime Windows: 13/210 unidades\n";
        assert_eq!(progress(&log).0, 9.0);
        // One of three modules half done: a sixth of the translation share.
        log += "subsdk0: progress 500/1000 files 3\n";
        let (p, phase) = progress(&log);
        assert!((p - 11.0).abs() < 1e-9, "{p}");
        assert_eq!(phase, "Traduzindo o código do jogo");
        log += "subsdk0: wrote 115 chunks, 11s total\nsdk: progress 10/20 files 1\nGeração C concluída em 261.3 s.\n";
        assert_eq!(progress(&log).0, 21.0);
        log += "Compilação nativa: 8 compiladores, 484 unidades.\nCompilação nativa: 242/484 unidades\n";
        let (p, phase) = progress(&log);
        assert!((p - 48.0).abs() < 1e-9, "{p}");
        assert_eq!(phase, "Compilando para o seu PC");
        log += "Compilação nativa concluída em 660.1 s.\n";
        assert_eq!(progress(&log).0, 75.0);
        log += "Ligando módulo sdk...\nLigando módulo main...\nDependência: libgcc\n";
        assert_eq!(progress(&log).0, 88.0);
        log += "Etapa: preparar os dados do jogo.\n";
        assert_eq!(progress(&log), (90.0, "Preparando os dados do jogo".into()));
        log += "Build experimental integrada. Use Testar solo experimental.\n";
        assert_eq!(progress(&log), (100.0, "Concluído".into()));
    }

    #[test]
    fn progress_reports_runtime_update_and_full_fallback() {
        let update = "Etapa: verificar compatibilidade da biblioteca do jogo.\n\
                      Etapa: atualizar apenas o runtime.\n\
                      Runtime x86_64-windows-gnu: 2/4 unidades\n";
        assert_eq!(
            progress(update),
            (47.5, "Atualizando apenas o runtime".into())
        );
        assert_eq!(
            progress(&format!("{update}Preparação completa: incompatível.\n")).1,
            "Preparando a build completa"
        );
        assert_eq!(
            progress(&format!(
                "{update}Runtime atualizado; biblioteca do jogo preservada."
            ))
            .0,
            100.0
        );
    }

    #[test]
    fn a_reused_import_and_out_of_order_lines_never_go_back() {
        let log = "Importação: reaproveitando arquivos extraídos.\nCompilação nativa: 400/484 unidades\nsubsdk0: progress 1/10 files 1\n";
        assert!(progress(log).0 > 65.0);
        assert_eq!(
            progress("Importação: reaproveitando arquivos extraídos.\n").0,
            8.0
        );
    }

    #[test]
    fn the_real_log_of_a_first_build_reaches_every_stage_in_order() {
        // Stage lines of the 1218 s build this calibration comes from (progress lines thinned).
        let log = include_str!("../tests/first-build.log");
        let mut previous = 0.0;
        let mut text = String::new();
        for line in log.lines() {
            text += line;
            text += "\n";
            let (p, _) = progress(&text);
            assert!(p >= previous, "{line}: {p} < {previous}");
            previous = p;
        }
        assert_eq!(previous, 100.0);
    }
}
