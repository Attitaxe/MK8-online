pub(crate) mod variants;

use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    io::{self, Write},
    path::{Path, PathBuf},
    process::Command,
};
use unicase::UniCase;

const MAX_MODS: usize = 128; // runtime usermods.c

pub fn folder(local: &Path) -> PathBuf {
    local.join("user-no-mii/mods")
}

#[derive(Clone, Serialize)]
pub struct Mod {
    id: String,
    enabled: bool,
    #[serde(skip)]
    line: Option<usize>,
}

#[derive(Serialize)]
pub struct List {
    mods: Vec<Mod>,
    pub(crate) crashed: Vec<String>,
    recovery: bool,
}

pub enum Edit<'a> {
    Toggle(&'a str, bool),
    Move(&'a str, bool),
    Rename(&'a str, &'a str),
    Delete(&'a str),
    Recover,
}

fn read_ini(dir: &Path) -> io::Result<Vec<u8>> {
    match fs::read(dir.join("mods.ini")) {
        Err(error) if error.kind() == io::ErrorKind::NotFound => Ok(Vec::new()),
        contents => contents,
    }
}

fn valid_id(id: &str) -> bool {
    !id.is_empty()
        && id.len() < 96
        && !id.starts_with('#')
        && !matches!(id, "." | "..")
        && !id.contains(['/', '\\', ':', '=', '\r', '\n', '\0'])
}

fn valid_new_id(id: &str) -> bool {
    let stem = id
        .split('.')
        .next()
        .unwrap_or("")
        .trim_end()
        .to_ascii_uppercase();
    valid_id(id)
        && id.trim() == id
        && !id.starts_with('.')
        && !id.ends_with('.')
        && !id.contains(['<', '>', '"', '|', '?', '*'])
        && !id.chars().any(char::is_control)
        && !matches!(
            stem.as_str(),
            "CON" | "PRN" | "AUX" | "NUL" | "CONIN$" | "CONOUT$"
        )
        && !["COM", "LPT"].iter().any(|prefix| {
            stem.strip_prefix(prefix).is_some_and(|suffix| {
                matches!(
                    suffix,
                    "0" | "1" | "2" | "3" | "4" | "5" | "6" | "7" | "8" | "9" | "¹" | "²" | "³"
                )
            })
        })
}

fn entry(line: &[u8]) -> Option<(&str, bool)> {
    let (id, value) = std::str::from_utf8(line).ok()?.split_once('=')?;
    valid_id(id).then(|| {
        (
            id,
            value.trim().parse::<i32>().is_ok_and(|value| value != 0),
        )
    })
}

fn catalog(dir: &Path, ini: &[u8]) -> io::Result<Vec<Mod>> {
    let folders = match fs::read_dir(dir) {
        Ok(folders) => folders,
        Err(error) if error.kind() == io::ErrorKind::NotFound => return Ok(Vec::new()),
        Err(error) => return Err(error),
    };
    let mut installed = BTreeMap::new();
    for item in folders {
        let item = item?;
        let Ok(id) = item.file_name().into_string() else {
            continue;
        };
        if valid_id(&id) && item.path().is_dir() {
            installed.insert(id, item.path().join("romfs").is_dir());
        }
    }
    // The runtime takes the first listed occurrence, then appends new folders sorted and off.
    let listed = ini
        .split_inclusive(|&byte| byte == b'\n')
        .enumerate()
        .filter_map(|(line_number, line)| {
            let (id, enabled) = entry(line)?;
            let romfs = installed.remove(id)?;
            Some((
                romfs,
                Mod {
                    id: id.to_owned(),
                    enabled,
                    line: Some(line_number),
                },
            ))
        })
        .collect::<Vec<_>>();
    let new = installed
        .into_iter()
        .filter(|(id, _)| !id.starts_with('.'))
        .map(|(id, romfs)| {
            (
                romfs,
                Mod {
                    id,
                    enabled: false,
                    line: None,
                },
            )
        });
    Ok(listed
        .into_iter()
        .chain(new)
        .take(MAX_MODS)
        .filter_map(|(romfs, item)| romfs.then_some(item))
        .collect())
}

pub fn recovery_pending(local: &Path) -> bool {
    folder(local).join(".crashed").is_file()
}

// Use the very same order, enable bits and folder limit as the RomFS page.
pub(crate) fn enabled_variants(local: &Path) -> io::Result<Vec<String>> {
    let dir = folder(local);
    let mut names = Vec::new();
    for item in catalog(&dir, &read_ini(&dir)?)? {
        if item.enabled && dir.join(&item.id).join("variant.json").try_exists()? {
            names.push(item.id);
        }
    }
    Ok(names)
}

fn crashed_ids(dir: &Path) -> io::Result<Vec<String>> {
    let path = dir.join(".crashed");
    match path.symlink_metadata() {
        Ok(meta) if meta.is_file() && !is_link(&meta) && meta.len() <= 32 * 1024 => {
            Ok(String::from_utf8_lossy(&fs::read(path)?)
                .lines()
                .map(str::to_owned)
                .collect())
        }
        Ok(_) => Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "Marcador de falha dos mods inválido.",
        )),
        Err(error) if error.kind() == io::ErrorKind::NotFound => Ok(Vec::new()),
        Err(error) => Err(error),
    }
}

pub fn list(local: &Path) -> io::Result<List> {
    let dir = folder(local);
    let mods = catalog(&dir, &read_ini(&dir)?)?;
    let crashed = crashed_ids(&dir)?;
    Ok(List {
        crashed: mods
            .iter()
            .filter(|item| crashed.contains(&item.id))
            .map(|item| item.id.clone())
            .collect(),
        recovery: recovery_pending(local),
        mods,
    })
}

#[cfg(test)]
pub fn any_enabled(local: &Path) -> bool {
    let dir = folder(local);
    let Ok(ini) = read_ini(&dir) else {
        return false;
    };
    catalog(&dir, &ini).is_ok_and(|mods| mods.iter().any(|item| item.enabled))
        // Preserve the warning for older Windows installations with locally encoded names.
        || ini.split(|&byte| byte == b'\n').any(|line| {
            let line = String::from_utf8_lossy(line);
            entry(line.as_bytes()).is_some_and(|(id, enabled)| enabled && id.contains('\u{fffd}'))
        })
}

pub(crate) fn is_link(meta: &fs::Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        meta.file_attributes() & 0x400 != 0
    }
    #[cfg(not(windows))]
    {
        meta.is_symlink()
    }
}

fn checked_dir(path: &Path, create: bool) -> Result<(), String> {
    if create && !path.try_exists().map_err(|error| error.to_string())? {
        fs::create_dir(path).map_err(|error| error.to_string())?;
    }
    let meta = path.symlink_metadata().map_err(|error| error.to_string())?;
    if !meta.is_dir() || is_link(&meta) {
        return Err("Pasta de mods RomFS inválida ou redirecionada.".into());
    }
    Ok(())
}

pub(crate) fn checked_folder(local: &Path, create: bool) -> Result<PathBuf, String> {
    checked_dir(&local.join("user-no-mii"), create)?;
    let dir = folder(local);
    checked_dir(&dir, create)?;
    Ok(dir)
}

fn check_names(dir: &Path, names: &[&str], renamed_from: Option<&str>) -> Result<usize, String> {
    let mut ids = BTreeSet::new();
    for &name in names {
        if !valid_new_id(name) {
            return Err("Nome de mod inválido.".into());
        }
        if !ids.insert(UniCase::new(name)) {
            return Err("Já existe um mod com esse nome.".into());
        }
    }
    let mut slots = MAX_MODS;
    for item in fs::read_dir(dir).map_err(|error| error.to_string())? {
        let item = item.map_err(|error| error.to_string())?;
        let existing = item.file_name();
        if let Some(id) = existing.to_str() {
            if ids.contains(&UniCase::new(id)) && Some(id) != renamed_from {
                return Err("Já existe um mod com esse nome.".into());
            }
        }
        if !existing.to_string_lossy().starts_with('.') && item.path().is_dir() {
            slots = slots.saturating_sub(1);
        }
    }
    Ok(slots)
}

fn swap_file(path: &Path, content: &[u8]) -> Result<(), String> {
    let nonce = u64::from_le_bytes(mk8_transport::random::<8>());
    let staged = path.with_extension(format!("launcher-{nonce:x}.tmp"));
    let mut file = fs::File::create_new(&staged).map_err(|error| error.to_string())?;
    let written = file.write_all(content).and_then(|()| file.sync_all());
    drop(file);
    if let Err(error) = written.and_then(|()| fs::rename(&staged, path)) {
        let _ = fs::remove_file(&staged);
        return Err(error.to_string());
    }
    Ok(())
}

fn save_order(dir: &Path, ini: &[u8], before: &[Mod], after: &[Mod]) -> Result<(), String> {
    let slots: BTreeSet<_> = before.iter().filter_map(|item| item.line).collect();
    let names: BTreeSet<_> = before
        .iter()
        .chain(after)
        .map(|item| item.id.as_str())
        .collect();
    let mut ordered = after.iter();
    let mut output = Vec::new();
    let append = |output: &mut Vec<u8>, item: &Mod, original: &[u8]| {
        if !output.is_empty() && !output.ends_with(b"\n") {
            output.push(b'\n');
        }
        if entry(original) == Some((&item.id, item.enabled)) {
            output.extend_from_slice(original);
        } else {
            writeln!(output, "{}={}", item.id, u8::from(item.enabled)).unwrap();
        }
    };
    for (index, original) in ini.split_inclusive(|&byte| byte == b'\n').enumerate() {
        if slots.contains(&index) {
            if let Some(item) = ordered.next() {
                append(&mut output, item, original);
            }
        } else if !entry(original).is_some_and(|(id, _)| names.contains(id)) {
            output.extend_from_slice(original);
        }
    }
    for item in ordered {
        append(&mut output, item, b"");
    }
    if output != ini {
        swap_file(&dir.join("mods.ini"), &output)?;
    }
    Ok(())
}

pub fn edit(local: &Path, change: Edit<'_>) -> Result<(), String> {
    let dir = checked_folder(local, false)?;
    let ini = read_ini(&dir).map_err(|error| error.to_string())?;
    let before = catalog(&dir, &ini).map_err(|error| error.to_string())?;
    let mut after = before.clone();
    let index = |id: &str| {
        before
            .iter()
            .position(|item| item.id == id)
            .ok_or("Mod RomFS não encontrado.")
    };
    let mut move_path = None;
    let mut discard = false;
    match change {
        Edit::Toggle(id, enabled) => after[index(id)?].enabled = enabled,
        Edit::Move(id, up) => {
            let i = index(id)?;
            let next = if up { i.checked_sub(1) } else { Some(i + 1) };
            if let Some(next) = next.filter(|&next| next < after.len()) {
                after.swap(i, next);
            }
        }
        Edit::Rename(id, name) => {
            let i = index(id)?;
            if id == name {
                return Ok(());
            }
            let from = dir.join(id);
            checked_dir(&from, false)?;
            check_names(&dir, &[name], Some(id))?;
            let to = dir.join(name);
            variants::pin_identity(&from, id, name)?;
            let mut crashed = crashed_ids(&dir).map_err(|error| error.to_string())?;
            if crashed.iter().any(|item| item == id) {
                // Keep the old name during the rename so either path remains covered on interruption.
                crashed.push(name.to_owned());
                swap_file(
                    &dir.join(".crashed"),
                    (crashed.join("\n") + "\n").as_bytes(),
                )?;
            }
            after[i].id = name.to_owned();
            move_path = Some((from, to));
        }
        Edit::Delete(id) => {
            let i = index(id)?;
            let from = dir.join(id);
            checked_dir(&from, false)?;
            let nonce = u64::from_le_bytes(mk8_transport::random::<8>());
            let to = dir.join(format!(".removed-{nonce:x}"));
            after.remove(i);
            move_path = Some((from, to));
            discard = true;
        }
        Edit::Recover => {
            return disable_after_crash(local, &list(local).map_err(|e| e.to_string())?.crashed)
        }
    }
    if let Some((from, to)) = &move_path {
        fs::rename(from, to).map_err(|error| error.to_string())?;
    }
    if let Err(error) = save_order(&dir, &ini, &before, &after) {
        if let Some((from, to)) = move_path {
            fs::rename(to, from).map_err(|rollback| format!("{error}\n{rollback}"))?;
        }
        return Err(error);
    }
    if discard {
        let (_, to) = move_path.unwrap();
        checked_dir(&to, false)?;
        fs::remove_dir_all(&to).map_err(|error| {
            format!(
                "O mod saiu da lista, mas não foi possível apagar a pasta {}: {error}",
                to.display()
            )
        })?;
    }
    Ok(())
}

pub(crate) fn disable_after_crash(local: &Path, ids: &[String]) -> Result<(), String> {
    let dir = checked_folder(local, false)?;
    let ini = read_ini(&dir).map_err(|error| error.to_string())?;
    let before = catalog(&dir, &ini).map_err(|error| error.to_string())?;
    let mut after = before.clone();
    for item in &mut after {
        if ids.contains(&item.id) {
            item.enabled = false;
        }
    }
    save_order(&dir, &ini, &before, &after)?;
    if recovery_pending(local) {
        fs::remove_file(dir.join(".crashed")).map_err(|error| error.to_string())?;
    }
    Ok(())
}

#[derive(Deserialize, Serialize)]
pub struct Selection {
    stamp: String,
    items: Vec<(usize, String)>,
    variants: bool,
}

pub fn inspect(root: &Path, local: &Path, body: &str) -> Result<Value, String> {
    let request: Value = serde_json::from_str(body).map_err(|e| e.to_string())?;
    let path = request["path"]
        .as_str()
        .ok_or("Selecione um mod em ZIP, RAR ou 7Z.")?;
    let python = crate::setup::local_python(root);
    if !python.is_file() {
        return Err("Prepare as ferramentas antes de instalar um mod.".into());
    }
    let mut command = Command::new(python);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000);
    }
    let result = command
        .args(["-I", "-X", "utf8"])
        .arg(root.join("toolchain/import_mod.py"))
        .args(["--inspect", path])
        .output()
        .map_err(|e| e.to_string())?;
    let mut data: Value = serde_json::from_slice(&result.stdout)
        .map_err(|_| "Não foi possível ler o arquivo do mod. Confira o formato, a integridade e se está sem senha.")?;
    if let Some(error) = data["error"].as_str() {
        return Err(error.to_owned());
    }
    if data["choices"].is_array() {
        let slots = if folder(local).exists() {
            check_names(&checked_folder(local, false)?, &[], None)?
        } else {
            MAX_MODS
        };
        data["slots"] = slots.into();
    }
    Ok(data)
}

pub fn prepare_import(
    local: &Path,
    name: Option<&str>,
    selection: Option<&Selection>,
) -> Result<PathBuf, String> {
    let names = match selection {
        Some(plan) => {
            if plan.stamp.len() != 64
                || !plan.stamp.bytes().all(|b| b.is_ascii_hexdigit())
                || plan.items.is_empty()
            {
                return Err(
                    "A seleção não corresponde ao pacote. Selecione o arquivo de novo.".into(),
                );
            }
            plan.items
                .iter()
                .map(|(_, name)| name.as_str())
                .collect::<Vec<_>>()
        }
        None => vec![name.ok_or("Nome de mod inválido.")?],
    };
    let dir = checked_folder(local, true)?;
    if names.len() > check_names(&dir, &names, None)? {
        return Err("Limite de mods RomFS atingido.".into());
    }
    let ini = read_ini(&dir).map_err(|error| error.to_string())?;
    // New folders default to off. Remove stale entries so reinstalling cannot enable one.
    let clean: Vec<_> = ini
        .split_inclusive(|&byte| byte == b'\n')
        .filter(|line| {
            !entry(line)
                .is_some_and(|(id, _)| names.iter().any(|name| id.eq_ignore_ascii_case(name)))
        })
        .flatten()
        .copied()
        .collect();
    if clean != ini {
        swap_file(&dir.join("mods.ini"), &clean)?;
    }
    // Pin the current order before new, unlisted folders are appended alphabetically.
    let before = catalog(&dir, &clean).map_err(|error| error.to_string())?;
    save_order(&dir, &clean, &before, &before)?;
    Ok(if selection.is_some() {
        dir
    } else {
        dir.join(names[0])
    })
}
