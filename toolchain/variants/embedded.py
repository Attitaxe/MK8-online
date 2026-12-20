"""Read only changed messages and character portraits from a pack's UI archives."""

import struct

from ctgp_pack import bntx_textures, msbt_read, rgba8_linear, sarc_read

from . import archives, catalog

# UI is optional. A bad member must not prevent registering a valid model or a different archive.
INVALID = (ValueError, IndexError, KeyError, struct.error, OverflowError)
ICONS = {'menu': 'mn_L_CharaIcon_00.szs', 'common': 'cm_L_CharaIcon_00.szs'}


def member(path, name, limit):
    if not 0 < path.stat().st_size <= limit:
        raise ValueError('Invalid UI archive size')
    data = path.read_bytes()
    if len(data) > limit or struct.unpack_from('<I', data, 8)[0] != len(data):
        raise ValueError('Invalid UI archive')
    (entry,) = [b for n, _, _, b, _ in sarc_read(data)['files'] if n == name]
    return entry


def region(language):
    return {'pt-BR': 'EUpt', 'es': 'USes'}.get(language, 'USen')


def messages(path):
    common = member(path, 'Common.msbt', 2 << 20)
    if len(common) > 512 << 10 or struct.unpack_from('<I', common, 0x12)[0] != len(common):
        raise ValueError('Invalid Common.msbt')
    labels, texts = msbt_read(common)

    def display(key):
        text = texts[labels[str(key)]].rstrip('\0')
        # Ignore inline commands (e.g. the Silver Arrow's spacing), never pass them into a label.
        out = []
        i = 0
        while i < len(text):
            if text[i] == '\x0e':
                size = ord(text[i + 3])
                i += 4 + size // 2
                if i > len(text) or size % 2:
                    raise ValueError('Invalid menu command')
            else:
                out.append(text[i])
                i += 1
        text = ''.join(out)
        if not text or not text.isprintable():
            raise ValueError('Invalid menu text')
        return text

    return display


def game_names(rom, language):
    return messages(rom / f'UI/{region(language)}/message.sarc')


def changed_names(source, rom, language, keys):
    result = {}
    # Compare each translation with its own original before falling back to English.
    for locale in dict.fromkeys((region(language), 'USen', 'EUen')):
        rel = f'UI/{locale}/message.sarc'
        mod = catalog.safe(source, rel)
        base = catalog.safe(rom, rel) if mod else None
        if not base:
            continue
        try:
            original, pack = messages(base), messages(mod)
        except INVALID:
            continue
        for key in keys - result.keys():
            try:
                name = pack(key).strip()
                if catalog.valid_label(name) and name != original(key).strip():
                    result[key] = name
            except INVALID:
                continue
    return result


def textures(path, ns):
    archive = archives.unpack(member(path, ICONS[ns], 64 << 20))
    (data,) = [b for _, _, _, b, _ in sarc_read(archive)['files'] if b[:4] == b'BNTX']
    count = struct.unpack_from('<I', data, 0x24)[0]
    if data[0x20:0x24] != b'NX  ' or not 0 < count <= 512:
        raise ValueError('Invalid character texture table')
    info = bntx_textures(data)
    if len(info) != count:
        raise ValueError('Duplicate character texture')
    return data, info


def pixels(table, key, side):
    data, info = table
    fmt, w, h, mips, size, tile, offset = info[key]
    if (fmt, w, h, mips) != (0xB06, side, side, 1) or tile > 5:
        raise ValueError('Unsupported character texture')
    height = 8 << tile
    expected = ((w + 15) // 16) * 64 * ((h + height - 1) // height) * height
    if size != expected or not 0 < offset <= len(data) - size:
        raise ValueError('Invalid character texture size')
    return rgba8_linear(data[offset:offset + size], w, h, 1 << tile)


def changed_portraits(source, rom, stems):
    result = {}
    for ns in ICONS:
        rel = f'UI/cmn/{ns}.sarc'
        mod = catalog.safe(source, rel)
        base = catalog.safe(rom, rel) if mod else None
        if not base:
            continue
        try:
            original, pack = textures(base, ns), textures(mod, ns)
        except INVALID:
            continue
        for kind, role, _, side in catalog.portraits:
            if kind != ns:
                continue
            for stem in stems:
                key = f'tc_{role}_{stem}^l'
                try:
                    image = pixels(pack, key, side)
                    if any(image[3::4]) and image != pixels(original, key, side):
                        result[stem, role] = image
                except INVALID:
                    continue
    return result
