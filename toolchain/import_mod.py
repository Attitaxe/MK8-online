"""Install the RomFS files from a ZIP, RAR or 7Z archive into a fresh mod folder."""
from pathlib import Path
import re
import shutil
import stat
import struct
import sys
import tempfile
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


def contents(entries):
    files = []
    roots = set()
    loose = set()
    for index, (name, mode, _) in enumerate(entries):
        path = entry_path(name, mode)
        keys = tuple(part.casefold() for part in path)
        if (name.endswith(("/", "\\")) or stat.S_ISDIR(mode)
                or any(part.startswith(".") or part in SKIP for part in keys)):
            continue
        files.append((index, path))
        if "romfs" in keys[:-1]:
            roots.add(path[:keys.index("romfs") + 1])
        elif (asset := next((i for i, key in enumerate(keys[:-1]) if key in ASSET_FOLDERS), None)) is not None:
            loose.add(path[:asset])
    candidates = roots or loose
    if len(candidates) > 1:
        raise ValueError("O pacote contém mais de uma pasta de mod. Separe os mods em pacotes individuais.")
    if not candidates:
        raise ValueError("Não encontrei arquivos RomFS no pacote.")
    root = next(iter(candidates))
    selected = {}
    names = set()
    for index, path in files:
        if path[:len(root)] != root or len(path) <= len(root):
            continue
        relative = path[len(root):]
        if not roots and relative[0].casefold() not in ASSET_FOLDERS:
            continue
        key = tuple(part.casefold() for part in relative)
        if key in names:
            raise ValueError("O pacote contém caminhos de arquivos duplicados.")
        names.add(key)
        selected[index] = relative
    if not selected:
        raise ValueError("Não encontrei arquivos RomFS no pacote.")
    return selected


def install(package, target):
    if not package.is_file() or package.suffix.lower() not in (".zip", ".rar", ".7z"):
        raise ValueError("Selecione um mod em ZIP, RAR ou 7Z.")
    try:
        entries = [metadata for metadata, _ in members(package)]
        selected = contents(entries)
        required = sum(entries[i][2] for i in selected)
        if shutil.disk_usage(target.parent).free < required + (4 << 30):
            raise ValueError("Espaço insuficiente para instalar o mod e preservar a reserva de 4 GiB.")
        with tempfile.TemporaryDirectory(prefix=".import-", dir=target.parent) as scratch:
            staged = Path(scratch) / "romfs"
            # Solid archives must be read in order. Reject changed headers between passes.
            count = 0
            for i, (metadata, copy) in enumerate(members(package)):
                if i >= len(entries) or metadata != entries[i]:
                    raise ValueError(READ_ERROR)
                count += 1
                if i in selected:
                    dest = staged.joinpath(*selected[i])
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with dest.open("xb") as output:
                        copy(output)
                        if output.tell() != metadata[2]:
                            raise ValueError(READ_ERROR)
            if count != len(entries):
                raise ValueError(READ_ERROR)
            target.mkdir()
            try:
                staged.rename(target / "romfs")
            except OSError:
                target.rmdir()
                raise
    except FileExistsError as error:
        raise ValueError("Já existe um mod ou caminho com esse nome.") from error
    except (BadZipFile, NotImplementedError, RuntimeError, UnicodeError) as error:
        raise ValueError(READ_ERROR) from error


if __name__ == "__main__":
    install(Path(sys.argv[1]), Path(sys.argv[2]))
