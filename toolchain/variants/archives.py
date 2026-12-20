"""Bounded Yaz0 and PNG conversion with the codec from the verified game build."""

import struct
from ctypes import CDLL, c_uint, c_void_p, create_string_buffer


def load(path):
    global codec
    codec = CDLL(str(path))
    for fn in (codec.encode, codec.decode):
        fn.argtypes = [c_void_p, c_uint, c_void_p, c_uint]
        fn.restype = c_uint
    codec.portrait.argtypes = [c_void_p, c_uint, c_void_p, c_uint, c_uint]
    codec.portrait.restype = c_uint


def fits_image(header, w, h):
    if len(header) < 24 or header[:8] != b'\x89PNG\r\n\x1a\n' or header[8:16] != b'\0\0\0\rIHDR':
        return False
    x, y = struct.unpack_from('>II', header, 16)
    return (x, y) == (w, h) or (w == h and x == y and w < x <= 256)


def image(path, w, h, *, optional=False):
    data = path.read_bytes()
    if len(data) > 4 * 1024**2 or not fits_image(data, w, h):
        raise ValueError('Invalid variant artwork')
    pixels = create_string_buffer(w * h * 4)
    if not codec.portrait(data, len(data), pixels, w, h):
        if optional:
            return None
        raise ValueError('Cannot decode variant artwork')
    return pixels.raw


def scale_portrait(pixels, side):
    """Nearest-neighbor downsampling for the native grid and launcher previews."""
    if len(pixels) != 128 * 128 * 4 or not 0 < side <= 128:
        raise ValueError('Invalid portrait size')
    return b''.join(
        pixels[i:i + 4]
        for y in range(side)
        for x in range(side)
        for i in [((y * 128 // side) * 128 + x * 128 // side) * 4]
    )


def unpack(data):
    if len(data) < 16 or data[:4] != b'Yaz0':
        raise ValueError('Expected Yaz0 archive')
    size = int.from_bytes(data[4:8], 'big')
    if not 0 < size <= 64 << 20 or len(data) > 80 << 20:
        raise ValueError('Archive exceeds resource budget')
    out = create_string_buffer(size)
    if not codec.decode(bytes(data), len(data), out, size):
        raise ValueError('Invalid Yaz0 stream')
    return out.raw


def compress(data, alignment):
    if not 0 < len(data) <= 64 << 20:
        raise ValueError('Archive exceeds resource budget')
    out = create_string_buffer(len(data) + (len(data) + 7) // 8)
    n = codec.encode(bytes(data), len(data), out, len(out))
    if not n:
        raise ValueError('Yaz0 compression failed')
    encoded = b'Yaz0' + struct.pack('>III', len(data), alignment, 0) + out[:n]
    if unpack(encoded) != data:
        raise ValueError('Archive round trip failed')
    return encoded


# shortcut: 4.0.1 had 12,388,584 bytes left. Recheck the margin if the base menu changes.
MENU_BUDGET = 10 * 1024**2


def menu_growth(original, updated, panes):
    # Include the extra in-memory panes in each local layout, in addition to the Yaz0 data.
    growth = panes * 1280
    for name, new in updated.items():
        old = original[name]
        if old[:4] != b'Yaz0' or new[:4] != b'Yaz0':
            raise ValueError('Invalid menu entry')
        growth += max(0, int.from_bytes(new[4:8], 'big') - int.from_bytes(old[4:8], 'big'))
    return growth


def check_menu(original, updated, panes):
    growth = menu_growth(original, updated, panes)
    if growth > MENU_BUDGET:
        raise ValueError(
            f'The unpacked menu needs an estimated {growth / 1048576:.1f} MiB extra. '
            'The limit is 10 MiB. Disable some variants and retry.'
        )
    return growth


def add_icons(data, items):
    # Several named portraits can use the same fallback. Keep their descriptors and share the pixels.
    from ctgp_pack import _bntx_slots, bntx_add_textures, bntx_textures

    raw = bntx_add_textures(data, items)
    if len({pixels for _, _, pixels in items}) == len(items):
        return raw
    info = bntx_textures(raw)
    sections, slots = _bntx_slots(raw)
    brtd = sections[1][1]
    end = struct.unpack_from('<I', raw, 0x18)[0]
    start = info[items[0][0]][6]
    out = bytearray(raw[:start])
    seen, moved = {}, {}
    for name, _, pixels in items:
        desc = info[name]
        off = desc[6]
        assert desc[3] == 1 and desc[4] == len(pixels) and start <= off <= end - len(pixels)
        key = desc[:6], pixels
        if key not in seen:
            out += bytes((brtd - len(out)) % 4096)
            seen[key] = len(out)
            out += pixels
        moved[off] = seen[key]
    for section, offset in slots:
        if section == 1:
            old = struct.unpack_from('<Q', raw, offset)[0]
            if old >= start:
                struct.pack_into('<Q', out, offset, moved[old])
    out += bytes(-len(out) % 8)
    table = len(out)
    out += raw[end:]
    struct.pack_into('<II', out, 0x18, table, len(out))
    struct.pack_into('<I', out, brtd + 8, table - brtd)
    struct.pack_into('<I', out, table + 4, table)
    struct.pack_into('<I', out, table + 0x10 + 0x18 + 12, table - brtd)
    assert _bntx_slots(out)[1] == slots
    for name, desc in bntx_textures(out).items():
        prior = info[name]
        assert desc[:6] == prior[:6] and out[desc[6] : desc[6] + desc[4]] == raw[prior[6] : prior[6] + prior[4]]
    return bytes(out)
