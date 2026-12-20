//! The enable bit and load order stay in mods.ini. Only a live marker reserves a folder for the selector.
use super::{checked_dir, checked_folder, folder, is_link, list, swap_file, List};
use mk8_manifest::{verify, Installation, Result};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::{
    collections::{BTreeMap, HashMap, HashSet},
    fs, io,
    path::Path,
    process::Command,
};
use unicase::UniCase;

const ACTIVE: &str = "variant.json";
const STORED: &str = "variant.json.disabled";
const INVALID: &str = "Confira o arquivo variant.json e a pasta do mod.";
const UNAVAILABLE: &str = "Prepare o jogo com esta versão do launcher para usar variantes.";
const BAD_LABEL: &str = "Escolha um nome de até 56 caracteres para o jogo.";
const INCOMPATIBLE: &str =
    "A opção escolhida não combina com os arquivos deste mod. Verifique a lista novamente.";
const MAX_MARKER: u64 = 32 * 1024;

#[derive(Default, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Preference {
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    disabled: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    label: Option<String>,
}

type Preferences = BTreeMap<String, Preference>;

#[derive(Default, Deserialize, Serialize)]
#[serde(deny_unknown_fields)]
struct Marker {
    #[serde(skip_serializing_if = "Option::is_none")]
    id: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    label: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    target: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    driver: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    roles: Option<Vec<String>>,
    #[serde(default, skip_serializing_if = "BTreeMap::is_empty")]
    choices: Preferences,
}

impl Marker {
    fn key<'a>(&'a self, name: &'a str) -> &'a str {
        self.id.as_deref().unwrap_or(name)
    }

    fn reserve_id(&mut self, dir: &Path, mods: &List, name: &str, new: bool) -> Result<()> {
        // The catalog and saved choices use Python's casefold(), not lowercase.
        let duplicate = mods.mods.iter().any(|other| {
            other.id != name
                && matches!(read(&dir.join(&other.id)),
                    Ok(Some((_, m))) if unicase::eq(m.key(&other.id), self.key(name)))
        });
        if duplicate {
            if !new {
                return Err("Dois mods têm o mesmo identificador de variante.".into());
            }
            // A renamed pack can still own this folder name as its saved identity.
            let nonce = u64::from_le_bytes(mk8_transport::random::<8>());
            self.id = Some(format!("variant-{nonce:016x}"));
        }
        Ok(())
    }
}

fn read(dir: &Path) -> Result<Option<(bool, Marker)>> {
    checked_dir(dir, false)?;
    let mut result = None;
    for file in [ACTIVE, STORED] {
        let path = dir.join(file);
        let meta = match path.symlink_metadata() {
            Ok(meta) => meta,
            Err(e) if e.kind() == io::ErrorKind::NotFound => continue,
            Err(e) => return Err(e.to_string()),
        };
        if result.is_some() || !meta.is_file() || is_link(&meta) || meta.len() > MAX_MARKER {
            return Err(INVALID.into());
        }
        let bytes = fs::read(path).map_err(|e| e.to_string())?;
        let data: Marker =
            serde_json::from_slice(bytes.strip_prefix(b"\xef\xbb\xbf").unwrap_or(&bytes))
                .map_err(|_| INVALID)?;
        if [&data.id, &data.label, &data.target, &data.driver]
            .into_iter()
            .flatten()
            .any(|s| {
                s.trim().is_empty() || s.chars().count() > 96 || s.chars().any(char::is_control)
            })
            || !matches!(
                (&data.target, &data.driver, &data.roles),
                (None, None, None) | (Some(_), Some(_), Some(_))
            )
            || data.roles.as_ref().is_some_and(Vec::is_empty)
            || data.choices.len() > 96
            || data.choices.values().any(|p| {
                p.label.as_ref().is_some_and(|s| {
                    s.trim().is_empty()
                        || s.encode_utf16().count() > 56
                        || s.chars().any(char::is_control)
                })
            })
        {
            return Err(INVALID.into());
        }
        result = Some((file == ACTIVE, data));
    }
    Ok(result)
}

// Legacy markers use the folder name for both saved choices and incoming links.
pub(super) fn pin_identity(dir: &Path, name: &str, new_name: &str) -> Result<()> {
    if let Some((active, mut marker)) = read(dir)? {
        let long_name = marker.label.is_none()
            && marker.target.is_none()
            && new_name.encode_utf16().count() > 56;
        if marker.id.is_none() || long_name {
            marker.id.get_or_insert_with(|| name.to_owned());
            if long_name {
                marker.label = Some(name.to_owned());
            }
            swap_file(
                &dir.join(if active { ACTIVE } else { STORED }),
                json!(marker).to_string().as_bytes(),
            )?;
        }
    }
    Ok(())
}

fn state(active: bool, marker: &Marker) -> Value {
    json!({"active": active, "marker": marker})
}

fn markers<'a>(dir: &Path, mods: &'a List) -> (Value, HashMap<UniCase<String>, &'a str>) {
    let mut markers = json!({});
    let mut owners = HashMap::new();
    for item in &mods.mods {
        match read(&dir.join(&item.id)) {
            Ok(Some((active, marker))) => {
                markers[&item.id] = state(active, &marker);
                if active && marker.target.is_none() {
                    let key = UniCase::new(marker.key(&item.id).to_owned());
                    owners.entry(key).or_insert_with(Vec::new).push(item);
                }
            }
            Ok(None) => (),
            Err(_) => markers[&item.id] = json!({"invalid":true}),
        }
    }
    // Keep a single disabled target visible. With legacy duplicates, only the
    // enabled pack can own the link, and load order must never break a tie.
    let targets = owners
        .into_iter()
        .filter_map(|(key, packs)| {
            let mut choices = packs.iter().filter(|p| packs.len() == 1 || p.enabled);
            let owner = choices.next()?;
            choices.next().is_none().then_some((key, owner.id.as_str()))
        })
        .collect();
    (markers, targets)
}

pub(crate) fn listing(local: &Path, install: Option<&Installation>) -> Result<Value> {
    let mods = list(local).map_err(|e| e.to_string())?;
    let mut data = json!(mods);
    data["variant_support"] =
        json!(install.is_some_and(|game| game.files.contains_key("variant-codec")));
    data["variants"] = json!({});
    data["variant_targets"] = json!({});
    if !mods.mods.is_empty() {
        let (entries, targets) = markers(&checked_folder(local, false)?, &mods);
        for item in &mods.mods {
            if let Some(target) = entries[&item.id]["marker"]["target"].as_str() {
                if let Some(pack) = targets.get(&UniCase::new(target.to_owned())) {
                    data["variant_targets"][&item.id] = json!(pack);
                }
            }
        }
        data["variants"] = entries;
    }
    Ok(data)
}

pub(crate) fn command(root: &Path) -> Command {
    let mut command = Command::new(crate::setup::local_python(root));
    command
        .args(["-B", "-s", "-E", "-X", "utf8"])
        .arg(root.join("toolchain/variant_catalog.py"));
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000);
    }
    command
}

#[derive(Deserialize, Serialize)]
struct Link {
    pack: String,
    driver: String,
    name: String,
    roles: Vec<String>,
}

#[derive(Deserialize, Serialize)]
struct DriverChoice {
    id: String,
    base: String,
    status: String,
    name: Option<String>,
    portraits: Vec<String>,
    preview: Option<String>,
}

#[derive(Deserialize, Serialize)]
struct Options {
    drivers: BTreeMap<String, String>,
    choices: Vec<DriverChoice>,
    distinct_models: bool,
    parts: Vec<String>,
    links: Vec<Link>,
    extra: bool,
}

fn inspect(
    root: &Path,
    local: &Path,
    install: &Installation,
    language: &str,
    name: &str,
    labels: &[&str],
    mods: &List,
) -> Result<Options> {
    let dir = folder(local);
    let codec = install.files.get("variant-codec").ok_or(UNAVAILABLE)?;
    verify(codec)?;
    let (_, owners) = markers(&dir, mods);
    let owners: HashSet<_> = owners.into_values().collect();
    let targets = mods
        .mods
        .iter()
        .filter(|item| item.id != name && owners.contains(item.id.as_str()));
    let output = command(root)
        .arg("--inspect")
        .arg(local)
        .arg(install.data_root.join("extracted/romfs"))
        .arg(&codec.path)
        .arg(language)
        .arg(name)
        .arg(json!(labels).to_string())
        .args(targets.map(|m| &m.id))
        .output()
        .map_err(|e| e.to_string())?;
    if output.status.code() == Some(3) {
        return Err(BAD_LABEL.into());
    }
    if !output.status.success() {
        return Err(
            "Não foi possível analisar este mod. Confira os arquivos e a preparação do jogo."
                .into(),
        );
    }
    serde_json::from_slice(&output.stdout).map_err(|e| e.to_string())
}

fn update(
    dir: &Path,
    name: &str,
    mut marker: Marker,
    options: &Options,
    change: &Value,
    preferences: Option<Preferences>,
) -> Result<Marker> {
    match change["mode"].as_str() {
        Some("variant") if !options.drivers.is_empty() || !options.parts.is_empty() => {
            let title = change["label"].as_str().ok_or(INCOMPATIBLE)?.trim();
            if let Some(mut edits) = preferences {
                // Require the same selectable rows we just inspected. Preserve overrides for
                // unavailable costumes so that updating a pack cannot discard those edits.
                let mut selected = false;
                for choice in options.choices.iter().filter(|c| c.status == "active") {
                    let pref = edits.remove(&choice.id).ok_or(INCOMPATIBLE)?;
                    selected |= !pref.disabled;
                    if pref.disabled || pref.label.is_some() {
                        marker.choices.insert(choice.id.clone(), pref);
                    } else {
                        marker.choices.remove(&choice.id);
                    }
                }
                if !edits.is_empty() || (!selected && options.parts.is_empty()) {
                    return Err(INCOMPATIBLE.into());
                }
            }
            marker.label = (!title.is_empty()).then(|| title.to_owned());
            marker.target = None;
            marker.driver = None;
            marker.roles = None;
        }
        Some("link") => {
            let link = options
                .links
                .iter()
                .find(|l| change["target"] == l.pack && change["driver"] == l.driver)
                .ok_or(INCOMPATIBLE)?;
            let Some((true, target)) = read(&dir.join(&link.pack))? else {
                return Err(INCOMPATIBLE.into());
            };
            let roles = change["roles"].as_array().ok_or(INCOMPATIBLE)?;
            let selected: Vec<_> = link
                .roles
                .iter()
                .filter(|r| roles.iter().any(|v| v == *r))
                .cloned()
                .collect();
            if selected.is_empty()
                || selected.len() != roles.len()
                || target.target.is_some()
                || link.pack == name
            {
                return Err(INCOMPATIBLE.into());
            }
            marker.target = Some(target.key(&link.pack).to_owned());
            marker.driver = Some(link.driver.clone());
            marker.roles = Some(selected);
        }
        _ => return Err(INCOMPATIBLE.into()),
    }
    marker.id.get_or_insert_with(|| name.to_owned());
    Ok(marker)
}

pub(crate) fn manage(
    root: &Path,
    local: &Path,
    install: Option<&Installation>,
    language: &str,
    change: &Value,
) -> Result<Value> {
    let dir = checked_folder(local, false)?;
    let mods = list(local).map_err(|e| e.to_string())?;
    let name = change["id"]
        .as_str()
        .filter(|id| mods.mods.iter().any(|m| m.id == *id))
        .ok_or("Mod RomFS não encontrado.")?;
    let pack = dir.join(name);
    let current = read(&pack)?;
    if let Some(previous) = change.get("previous") {
        let actual = current
            .as_ref()
            .map(|(active, marker)| state(*active, marker))
            .unwrap_or(Value::Null);
        if previous != &actual {
            return Err("O mod mudou. Atualize a lista e tente novamente.".into());
        }
    }
    let live = pack.join(ACTIVE);
    let stored = pack.join(STORED);
    if change["action"] == "configure" && change["mode"] == "replacement" {
        if matches!(current, Some((true, _))) {
            // Keep preferences and links available if the user later switches back.
            fs::rename(live, stored).map_err(|e| e.to_string())?;
        }
    } else {
        let mut labels = Vec::new();
        let mut preferences = None;
        if change["mode"] == "variant" {
            let title = change["label"].as_str().ok_or(INCOMPATIBLE)?.trim();
            labels.push(if title.is_empty() { name } else { title });
            if let Some(edits) = change.get("choices") {
                let parsed: Preferences =
                    serde_json::from_value(edits.clone()).map_err(|_| INCOMPATIBLE)?;
                if parsed.len() > 96 {
                    return Err(INCOMPATIBLE.into());
                }
                preferences = Some(parsed);
                labels.extend(
                    preferences
                        .iter()
                        .flat_map(|p| p.values())
                        .filter_map(|p| p.label.as_deref()),
                );
            }
            if labels.iter().any(|s| {
                s.trim().is_empty()
                    || s.encode_utf16().count() > 56
                    || s.chars().any(char::is_control)
            }) {
                return Err(BAD_LABEL.into());
            }
        }
        let options = inspect(
            root,
            local,
            install.ok_or(UNAVAILABLE)?,
            language,
            name,
            &labels,
            &mods,
        )?;
        if change["action"] == "inspect" {
            return Ok(json!(options));
        }
        let restore = matches!(current, Some((false, _)));
        let new = current.is_none();
        let mut marker = update(
            &dir,
            name,
            current.map(|(_, m)| m).unwrap_or_default(),
            &options,
            change,
            preferences,
        )?;
        marker.reserve_id(&dir, &mods, name, new)?;
        let encoded = serde_json::to_vec(&marker).map_err(|_| INVALID)?;
        if encoded.len() > MAX_MARKER as usize {
            return Err(INVALID.into());
        }
        swap_file(if restore { &stored } else { &live }, &encoded)?;
        if restore {
            fs::rename(stored, live).map_err(|e| e.to_string())?;
        }
    }
    listing(local, install)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn driver_edits_require_the_same_active_costumes_and_keep_pack_identity() {
        let options: Options = serde_json::from_value(json!({
            "drivers":{"Yoshi":"Yoshi"},"parts":[],"links":[],"extra":false,"distinct_models":false,
            "choices":[
                {"id":"Yoshi:0","base":"Yoshi","status":"active","portraits":[]},
                {"id":"Yoshi:1","base":"Red Yoshi","status":"active","portraits":["Chara"]},
                {"id":"SplatoonGirl","base":"Inkling Girl","status":"requires paired kart","portraits":[]}
            ]
        })).unwrap();
        let save = |marker, edits: Value| {
            update(
                Path::new("."),
                "Folder",
                marker,
                &options,
                &json!({"mode":"variant","label":""}),
                Some(serde_json::from_value(edits).unwrap()),
            )
        };
        let marker =
            serde_json::from_value(json!({"id":"kept","choices":{"Luigi":{"label":"Later"}}}))
                .unwrap();
        let changed = save(
            marker,
            json!({"Yoshi:0":{"disabled":true},"Yoshi:1":{"label":"Nova"}}),
        )
        .unwrap();
        assert_eq!(changed.key("Folder"), "kept");
        assert_eq!(
            json!(changed)["choices"],
            json!({
                "Yoshi:0":{"disabled":true},"Yoshi:1":{"label":"Nova"},"Luigi":{"label":"Later"}
            })
        );
        let reset = save(changed, json!({"Yoshi:0":{},"Yoshi:1":{}})).unwrap();
        assert_eq!(json!(reset)["choices"], json!({"Luigi":{"label":"Later"}}));
        for stale in [
            json!({"Yoshi:0":{}}),
            json!({"Yoshi:0":{},"Yoshi:1":{},"SplatoonGirl":{}}),
            json!({"Yoshi:0":{"disabled":true},"Yoshi:1":{"disabled":true}}),
        ] {
            assert!(save(Marker::default(), stale).is_err());
        }
        assert!(
            serde_json::from_value::<Preferences>(json!({"Yoshi:1":{"file":"other"}})).is_err()
        );
    }

    #[test]
    fn unicode_ids_keep_links_and_reserve_disabled_packs() {
        let base = std::env::temp_dir().join(format!("mk8-variant-ids-{}", std::process::id()));
        let dir = folder(&base);
        for name in ["Strasse", "Icons", "Renamed"] {
            fs::create_dir_all(dir.join(name).join("romfs")).unwrap();
        }
        fs::write(dir.join("mods.ini"), "Strasse=1\nIcons=1\nRenamed=0\n").unwrap();
        let original = dir.join("Renamed");
        fs::write(original.join(ACTIVE), r#"{"id":"Straße"}"#).unwrap();
        fs::write(
            dir.join("Icons").join(ACTIVE),
            r#"{"target":"STRASSE","driver":"Luigi","roles":["Chara"]}"#,
        )
        .unwrap();
        let data = listing(&base, None).unwrap();
        assert_eq!(data["variant_targets"]["Icons"], "Renamed");
        assert_eq!(data["variants"]["Renamed"]["marker"]["id"], "Straße");
        // Older launchers could save both IDs. A disabled pack must not steal a live link.
        fs::write(dir.join("Strasse").join(ACTIVE), "{}").unwrap();
        assert_eq!(
            listing(&base, None).unwrap()["variant_targets"]["Icons"],
            "Strasse"
        );
        fs::write(dir.join("mods.ini"), "Strasse=1\nIcons=1\nRenamed=1\n").unwrap();
        assert_eq!(listing(&base, None).unwrap()["variant_targets"], json!({}));
        fs::write(dir.join("mods.ini"), "Strasse=0\nIcons=1\nRenamed=1\n").unwrap();
        assert_eq!(
            listing(&base, None).unwrap()["variant_targets"]["Icons"],
            "Renamed"
        );
        fs::remove_file(dir.join("Strasse").join(ACTIVE)).unwrap();
        fs::rename(original.join(ACTIVE), original.join(STORED)).unwrap();
        assert_eq!(listing(&base, None).unwrap()["variant_targets"], json!({}));
        let mods = list(&base).unwrap();
        let mut marker = Marker::default();
        assert!(marker.reserve_id(&dir, &mods, "Strasse", false).is_err());
        marker.reserve_id(&dir, &mods, "Strasse", true).unwrap();
        assert!(marker.key("Strasse").starts_with("variant-"));
        marker.reserve_id(&dir, &mods, "Strasse", false).unwrap();
        fs::remove_dir_all(base).unwrap();
    }

    #[test]
    fn preserve_identity_and_require_a_live_compatible_target() {
        let base = std::env::temp_dir().join(format!("mk8-variant-test-{}", std::process::id()));
        let dir = folder(&base);
        let pack = dir.join("A");
        fs::create_dir_all(pack.join("romfs")).unwrap();
        fs::write(dir.join("mods.ini"), "A=1\n").unwrap();
        fs::write(pack.join(ACTIVE), "{}").unwrap();
        pin_identity(&pack, "A", &"x".repeat(57)).unwrap();
        let current = listing(&base, None).unwrap();
        assert_eq!(
            current["variants"]["A"]["marker"],
            json!({"id":"A","label":"A"})
        );
        assert_eq!(current["variant_support"], false);
        let options = Options {
            drivers: Default::default(),
            choices: vec![],
            distinct_models: false,
            parts: vec![],
            extra: true,
            links: vec![Link {
                pack: "A".into(),
                driver: "Luigi".into(),
                name: "Luigi".into(),
                roles: vec!["Driver".into(), "Chara".into()],
            }],
        };
        let mut link = json!({"mode":"link","driver":"Luigi","target":"A","roles":["Chara"]});
        let attach = |v: &Value| update(&dir, "Art", Marker::default(), &options, v, None);
        let linked = attach(&link).unwrap();
        assert_eq!(linked.target.as_deref(), Some("A"));
        assert_eq!(linked.roles.unwrap(), ["Chara"]);
        for bad in [json!([]), json!(["Driver", "Driver"]), json!(["MapChara"])] {
            link["roles"] = bad;
            assert!(attach(&link).is_err());
        }
        link["roles"] = json!(["Driver"]);
        let mut change =
            json!({"action":"configure","mode":"replacement","id":"A","previous":null});
        let edit = |v: &Value| manage(&base, &base, None, "en", v);
        assert!(edit(&change).is_err());
        change["previous"] = current["variants"]["A"].clone();
        let after = edit(&change).unwrap();
        assert_eq!(after["variants"]["A"]["active"], false);
        assert!(pack.join(STORED).is_file());
        assert!(!pack.join(ACTIVE).exists());
        assert_eq!(fs::read(dir.join("mods.ini")).unwrap(), b"A=1\n");
        assert!(attach(&link).is_err());
        assert!(edit(&change).is_err());
        fs::write(pack.join(ACTIVE), "{}").unwrap();
        assert!(read(&pack).is_err());
        assert_eq!(
            listing(&base, None).unwrap()["variants"]["A"]["invalid"],
            true
        );
        assert!(edit(&json!({"action":"configure","id":"../A","mode":"replacement"})).is_err());
        fs::remove_dir_all(base).unwrap();
    }
}
