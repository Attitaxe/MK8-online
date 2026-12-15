#[cfg(any(mk8_portable, test))]
use std::fs;
use std::path::Path;
#[cfg(mk8_portable)]
use std::path::PathBuf;

pub fn free_gib(path: &Path) -> Option<f64> {
    use std::{ffi::CString, os::unix::ffi::OsStrExt};
    let existing = path.ancestors().find(|p| p.is_dir())?;
    let path = CString::new(existing.as_os_str().as_bytes()).ok()?;
    let mut info = std::mem::MaybeUninit::<libc::statvfs>::uninit();
    if unsafe { libc::statvfs(path.as_ptr(), info.as_mut_ptr()) } != 0 {
        return None;
    }
    let info = unsafe { info.assume_init() };
    Some(info.f_bavail as f64 * info.f_frsize as f64 / (1u64 << 30) as f64)
}

#[cfg(mk8_portable)]
fn default_data_root() -> Result<PathBuf, crate::Error> {
    let base = std::env::var_os("XDG_DATA_HOME")
        .map(PathBuf::from)
        .filter(|p| p.is_absolute())
        .or_else(|| std::env::var_os("HOME").map(|p| PathBuf::from(p).join(".local/share")))
        .ok_or("XDG_DATA_HOME e HOME indisponíveis")?;
    Ok(base.join("MK8-online"))
}

#[cfg(mk8_portable)]
fn metadata_file() -> Result<PathBuf, crate::Error> {
    Ok(default_data_root()?.join("installation.json"))
}

#[cfg(mk8_portable)]
fn installed() -> Option<serde_json::Value> {
    serde_json::from_slice(&fs::read(metadata_file().ok()?).ok()?).ok()
}

#[cfg(mk8_portable)]
pub fn data_root() -> Result<PathBuf, crate::Error> {
    if let Some(data) = installed()
        .and_then(|state| state["data"].as_str().map(PathBuf::from))
        .filter(|path| path.is_absolute())
    {
        return Ok(data);
    }
    default_data_root()
}

#[cfg(any(mk8_portable, test))]
fn create_folder(path: &Path) -> Result<(), crate::Error> {
    fs::create_dir_all(path).map_err(|error| {
        format!(
            "Não foi possível preparar a pasta {}: {error}",
            path.display()
        )
        .into()
    })
}

#[cfg(mk8_portable)]
pub fn project_root() -> Result<std::path::PathBuf, crate::Error> {
    let base = default_data_root()?;
    let root = base
        .join("versions")
        .join(&env!("MK8_LAUNCHER_PAYLOAD_ID")[..16]);
    prepare_payload(&root, include_bytes!(env!("MK8_LAUNCHER_PAYLOAD")))?;
    Ok(root)
}

#[cfg(any(mk8_portable, test))]
fn prepare_payload(root: &Path, payload: &[u8]) -> Result<(), crate::Error> {
    if root.is_dir() {
        return Ok(());
    }
    create_folder(root.parent().ok_or("Pasta das versões indisponível")?)?;
    // An interrupted install can leave a directory behind, and Linux reuses PIDs.
    let nonce = u64::from_le_bytes(mk8_transport::random());
    let stage = root.with_extension(format!("{}-{nonce:016x}", std::process::id()));
    fs::create_dir(&stage)?;
    let archive = flate2::read::GzDecoder::new(payload);
    if let Err(error) = tar::Archive::new(archive).unpack(&stage) {
        let _ = fs::remove_dir_all(&stage);
        return Err(format!("Falha ao preparar o launcher: {error}").into());
    }
    crate::publish_payload(&stage, root, std::time::Duration::from_secs(15))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn invalid_payload_leaves_no_prepared_or_staging_directory() {
        let nonce = u64::from_le_bytes(mk8_transport::random());
        let folder = std::env::temp_dir().join(format!("mk8-payload-{nonce:016x}"));
        let target = folder.join("version");
        let error = prepare_payload(&target, b"invalid gzip").unwrap_err();
        let empty = fs::read_dir(&folder).unwrap().next().is_none();
        fs::remove_dir(&folder).unwrap();
        assert!(empty);
        assert!(error
            .to_string()
            .starts_with("Falha ao preparar o launcher:"));
    }
}

#[cfg(mk8_portable)]
mod package {
    use super::{
        create_folder, data_root, default_data_root, installed, metadata_file, project_root,
    };
    use crate::Error;
    use serde_json::json;
    use std::{
        fs,
        path::{Path, PathBuf},
        sync::{Mutex, OnceLock},
    };

    static ACTIVE_COPY: OnceLock<(PathBuf, bool)> = OnceLock::new();

    pub fn installed_target_for_process() -> Option<(&'static Path, bool)> {
        ACTIVE_COPY
            .get()
            .map(|(path, image)| (path.as_path(), *image))
    }

    pub fn initialize() -> Result<(), Error> {
        let tools = default_data_root()?.join("native-tools");
        create_folder(&tools)?;
        std::env::set_var("MK8_NATIVE_TOOLS", tools);
        Ok(())
    }

    pub const NEEDED_GIB: f64 = 30.0;

    pub struct Options {
        pub app: PathBuf,
        pub data: PathBuf,
        pub desktop: bool,
    }

    pub struct Previous {
        pub app: PathBuf,
        pub data: PathBuf,
        pub desktop: bool,
        pub found: bool,
    }

    #[derive(Clone, Default)]
    pub struct Progress {
        pub percent: f64,
        pub step: String,
        pub state: String,
        pub error: Option<String>,
    }

    pub fn launcher_data(base: &Path) -> PathBuf {
        base.to_path_buf()
    }

    fn application() -> Option<(PathBuf, bool)> {
        if let Some(path) = std::env::var_os("APPIMAGE")
            .map(PathBuf::from)
            .filter(|p| p.is_file())
        {
            return Some((path, true));
        }
        let root = std::env::var_os("MK8_PACKAGE_ROOT").map(PathBuf::from)?;
        let entry = root.join("AppRun");
        (entry.is_file() && root.join(".mk8-package.json").is_file()).then_some((entry, false))
    }

    pub fn should_setup(args: &[String]) -> bool {
        application().is_some()
            && (args.iter().any(|arg| arg == "--install")
                || (installed().is_none() && crate::argument(args, "--data-dir").is_none()))
    }

    impl Previous {
        pub fn find() -> Self {
            let previous = installed();
            let package = application();
            let app = package
                .and_then(|(entry, _)| entry.parent().map(Path::to_path_buf))
                .unwrap_or_default();
            Self {
                app,
                data: data_root().unwrap_or_default(),
                desktop: previous
                    .as_ref()
                    .and_then(|v| v["desktop"].as_bool())
                    .unwrap_or(true),
                found: previous.is_some(),
            }
        }
    }

    pub fn hard_disk(_: &Path) -> Option<bool> {
        None
    }

    /// The menu entries: the launcher, and "MK8-online — Play" (`--play`) to add to Steam as a non-Steam game
    /// (Game Mode on the Steam Deck). On immutable systems AppRun takes both into the Distrobox by itself.
    fn desktop_entries(entry: &Path) -> Result<[String; 2], Error> {
        let exec = desktop_exec(entry)?;
        let common = "Icon=io.github.mk8online.launcher\nCategories=Game;\nTerminal=false\n";
        Ok([
            format!("[Desktop Entry]\nType=Application\nName=MK8-online\nExec={exec}\n{common}"),
            format!(
                "[Desktop Entry]\nType=Application\nName=MK8-online — Play\nName[pt_BR]=MK8-online — Jogar\n\
                 Name[es]=MK8-online — Jugar\nExec={exec} --play\n{common}"
            ),
        ])
    }

    fn desktop_exec(entry: &Path) -> Result<String, Error> {
        let path = entry
            .to_str()
            .ok_or("O caminho do programa deve ser UTF-8.")?;
        if path.chars().any(char::is_control) {
            return Err("Caminho do programa inválido.".into());
        }
        let mut quoted = String::new();
        for c in path.chars() {
            match c {
                '%' => quoted.push_str("%%"),
                '\\' => quoted.push_str(r"\\\\"),
                '"' | '`' | '$' => {
                    quoted.push_str(r"\\");
                    quoted.push(c);
                }
                _ => quoted.push(c),
            }
        }
        Ok(format!("\"{quoted}\""))
    }

    #[test]
    fn appimage_conflict_preserves_previous_copy_and_allows_retry() {
        let dir = std::env::temp_dir().join(format!("mk8-image-{}", std::process::id()));
        fs::create_dir(&dir).unwrap();
        let entry = dir.join("source");
        let target = dir.join("Launcher.AppImage");
        fs::write(&entry, "new").unwrap();
        fs::write(&target, "old").unwrap();
        let install = || copy_package(&dir, &entry, &dir, &target, true);
        let error = install().unwrap_err().to_string();
        assert_eq!(fs::read(&target).unwrap(), b"old");
        fs::remove_file(&target).unwrap();
        install().unwrap();
        install().unwrap();
        assert_eq!(fs::read(&target).unwrap(), b"new");
        fs::remove_file(&target).unwrap();
        fs::remove_file(&entry).unwrap();
        fs::remove_dir(&dir).unwrap();
        assert!(error.contains(&target.display().to_string()));
        assert!(error.contains("Escolha outra pasta"));
    }

    fn copy_package(
        source: &Path,
        entry: &Path,
        app: &Path,
        target: &Path,
        image: bool,
    ) -> Result<(), Error> {
        let parent = if image {
            app
        } else {
            app.parent().ok_or("Pasta do programa indisponível.")?
        };
        if super::free_gib(parent).is_none_or(|free| free < 4.25) {
            return Err("A cópia do programa precisa preservar a reserva de 4 GiB.".into());
        }
        let stamp = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)?
            .as_nanos();
        let stage = parent.join(format!(".mk8-install-{}-{stamp}", std::process::id()));
        if image {
            let conflict = || -> Error {
                format!(
                    "Já existe outro arquivo em {}. Escolha outra pasta do programa.",
                    target.display()
                )
                .into()
            };
            if target.try_exists()? {
                if mk8_manifest::hash_file(target)?.sha256 == mk8_manifest::hash_file(entry)?.sha256
                {
                    return Ok(());
                }
                return Err(conflict());
            }
            let mut file = fs::OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(&stage)?;
            let published = (|| -> Result<(), Error> {
                std::io::copy(&mut fs::File::open(entry)?, &mut file)?;
                file.set_permissions(fs::metadata(entry)?.permissions())?;
                file.sync_all()?;
                if let Err(error) = fs::hard_link(&stage, target) {
                    if error.kind() == std::io::ErrorKind::AlreadyExists {
                        return Err(conflict());
                    }
                    return Err(error.into());
                }
                Ok(())
            })();
            let _ = fs::remove_file(stage);
            return published;
        }
        if app.starts_with(source) || fs::read_dir(app)?.next().is_some() {
            return Err("Escolha uma pasta vazia fora da origem do pacote.".into());
        }
        fs::create_dir(&stage)?;
        let published = (|| -> Result<(), Error> {
            let status = std::process::Command::new("cp")
                .arg("-a")
                .arg("--")
                .arg(source.join("."))
                .arg(&stage)
                .status()?;
            if !status.success() {
                return Err("A cópia do programa falhou.".into());
            }
            fs::rename(&stage, app)?;
            Ok(())
        })();
        if published.is_err() {
            let _ = fs::remove_dir_all(stage);
        }
        published
    }

    fn install_steps(options: &Options, progress: &Mutex<Progress>) -> Result<(), Error> {
        let (entry, image) = application().ok_or("Pacote Linux indisponível.")?;
        let source = entry
            .parent()
            .ok_or("Pasta do programa indisponível.")?
            .canonicalize()?;
        create_folder(&options.app)?;
        let app = options.app.canonicalize()?;
        create_folder(&options.data)?;
        let data = options.data.canonicalize()?;
        if !image && data.starts_with(&app) {
            return Err("Escolha uma pasta de dados fora da pasta do programa.".into());
        }
        let target = app.join(entry.file_name().ok_or("Nome do programa indisponível.")?);
        project_root()?;
        if app != source {
            {
                let mut state = progress.lock().unwrap();
                state.percent = 45.0;
                state.step = "Copiar o MK8-online".to_owned();
            }
            copy_package(&source, &entry, &app, &target, image)?;
        }
        let [launcher_entry, play_entry] = desktop_entries(&target)?;
        let share = default_data_root()?
            .parent()
            .ok_or("Pasta XDG indisponível.")?
            .to_path_buf();
        let folder = share.join("applications");
        let entries = [
            (
                folder.join("io.github.mk8online.launcher.desktop"),
                launcher_entry,
            ),
            (
                folder.join("io.github.mk8online.launcher.play.desktop"),
                play_entry,
            ),
        ];
        let icon = share.join("icons/hicolor/256x256/apps/io.github.mk8online.launcher.png");
        if options.desktop {
            create_folder(&folder)?;
            for (path, text) in &entries {
                fs::write(path, text)?;
            }
            // (the menu and Steam show this icon; without it they only use the generic one)
            // (inside the package: an AppImage's own folder is just where it was downloaded)
            let png = std::env::var_os("MK8_PACKAGE_ROOT")
                .map(PathBuf::from)
                .unwrap_or_else(|| source.clone())
                .join("io.github.mk8online.launcher.png");
            if png.is_file() {
                create_folder(icon.parent().ok_or("Pasta de ícones indisponível.")?)?;
                fs::copy(&png, &icon)?;
            }
        } else {
            for (path, _) in &entries {
                if path.exists() {
                    fs::remove_file(path)?;
                }
            }
        }
        mk8_manifest::save(
            &metadata_file()?,
            &json!({"data": data, "desktop": options.desktop}),
        )?;
        let _ = ACTIVE_COPY.set((if image { target } else { app }, image));
        Ok(())
    }

    pub fn install(options: &Options, progress: &Mutex<Progress>) -> Result<(), Error> {
        let result = install_steps(options, progress);
        let mut state = progress.lock().unwrap();
        match &result {
            Ok(()) => {
                state.percent = 100.0;
                state.step = "Tudo pronto".into();
                state.state = "done".into();
            }
            Err(error) => {
                state.state = "failed".into();
                state.error = Some(error.to_string());
            }
        }
        result
    }
}

#[cfg(mk8_portable)]
pub use package::*;
