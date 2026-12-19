//! Keeps the game and its resource locks alive after the UI process exits.
use mk8_build_manager::{acquire_game, supervisor};
use mk8_manifest::{Installation, Result};
use serde::{Deserialize, Serialize};
use std::path::PathBuf;

#[derive(Serialize, Deserialize)]
pub struct Request {
    pub root: PathBuf,
    pub local: PathBuf,
    #[serde(default)]
    pub browser_language: String,
    #[serde(default)]
    pub debug_profile: Option<crate::debug_options::Profile>,
    #[serde(default)]
    pub capture: Option<crate::debug_options::Capture>,
    pub install: Installation,
    pub network: Option<(String, u8)>,
    pub username: String,
    pub candidate: bool,
    #[serde(default)]
    pub launcher_pid: Option<u32>,
    #[cfg(target_os = "linux")]
    #[serde(default)]
    pub steam_shortcut: Option<SteamShortcut>,
    /// "host" or "guest": the runtime enters the LAN room by itself (MK8_AUTO_LAN, runtime/mk8/net/auto_lan.c).
    #[serde(default)]
    pub auto_lan: Option<String>,
    #[serde(default)]
    pub two_player_guest: bool,
    #[serde(default)]
    pub skip_romfs_mods: bool,
    #[serde(default)]
    pub infinity: Option<crate::infinity::Seat>,
    /// Rustendo online play: what Rustendo gave for this game (crate::rustendo).
    #[serde(default)]
    pub rustendo: Option<crate::rustendo::Session>,
}

#[cfg(windows)]
pub fn request_close(pid: u32) -> Result<()> {
    use windows_sys::Win32::{
        Foundation::{CloseHandle, HWND, INVALID_HANDLE_VALUE, LPARAM},
        System::Diagnostics::ToolHelp::{
            CreateToolhelp32Snapshot, Process32FirstW, Process32NextW, PROCESSENTRY32W,
            TH32CS_SNAPPROCESS,
        },
        UI::WindowsAndMessaging::{
            EnumWindows, GetWindowThreadProcessId, IsWindowVisible, PostMessageW, WM_CLOSE,
        },
    };

    struct Target {
        pids: Vec<u32>,
        posted: bool,
    }

    unsafe extern "system" fn close_window(hwnd: HWND, data: LPARAM) -> windows_sys::core::BOOL {
        let target = unsafe { &mut *(data as *mut Target) };
        let mut owner = 0;
        unsafe {
            GetWindowThreadProcessId(hwnd, &mut owner);
            if target.pids.contains(&owner) && IsWindowVisible(hwnd) != 0 {
                target.posted |= PostMessageW(hwnd, WM_CLOSE, 0, 0) != 0;
            }
        }
        1
    }

    // Windows can relaunch the game executable as a child to reserve its address space.
    let mut pids = vec![pid];
    let snapshot = unsafe { CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0) };
    if snapshot != INVALID_HANDLE_VALUE {
        let mut names = Vec::new();
        let mut entry = PROCESSENTRY32W {
            dwSize: std::mem::size_of::<PROCESSENTRY32W>() as u32,
            ..unsafe { std::mem::zeroed() }
        };
        let mut found = unsafe { Process32FirstW(snapshot, &mut entry) };
        while found != 0 {
            if entry.th32ProcessID == pid || entry.th32ParentProcessID == pid {
                names.push((entry.th32ProcessID, entry.szExeFile));
            }
            found = unsafe { Process32NextW(snapshot, &mut entry) };
        }
        unsafe { CloseHandle(snapshot) };
        if let Some((_, executable)) = names.iter().find(|(owner, _)| *owner == pid) {
            pids.extend(names.iter().filter_map(|(owner, name)| {
                (*owner != pid && name == executable).then_some(*owner)
            }));
        }
    }
    let mut target = Target {
        pids,
        posted: false,
    };
    unsafe { EnumWindows(Some(close_window), &mut target as *mut Target as LPARAM) };
    if target.posted {
        Ok(())
    } else {
        Err("A janela do jogo ainda não está disponível. Tente novamente.".into())
    }
}

#[cfg(target_os = "linux")]
pub fn request_close(pid: u32) -> Result<()> {
    // SDL converts SIGINT to the same quit event as closing its window.
    if unsafe { libc::kill(pid as libc::pid_t, libc::SIGINT) } == 0 {
        Ok(())
    } else {
        Err(std::io::Error::last_os_error().to_string())
    }
}

pub fn spawn(request: &Request) -> Result<(supervisor::GameProcess, u32)> {
    supervisor::spawn_game(request, |notice| {
        crate::report::record_launch_notice(&request.local, notice)
    })
    .inspect_err(|error| {
        crate::report::record_launch_failure(
            &request.local,
            &request.install.executable.path,
            error,
        );
    })
}

pub fn run() -> Result<i32> {
    let mut request: Request = supervisor::read_request()?;
    // Before the checks below, which take a while. Given back however this ends.
    let seat = match request.infinity.take() {
        Some(seat) => {
            Some(crate::infinity::Infinity::new(&request.local).keep(seat, &request.local)?)
        }
        None => None,
    };
    let rustendo = match request.rustendo.take() {
        Some(session) => Some(crate::rustendo::Files::new(&session, &request.local)?),
        None => None,
    };
    #[cfg(target_os = "linux")]
    if let Some(shortcut) = &request.steam_shortcut {
        shortcut.configure_game(request.network.is_none());
    }
    let _guards = acquire_game(&request.root, &request.local)
        .map_err(|e| format!("acquire game locks: {e}"))?;
    if request.candidate {
        mk8_installer::validate_candidate(&request.install, &request.local)
    } else {
        mk8_installer::validate_installation(&request.install, &request.local)
    }
    .map_err(|e| format!("validate game installation: {e}"))?;
    crate::vulkan::check(&request.install, &request.local)
        .map_err(|e| format!("check Vulkan: {e}"))?;
    std::env::set_var(
        "MK8_MANUAL_VIEWER",
        std::env::current_exe().map_err(|e| format!("locate launcher: {e}"))?,
    );

    crate::graphics::configure(&request.local, (&request.install).into())
        .map_err(|e| format!("configure graphics: {e}"))?;
    crate::fonts::configure(&request.local).map_err(|e| format!("configure fonts: {e}"))?;
    let wrench_layout =
        crate::game_settings::configure_menu(&request.local, (&request.install).into())
            .map_err(|e| format!("configure settings menu: {e}"))?;
    crate::game_settings::configure_eight_players(&request.local, (&request.install).into())
        .map_err(|e| format!("configure eight-player mode: {e}"))?;
    #[cfg(target_os = "linux")]
    crate::fsr::configure(&request.local).map_err(|e| format!("configure FSR: {e}"))?;
    #[cfg(target_os = "linux")]
    if steam_needs_x11(request.steam_shortcut.is_some(), |key| {
        std::env::var_os(key).is_some_and(|value| !value.is_empty())
    }) {
        std::env::set_var("SDL_VIDEODRIVER", "x11");
    }
    crate::debug_options::configure(&request.local)
        .map_err(|e| format!("configure debug options: {e}"))?;
    let overlay_language = crate::language::selected(&request.local, &request.browser_language);
    std::env::set_var("MK8_UI_LANGUAGE", &overlay_language);
    std::env::set_var("MK8_SETTINGS_LANGUAGE", &overlay_language);
    std::env::remove_var("MK8_SETTINGS_ROMFS");
    std::env::remove_var("MK8_VARIANT_CATALOG");
    std::env::remove_var("MK8_VARIANT_PREFS");
    if wrench_layout {
        if let Some(pack) = mk8_installer::ctgp::launch_overlay(&request.local, &request.install)
            .map_err(|e| format!("locate CTGP overlay: {e}"))?
        {
            if let Some(output) = ctgp_menu_overlay(&request, &pack)
                .map_err(|e| format!("prepare CTGP settings menu: {e}"))?
            {
                std::env::set_var("MK8_SETTINGS_ROMFS", output);
            }
        } else if !request.skip_romfs_mods
            && seat.is_none()
            && rustendo.is_none()
            && std::env::var_os("MK8_EIGHT_PLAYERS").is_none()
            && std::env::var_os("RECOMP_MOD_DIR").is_none()
        {
            prepare_variants(&request, &overlay_language)?;
        }
    }
    let signal = request.local.join("open-rooms");
    if signal.exists() {
        std::fs::remove_file(signal).map_err(|e| format!("reset room menu signal: {e}"))?;
    }
    // A report request belongs to the current game session.
    let _ = std::fs::remove_file(request.local.join("hang-request"));
    // (inherited by the game the launch below starts; never left over from the launcher's own environment)
    let role = match request.auto_lan.as_deref() {
        Some("host") if request.network.is_some() => Some("host"),
        Some("guest")
            if request.network.is_some() && request.install.direct_lan_guest_supported =>
        {
            Some("guest")
        }
        _ => None,
    };
    if let Some(role) = role {
        std::env::set_var("MK8_AUTO_LAN", role);
    } else {
        std::env::remove_var("MK8_AUTO_LAN");
    }
    if role == Some("guest") && request.two_player_guest {
        std::env::set_var("MK8_LAN_PLAYERS", "2");
    } else {
        std::env::remove_var("MK8_LAN_PLAYERS");
    }
    let launch = if request.candidate {
        mk8_installer::launch_candidate
    } else {
        mk8_installer::launch
    };
    if request.skip_romfs_mods {
        // The runtime supports an explicit RomFS folder in place of the managed mods.
        let empty = request.local.join(".offline-no-romfs");
        match std::fs::create_dir(&empty) {
            Ok(()) => (),
            Err(error) if error.kind() == std::io::ErrorKind::AlreadyExists => (),
            Err(error) => return Err(error.to_string()),
        }
        let meta = empty
            .symlink_metadata()
            .map_err(|error| error.to_string())?;
        if !meta.is_dir()
            || crate::romfs_mods::is_link(&meta)
            || std::fs::read_dir(&empty)
                .map_err(|error| error.to_string())?
                .next()
                .is_some()
        {
            return Err("Pasta vazia de recuperação de mods inválida.".into());
        }
        std::env::set_var("RECOMP_MOD_DIR", empty);
    }
    #[cfg(windows)]
    let _renhdrum = crate::renhdrum::configure(&request.local, &request.install);
    let discord =
        crate::discord::configured_id().filter(|_| crate::discord::enabled(&request.local));
    std::env::set_var(
        "MK8_DISCORD_RACE",
        if discord.is_some() { "1" } else { "0" },
    );
    let online: Option<&[(&'static str, std::ffi::OsString)]> = match (&seat, &rustendo) {
        (Some(seat), _) => Some(seat.environment()),
        (None, Some(files)) => Some(files.environment()),
        (None, None) => None,
    };
    if let Some(environment) = online {
        for key in [
            "RECOMP_NET_HOSTS",
            "RECOMP_NET_TLS_TRUST",
            "RECOMP_NET_NEX_TOKEN_FILE",
        ] {
            std::env::remove_var(key);
        }
        for (key, value) in environment {
            std::env::set_var(key, value);
        }
        // Steam rooms leave Steam's test application (480) in this environment, and Steam's shader recorder then
        // treats the game as that one. Infinity uses nothing of Steam.
        #[cfg(windows)]
        {
            for key in [
                "SteamAppId",
                "SteamGameId",
                "ENABLE_VK_LAYER_VALVE_steam_fossilize_1",
            ] {
                std::env::remove_var(key);
            }
            std::env::set_var("DISABLE_VK_LAYER_VALVE_steam_fossilize_1", "1");
        }
    }
    // The supervisor is a separate process. Direct launches keep normal exit codes.
    if let Some(pid) = request.launcher_pid {
        std::env::set_var("MK8_LAUNCHER_QUIT", pid.to_string());
    } else {
        std::env::remove_var("MK8_LAUNCHER_QUIT");
    }
    std::env::remove_var("MK8_INCIDENT_DIR");
    std::env::remove_var("MK8_INCIDENT_PNG");
    if let Some(profile) = request.debug_profile {
        profile.enable();
        if let Some(capture) = request.capture {
            std::env::set_var("MK8_INCIDENT_DIR", capture.folder());
            if capture.screenshots {
                std::env::set_var("MK8_INCIDENT_PNG", "1");
            }
        }
    }
    let mut game = launch(
        &request.install,
        &request.local,
        request.network,
        &request.username,
    )
    .map_err(|e| format!("start game: {e}"))?;
    // Once the game exists, a closed UI pipe must not kill it or release its locks.
    let _ = supervisor::game_ready(game.id());
    if let Some(id) = discord {
        crate::discord::start(game.id(), &request.local, id);
    }
    let exit = game.wait().map_err(|e| e.to_string())?;
    Ok(exit.code().unwrap_or(1))
}

fn prepare_variants(request: &Request, language: &str) -> Result<()> {
    // Older game libraries may share a new host. Only a compatible preparation has this file.
    let Some(codec) = request.install.files.get("variant-codec") else {
        return Ok(());
    };
    let names = crate::romfs_mods::enabled_variants(&request.local).map_err(|e| e.to_string())?;
    if names.is_empty() {
        return Ok(());
    }
    let settings = request
        .install
        .files
        .get("settings-layout")
        .and_then(|file| file.path.parent())
        .ok_or("Caminho do layout do menu inválido.")?;
    let mut command = std::process::Command::new(crate::setup::local_python(&request.root));
    command
        .args(["-B", "-s", "-E", "-X", "utf8"])
        .arg(request.root.join("toolchain/variant_catalog.py"))
        .arg(&request.local)
        .arg(request.install.data_root.join("extracted/romfs"))
        .arg(settings)
        .arg(&codec.path)
        .arg(language)
        .args(names);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000);
    }
    let result = command
        .output()
        .map_err(|e| format!("prepare variants: {e}"))?;
    if !result.status.success() {
        let error = String::from_utf8_lossy(&result.stderr);
        let message = crate::language::pick(
            language,
            "Não foi possível preparar as variantes. Verifique ou desative os mods.",
            "Could not prepare variants. Check or disable the selected mods.",
            "No se pudieron preparar las variantes. Revisa o desactiva los mods.",
        );
        return Err(format!(
            "{message} {}",
            error.lines().last().unwrap_or_default()
        ));
    }
    if String::from_utf8_lossy(&result.stdout).lines().last() == Some("ready") {
        let cache = request.local.join("derived/variants/current");
        std::env::set_var("MK8_VARIANT_CATALOG", cache.join("variants.bin"));
        std::env::set_var("MK8_SETTINGS_ROMFS", cache.join("romfs"));
        std::env::set_var(
            "MK8_VARIANT_PREFS",
            request.local.join("user-no-mii/variant-choices.bin"),
        );
    }
    Ok(())
}

fn ctgp_menu_overlay(request: &Request, pack: &std::path::Path) -> Result<Option<PathBuf>> {
    let pack_menu = pack.join("UI/cmn/menu.sarc");
    let custom_menu = pack_menu.try_exists().map_err(|e| e.to_string())?;
    if !custom_menu && request.install.menu_themes_supported {
        return Ok(None);
    }
    let menu = request
        .install
        .files
        .get("settings-layout")
        .ok_or("Atualize a build do jogo para combinar o CTGP com o menu da chave inglesa.")?;
    if !custom_menu {
        // The legacy host requires an explicit layout even if the pack keeps the original menu.
        return menu
            .path
            .ancestors()
            .nth(3)
            .map(|p| Some(p.to_path_buf()))
            .ok_or_else(|| "Caminho do layout do menu inválido.".into());
    }
    let output = request.local.join("derived/settings-ctgp");
    let mut command = std::process::Command::new(crate::setup::local_python(&request.root));
    command
        .arg(request.root.join("toolchain/settings_layout.py"))
        .arg(&menu.path)
        .arg(pack_menu)
        .arg(&output);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000);
    }
    let result = match command.output() {
        Ok(result) => result,
        // A new launcher version has its own Tools directory. The runtime already supports a
        // custom CTGP menu without the optional wrench overlay.
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(None),
        Err(error) => {
            let cwd = std::env::current_dir()
                .map_or_else(|_| "<unavailable>".into(), |p| p.display().to_string());
            return Err(format!(
                "run layout helper (executable={:?}, cwd={cwd:?}): {error}",
                command.get_program()
            ));
        }
    };
    if !result.status.success() {
        return Err(format!(
            "Could not combine CTGP and Settings layouts: {}",
            String::from_utf8_lossy(&result.stderr)
        ));
    }
    Ok(Some(output))
}

#[cfg(target_os = "linux")]
#[derive(Clone, Serialize, Deserialize)]
pub struct SteamShortcut {
    app_id: Option<std::ffi::OsString>,
    game_id: Option<std::ffi::OsString>,
}

#[cfg(target_os = "linux")]
impl SteamShortcut {
    fn configure_game(&self, solo: bool) {
        if !solo {
            return;
        }
        for (key, value) in [("SteamAppId", &self.app_id), ("SteamGameId", &self.game_id)] {
            if let Some(value) = value {
                std::env::set_var(key, value);
            } else {
                std::env::remove_var(key);
            }
        }
    }
}

#[cfg(target_os = "linux")]
static STEAM_SHORTCUT: std::sync::OnceLock<SteamShortcut> = std::sync::OnceLock::new();

#[cfg(target_os = "linux")]
pub fn steam_shortcut() -> Option<SteamShortcut> {
    STEAM_SHORTCUT.get().cloned()
}

/// Capture the shortcut before Steam room initialization changes the launcher's IDs.
#[cfg(target_os = "linux")]
pub fn record_steam_launch() {
    if ["SteamGameId", "SteamAppId", "SteamClientLaunch"]
        .iter()
        .any(|key| std::env::var_os(key).is_some_and(|value| !value.is_empty()))
    {
        STEAM_SHORTCUT.get_or_init(|| SteamShortcut {
            app_id: std::env::var_os("SteamAppId"),
            game_id: std::env::var_os("SteamGameId"),
        });
    }
}

/// Steam on a Wayland desktop does not follow focus from the launcher to the game window, and the Steam Controller
/// stays in its desktop ("lizard") mode (#131). Under XWayland it does: started by Steam, in a Wayland session with
/// XWayland, the game uses SDL's X11 driver unless the player chose a driver.
#[cfg_attr(not(target_os = "linux"), allow(dead_code))]
fn steam_needs_x11(steam: bool, set: impl Fn(&str) -> bool) -> bool {
    steam && set("WAYLAND_DISPLAY") && set("DISPLAY") && !set("SDL_VIDEODRIVER")
}

/// (#326, #126) The renderer needs Vulkan 1.3 (dynamic rendering, maintenance4) and has no path for older
/// GPUs. The runtime only says "no Vulkan 1.3 device"; this names the GPUs it saw (`[vk] gpu N: name (api
/// x.y.z)`) and what the player can do, so the exit code alone does not send them hunting for "fixes".
fn vulkan_requirement(log: &str, fatal: &str, language: &str) -> Option<String> {
    let pick = |pt, en, es| crate::language::pick(language, pt, en, es);
    let no_driver = fatal.starts_with("vkCreateInstance:") || fatal == "no Vulkan device";
    if !no_driver && fatal != "no Vulkan 1.3 device" {
        return None;
    }
    let gpus: Vec<String> = log
        .lines()
        .filter_map(|line| {
            let (_, rest) = line.strip_prefix("[vk] gpu ")?.split_once(": ")?;
            let (name, api) = rest.rsplit_once(" (api ")?;
            let version: Vec<&str> = api.trim_end_matches(')').split('.').take(2).collect();
            Some(format!("{} (Vulkan {})", name.trim(), version.join(".")))
        })
        .take(4)
        .collect();
    let found = if gpus.is_empty() {
        String::new()
    } else {
        format!(
            " {} {}.",
            pick("Encontradas:", "Found:", "Encontradas:"),
            gpus.join(", ")
        )
    };
    if no_driver {
        return Some(format!(
            "{}{found} {}",
            pick(
                "Nenhum driver Vulkan foi encontrado.",
                "No Vulkan driver was found.",
                "No se encontró ningún controlador Vulkan.",
            ),
            pick(
                "Instale o driver da sua placa de vídeo pelo site da AMD, NVIDIA ou Intel (o driver genérico do Windows não traz Vulkan).",
                "Install your graphics driver from AMD, NVIDIA or Intel (Windows' generic driver has no Vulkan).",
                "Instala el controlador de tu tarjeta gráfica desde AMD, NVIDIA o Intel (el controlador genérico de Windows no incluye Vulkan).",
            )
        ));
    }
    Some(format!(
        "{}{found} {}",
        pick(
            "O jogo precisa de uma placa de vídeo com Vulkan 1.3.",
            "The game needs a graphics card with Vulkan 1.3.",
            "El juego necesita una tarjeta gráfica con Vulkan 1.3.",
        ),
        pick(
            "Atualize o driver da placa de vídeo pelo site do fabricante. Placas mais antigas, como GeForce GTX 600/700 e Radeon HD 7000/R7/R9 200 no Windows, não oferecem Vulkan 1.3 e não rodam o jogo; nas Radeon, o Linux (driver RADV do Mesa) pode oferecer.",
            "Update the graphics driver from the manufacturer's site. Older cards, such as GeForce GTX 600/700 and Radeon HD 7000/R7/R9 200 on Windows, do not offer Vulkan 1.3 and cannot run the game; for Radeon cards, Linux (Mesa's RADV driver) may offer it.",
            "Actualiza el controlador de la tarjeta gráfica desde el sitio del fabricante. Las tarjetas más antiguas, como GeForce GTX 600/700 y Radeon HD 7000/R7/R9 200 en Windows, no ofrecen Vulkan 1.3 y no pueden ejecutar el juego; en las Radeon, Linux (controlador RADV de Mesa) puede ofrecerlo.",
        )
    ))
}

// #340: the process can exit with 0xc0000409 after logging the original access violation.
// Only the faulting instruction identifies the module, not a driver name in the backtrace.
fn intel_vulkan_fault(log: &str) -> bool {
    let Some((_, exception)) = log.rsplit_once("*** exception ") else {
        return false;
    };
    let mut lines = exception.lines();
    if !lines
        .next()
        .is_some_and(|s| s.starts_with("c0000005 accessing "))
    {
        return false;
    }
    lines.next().is_some_and(|line| {
        line.trim_start()
            .strip_prefix("host pc ")
            .and_then(|pc| pc.split_once(" ("))
            .and_then(|(_, location)| location.split_once('+'))
            .is_some_and(|(module, _)| module.eq_ignore_ascii_case("igvk64.dll"))
    })
}

pub fn exit_reason(log: &str, code: Option<i32>, language: &str) -> Option<String> {
    let pick = |pt, en, es| crate::language::pick(language, pt, en, es);
    if let Some(fatal) = log.lines().rev().find_map(|line| {
        line.strip_prefix("FATAL:")
            .map(str::trim)
            .filter(|s| !s.is_empty())
    }) {
        if let Some(reason) = vulkan_requirement(log, fatal, language) {
            return Some(reason);
        }
        return Some(fatal.chars().take(400).collect());
    }
    if let Some(library) = log.lines().rev().find_map(|line| {
        let (_, detail) = line.split_once(": error while loading shared libraries: ")?;
        let (library, cause) = detail.split_once(": ")?;
        let library = library.rsplit('/').next()?.trim();
        let cause = cause.strip_prefix("cannot open shared object file")?;
        (!library.is_empty() && (cause.is_empty() || cause.starts_with(": "))).then_some(library)
    }) {
        let library: String = library.chars().take(120).collect();
        return Some(format!(
            "{} {library}. {}",
            pick(
                "Não foi possível carregar a biblioteca Linux",
                "Could not load the Linux library",
                "No se pudo cargar la biblioteca de Linux",
            ),
            pick(
                "Abra o launcher no ambiente em que compilou o jogo ou use Atualizar a build no ambiente em que quer jogar.",
                "Open the launcher in the environment where you built the game, or use Update build in the environment where you want to play.",
                "Abre el launcher en el entorno donde compilaste el juego o usa Actualizar compilación en el entorno donde quieres jugar.",
            )
        ));
    }
    let reason = match code.map(|n| n as u32) {
        Some(0xc0000135) => pick(
            "O Windows não encontrou uma DLL necessária para iniciar o jogo.",
            "Windows could not find a DLL required to start the game.",
            "Windows no encontró una DLL necesaria para iniciar el juego.",
        ),
        Some(0xc000007b) => pick(
            "O Windows recusou o formato de um executável ou de uma DLL do jogo.",
            "Windows rejected the format of a game executable or DLL.",
            "Windows rechazó el formato de un ejecutable o una DLL del juego.",
        ),
        Some(0xc0000409 | 0xc0000005) if intel_vulkan_fault(log) => pick(
            "O registro mostra uma violação de acesso no driver Vulkan da Intel (igvk64.dll). Confira se há uma atualização do driver. Se a falha persistir, crie um relatório em Suporte.",
            "The log shows an access violation in the Intel Vulkan driver (igvk64.dll). Check for a graphics driver update. If the crash persists, create a report in Support.",
            "El registro muestra una infracción de acceso en el controlador Vulkan de Intel (igvk64.dll). Comprueba si hay una actualización del controlador. Si el fallo persiste, crea un informe en Soporte.",
        ),
        Some(0xc0000005)
            if log.lines().any(|line| {
                line == "[vk] instance layer available: VK_LAYER_RTSS"
                    || line.starts_with("[vk] instance layer available: VK_LAYER_RTSS (")
            }) =>
        {
            pick(
                "O jogo encerrou com uma violação de acesso e o Vulkan encontrou a camada do RTSS. No RTSS, defina Application detection level como None no perfil de mk8drecomp.exe e tente de novo.",
                "The game exited with an access violation and Vulkan found the RTSS layer. In RTSS, set Application detection level to None for mk8drecomp.exe, then try again.",
                "El juego se cerró con una infracción de acceso y Vulkan encontró la capa de RTSS. En RTSS, establece Application detection level en None para mk8drecomp.exe y vuelve a intentarlo.",
            )
        }
        _ => return None,
    };
    Some(reason.to_owned())
}

#[cfg(test)]
mod tests {
    use super::exit_reason;

    #[cfg(target_os = "linux")]
    #[test]
    fn solo_keeps_the_shortcut_identity_and_rooms_keep_the_configured_id() {
        const PROBE: &str = "MK8_TEST_SHORTCUT";
        if std::env::var_os(PROBE).is_some() {
            super::record_steam_launch();
            let shortcut = super::steam_shortcut().unwrap();
            let original = std::env::var_os("SteamAppId");
            // Model the launcher-to-supervisor request crossing a process boundary.
            let encoded = serde_json::to_vec(&shortcut).unwrap();
            let received: super::SteamShortcut = serde_json::from_slice(&encoded).unwrap();
            std::env::set_var("SteamAppId", "777");
            std::env::set_var("SteamGameId", "777");
            received.configure_game(false);
            assert_eq!(std::env::var("SteamAppId").unwrap(), "777");
            assert_eq!(std::env::var("SteamGameId").unwrap(), "777");
            received.configure_game(true);
            assert_eq!(std::env::var_os("SteamAppId"), original);
            assert_eq!(
                std::env::var("SteamGameId").unwrap(),
                "12979583980323618816"
            );
            return;
        }
        for app_id in [None, Some("0")] {
            let mut cmd = std::process::Command::new(std::env::current_exe().unwrap());
            cmd.args(["--exact", "game_session::tests::solo_keeps_the_shortcut_identity_and_rooms_keep_the_configured_id"])
                .env(PROBE, "1").env("SteamGameId", "12979583980323618816").env_remove("SteamAppId");
            if let Some(id) = app_id {
                cmd.env("SteamAppId", id);
            }
            assert!(cmd.status().unwrap().success());
        }
    }

    #[test]
    fn reports_the_last_fatal_or_windows_loader_status_without_guessing() {
        let log = format!(
            "{}FATAL: older error\nFATAL: SDL_Vulkan_CreateSurface: VK_KHR_win32_surface\n",
            "[net] backend infinity: 216.238.102.237\n"
        );
        assert_eq!(
            exit_reason(&log, Some(1), "en").unwrap(),
            "SDL_Vulkan_CreateSurface: VK_KHR_win32_surface"
        );
        assert!(exit_reason("", Some(0xc0000135u32 as i32), "en")
            .unwrap()
            .contains("DLL"));
        assert!(exit_reason("", Some(0xc000007bu32 as i32), "es")
            .unwrap()
            .contains("formato"));
        assert_eq!(exit_reason("[vk] loader initialized", Some(1), "en"), None);
    }

    #[test]
    fn explains_the_vulkan_requirement_with_the_gpus_found() {
        // #326: 0xc0000409 after the runtime's FATAL on an old card.
        let log = "[vk] gpu 0: AMD Radeon HD 7700 Series (api 1.2.178)\n\
                   [vk] gpu 1: Microsoft Basic Render Driver (api 1.0.2)\nFATAL: no Vulkan 1.3 device\n";
        let crash = Some(0xc0000409u32 as i32);
        let es = exit_reason(log, crash, "es").unwrap();
        assert!(
            es.contains("Vulkan 1.3") && es.contains("AMD Radeon HD 7700 Series (Vulkan 1.2)"),
            "{es}"
        );
        assert!(es.contains("Actualiza el controlador"));
        let pt = exit_reason(log, crash, "pt-BR").unwrap();
        assert!(
            pt.contains("Atualize o driver") && pt.contains("Encontradas:"),
            "{pt}"
        );
        let none = "FATAL: vkCreateInstance: -9 (is a Vulkan 1.3 driver installed?)\n";
        assert!(exit_reason(none, crash, "en")
            .unwrap()
            .starts_with("No Vulkan driver was found."));
        // Other fatal lines are still shown as they are.
        assert_eq!(
            exit_reason("FATAL: no graphics+present queue\n", crash, "en").unwrap(),
            "no graphics+present queue"
        );
    }

    #[test]
    fn identifies_intel_vulkan_only_at_the_faulting_instruction() {
        let fault =
            "*** exception c0000005 accessing 0x68\r\n    host pc 1234 (igvk64.dll+123)\r\n";
        let code = Some(0xc0000409u32 as i32);
        for language in ["en", "pt-BR", "es"] {
            for exit in [code, Some(0xc0000005u32 as i32)] {
                assert!(exit_reason(fault, exit, language)
                    .unwrap()
                    .contains("igvk64.dll"));
            }
        }
        let uppercase = fault.replace("igvk64.dll", "IGVK64.DLL");
        assert_eq!(
            exit_reason(&uppercase, code, "en"),
            exit_reason(fault, code, "en")
        );
        assert_eq!(exit_reason(fault, Some(1), "en"), None);
        assert_eq!(
            exit_reason(&fault.replace("c0000005", "c000001d"), code, "en"),
            None
        );
        assert_eq!(
            exit_reason(
                &format!("{fault}*** exception c0000005 accessing 0x00"),
                code,
                "en"
            ),
            None
        );
        let other = fault.replace("igvk64.dll", "other.dll");
        let trace = format!("{fault}{other}  #3  1234 igvk64.dll+123");
        assert_eq!(exit_reason(&trace, code, "en"), None);
        assert_eq!(
            exit_reason(&format!("{fault}FATAL: device lost"), code, "en").as_deref(),
            Some("device lost")
        );
    }

    #[test]
    fn suggests_per_game_rtss_setting_for_an_access_violation_with_the_layer() {
        let access_violation = Some(0xc0000005u32 as i32);
        let layer = "[vk] instance layer available: VK_LAYER_RTSS (spec 1.3.224, version 1)\r\n";
        for language in ["en", "pt-BR", "es"] {
            let detail = exit_reason(layer, access_violation, language).unwrap();
            assert!(detail.contains("Application detection level"));
            assert!(detail.contains("mk8drecomp.exe"));
        }
        assert_eq!(exit_reason(layer, Some(1), "en"), None);
        assert_eq!(
            exit_reason(
                "[vk] instance layer available: VK_LAYER_RTSS_OTHER (spec 1.3.224, version 1)",
                access_violation,
                "en"
            ),
            None
        );
        assert_eq!(
            exit_reason(
                &format!("{layer}FATAL: Vulkan device lost"),
                access_violation,
                "en"
            )
            .as_deref(),
            Some("Vulkan device lost")
        );
    }

    #[test]
    fn identifies_a_missing_linux_library_and_explains_how_to_launch() {
        let log = "/home/player/builds/id/host-optimized/mk8drecomp: error while loading shared libraries: libavformat.so.63: cannot open shared object file: No such file or directory\n";
        for (language, guidance) in [
            ("en", "environment where you built the game"),
            ("pt-BR", "ambiente em que compilou o jogo"),
            ("es", "entorno donde compilaste el juego"),
        ] {
            let message = exit_reason(log, Some(127), language).unwrap();
            assert!(message.contains("libavformat.so.63") && message.contains(guidance));
            assert!(!message.contains("/home/player"));
        }
        assert_eq!(exit_reason("", Some(127), "en"), None);
        assert!(exit_reason(log.split(": No such").next().unwrap(), Some(127), "en").is_some());
        assert_eq!(
            exit_reason(
                &log.replace("cannot open shared object file", "wrong ELF class"),
                Some(127),
                "en"
            ),
            None
        );
        assert_eq!(
            exit_reason(
                &format!("{log}FATAL: specific runtime error\n"),
                Some(127),
                "en"
            )
            .as_deref(),
            Some("specific runtime error")
        );
    }

    #[test]
    fn steam_on_wayland_uses_xwayland_unless_the_player_chose_a_driver() {
        use super::steam_needs_x11;
        let session = |vars: &'static [&'static str]| move |key: &str| vars.contains(&key);
        assert!(steam_needs_x11(
            true,
            session(&["WAYLAND_DISPLAY", "DISPLAY"])
        ));
        assert!(!steam_needs_x11(
            false,
            session(&["WAYLAND_DISPLAY", "DISPLAY"])
        ));
        assert!(!steam_needs_x11(true, session(&["DISPLAY"]))); // (X11 session)
        assert!(!steam_needs_x11(true, session(&["WAYLAND_DISPLAY"]))); // (no XWayland)
        assert!(!steam_needs_x11(
            true,
            session(&["WAYLAND_DISPLAY", "DISPLAY", "SDL_VIDEODRIVER"])
        ));
    }
}
