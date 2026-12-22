"""Inspect ZIP, RAR and 7Z archives and stage each chosen RomFS in its own fresh folder."""
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import re
import shutil
import stat
import struct
import sys
import tempfile
import time
from zipfile import BadZipFile, ZipFile
from zlib import crc32


ASSET_FOLDERS = {
    "ai", "audio", "common", "course", "data", "driver", "driveranim", "drivertex",
    "effect", "env", "font", "ghost", "kart", "layout", "mapobj", "message", "mii",
    "model", "movie", "pack", "racecommon", "shader", "sound", "stage", "trophy",
    "ui", "ui3d", "vehicle",
}
SKIP = {"__macosx", "exefs", "exefs_patches", "skyline"}
RESERVED = re.compile(r"(?i)(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³])(?:\.|$)")


READ_ERROR = "Não foi possível ler o arquivo do mod. Confira o formato, a integridade e se está sem senha."
LINK_ERROR = "O pacote contém um link ou arquivo especial."


def rar4_checksum(package, start, end):
    # libarchive can return EOF before checking the CRC of a stored RAR4 file.
    # Inspect only the header range reported by the reader, never the member name.
    with package.open("rb") as source:
        pos = start or 7  # Skip the RAR4 signature before the main header.
        while pos + 7 <= end:
            source.seek(pos)
            header = source.read(20)
            if len(header) < 20:
                break
            kind, flags, length, packed = struct.unpack_from("<BHHI", header, 2)
            if length < 7:
                break
            pos += length
            if kind == 0x74:  # FILE_HEAD, single volume only.
                if pos != end or length < 32 or flags & 3:
                    break
                return int.from_bytes(header[16:20], "little")
            if flags & 0x8000:
                pos += packed
    raise ValueError(READ_ERROR)


def packed_members(package):
    # Only use libarchive to read headers and bytes. The importer owns every destination path.
    import ctypes as c
    ptr = c.c_void_p
    try:
        if sys.platform == "win32":
            lib = c.CDLL("archiveint.dll", winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
        else:
            lib = c.CDLL("libarchive.so.13")

        def bind(name, result, *args):
            return c.CFUNCTYPE(result, *args)((name, lib))

        new = bind("archive_read_new", ptr)
        free = bind("archive_read_free", c.c_int, ptr)
        formats = ["7zip"] if package.suffix.lower() == ".7z" else ["rar", "rar5"]
        enable = [bind("archive_read_support_format_" + fmt, c.c_int, ptr) for fmt in formats]
        start = bind("archive_read_open_filename_w", c.c_int, ptr, c.c_wchar_p, c.c_size_t)
        header = bind("archive_read_next_header", c.c_int, ptr, c.POINTER(ptr))
        pathname = bind("archive_entry_pathname_w", c.c_wchar_p, ptr)
        filetype = bind("archive_entry_filetype", c.c_uint, ptr)
        hardlink = bind("archive_entry_hardlink_w", ptr, ptr)
        encrypted = bind("archive_entry_is_encrypted", c.c_int, ptr)
        length = bind("archive_entry_size", c.c_int64, ptr)
        read = bind("archive_read_data", c.c_ssize_t, ptr, ptr, c.c_size_t)
        archive_format = bind("archive_format", c.c_int, ptr)
        position = bind("archive_read_header_position", c.c_int64, ptr)
        consumed = bind("archive_filter_bytes", c.c_int64, ptr, c.c_int)
    except (AttributeError, OSError) as error:
        raise ValueError("Leitor RAR e 7Z indisponível. Atualize o Windows ou instale a libarchive no Linux.") from error

    archive = new()
    if not archive:
        raise ValueError(READ_ERROR)
    try:
        if any(fn(archive) != 0 for fn in enable) or start(archive, str(package.absolute()), 65536) != 0:
            raise ValueError(READ_ERROR)
        entry = ptr()
        buffer = c.create_string_buffer(65536)

        def copy(output):
            remaining = size
            expected = None
            if archive_format(archive) == 0xD0000:  # ARCHIVE_FORMAT_RAR (pre-RAR5)
                expected = rar4_checksum(package, position(archive), consumed(archive, 0))
            checksum = 0
            while True:
                count = read(archive, buffer, len(buffer))
                if count < 0 or count > remaining:
                    raise ValueError(READ_ERROR)
                if not count:
                    if expected is not None and checksum != expected:
                        raise ValueError(READ_ERROR)
                    return
                block = buffer[:count]
                if expected is not None:
                    checksum = crc32(block, checksum)
                output.write(block)
                remaining -= count

        while True:
            status = header(archive, c.byref(entry))
            if status == 1:  # ARCHIVE_EOF
                return
            if status != 0 or not entry or encrypted(entry):
                raise ValueError(READ_ERROR)
            name, mode, size = pathname(entry), filetype(entry), length(entry)
            if not name or size < 0:
                raise ValueError(READ_ERROR)
            if hardlink(entry) or mode not in (stat.S_IFREG, stat.S_IFDIR):
                raise ValueError(LINK_ERROR)
            yield (name, mode, size), copy
    finally:
        free(archive)


def members(package):
    if package.suffix.lower() != ".zip":
        yield from packed_members(package)
        return
    with ZipFile(package) as archive:
        for info in archive.infolist():
            def copy(output):
                with archive.open(info) as source:
                    shutil.copyfileobj(source, output, 1024 * 1024)

            yield (info.orig_filename, stat.S_IFMT(info.external_attr >> 16), info.file_size), copy


def entry_path(name, kind):
    # Treat both separators the same on Windows and Linux. Never extract archive permissions or links.
    fields = name.replace("\\", "/").removesuffix("/").split("/")
    if any(not part or part in (".", "..") or part.endswith((".", " "))
           or any(ord(c) < 32 or c in '<>:"|?*' for c in part)
           or RESERVED.match(part.split(".", 1)[0].rstrip()) for part in fields):
        raise ValueError("O pacote contém um caminho de arquivo inválido.")
    if kind not in (0, stat.S_IFREG, stat.S_IFDIR):
        raise ValueError(LINK_ERROR)
    return tuple(fields)


CHANGED = "A seleção não corresponde ao pacote. Selecione o arquivo de novo."


def groups(entries):
    roots, loose, portraits = {}, {}, {}
    for index, (name, mode, size) in enumerate(entries):
        path = entry_path(name, mode)
        keys = tuple(part.casefold() for part in path)
        if (name.endswith(("/", "\\")) or stat.S_ISDIR(mode)
                or any(part.startswith(".") or part in SKIP for part in keys)):
            continue
        if 0 < size <= 4 * 1024**2 and re.fullmatch(
                r"(?:tc_(?:Chara|edChara|MapChara|CharaMap)_.+|(?:CSS|Map|Common)(?:[0-9]{2})?)\.png", path[-1]):
            siblings = portraits.setdefault(path[:-1], {})
            siblings[keys[-1]] = (index, path[-1]) if keys[-1] not in siblings else None
        if "romfs" in keys[:-1]:
            depth = keys.index("romfs") + 1
            group = roots
        elif (asset := next((i for i, key in enumerate(keys[:-1]) if key in ASSET_FOLDERS), None)) is not None:
            depth = asset
            group = loose
        else:
            continue
        group.setdefault(path[:depth], {})[index] = path[depth:]
    candidates = roots or loose
    if not candidates:
        raise ValueError("Não encontrei arquivos RomFS no pacote.")
    result = []
    for root, files in sorted(candidates.items()):
        names = {tuple(part.casefold() for part in path) for path in files.values()}
        if len(names) != len(files):
            raise ValueError("O pacote contém caminhos de arquivos duplicados.")
        folder = root[:-1] if roots else root
        driver = any(len(k) == 2 and k[0] in ("driver", "drivertex") and k[1].endswith(".szs") for k in names)
        if driver:
            # Loose portraits belong only to the adjacent RomFS. Its own UI files take precedence.
            for key, sibling in portraits.get(folder, {}).items():
                if sibling and ("ui", key) not in names:
                    index, filename = sibling
                    files[index] = ("UI", filename)
        result.append((folder, files, driver))
    return result


def contents(entries):
    parts = groups(entries)
    if len(parts) != 1:
        raise ValueError("O pacote contém mais de uma pasta de mod. Separe os mods em pacotes individuais.")
    return parts[0][1]


def read_package(package):
    if not package.is_file() or package.suffix.lower() not in (".zip", ".rar", ".7z"):
        raise ValueError("Selecione um mod em ZIP, RAR ou 7Z.")
    try:
        return [metadata for metadata, _ in members(package)]
    except (BadZipFile, NotImplementedError, RuntimeError, UnicodeError) as error:
        raise ValueError(READ_ERROR) from error


def stamp(entries):
    # A picker index must still name the same folder when the user confirms.
    return hashlib.sha256(json.dumps(entries).encode()).hexdigest()


def inspect_package(package):
    entries = read_package(package)
    parts = groups(entries)
    if len(parts) == 1:
        return {}
    choices = [dict(folder="/".join(root), driver=driver) for root, _, driver in parts]
    return dict(stamp=stamp(entries), choices=choices)


def selection(entries, target, plan):
    if plan is None:
        return [(target, contents(entries), False)]
    parts = groups(entries)
    if (len(parts) < 2 or not isinstance(plan, dict) or plan.get("stamp") != stamp(entries)
            or not isinstance(plan.get("items"), list) or not 1 <= len(plan["items"]) <= 128
            or not isinstance(plan.get("variants"), bool)):
        raise ValueError(CHANGED)
    selected, ids, names = [], set(), set()
    for item in plan["items"]:
        if not isinstance(item, list) or len(item) != 2:
            raise ValueError(CHANGED)
        index, name = item
        if (type(index) is not int or not 0 <= index < len(parts) or index in ids
                or not isinstance(name, str) or entry_path(name, stat.S_IFDIR) != (name,)
                or name.startswith((".", "#")) or not name.isprintable()
                or "=" in name or name != name.strip() or len(name.encode()) >= 96 or name.casefold() in names):
            raise ValueError(CHANGED)
        ids.add(index)
        names.add(name.casefold())
        _, files, driver = parts[index]
        variant = driver and plan["variants"]
        if variant and len(name.encode("utf-16le")) > 112:
            raise ValueError("Nome de mod inválido.")
        selected.append((target / name, files, variant))
    return selected


def rename_staged(source, target):
    # Windows can briefly refuse a folder rename while a freshly written file is open.
    for delay in (0.05, 0.1, 0.2, 0.4, 0.8):
        try:
            return source.rename(target)
        except PermissionError as error:
            if getattr(error, "winerror", None) not in (5, 32):
                raise
            time.sleep(delay)
    return source.rename(target)


def install(package, target, plan=None):
    try:
        entries = read_package(package)
        selected = selection(entries, target, plan)
        parent = selected[0][0].parent
        required = sum(entries[i][2] for _, files, _ in selected for i in files)
        if shutil.disk_usage(parent).free < required + (4 << 30):
            raise ValueError("Espaço insuficiente para instalar o mod e preservar a reserva de 4 GiB.")
        with tempfile.TemporaryDirectory(prefix=".import-", dir=parent) as scratch:
            destinations = {}
            for j, (_, files, variant) in enumerate(selected):
                staged = Path(scratch) / str(j)
                staged.mkdir()
                for i, path in files.items():
                    destinations[i] = (staged / "romfs").joinpath(*path)
                if variant:
                    (staged / "variant.json").write_text("{}", encoding="utf-8")
            # Solid archives must be read in order. Reject changed headers between passes.
            count = 0
            for i, (metadata, copy) in enumerate(members(package)):
                if i >= len(entries) or metadata != entries[i]:
                    raise ValueError(READ_ERROR)
                count += 1
                if i in destinations:
                    dest = destinations[i]
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with dest.open("xb") as output:
                        copy(output)
                        if output.tell() != metadata[2]:
                            raise ValueError(READ_ERROR)
            if count != len(entries):
                raise ValueError(READ_ERROR)
            # Reserve every folder before publishing. Undo only paths made by this import.
            with ExitStack() as rollback:
                for dest, _, _ in selected:
                    dest.mkdir()
                    rollback.callback(dest.rmdir)
                for j, (dest, _, _) in enumerate(selected):
                    for item in list((Path(scratch) / str(j)).iterdir()):
                        published = rename_staged(item, dest / item.name)
                        rollback.callback(rename_staged, published, item)
                rollback.pop_all()
    except FileExistsError as error:
        raise ValueError("Já existe um mod ou caminho com esse nome.") from error
    except (BadZipFile, NotImplementedError, RuntimeError, UnicodeError) as error:
        raise ValueError(READ_ERROR) from error


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--inspect":
        try:
            print(json.dumps(inspect_package(Path(sys.argv[2]))))
        except ValueError as error:
            print(json.dumps({"error": str(error)}))
    else:
        try:
            install(Path(sys.argv[1]), Path(sys.argv[2]), json.loads(sys.argv[3]) if len(sys.argv) > 3 else None)
        except ValueError as error:
            translations = json.loads(sys.argv[4]) if len(sys.argv) > 4 else {}
            raise ValueError(translations.get(str(error), str(error))) from None
