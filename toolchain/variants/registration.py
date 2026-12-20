"""Create data for the fixed 4.0.1 hooks. No mod input goes into C source."""

import hashlib
import json
import re
import struct

from music_voices import bank_keys, u32

from .catalog import aliases, driver_stems, paint, part_keys, parts, resource, suppress_lamps

HEADER = struct.Struct('<8s6I')
DRIVER = struct.Struct('<6IQ16s24s4s32s32s36s36s16s16s' + '52s' * (2 * len(paint)) + '116s116s')
PART = struct.Struct('<3IQ116s')
ALIAS = struct.Struct('<I48s48s')
THUMB = struct.Struct('<3I40s')
CLIP = struct.Struct('<6I128s')
MAGIC = b'MK8V0001'


def text(value, size):
    raw = value.encode('ascii')
    if len(raw) >= size or b'\0' in raw:
        raise ValueError(f'Invalid catalog field: {value!r}')
    return raw


def label(value):
    raw = value.encode('utf-16le')
    if not value.isprintable() or not 0 < len(raw) <= 112:
        raise ValueError('Invalid variant label')
    return raw


def pack_key(r):
    # The stable pack ID survives reordering and optional folder renames.
    identity = [r['identity'].casefold(), r['model'], r.get('color'), r.get('kind')]
    value = hashlib.blake2b(json.dumps(identity).encode(), digest_size=8, person=b'mk8-variant').digest()
    return int.from_bytes(value, 'little')


def driver(r, fleet):
    model, tag = driver_stems[r['slot']], r['tag']
    linked = next(
        (
            v['uid']
            for v in fleet
            if v['kind'] == 0 and v['pack'] == r['pack'] and v['part'] == r.get('paired_body')
        ),
        0,
    )
    if 'paired_body' in r and not linked:
        raise ValueError('Missing paired vehicle')

    def paths(alias):
        for i, pat in enumerate(paint):
            role = f'paint{i}'
            if role not in r['assets']:
                yield b''
            else:
                base = pat.format(tag) if alias else r['assets'][role][:-4]
                yield text(base + '.bfres', 52)

    def suit(name):
        return text(f'Driver/{name}Suit.bfres', 36) if 'suit' in r['assets'] else b''

    return DRIVER.pack(
        r['vid'],
        r['slot'],
        r.get('color', 0),
        int('texture' in r['assets']),
        linked,
        0,
        pack_key(r),
        text(model, 16),
        text(r['ui'], 24),
        text(tag, 4),
        text(f'Driver/{model}.bfres', 32),
        text(f'Driver/{tag}.bfres', 32),
        suit(model),
        suit(tag),
        text('N_Badge' + tag, 16),
        text('N_Badge' + tag + '2', 16),
        *paths(False),
        *paths(True),
        label(r['name']),
        label(r['label']),
    )


def write_catalog(rows, extras, rom, asset, dest):
    drivers = [r for r in rows if 'slot' in r]
    fleet = [r for r in rows if 'uid' in r]
    if any(v['kind'] == 0 for v in fleet):
        mounts = (rom / 'Common/Mush/Parts.bin').read_bytes()
        if (
            hashlib.sha256(mounts).hexdigest()
            != 'b47613c75d95e1decab07c82caba983baccb606abaa74639c5a6431d01f6d976'
        ):
            raise ValueError('Unexpected parts table')
    identities = {pack_key(r) for r in rows}
    if len(identities) != len(rows) or identities & {0, 1}:
        raise ValueError('Ambiguous pack identity')
    entries = [driver(r, fleet) for r in drivers]
    vehicles = []
    paths = []
    for uid, v in enumerate(fleet, 1):
        if v['uid'] != uid:
            raise ValueError('Vehicle index mismatch')
        hide = v['kind'] == 0 and suppress_lamps(mounts, v['part'], resource(asset(v, 'body')))
        vehicles.append(PART.pack(v['kind'], v['part'], int(hide), pack_key(v), label(v['label'])))
        for _, src, dst in aliases(v):
            paths.append(ALIAS.pack(uid, text(src + '.bfres', 48), text(dst + '.bfres', 48)))
    ids = {key: (kind, keys.index(key)) for key in parts for kind, keys in enumerate(part_keys) if key in keys}
    table = {'tc_KP_' + tag + '_' + r['tag'] + '^l': (*key, r['vid']) for r in drivers for tag, key in ids.items()}
    if len(set(extras)) != len(extras):
        raise ValueError('Duplicate thumbnail')
    thumbs = [THUMB.pack(*table[t], text(t + '.bntx', 40)) for t in extras]
    clips, blob = voices(drivers, fleet, rom, asset)
    if len(clips) > 32768 or len(blob) > 256 * 1024**2:
        raise ValueError('Voice catalog too large')
    with dest.open('wb') as f:
        f.write(HEADER.pack(MAGIC, len(entries), len(vehicles), len(paths), len(thumbs), len(clips), len(blob)))
        for seq in (entries, vehicles, paths, thumbs, clips):
            f.writelines(seq)
        f.write(blob)


def bank(path, menu, stock_body=False):
    b = path.read_bytes()
    n = u32(b, 12)
    assert 0 < n <= 512 and 16 + 12 * n <= len(b)
    out = {}
    for j in range(n):
        meta, k = struct.unpack_from('<II', b, 16 + 4 * n + 8 * j)
        assert b[meta : meta + 4] == b'AMTA' and b[k : k + 4] == b'FWAV'
        name = b[meta + u32(b, meta + 24) + 8 :][:128].split(b'\0')[0].decode('ascii')
        assert re.fullmatch('[a-zA-Z0-9_]+', name) and name not in out
        z = b[k : k + u32(b, k + 12)]
        assert len(z) >= 104 and u32(z, 12) == len(z) and z[4:6] == b'\xff\xfe'
        d = u32(z, 36)
        assert u32(z, 24) == 64 and z[64:68] == b'INFO' and 64 + u32(z, 68) <= d
        assert z[d : d + 4] == b'DATA' and d + u32(z, d + 4) <= len(z)
        pcm = stock_body and name == 'pSE_EG_LOOP_K_PCH' and z[72] == 1
        assert (pcm or z[72] == 2) and 0 < u32(z, 76) <= 192000 and u32(z, 92) == 1 + int(menu)
        samples = u32(z, 84)
        assert samples > u32(z, 80)
        for ch in range(u32(z, 92)):
            info = 92 + u32(z, 100 + 8 * ch)
            if pcm:
                assert info >= 104 and info + 20 <= d and 8 + u32(z, info + 4) + 2 * samples <= u32(z, d + 4)
                continue
            assert info >= 104 and info + 20 <= d and info + u32(z, info + 12) + 46 <= d
            assert 8 + u32(z, info + 4) + (samples * 8 + 13) // 14 <= u32(z, d + 4)
        out[name] = z
    assert {n.decode() for n, key in bank_keys(b)} == set(out) - ({'pSE_EG_LOOP_K_PCH'} if stock_body else set())
    return out


def voices(drivers, fleet, rom, asset):
    blob = bytearray()
    rows = []
    for r in drivers + fleet:
        for role in ['DriverMenu', 'Driver', 'Body']:
            if role not in r['assets']:
                continue
            menu = role == 'DriverMenu'
            try:
                src = bank(rom / r['assets'][role], menu, role == 'Body')
                dst = bank(asset(r, role), menu)
                assert set(src) == set(dst)
            except (ValueError, AssertionError, struct.error, IndexError) as e:
                print(r['pack'], role, 'using stock voice, unsupported bank', type(e).__name__)
                continue
            for label, b in src.items():
                if b == dst[label]:
                    continue
                offsets = []
                for z in [b, dst[label]]:
                    blob += bytes(-len(blob) % 64)
                    offsets.append(len(blob))
                    blob += z
                rows.append(
                    CLIP.pack(
                        r['vid'] if role != 'Body' else r['uid'] * 256 + r['part'],
                        2 if role == 'Body' else int(menu),
                        len(b),
                        *offsets,
                        len(dst[label]),
                        text(label, 128),
                    )
                )
                if len(blob) > 256 * 1024**2:
                    raise ValueError('Voice catalog too large')
    return rows, blob
