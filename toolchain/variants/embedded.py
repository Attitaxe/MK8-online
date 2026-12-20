"""Read only changed messages and character portraits from a pack's UI archives."""

import os
import re
import struct

from ctgp_pack import bntx_textures, msbt_read, rgba8_linear, sarc_read

from . import archives, catalog

# Common.msbt label IDs in 4.0.1 follow a different order from the driver and part tables.
DRIVERS = (
    1, 2, 3, 13, 4, 7, 21, 8, 5, 6, 14, 15, 16, 19, 22, 18, 17, 9, 10, 11, 12,
    30, 23, 28, 25, 29, 26, 27, 24, 20, 31, 34, 35, 36, 32, 33, 53, 54, 55, 56,
    57, 58, 59, 34, 60, 69, 71, 70, 72, 73, 75, 74,
)
assert len(DRIVERS) == len(catalog.models)
# Texture number, not position in the selection grid. Birdo's names are in a third order.
COLORS = {
    'Yoshi': (4, *range(37, 45)),
    'Heyho': (17, *range(45, 53)),
    'DrvChr01': (60, 65, 62, 63, 66, 67, 61, 68, 64),
}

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


def game_region(user):
    # result_name compares against the original text in the game's language. The launcher
    # can use a different language. Mirror settings.c and desired_language.py for Auto.
    regions = {
        'ja': 'JPja', 'en-US': 'USen', 'es': 'EUes', 'es-419': 'USes', 'fr': 'EUfr',
        'de': 'EUde', 'it': 'EUit', 'nl': 'EUnl', 'ru': 'EUru', 'ko': 'KRko',
        'zh-CN': 'CNzh', 'zh-TW': 'TWzh', 'pt': 'EUpt',
    }
    code = 'auto'
    ini = catalog.safe(user, 'mk8d.ini')
    if ini and ini.stat().st_size <= 1 << 20:
        for line in ini.read_text(encoding='utf-8', errors='replace').splitlines():
            key, _, value = line.partition('=')
            if key.strip() == 'language':
                code = value.strip()
    if code not in regions and os.name != 'nt':
        locale = os.getenv('LC_ALL') or os.getenv('LC_MESSAGES') or os.getenv('LANG', '')
        code = re.split('[_.@]', locale, 1)[0]
        if code == 'zh':
            code = 'zh-TW' if locale.startswith('zh_T') else 'zh-CN'
    return regions.get(code, 'USen')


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


def message_id(row):
    colors = COLORS.get(row['model'])
    number = colors[row.get('color', 0)] if colors else DRIVERS[row['slot']]
    return 1000 + number


def match(source, rom, language, drivers):
    """Match existing driver choices only. Art or messages alone never create a driver."""
    keys = {r['ui']: message_id(r) for r in drivers if r['status'] == 'active'}
    if not keys:
        return {}
    names = changed_names(source, rom, language, set(keys.values()))
    result = {ui: {'Name': names[key]} for ui, key in keys.items() if key in names}
    for (ui, role), image in changed_portraits(source, rom, keys).items():
        result.setdefault(ui, {})[role] = image
    return result
