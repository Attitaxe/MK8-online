"""Importação local do Booster Course Pass verificado para o perfil MK8 4.0.1."""
import argparse
import hashlib
import os
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time

from build import atomic_json, file_record, sha
from build_lock import exclusive_build
from import_mk8 import CHUNK, HEADER, Entry, entries, ncz_chunks, write_verified_member
from repair import is_link
from storage import GIB, require_space

ROOT = Path(__file__).resolve().parents[1]
TITLE = 0x0100152000023001
APPLICATION = 0x0100152000022000
CONTENTS = {
    "a3e030a30e112d39de059a24f7c80b63.nca": (114688, "a3e030a30e112d39de059a24f7c80b63b40d4975f9bb9382bc51a880d77f4e31"),
    "1fa7f2036e3aabdede91fa1cd78705ca.cnmt.nca": (3584, "1fa7f2036e3aabdede91fa1cd78705ca7e23cb2541654ec923cfda902051af07"),
}
FILES = {
    "contents.dat": (4096, "93f0853a9cdcd28280735faad6a4a04ba9c2ce84b25ca46b632f46e2a6e99b46"),
    "version.txt": (5, "56acd2f85500d246e0851f77035f8b4414a57c4f31735c8f37c9cec0f3739d47"),
}
MANIFEST = struct.Struct("<8sQQIIQQ32s32s")
# Repacked dumps (standard crypto, other dump tools) rename the NCAs. Stage hex-named NCAs whose
# size matches the pinned contents and let the native tool identify them by header; the extracted
# RomFS files stay pinned by FILES.
REPACK_NAME = re.compile(rb"[0-9a-f]{32}(\.cnmt)?\.nc[az]")
REPACK_LIMIT = 16
REPACK_MAX = 64 * 1024**2  # (the Booster Course Pass contents are ~100 KiB; game and update NCAs are far larger)
KNOWN_TITLES = {"0100152000022000": "jogo base", "0100152000022800": "atualização",
                "0100152000023001": "Booster Course Pass"}
TOOL_ERRORS = {
    21: "DLC: o pacote não tem os metadados do Booster Course Pass 0100152000023001. Confira se o arquivo é a DLC "
        "e se o prod.keys é do mesmo console.",
    22: "DLC: o Booster Course Pass do pacote não é a versão v65536 suportada.",
    23: "DLC: o conteúdo do Booster Course Pass não foi encontrado ou está incompleto no pacote.",
}


def regular_path(path):
    for parent in (path, *path.parents):
        if is_link(parent):
            raise ValueError(f"DLC: caminho com link recusado: {parent}")


def validate_files(folder):
    regular_path(folder)
    if {p.name for p in folder.iterdir()} != set(FILES):
        raise ValueError("DLC: conjunto de arquivos inesperado.")
    for name, (size, expected) in FILES.items():
        path = folder / name
        regular_path(path)
        if not path.is_file():
            raise ValueError(f"DLC: arquivo não corresponde ao perfil: {name}")
        actual = path.stat().st_size
        if actual != size:
            raise ValueError(f"DLC: {name} tem {actual} bytes. Esperado: {size} bytes.")
        if sha(path) != expected:
            raise ValueError(f"DLC: o SHA-256 de {name} não corresponde ao perfil.")


def manifest_bytes():
    return MANIFEST.pack(b"MK8DLC1\0", APPLICATION, TITLE, 65536, 1,
                         FILES["contents.dat"][0], FILES["version.txt"][0],
                         bytes.fromhex(FILES["contents.dat"][1]), bytes.fromhex(FILES["version.txt"][1]))


def validate_installation(folder):
    regular_path(folder / "installed.bin")
    if {p.name for p in folder.iterdir()} != {"installed.bin", f"{TITLE:016x}"} or \
            {p.name for p in (folder / f"{TITLE:016x}").iterdir()} != {"romfs"}:
        raise ValueError("DLC: estrutura de instalação inesperada.")
    if (folder / "installed.bin").read_bytes() != manifest_bytes():
        raise ValueError("DLC: manifesto inválido.")
    validate_files(folder / f"{TITLE:016x}/romfs")


def attach(candidate, local):
    """Reaproveita a instalação independente da identidade da build."""
    stable = local / "dlc"
    regular_path(stable)
    legacy = Path(candidate["data_root"]) / "extracted/dlc"
    if not stable.exists() and not legacy.exists() and (local / "candidate.json").is_file():
        previous = json.loads((local / "candidate.json").read_text(encoding="utf-8"))
        legacy = Path(previous["data_root"]) / "extracted/dlc"
    regular_path(legacy)
    if not legacy.resolve().is_relative_to(local.resolve()):
        raise ValueError("DLC: instalação anterior fora da pasta selecionada.")
    if not stable.exists() and legacy.exists():
        validate_installation(legacy)
        require_space(local, 4 * GIB + 2 * 1024**2)
        stage = local / f"dlc-migration-{time.time_ns()}"
        shutil.copytree(legacy, stage)
        validate_installation(stage)
        stage.rename(stable)
    if not stable.exists():
        return
    validate_installation(stable)
    romfs = stable / f"{TITLE:016x}/romfs"
    for label, path in (("dlc-manifest", stable / "installed.bin"), ("dlc-contents", romfs / "contents.dat"),
                        ("dlc-version", romfs / "version.txt")):
        candidate["files"][label] = file_record(path)


def unpacked_size(entry, name):
    """Size of the NCA a member decodes to; None when an NCZ header is unreadable."""
    if name.endswith(b".nca"):
        return entry.size
    entry.pos = HEADER
    head = entry.read(16)
    if len(head) != 16:
        return None
    magic, count = struct.unpack("<8sQ", head)
    if magic != b"NCZSECTN" or not 0 < count <= 64:
        return None
    total = HEADER
    for _ in range(count):
        section = entry.read(64)
        if len(section) != 64:
            return None
        total += struct.unpack_from("<QQ", section)[1]
    return total


def package_titles(index):
    titles = sorted({name[:16].decode() for name in index
                     if name.endswith(b".tik") and re.fullmatch(rb"[0-9a-fA-F]{32}\.tik", name)})
    return ", ".join(f"{title} ({KNOWN_TITLES.get(title.lower(), 'outro título')})" for title in titles)


def log_package_members(index):
    members = sorted((entry.decode("ascii"), index[entry][1]) for entry in index if REPACK_NAME.fullmatch(entry.lower()))
    listing = ", ".join(f"{name} ({size} bytes)" for name, size in members[:32]) or "nenhum"
    if len(members) > 32:
        listing += f" (+{len(members) - 32} omitidos)"
    print(f"DLC: entradas NCA/NCZ no pacote ({len(members)}): {listing}", flush=True)


def stage_member(stream, index, name, size, stage, staged):
    target = stage / (os.fsdecode(name[:-4]) + ".nca")
    if target.exists() or len(staged) >= REPACK_LIMIT:
        raise ValueError("DLC: o NSP/NSZ contém conteúdos repetidos ou demais para o Booster Course Pass.")
    entry = Entry(stream, *index[name])
    pieces = ncz_chunks(entry, size) if name.endswith(b".ncz") else iter(lambda: entry.read(CHUNK), b"")
    with target.open("xb") as out:
        for data in pieces:
            out.write(data)
        if out.tell() != size:
            raise ValueError(f"DLC: conteúdo truncado no pacote: {name.decode()}.")
    staged.append(size)


def stage_repacked(stream, index, stage, missing):
    sizes = {size for size, _ in CONTENTS.values()}
    members = []
    for name in sorted(index):
        if REPACK_NAME.fullmatch(name):
            members.append((name, unpacked_size(Entry(stream, *index[name]), name)))
    staged = []
    for name, size in members:
        if size in sizes:
            stage_member(stream, index, name, size, stage, staged)
    if all(size in staged for size in sizes):
        return
    titles = package_titles(index)
    found = f" O pacote contém: {titles}." if titles else ""
    has_dlc_ticket = f"{TITLE:016x}" in titles.lower()
    hint = ("Extraia uma nova cópia do Booster Course Pass do seu console." if has_dlc_ticket else
            "Selecione o arquivo da DLC, não o do jogo ou da atualização.")
    unsupported = ValueError(f"DLC: falta o arquivo {missing} (ou a variante .ncz) no NSP/NSZ do Booster Course Pass "
                             f"{TITLE:016X} v65536, e nenhum conteúdo equivalente foi encontrado.{found} {hint}")
    # Only tickets of other titles: the player selected the game or the update.
    if titles and not has_dlc_ticket:
        log_package_members(index)
        raise unsupported
    # (#257) Other dumpers re-encrypt or pad the NCAs to other sizes. Give every small NCA to the native tool:
    # it picks the Booster Course Pass by header and metadata, and the extracted RomFS files stay pinned.
    log_package_members(index)
    small = [(name, size) for name, size in members if size is not None and size <= REPACK_MAX]
    if not small or len(small) > REPACK_LIMIT:
        raise unsupported
    print("DLC: tamanhos diferentes dos verificados; a ferramenta identifica o conteúdo pelo cabeçalho.", flush=True)
    for path in stage.glob("*.nca"):
        path.unlink()
    staged.clear()
    for name, size in small:
        stage_member(stream, index, name, size, stage, staged)


def log_extracted(folder):
    """(#225, #257) What the package's RomFS held when it is not the verified edition: names, sizes and hashes
    only, so a report tells another edition from a damaged dump. Never the contents."""
    try:
        found = sorted(folder.iterdir()) if folder.is_dir() and not is_link(folder) else []
    except OSError:
        found = []
    if not found:
        print("DLC: a ferramenta não extraiu nenhum arquivo da RomFS.", flush=True)
    for path in found[:16]:
        if is_link(path) or not path.is_file():
            print(f"DLC: extraído {path.name}: não é um arquivo comum.", flush=True)
            continue
        size, digest = path.stat().st_size, sha(path)
        expected = FILES.get(path.name)
        if not expected:
            print(f"DLC: extraído {path.name}: {size} bytes, SHA-256 {digest} (fora do perfil).", flush=True)
        elif (size, digest) == expected:
            print(f"DLC: extraído {path.name}: {size} bytes, SHA-256 {digest} (igual ao perfil).", flush=True)
        else:
            print(f"DLC: extraído {path.name}: {size} bytes, SHA-256 {digest} (diferente do perfil).", flush=True)
    if len(found) > 16:
        print(f"DLC: (+{len(found) - 16} arquivos extraídos omitidos)", flush=True)


def install(package, keys, local, *, reinstall=False):
    local = local.absolute()
    regular_path(local)
    local = local.resolve()
    require_space(local, 4 * GIB + 2 * 1024**2)
    candidate_path = local / "candidate.json"
    regular_path(candidate_path)
    candidate = json.loads(candidate_path.read_text(encoding="utf-8"))
    if candidate.get("schema") != 2 or candidate.get("profile") != "mk8d-smm2-experimental" or candidate.get("gameplay_verified"):
        raise ValueError("DLC: candidato experimental incompatível.")
    for record in (candidate["executable"], *(record for name, record in candidate["files"].items() if not name.startswith("dlc-"))):
        if sha(Path(record["path"])) != record["sha256"]:
            raise ValueError("DLC: arquivos da build alterados; verifique o candidato antes de importar.")
    profile = json.loads((ROOT / "games/mk8d/profiles/4.0.1.json").read_text(encoding="utf-8"))
    for name, expected in profile["input_sha256"].items():
        record = candidate["files"]["npdm" if name == "main.npdm" else name]
        if record["sha256"] != expected or sha(Path(record["path"])) != expected:
            raise ValueError("DLC: prepare primeiro o MK8 4.0.1 AArch64 verificado.")
    data = Path(candidate["data_root"])
    if not data.is_absolute():
        raise ValueError("DLC: dados do jogo fora da pasta selecionada.")
    regular_path(data)
    data = data.resolve()
    if not data.is_relative_to(local):
        raise ValueError("DLC: dados do jogo fora da pasta selecionada.")
    if not Path(candidate["executable"]["path"]).resolve().is_relative_to(local):
        raise ValueError("DLC: executável fora da pasta de dados selecionada.")
    destination = local / "dlc"
    regular_path(destination)
    marker = destination / "installed.bin"
    regular_path(marker)
    expected_marker = manifest_bytes()
    valid = False
    if destination.exists():
        try:
            validate_installation(destination)
            valid = True
        except (ValueError, FileNotFoundError):
            pass
    generation = json.loads((local / "generation.json").read_text(encoding="utf-8"))["identity"]

    def save_candidate():
        attach(candidate, local)
        candidate["identity"] = hashlib.sha256(json.dumps({"generation": generation, "files": candidate["files"],
                                                         "exe": candidate["executable"]}, sort_keys=True).encode()).hexdigest()
        atomic_json(candidate_path, candidate)

    if valid and not reinstall:
        save_candidate()
        return
    if not keys.is_file() or keys.stat().st_size == 0:
        raise ValueError("DLC: selecione o prod.keys do seu console. O arquivo de chaves está ausente ou vazio.")
    with tempfile.TemporaryDirectory(dir=local, prefix="dlc-stage-") as folder:
        stage = Path(folder)
        with package.open("rb") as stream:
            index = entries(stream, package.stat().st_size)
            variants = {name: [n.encode() for n in (name, name.removesuffix(".nca") + ".ncz") if n.encode() in index]
                        for name in CONTENTS}
            for name, matches in variants.items():
                if len(matches) > 1:
                    raise ValueError(f"DLC: o NSP/NSZ contém as duas variantes (.nca e .ncz) de {name} no "
                                     f"Booster Course Pass {TITLE:016X} v65536.")
            # Combined NSPs may contain other titles; extract only this DLC and its ticket.
            tickets = [name for name in index if name.endswith(b".tik") and name.startswith(b"0100152000023001")]
            if len(tickets) > 1 or any(index[name][1] > 16384 for name in tickets):
                raise ValueError("DLC: ticket ausente ou incompatível.")
            if all(variants.values()):
                if not tickets:
                    raise ValueError("DLC: ticket ausente ou incompatível.")
                for name, (size, expected) in CONTENTS.items():
                    write_verified_member(stream, index, variants[name][0], size, expected, stage / name)
            else:
                missing = next(name for name, matches in variants.items() if not matches)
                stage_repacked(stream, index, stage, missing)
            if tickets:
                (stage / "content.tik").write_bytes(Entry(stream, *index[tickets[0]]).read())
        require_space(ROOT / "tools", 4 * GIB + 128 * 1024**2)
        subprocess.run([sys.executable, ROOT / "scripts/setup-import-tool.py"], check=True)
        tool = ROOT / "tools/mk8-import"
        result = subprocess.run([tool / ("dotnet/dotnet.exe" if os.name == "nt" else "dotnet/dotnet"), tool / "mk8-import.dll", "--dlc", stage, keys, stage / "output"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        if result.returncode:
            # The tool names what it found (metadata version, how many NCAs matched) without keys or contents.
            for line in (result.stderr or b"").decode(errors="replace").splitlines()[:8]:
                print(f"DLC (ferramenta): {line}", flush=True)
            if result.returncode in (21, 23):
                log_package_members(index)
            raise ValueError(TOOL_ERRORS.get(result.returncode,
                                             "DLC: falha na validação de metadados, chaves ou integridade do arquivo."))
        try:
            validate_files(stage / "output/romfs")
        except ValueError as error:
            log_extracted(stage / "output/romfs")
            raise ValueError(f"{error} O Booster Course Pass do pacote não corresponde à edição v65536 verificada; "
                             "extraia uma nova cópia do seu console.") from error
        publish = stage / "publish"
        target = publish / f"{TITLE:016x}"
        target.mkdir(parents=True)
        (stage / "output/romfs").rename(target / "romfs")
        (publish / "installed.bin").write_bytes(expected_marker)
        preference = local / "dlc.json"
        if not (valid or "dlc-manifest" in candidate["files"] or preference.exists()):
            atomic_json(preference, {"enabled": False})
        backup = local / f"dlc-backup-{time.time_ns()}"
        if destination.exists():
            destination.rename(backup)
        try:
            publish.rename(destination)
            try:
                save_candidate()
            except Exception:
                destination.rename(publish)
                raise
        except Exception:
            if backup.exists():
                backup.rename(destination)
            raise
    print("DLC importado e verificado. Requer runtime com suporte a conteúdo adicional.")


if __name__ == "__main__":
    from messages import configure
    configure()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument("--keys", required=True, type=Path)
    parser.add_argument("--local", required=True, type=Path)
    parser.add_argument("--reinstall", action="store_true", help="Valida o NSP novamente e preserva a instalação anterior em backup.")
    args = parser.parse_args()
    with exclusive_build(args.local):
        install(args.package, args.keys, args.local, reinstall=args.reinstall)
