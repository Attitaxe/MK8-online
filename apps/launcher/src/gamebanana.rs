//! GameBanana API v11. Only public MK8 Deluxe listings and scanned archives.
use crate::server::api_response;
use md5::{Digest, Md5};
use mk8_manifest::Result;
use serde::Deserialize;
use serde_json::{json, Value};
use std::{
    fs::{self, File},
    io::{self, Read, Write},
    num::NonZeroU32 as Id,
    path::{Path, PathBuf},
    process::{Child, ChildStdout, Command, Stdio},
    sync::{
        atomic::{AtomicBool, AtomicU64, Ordering::Relaxed},
        Arc, Mutex, Weak,
    },
    thread,
};

const GAME: u64 = 6507;
const API: &str = "https://gamebanana.com/apiv11";
const MAX_RESPONSE: u64 = 4 << 20;
const INVALID: &str = "Resposta inválida do GameBanana.";
const NETWORK: &str = "Não foi possível acessar o GameBanana. Tente novamente.";
const UNAVAILABLE: &str = "Este arquivo não está disponível para download.";
const STORAGE: &str = "Não foi possível salvar o arquivo do GameBanana.";
const MISMATCH: &str = "O tamanho ou a soma de verificação do arquivo não confere.";
const CANCELLED: &str = "Download cancelado.";

#[derive(Clone, Copy, Deserialize)]
enum Kind {
    Mod,
    Sound,
}

impl Kind {
    fn model(self) -> &'static str {
        match self {
            Self::Mod => "Mod",
            Self::Sound => "Sound",
        }
    }

    fn section(self) -> &'static str {
        match self {
            Self::Mod => "mods",
            Self::Sound => "sounds",
        }
    }
}

#[derive(Deserialize)]
#[serde(tag = "action", rename_all = "lowercase", deny_unknown_fields)]
enum Request {
    Courses,
    Categories {
        kind: Kind,
        parent: Option<Id>,
    },
    Browse {
        kind: Kind,
        category: Option<Id>,
        page: Id,
        search: String,
        sort: String,
    },
    Files {
        kind: Kind,
        id: Id,
    },
    Download {
        kind: Kind,
        id: Id,
        file: Id,
    },
    Source {
        kind: Kind,
        id: Id,
    },
    Progress,
    Cancel,
}

#[derive(Default)]
pub struct Browser {
    workers: Vec<thread::JoinHandle<()>>,
    download: Weak<Transfer>,
}

#[derive(Default)]
struct Transfer {
    bytes: AtomicU64,
    cancelled: AtomicBool,
    active: Mutex<Option<Child>>,
}

impl Browser {
    pub fn handle(&mut self, req: tiny_http::Request, local: &Path, body: &str) {
        let Ok(action) = serde_json::from_str::<Request>(body) else {
            return api_response(req, Err("Pedido inválido para o GameBanana.".into()));
        };
        if matches!(action, Request::Progress | Request::Cancel) {
            let bytes = self.download.upgrade().map(|d| {
                if matches!(action, Request::Cancel) {
                    d.cancel();
                }
                d.bytes.load(Relaxed)
            });
            return api_response(req, Ok(json!(bytes)));
        }
        // Never hold up the launcher's game supervision or status polling on HTTP.
        self.workers.retain(|job| !job.is_finished());
        if self.workers.len() >= 5
            || (matches!(action, Request::Download { .. }) && self.download.upgrade().is_some())
        {
            return api_response(
                req,
                Err("GameBanana ocupado. Aguarde e tente novamente.".into()),
            );
        }
        let transfer = Arc::new(Transfer::default());
        if matches!(action, Request::Download { .. }) {
            self.download = Arc::downgrade(&transfer);
        }
        let local = local.to_owned();
        self.workers.push(thread::spawn(move || {
            let reply = action.run(&local, &transfer);
            drop(transfer);
            api_response(req, reply)
        }));
    }
}

impl Request {
    fn run(self, local: &Path, transfer: &Transfer) -> Result<Value> {
        match self {
            Self::Courses => Ok(json!(crate::courses::COURSES.as_slice())),
            Self::Categories { kind, parent } => {
                let scope = parent.map_or_else(
                    || format!("_idGameRow={GAME}"),
                    |id| format!("_idCategoryRow={id}"),
                );
                let data = transfer.fetch(&format!(
                    "{}/Categories?{scope}&_sSort=a_to_z&_bShowEmpty=false",
                    kind.model()
                ))?;
                let rows = data.as_array().ok_or(INVALID)?;
                let categories = rows
                    .iter()
                    .filter(|c| {
                        c["_bIsObsolete"] != true && c["_idRow"].is_u64() && c["_sName"].is_string()
                    })
                    .map(|c| {
                        json!({
                            "id": c["_idRow"], "name": c["_sName"], "children": c["_nCategoryCount"]
                        })
                    })
                    .collect();
                Ok(Value::Array(categories))
            }
            Self::Browse {
                kind,
                category,
                page,
                search,
                sort,
            } => {
                let data = transfer.fetch(&index(kind, category, page, &search, &sort)?)?;
                listings(&data)
            }
            Self::Files { kind, id } => {
                let data = details(kind, id, transfer)?;
                let files = data["_aFiles"]
                    .as_array()
                    .into_iter()
                    .flatten()
                    .filter(|f| f["_bIsArchived"] != true)
                    .map(|f| {
                        json!({
                            "id": f["_idRow"], "name": f["_sFile"], "size": f["_nFilesize"],
                            "description": f["_sDescription"], "blocked": blocked(f)
                        })
                    })
                    .collect::<Vec<_>>();
                Ok(json!({"description":data["_sDescription"],"files":files}))
            }
            Self::Download { kind, id, file } => {
                let data = details(kind, id, transfer)?;
                let row = data["_aFiles"]
                    .as_array()
                    .into_iter()
                    .flatten()
                    .find(|f| f["_idRow"] == file.get() && blocked(f).is_none())
                    .ok_or(UNAVAILABLE)?;
                download(local, kind, file, row, transfer)
            }
            Self::Source { kind, id } => {
                crate::server::open_url(&format!(
                    "https://gamebanana.com/{}/{id}",
                    kind.section()
                ))?;
                Ok(Value::Null)
            }
            Self::Progress | Self::Cancel => unreachable!(),
        }
    }
}

fn index(kind: Kind, category: Option<Id>, page: Id, search: &str, sort: &str) -> Result<String> {
    let search = search.trim();
    if search.chars().count() > 100
        || search.chars().any(char::is_control)
        || !matches!(
            sort,
            "Newest" | "MostLiked" | "MostDownloaded" | "LatestUpdated"
        )
    {
        return Err("Pesquisa inválida no GameBanana.".into());
    }
    let mut url = tauri::Url::parse(API).unwrap();
    let mut params = url.query_pairs_mut();
    params.append_pair("_aFilters[Generic_Game]", &GAME.to_string());
    if let Some(id) = category {
        params.append_pair("_aFilters[Generic_Category]", &id.to_string());
    }
    if !search.is_empty() {
        params.append_pair("_aFilters[Generic_Name]", &format!("contains,{search}"));
    }
    drop(params);
    Ok(format!(
        "{}/Index?{}&_sSort=Generic_{sort}&_nPage={page}&_nPerpage=12",
        kind.model(),
        url.query().unwrap()
    ))
}

fn thumbnail(row: &Value) -> Option<String> {
    let image = &row["_aPreviewMedia"]["_aImages"][0];
    let base = image["_sBaseUrl"].as_str()?;
    let file = image["_sFile530"]
        .as_str()
        .or_else(|| image["_sFile220"].as_str())?;
    (matches!(
        base,
        "https://images.gamebanana.com/img/ss/mods" | "https://images.gamebanana.com/img/ss/sounds"
    ) && file
        .bytes()
        .all(|c| c.is_ascii_alphanumeric() || b"-_.".contains(&c))
        && matches!(
            file.rsplit('.').next(),
            Some("jpg" | "png" | "webp" | "jpeg")
        ))
    .then(|| format!("{base}/{file}"))
}

fn visible(row: &Value) -> bool {
    row["_aGame"]["_idRow"] == GAME
        && row["_sInitialVisibility"] == "show"
        && row["_bIsObsolete"] != true
        && row["_bIsPrivate"] != true
        && row["_bIsTrashed"] != true
        && row["_bIsWithheld"] != true
}

fn listings(data: &Value) -> Result<Value> {
    let rows = data["_aRecords"].as_array().ok_or(INVALID)?;
    let meta = &data["_aMetadata"];
    let total = meta["_nRecordCount"].as_u64().ok_or(INVALID)?;
    let per_page = meta["_nPerpage"]
        .as_u64()
        .filter(|&p| p > 0)
        .ok_or(INVALID)?;
    let items = rows
        .iter()
        .filter(|r| {
            visible(r)
                && r["_idRow"].is_u64()
                && r["_sName"].is_string()
                && r["_bHasContentRatings"] == false
        })
        .map(|r| {
            let category = r["_aSubCategory"]["_sName"]
                .as_str()
                .or_else(|| r["_aRootCategory"]["_sName"].as_str());
            json!({
                "id": r["_idRow"], "name": r["_sName"], "image": thumbnail(r),
                "author": r["_aSubmitter"]["_sName"], "likes": r["_nLikeCount"],
                "category": category
            })
        })
        .collect::<Vec<_>>();
    Ok(json!({"items":items, "pages":total.div_ceil(per_page), "count":total}))
}

fn details(kind: Kind, id: Id, transfer: &Transfer) -> Result<Value> {
    // The property endpoint omits visibility. Recheck the public profile on every download.
    let data = transfer.fetch(&format!("{}/{id}/ProfilePage", kind.model()))?;
    if !visible(&data) || data["_idRow"] != id.get() {
        return Err(UNAVAILABLE.into());
    }
    Ok(data)
}

fn curl(url: &str, max: u64, timeout: &str) -> Command {
    let mut cmd = crate::update::curl();
    cmd.args([
        "--no-location",
        "--globoff",
        "--connect-timeout",
        "8",
        "--max-time",
        timeout,
        "--max-filesize",
        &max.to_string(),
        "--url",
        url,
    ]);
    cmd
}

impl Transfer {
    fn cancel(&self) {
        self.cancelled.store(true, Relaxed);
        // Interrupt a blocked read even if the mirror hasn't sent the first byte.
        if let Some(child) = self.active.lock().unwrap().as_mut() {
            let _ = child.kill();
        }
    }

    fn run<T>(
        &self,
        command: &mut Command,
        consume: impl FnOnce(ChildStdout) -> Result<T>,
    ) -> Result<T> {
        let stdout = {
            let mut active = self.active.lock().unwrap();
            if self.cancelled.load(Relaxed) {
                return Err(CANCELLED.into());
            }
            let mut child = command
                .stderr(Stdio::null())
                .stdout(Stdio::piped())
                .spawn()
                .map_err(|_| "Não foi possível iniciar o cliente HTTPS (curl).")?;
            let stdout = child.stdout.take().unwrap();
            *active = Some(child);
            stdout
        };
        let result = consume(stdout);
        let mut child = self.active.lock().unwrap().take().unwrap();
        if result.is_err() {
            let _ = child.kill();
        }
        let status = child.wait().map_err(|_| NETWORK)?;
        if self.cancelled.load(Relaxed) {
            return Err(CANCELLED.into());
        }
        // HTTP failures and timeouts can also leave a short body.
        if !status.success() && (result.is_ok() || matches!(status.code(), Some(22 | 28))) {
            return Err(NETWORK.into());
        }
        result
    }

    fn response(&self, command: &mut Command) -> Result<Vec<u8>> {
        self.run(command, |source| {
            let mut data = Vec::new();
            source
                .take(MAX_RESPONSE + 1)
                .read_to_end(&mut data)
                .map_err(|_| NETWORK)?;
            if data.len() as u64 > MAX_RESPONSE {
                return Err(INVALID.into());
            }
            Ok(data)
        })
    }

    fn fetch(&self, path: &str) -> Result<Value> {
        let bytes = self.response(&mut curl(&format!("{API}/{path}"), MAX_RESPONSE, "25"))?;
        serde_json::from_slice(&bytes).map_err(|_| INVALID.into())
    }
}

fn blocked(f: &Value) -> Option<&'static str> {
    let name = f["_sFile"]
        .as_str()
        .unwrap_or_default()
        .to_ascii_lowercase();
    if ![".zip", ".rar", ".7z"]
        .iter()
        .any(|ext| name.ends_with(ext))
    {
        return Some("format");
    }
    if f["_sAvState"] != "done"
        || f["_sAvResult"] != "clean"
        || f["_sAnalysisState"] != "done"
        || f["_sAnalysisResult"] != "ok"
    {
        return Some("scan");
    }
    if f["_bIsArchived"] != false
        || !f["_idRow"]
            .as_u64()
            .is_some_and(|n| n > 0 && n <= u64::from(u32::MAX))
        || !f["_nFilesize"]
            .as_u64()
            .is_some_and(|n| n > 0 && n <= 4 << 30)
        || !f["_sMd5Checksum"]
            .as_str()
            .is_some_and(|s| s.len() == 32 && s.bytes().all(|c| c.is_ascii_hexdigit()))
    {
        return Some("invalid");
    }
    None
}

pub fn folder(local: &Path) -> Result<PathBuf> {
    let dir = local.join("gamebanana");
    if let Err(err) = fs::create_dir(&dir) {
        if err.kind() != io::ErrorKind::AlreadyExists {
            return Err(STORAGE.into());
        }
    }
    let meta = dir.symlink_metadata().map_err(|_| STORAGE)?;
    if !meta.is_dir() || crate::romfs_mods::is_link(&meta) {
        return Err(STORAGE.into());
    }
    Ok(dir)
}

fn filename(file: Id, name: &str) -> String {
    let (stem, ext) = name.rsplit_once('.').unwrap();
    let stem: String = stem
        .chars()
        .map(|c| {
            if c.is_alphanumeric() || matches!(c, '-' | '_') {
                c
            } else {
                '_'
            }
        })
        .take(52)
        .collect();
    format!("{file}-{stem}.{}", ext.to_ascii_lowercase())
}

fn allowed_cdn(url: &str, kind: Kind) -> bool {
    let Some((host, file)) = url
        .strip_prefix("https://")
        .and_then(|s| s.split_once(&format!(".gamebanana.com/{}/", kind.section())))
    else {
        return false;
    };
    (host == "files"
        || host
            .strip_prefix("filecache")
            .is_some_and(|n| !n.is_empty() && n.bytes().all(|c| c.is_ascii_digit())))
        && !file.is_empty()
        && !file.contains(['/', '\\', '?', '#'])
        && !file.chars().any(char::is_control)
}

// The download endpoint redirects to files, which may select a numbered mirror.
fn mirror(kind: Kind, file: Id, transfer: &Transfer) -> Result<String> {
    let mut url = format!("https://gamebanana.com/dl/{file}");
    let null = if cfg!(windows) { "NUL" } else { "/dev/null" };
    for _ in 0..3 {
        let redirect = transfer.response(curl(&url, 4 << 30, "20").args([
            "--head",
            "--output",
            null,
            "--write-out",
            "%{redirect_url}",
        ]))?;
        if redirect.is_empty() {
            return if allowed_cdn(&url, kind) {
                Ok(url)
            } else {
                Err(UNAVAILABLE.into())
            };
        }
        url = String::from_utf8(redirect).map_err(|_| INVALID)?;
        if !allowed_cdn(&url, kind) {
            break;
        }
    }
    Err(UNAVAILABLE.into())
}

fn download(local: &Path, kind: Kind, file: Id, row: &Value, transfer: &Transfer) -> Result<Value> {
    let size = row["_nFilesize"].as_u64().ok_or(INVALID)?;
    let digest = row["_sMd5Checksum"].as_str().ok_or(INVALID)?;
    let dir = folder(local)?;
    let target = dir.join(filename(file, row["_sFile"].as_str().ok_or(INVALID)?));
    if let Ok(meta) = target.symlink_metadata() {
        if meta.is_file() && !crate::romfs_mods::is_link(&meta) && meta.len() == size {
            let existing = File::open(&target).map_err(|_| STORAGE)?;
            match verify(existing, io::sink(), size, digest, transfer) {
                Ok(()) => return Ok(json!({"path":target})),
                Err(err) if err != MISMATCH => return Err(err),
                _ => (),
            }
        }
        return Err(
            "Já existe um arquivo diferente com esse nome. Verifique a pasta de downloads.".into(),
        );
    }
    if crate::installer::free_gib(&dir)
        .is_none_or(|free| free < 4.0 + size as f64 / (1u64 << 30) as f64)
    {
        return Err("É preciso manter 4 GiB livres após o download.".into());
    }
    let url = mirror(kind, file, transfer)?;
    let temp = dir.join(format!(".{file}-{:016x}.part", rand::random::<u64>()));
    let out = File::create_new(&temp).map_err(|_| STORAGE)?;
    let result = transfer
        .run(
            curl(&url, size, "1800").args(["--speed-time", "20", "--speed-limit", "256"]),
            |src| verify(src, out, size, digest, transfer),
        )
        // Publish only verified bytes. A concurrent download must not replace an existing file.
        .and_then(|()| fs::hard_link(&temp, &target).map_err(|_| STORAGE.to_string()));
    let _ = fs::remove_file(temp);
    result?;
    Ok(json!({"path":target}))
}

fn verify(
    mut src: impl Read,
    mut out: impl Write,
    size: u64,
    digest: &str,
    transfer: &Transfer,
) -> Result<()> {
    let mut buf = [0u8; 65536];
    let mut hash = Md5::new();
    let mut count = 0;
    loop {
        if transfer.cancelled.load(Relaxed) {
            return Err(CANCELLED.into());
        }
        let n = src.read(&mut buf).map_err(|_| NETWORK)?;
        if n == 0 {
            break;
        }
        count += n as u64;
        if count > size {
            return Err(MISMATCH.into());
        }
        hash.update(&buf[..n]);
        out.write_all(&buf[..n]).map_err(|_| STORAGE)?;
        transfer.bytes.store(count, Relaxed);
    }
    if count != size || !format!("{:x}", hash.finalize()).eq_ignore_ascii_case(digest) {
        return Err(MISMATCH.into());
    }
    out.flush().map_err(|_| STORAGE.into())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn browse_is_scoped_and_escapes_the_title_as_one_filter() {
        let title = " Pão & Star + 1 #2 ";
        let path = index(
            Kind::Sound,
            Id::new(40),
            Id::new(2).unwrap(),
            title,
            "MostLiked",
        )
        .unwrap();
        let url = tauri::Url::parse(&format!("{API}/{path}")).unwrap();
        let params: std::collections::HashMap<_, _> = url.query_pairs().collect();
        assert_eq!(url.path(), "/apiv11/Sound/Index");
        assert_eq!(params["_aFilters[Generic_Game]"], "6507");
        assert_eq!(params["_aFilters[Generic_Category]"], "40");
        assert_eq!(
            params["_aFilters[Generic_Name]"],
            "contains,Pão & Star + 1 #2"
        );
        assert_eq!(params["_nPage"], "2");
        assert_eq!(params["_sSort"], "Generic_MostLiked");
        assert!(index(Kind::Mod, None, Id::new(1).unwrap(), "", "unknown").is_err());
        for request in [
            json!({"action":"download","kind":"Mod","id":1,"file":0}),
            json!({"action":"download","kind":"Other","id":1,"file":2}),
            json!({"action":"download","kind":"Mod","id":1,"file":2,"url":"test"}),
            json!({"action":"download","kind":"Mod","id":1,"file":2,"path":"test"}),
        ] {
            assert!(serde_json::from_value::<Request>(request).is_err());
        }
    }

    #[test]
    fn only_visible_mk8_listings_and_official_previews() {
        let mut item = json!({"_idRow":9,"_sName":"Test","_aGame":{"_idRow":GAME},
            "_bHasContentRatings":false,"_sInitialVisibility":"show","_aRootCategory":{"_sName":"Skins"},
            "_aSubCategory":{"_sName":"Mario"},"_aPreviewMedia":{"_aImages":[
                {"_sBaseUrl":"https://images.gamebanana.com/img/ss/mods","_sFile220":"preview.jpg"}]}});
        let mut input =
            json!({"_aMetadata":{"_nRecordCount":13,"_nPerpage":12},"_aRecords":[item]});
        let data = listings(&input).unwrap();
        assert_eq!(data["pages"], 2);
        assert_eq!(data["items"][0]["category"], "Mario");
        assert_eq!(
            data["items"][0]["image"],
            "https://images.gamebanana.com/img/ss/mods/preview.jpg"
        );
        item["_aPreviewMedia"]["_aImages"][0]["_sBaseUrl"] = json!("https://example.org");
        assert!(thumbnail(&item).is_none());
        for (key, bad) in [
            ("_aGame", json!({"_idRow":1})),
            ("_bHasContentRatings", json!(true)),
            ("_sInitialVisibility", json!("hide")),
            ("_bIsObsolete", json!(true)),
            ("_bIsWithheld", json!(true)),
            ("_bIsTrashed", json!(true)),
            ("_bIsPrivate", json!(true)),
        ] {
            input["_aRecords"][0] = item.clone();
            input["_aRecords"][0][key] = bad;
            assert_eq!(listings(&input).unwrap()["items"], json!([]));
        }
        input["_aMetadata"]["_nPerpage"] = json!(0);
        assert!(listings(&input).is_err());
    }

    fn file() -> Value {
        json!({"_sFile":"folder/My mod.ZIP","_idRow":42,"_nFilesize":3,"_sMd5Checksum":"900150983cd24fb0d6963f7d28e17f72",
            "_sAvState":"done","_sAvResult":"clean","_sAnalysisState":"done","_sAnalysisResult":"ok","_bIsArchived":false})
    }

    #[test]
    fn archive_requirements_and_mirrors_are_checked() {
        for ext in ["ZIP", "rar", "7z"] {
            let mut f = file();
            f["_sFile"] = json!(format!("test.{ext}"));
            assert_eq!(blocked(&f), None);
        }
        for (field, value) in [
            ("_sFile", json!("test.exe")),
            ("_sAvState", json!("pending")),
            ("_sAvResult", Value::Null),
            ("_sAnalysisState", Value::Null),
            ("_sAnalysisResult", json!("blocked")),
            ("_bIsArchived", json!(true)),
            ("_sMd5Checksum", json!("missing")),
            ("_nFilesize", json!(0)),
            ("_nFilesize", json!((4u64 << 30) + 1)),
        ] {
            let mut f = file();
            f[field] = value;
            assert!(blocked(&f).is_some(), "{field}");
        }
        assert!(allowed_cdn(
            "https://files.gamebanana.com/mods/a.7z",
            Kind::Mod
        ));
        assert!(allowed_cdn(
            "https://filecache45.gamebanana.com/sounds/b.zip",
            Kind::Sound
        ));
        for url in [
            "http://files.gamebanana.com/mods/a.zip",
            "https://filecache.gamebanana.com/mods/a.zip",
            "https://files.gamebanana.com/sounds/a.zip",
            "https://files.gamebanana.com.e.invalid/mods/a.zip",
            "https://files.gamebanana.com/mods/../a.zip",
            "https://elsewhere.invalid/mods/a.zip",
        ] {
            assert!(!allowed_cdn(url, Kind::Mod));
        }
        let name = filename(Id::new(42).unwrap(), file()["_sFile"].as_str().unwrap());
        assert_eq!(name, "42-folder_My_mod.zip");
    }

    #[test]
    fn transfer_verifies_size_checksum_and_cancellation() {
        let data = file();
        let checksum = data["_sMd5Checksum"].as_str().unwrap();
        let job = Transfer::default();
        let mut bytes = vec![];
        verify(&b"abc"[..], &mut bytes, 3, checksum, &job).unwrap();
        assert_eq!(bytes, b"abc");
        assert_eq!(job.bytes.load(Relaxed), 3);
        for bad in [&b"ab"[..], b"abd", b"abcd"] {
            assert_eq!(
                verify(bad, io::sink(), 3, checksum, &job).unwrap_err(),
                MISMATCH
            );
        }
        job.cancel();
        assert_eq!(
            verify(&b"abc"[..], io::sink(), 3, checksum, &job).unwrap_err(),
            CANCELLED
        );
    }
}
