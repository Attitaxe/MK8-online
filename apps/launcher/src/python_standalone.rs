//! Private CPython 3.12 for Linux systems that ship another Python only (#298: Debian 13 has 3.13).
//! Only the pinned python-build-standalone archive is extracted, after its size and SHA-256 match.
use crate::managed::{checked_tree, no_link};
use mk8_manifest::{hash_file, Result};
use std::{
    fs,
    path::{Path, PathBuf},
    process::{Command, Stdio},
};

const VERSION: &str = "3.12.16";
/// The pinned archive for the launcher's own architecture (sizes and hashes from the release's SHA256SUMS,
/// checked against the downloaded files). AArch64 Linux: #309.
#[cfg(not(target_arch = "aarch64"))]
const SHA256: &str = "9c494efad4224aa6f6ed2e0083ff26abd2a743c6698451fd99758974b453a617";
#[cfg(not(target_arch = "aarch64"))]
const BYTES: u64 = 34_760_539;
#[cfg(not(target_arch = "aarch64"))]
const URL: &str = "https://github.com/astral-sh/python-build-standalone/releases/download/20261201/cpython-3.12.16%2B20261201-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz";
#[cfg(target_arch = "aarch64")]
const SHA256: &str = "75e8448caee1ad84d8ed3b923e7f48046da746b5f944acc9ff0834b5d27d4f67";
#[cfg(target_arch = "aarch64")]
const BYTES: u64 = 29_468_926;
#[cfg(target_arch = "aarch64")]
const URL: &str = "https://github.com/astral-sh/python-build-standalone/releases/download/20261201/cpython-3.12.16%2B20261201-aarch64-unknown-linux-gnu-install_only_stripped.tar.gz";

// The pins are checked when the launcher is compiled (clippy refuses constant assertions in tests).
const _: () = assert!(SHA256.len() == 64 && BYTES > 20_000_000);

/// Where the private interpreter lives once installed.
pub fn interpreter(root: &Path) -> PathBuf {
    root.join(format!(
        "local/cpython-{VERSION}-standalone/python/bin/python3.12"
    ))
}

fn id() -> String {
    mk8_transport::random::<8>()
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect()
}

pub fn ready(python: &Path) -> bool {
    let mut cmd = Command::new(python);
    for (key, _) in std::env::vars_os() {
        if key
            .to_string_lossy()
            .to_ascii_uppercase()
            .starts_with("PYTHON")
        {
            cmd.env_remove(key);
        }
    }
    cmd.stdin(Stdio::null())
        .args([
            "-I",
            "-c",
            "import sys,struct,venv,ensurepip; sys.exit(0 if sys.version_info[:2]==(3,12) and struct.calcsize('P')==8 else 1)",
        ])
        .output()
        .is_ok_and(|out| out.status.success())
}

fn verify(archive: &Path) -> Result<()> {
    let actual = hash_file(archive)?;
    if actual.bytes != BYTES || actual.sha256 != SHA256 {
        return Err("Python: tamanho ou SHA-256 divergente; arquivo recusado.".into());
    }
    Ok(())
}

fn run(cmd: &mut Command) -> Result<()> {
    let exit = cmd.status().map_err(|e| e.to_string())?;
    if exit.success() {
        Ok(())
    } else {
        Err(format!(
            "Preparação do Python falhou ({exit}). Consulte o log."
        ))
    }
}

pub fn install(root: &Path) -> Result<PathBuf> {
    if !root.is_absolute() {
        return Err("A raiz das ferramentas deve ser absoluta.".into());
    }
    let python = interpreter(root);
    if ready(&python) {
        return Ok(python);
    }
    let local = root.join("local");
    for parent in local.ancestors() {
        no_link(parent)?;
    }
    fs::create_dir_all(&local).map_err(|e| e.to_string())?;
    if crate::installer::free_gib(&local).is_none_or(|n| n < 4.25) {
        return Err("Python requer 250 MiB além da reserva de 4 GiB.".into());
    }
    let base = local.join(format!("cpython-{VERSION}-standalone"));
    checked_tree(&base, &local)?;
    let archive = local.join(format!("python-{VERSION}-standalone.tar.gz"));
    no_link(&archive)?;
    if verify(&archive).is_err() {
        println!(
            "{}",
            mk8_build_manager::messages::tool(&format!(
                "Baixando CPython {VERSION} x64 (python-build-standalone, 35 MB)…"
            ))
        );
        let partial = local.join(format!("python-download-{}.tar.gz", id()));
        let result = run(crate::update::curl()
            .args([
                "--fail",
                "--location",
                "--connect-timeout",
                "15",
                "--max-time",
                "300",
                "--max-filesize",
                &BYTES.to_string(),
                "--output",
            ])
            .arg(&partial)
            .args(["--url", URL]))
        .and_then(|()| verify(&partial))
        .and_then(|()| fs::rename(&partial, &archive).map_err(|e| e.to_string()));
        if result.is_err() {
            let _ = fs::remove_file(&partial);
        }
        result?;
    }
    verify(&archive)?;
    println!(
        "{}",
        mk8_build_manager::messages::tool("Extraindo CPython com SHA-256 verificado…")
    );
    let stage = local.join(format!("cpython-staging-{}", id()));
    fs::create_dir(&stage).map_err(|e| e.to_string())?;
    let extracted = run(Command::new("tar")
        .stdin(Stdio::null())
        .arg("--no-same-owner")
        .arg("-xzf")
        .arg(&archive)
        .arg("-C")
        .arg(&stage))
    .and_then(|()| checked_tree(&stage, &local))
    .and_then(|()| {
        if ready(&stage.join("python/bin/python3.12")) {
            Ok(())
        } else {
            Err("CPython extraído não passou na verificação de versão.".into())
        }
    });
    if let Err(error) = extracted {
        let _ = fs::remove_dir_all(&stage);
        return Err(error);
    }
    if base.exists() {
        fs::remove_dir_all(&base).map_err(|e| e.to_string())?;
    }
    crate::publish_payload(&stage, &base, std::time::Duration::from_secs(15))
        .map_err(|e| e.to_string())?;
    Ok(python)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pinned_archive_is_required() {
        let local = std::env::temp_dir().join(format!("mk8-python-standalone-{}", id()));
        fs::create_dir(&local).unwrap();
        let archive = local.join("python.tar.gz");
        fs::write(&archive, b"untrusted").unwrap();
        assert!(verify(&archive).unwrap_err().contains("SHA-256"));
        assert!(interpreter(Path::new("/opt/mk8"))
            .ends_with("local/cpython-3.12.16-standalone/python/bin/python3.12"));
        assert!(install(Path::new("relative")).is_err());
        fs::remove_dir_all(local).unwrap();
    }

    #[test]
    fn archive_matches_the_launcher_architecture() {
        let arch = if cfg!(target_arch = "aarch64") {
            "aarch64"
        } else {
            "x86_64"
        };
        assert!(URL.contains(&format!(
            "%2B20261201-{arch}-unknown-linux-gnu-install_only_stripped"
        )));
    }
}
