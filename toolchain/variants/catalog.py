"""Read the launcher's mod order and resolve 4.0.1 driver replacements without modifying installs."""

import hashlib
import os
import re
import stat
import struct
from pathlib import Path

from ctgp_pack import PackError, bntx_textures

from .archives import fits_image, unpack as yaz0_decode

# Driver ID, file stem, kart suffix, localized UI key and English display name are distinct.
models = """Mario Luigi Peach Daisy Yoshi Kinopio Kinopico Nokonoko Koopa DK Wario Waluigi Rosetta MetalMario
MetalPeach Jugem Heyho BbMario BbLuigi BbPeach BbDaisy BbRosetta Larry Lemmy Wendy Ludwig Iggy Roy Morton
Mii TanukiMario Link AnimalBoyA Shizue CatPeach HoneKoopa AnimalGirlA GoldMario Karon KoopaJr KingTeresa
SplatoonGirl SplatoonBoy LinkBotw DrvChr01 Kameck BossPakkun Hanachan DiddyKong FK Kinopeach Pauline""".split()
# Keep the IDs used by saved choices and links. DLC models, suits and voice banks use numbered files.
driver_stems = models[:44] + [f'DrvChr{i:02d}' for i in range(1, 9)]
kart = """Mro Lig Pch Dsy Ysi Kno Knc Nok Kop Dkg Wro Wlg Rst MroM PchG Jgm Hyh MroB LigB PchB DsyB RstB
Lry Lmy Wdy Ldw Igy Roy Mtn Mii MroT Lnk Mrb Shz PchC KopB Mrg MroG Krn KopJ Ktr Spg Spb LnkB Dch01
Dch02 Dch03 Dch04 Dch05 Dch06 Dch07 Dch08""".split()
short = """Mro Lig Pch Dsy Ysi Kno Knc Nok Kop Dkg Wro Wlg Rst MroM PchG Jgm Hyh MroB LgiB PchB DsyB RstB
Lry Lmy Wdy Ldw Igy Roy Mtn Mii MroT Lnk BoyA Sze PchN KopH Mrg MroG Krn KopJ Ktr SplG SplB LnkB Dch01
Dch02 Dch03 Dch04 Dch05 Dch06 Dch07 Dch08""".split()
names = (
    'Mario|Luigi|Peach|Daisy|Yoshi|Toad|Toadette|Koopa Troopa|Bowser|Donkey Kong|Wario|Waluigi|Rosalina|Metal Mario|Pink Gold Peach|Lakitu|Shy Guy|Baby Mario|Baby Luigi|Baby Peach|Baby Daisy|Baby Rosalina|Larry|Lemmy|Wendy|Ludwig|Iggy|Roy|Morton|Mii|Tanooki Mario|Link|Villager|Isabelle|Cat Peach|Dry Bowser|Villager|Gold Mario|Dry Bones|Bowser Jr.|King Boo|Inkling Girl|Inkling Boy|Link|Birdo|Kamek|Petey Piranha|Wiggler|Diddy Kong|Funky Kong|Peachette|Pauline'
).split('|')
assert len(models) == len(kart) == len(short) == len(names) == 52
costumes = {29}
colors = {'Yoshi': 9, 'Heyho': 9, 'DrvChr01': 9, 'SplatoonGirl': 3, 'SplatoonBoy': 3}
driver_keys = set(models) - colors.keys() | {f'{m}:{i}' for m, count in colors.items() for i in range(count)}
ui_stems = {'Jugem': 'Jugemu', 'MetalPeach': 'PGoldPeach', 'DrvChr01': 'Catherine'}
parts = 'K_Std K_Skl B_Std V_Atv G_Std K_Fml K_Ten K_Shp K_Snk B_Mgp K_Gla B_Sct K_Kpc V_Spl V_Tnd G_Umb'.split()
paint = (
    ['Kart/Emblem/Emblem_{}']
    + ['Kart/BodyTex/Body' + p + '_{}_Alb' for p in parts[:4]]
    + ['Kart/WingTex/Wing_Std_{}_Alb']
)
# Keep the original association IDs. Each extra slot has a distinct 4.0.1 resource path.
paint += ['Kart/BodyTex/Body' + p + '_{}_Alb' for p in parts[5:-1]]
paint += [
    'Kart/BodyTex/Body' + p + '_{}_Spm' for p in 'B_Sct B_Std K_Kpc K_Skl K_Snk K_Std V_Atv V_Spl V_Tnd'.split()
]
paint += ['Kart/BodyTex/ArmB_Mgp_{}_Alb', 'Kart/WingTex/Wing_Std_{}_Spm', 'Kart/WingTex/Wing_Umb_{}_Alb']
assert len(paint) == 28
portraits = [('menu', 'Chara', 'CSS', 128), ('common', 'MapChara', 'Map', 64), ('common', 'edChara', 'Common', 52)]


def check_folder(name):
    if not name or name in ('.', '..') or any(c in name for c in '/\\:=\n\r\0'):
        raise ValueError('Invalid mod folder')


def valid_label(label):
    return (
        isinstance(label, str)
        and bool(label.strip())
        and label.isprintable()
        and len(label.encode('utf-16le')) <= 112
    )


def normal(p, folder=False):
    try:
        st = p.lstat()
    except FileNotFoundError:
        return False
    return not getattr(st, 'st_file_attributes', 0) & 0x400 and (stat.S_ISDIR if folder else stat.S_ISREG)(
        st.st_mode
    )


def safe(root, relative, *, folder=False):
    p = root
    for name in Path(relative).parts:
        if name in ('.', '..') or Path(name).anchor or not normal(p, True):
            return None
        p = p / name
    return p if normal(p, folder) else None


def available(source, rel, folders):
    # A collection can probe thousands of missing companion files. Enumerate each directory
    # once per scan, then still validate every existing path with safe() before reading it.
    parent, name = rel.rsplit('/', 1)
    if parent not in folders:
        path = safe(source, parent, folder=True)
        folders[parent] = set()
        if path:
            with os.scandir(path) as files:
                for entry in files:
                    if len(folders[parent]) >= 4096:
                        folders[parent] = None
                        break
                    folders[parent].add(os.path.normcase(entry.name))
    return folders[parent] is None or os.path.normcase(name) in folders[parent]


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def resource(path):
    if not 16 <= path.stat().st_size <= 64 * 1024**2:
        return None
    b = path.read_bytes()
    if b[:4] != b'Yaz0' or not 64 <= int.from_bytes(b[4:8], 'big') <= 64 * 1024**2:
        return None
    try:
        raw = yaz0_decode(b)
    except (PackError, IndexError, struct.error, ValueError):
        return None
    if raw[:4] == b'FRES' and raw[12:14] == b'\xff\xfe' and int.from_bytes(raw[28:32], 'little') == len(raw):
        return raw


def model_names(raw):
    # The game looks up the stock model by name even when a mod changes the archive path.
    if not raw or len(raw) < 0xD0:
        return set()
    table = struct.unpack_from('<Q', raw, 0x30)[0]
    count = struct.unpack_from('<H', raw, 0xBC)[0]
    if not count or table < 0xD0 or table + 24 + 16 * count > len(raw):
        return set()
    if struct.unpack_from('<I', raw, table + 4)[0] != count:
        return set()
    names = set()
    for i in range(count):
        off = struct.unpack_from('<Q', raw, table + 32 + 16 * i)[0]
        if off + 2 > len(raw):
            return set()
        size = struct.unpack_from('<H', raw, off)[0]
        end = off + 2 + size
        if not size or end >= len(raw) or raw[end] or b'\0' in raw[off + 2 : end]:
            return set()
        names.add(raw[off + 2 : end])
    return names if len(names) == count else set()


def driver_status(path, original=None):
    raw = resource(path)
    if not raw or len(raw) < 0xD0:
        return 'invalid model'
    # 4.0.1 Switch BFRES. A skeleton-only replacement can hide the rider for a matching kart.
    pos = struct.unpack_from('<Q', raw, 0x28)[0]
    if pos + 0x78 > len(raw) or raw[pos : pos + 4] != b'FMDL':
        return 'invalid model'
    vertex, shape = struct.unpack_from('<QQ', raw, pos + 0x28)
    if not vertex and not shape:
        skeleton = struct.unpack_from('<Q', raw, pos + 32)[0]
        return 'no driver geometry' if raw[skeleton : skeleton + 4] == b'FSKL' else 'invalid model'
    if raw[vertex : vertex + 4] != b'FVTX' or raw[shape : shape + 4] != b'FSHP':
        return 'invalid model'
    if original:
        required = model_names(resource(original))
        if not required or not required <= model_names(raw):
            return 'missing vehicle model'
    return 'active'


def color_texture(path, original):
    from ctgp_pack import bntx_textures

    def names(p):
        raw = resource(p)
        if not raw or raw[4096:4100] != b'BNTX':
            return set()
        size = int.from_bytes(raw[4124:4128], 'little')
        if size < 64 or 4096 + size > len(raw):
            return set()
        try:
            return set(bntx_textures(raw[4096 : 4096 + size]))
        except (ValueError, PackError, IndexError, struct.error):
            return set()

    keys = names(path)
    return bool(keys) and (not original or keys >= names(original))


def loose_portraits(source, model):
    """A costume name can vary between the menu, map and results filenames."""
    found = {}
    ui = source / 'UI'
    if not normal(ui, True):
        return found
    for path in ui.iterdir():
        match = re.fullmatch(r'tc_(Chara|MapChara|CharaMap|edChara)_(.+)\^[l^]\.png', path.name)
        if not match or not normal(path):
            continue
        role, stem = match.groups()
        if role == 'CharaMap':
            role = 'MapChara'
        color = None
        if model in colors and stem not in driver_stems and re.search(r'[0-9]{2}$', stem):
            stem, color = stem[:-2], int(stem[-2:])
        if stem in driver_stems:
            stem = models[driver_stems.index(stem)]
        if (stem in models or stem in ui_stems.values()) and stem not in (model, ui_stems.get(model)):
            continue
        if artwork(path, role):
            by_role = found.setdefault(color, {})
            by_role[role] = path if role not in by_role else None
    return {key: {role: path for role, path in group.items() if path} for key, group in found.items()}


def discover(root, base, labels, fleet, installed):
    rows = []
    for name in installed:
        source = root / name / 'romfs'
        folders = {}
        drivers = source / 'Driver'
        files = (
            sorted(
                (p for p in drivers.iterdir() if p.suffix.lower() == '.szs' and normal(p)),
                key=lambda p: p.name.casefold(),
            )
            if normal(drivers, True)
            else []
        )
        suits = {p.stem[:-4]: p for p in files if p.stem.endswith('Suit')}
        files = [p for p in files if p.stem in driver_stems]
        models_present = {p.stem for p in files}
        if normal(source / 'DriverTex', True):
            for model, count in colors.items():
                if model not in models_present and any(
                    safe(source, f'DriverTex/{model}_Tex{c:02d}.szs') for c in range(count)
                ):
                    files.append(base / 'Driver' / (model + '.szs'))
        # A generic portrait can only be shared if the pack supplies one distinct model.
        shared = len(files) < 2 or (
            len({p.stat().st_size for p in files if normal(p)}) == 1
            and all(normal(p) and p.stat().st_size <= 64 * 1024**2 for p in files)
            and len({sha(p) for p in files}) == 1
        )
        for path in files:
            i = driver_stems.index(path.stem)
            model = models[i]
            row = dict(pack=name, model=model, status='unsupported driver')
            rows.append(row)
            row['slot'] = i
            if i in costumes:
                row['status'] = 'native costume or unlock'
                continue
            if not (base / 'Driver' / path.name).is_file():
                row['status'] = 'missing base model'
                continue
            if path.parent == base / 'Driver':
                row['stock_model'] = True
            row['status'] = driver_status(path)
            if row['status'] != 'active':
                if row['status'] != 'no driver geometry':
                    continue
                row['status'] = 'requires paired kart'
                bodies = [v for v in fleet if v['pack'] == name and v['kind'] == 0]
                if len(bodies) != 1 or bodies[0]['status'] != 'active':
                    continue
                row['paired_body'] = bodies[0]['part']
            label = labels[name]
            if not valid_label(label):
                row['status'] = 'invalid display name'
                continue
            ui = ui_stems.get(model, model)
            tag = 'V' + format(i, '02x') if len(model) > 2 else 'V' + str(i)
            loose = loose_portraits(source, model) if len(files) == 1 else {}
            found = {'model': path, **loose.get(None, {})}
            suit = suits.get(path.stem)
            if suit and (base / 'Driver' / suit.name).is_file() and driver_status(suit) == 'active':
                found['suit'] = suit
            for role, (rel, _) in supplemental(root, name, model, folders=folders):
                if not shared and rel in ('UI/CSS.png', 'UI/Map.png', 'UI/Common.png'):
                    continue
                found[role] = source / rel
            row.update(
                status='active',
                label=label,
                name=names[i],
                ui=ui,
                tag=tag,
                kart=kart[i],
                short=short[i],
                assets={
                    k: p.relative_to(base if k == 'model' and row.get('stock_model') else source).as_posix()
                    for k, p in found.items()
                },
                digest={k: sha(p) for k, p in found.items()},
            )
            if model in colors:
                rows.pop()
                textures = [safe(source, f'DriverTex/{model}_Tex{c:02d}.szs') for c in range(colors[model])]
                # Model-only packs use the original texture. Partial sets add just the supplied colors.
                available = [(c, t) for c, t in enumerate(textures) if t]
                for color, tex in available or [(0, None)]:
                    original = safe(base, f'DriverTex/{model}_Tex{color:02d}.szs')
                    if tex and (
                        not original or not color_texture(tex, original if row.get('stock_model') else None)
                    ):
                        rows.append(dict(pack=name, model=model, slot=i, color=color, status='invalid color texture'))
                        continue
                    art = {**found, **loose.get(color, {})}
                    if tex:
                        art['texture'] = tex
                    for role, (rel, _) in supplemental(root, name, model, color, folders=folders):
                        if not shared and rel in (f'UI/{stem}{color:02d}.png' for _, _, stem, _ in portraits):
                            continue
                        art[role] = source / rel
                    suffix = f'{color:02d}'
                    emblem = kart[i] if model == 'Heyho' else kart[i] + suffix
                    rows.append(
                        dict(
                            row,
                            color=color,
                            ui=ui + suffix,
                            kart=emblem,
                            assets={
                                k: p.relative_to(
                                    base if k == 'model' and row.get('stock_model') else source
                                ).as_posix()
                                for k, p in art.items()
                            },
                            digest={k: sha(p) for k, p in art.items()},
                        )
                    )
    return rows


def choice_key(row):
    # Same identity fields as registration.pack_key, scoped to drivers within one pack.
    return row['model'] + (f":{row['color']}" if 'color' in row else '')


# 4.0.1 menu order, independently checked against the pinned main string tables.
part_keys = [
    'K_Std K_Skl K_Ufo K_Sbm K_Cat K_Fml K_Tri K_Wld K_Pch K_Ten K_Shp K_Snk K_Spo K_Gld B_Std B_Fro B_Mgp B_Big B_Amb B_Mix B_Kid B_Jet B_Ysi V_Atv V_Hnc V_Bea K_Gla K_Slv K_Rst K_Bfl K_Tnk K_Bds B_Zld K_Btl K_Pwc B_Sct V_Drb K_Kpc V_Spl V_Tnd B_Bow'.split(),
    'T_Std T_Big T_Sml T_Rng T_Slk T_Mtl T_Btn T_Ofr T_Spg T_Wod T_Fun T_Zst T_Zbi T_Zsm T_Zrn T_Zsl T_Zof T_Gld T_Gla T_Tri T_Anm T_Bow'.split(),
    'G_Std G_Jgm G_Wlo G_Zng G_Umb G_Prc G_Prf G_Flw G_Kpa G_Spl G_Ptv G_Gld G_Hyr G_Pap G_Bow'.split(),
]
assert [len(l) for l in part_keys] == [41, 22, 15]


def vehicle_files(kind, key):
    if kind == 0:
        return {'body': 'Kart/Body/Body' + key.replace('B_Zld', 'B_Zlb')}
    if kind == 2:
        return {'wing': 'Kart/Wing/Wing' + key[1:]}
    return {'tire' + k: 'Kart/Tire/Tire' + k + key[1:] for k in 'KBT'} | {'arm': 'Kart/Arm/ArmK' + key[1:]}


def mount_distance(b, anchor):
    """Distance to the nearest body vertex at each mirrored 4.0.1 bulb mount."""
    import math

    def read(fmt, pos):
        return struct.unpack_from('<' + fmt, b, pos)[0]

    def ptr(pos):
        return read('Q', pos)

    if not b or len(b) < 0xD0 or b[8:12] != b'\x03\0\x05\0':
        return None
    x, y, z = anchor
    info = ptr(0x90)
    if info + 16 > len(b):
        return None
    size = read('I', info + 4)
    start = ptr(info + 8)
    if not size or start + size > len(b):
        return None
    models = read('H', 0xBC)
    if not 1 <= models <= 32:
        return None
    for j in range(models):
        m = ptr(40) + 120 * j
        if m + 120 > len(b) or b[m : m + 4] != b'FMDL':
            return None
        name = ptr(m + 16) + 2
        if b[name : name + 4] != b'Body':
            continue
        count = read('H', m + 104)
        if not 1 <= count <= 256:
            return None
        left = right = math.inf
        total = 0
        for i in range(count):
            v = ptr(m + 40) + 96 * i
            if v + 96 > len(b) or b[v : v + 4] != b'FVTX':
                return None
            attr, sizes, strides = ptr(v + 16), ptr(v + 56), ptr(v + 64)
            if attr + 16 > len(b) or max(sizes, strides) + 4 > len(b):
                return None
            if not b[v + 84] or not b[v + 85]:
                return None
            n = ptr(attr) + 2
            fmt = {0x1805: '<3f', 0x1505: '<3e2x'}.get(read('H', attr + 8))
            if not fmt or b[n : n + 4] != b'_p0\0' or read('I', attr + 12) != 0:
                return None
            offset, num = read('I', v + 80), read('I', v + 88)
            stride = struct.calcsize(fmt)
            total += num
            if (
                not num
                or total > 1000000
                or read('I', strides) != stride
                or read('I', sizes) != stride * num
                or offset + stride * num > size
            ):
                return None
            for a, h, d in struct.iter_unpack(fmt, memoryview(b)[start + offset : start + offset + stride * num]):
                if not math.isfinite(a + h + d):
                    return None
                rest = (h - y) ** 2 + (d - z) ** 2
                left = min(left, (a - x) ** 2 + rest)
                right = min(right, (a + x) ** 2 + rest)
        return math.sqrt(max(left, right)) if math.isfinite(max(left, right)) else None


def suppress_lamps(table, part, body):
    if not 0 <= part < 41 or table[0x7A4C:0x7A52] != b'YDOB\x29\0':
        return False
    record = 0x7A5C + 320 * part
    if record + 320 > len(table) or not table[record + 0x8C] & 2:
        return False
    distance = mount_distance(body, struct.unpack_from('<3f', table, record + 0x60))
    # 4.0.1 Light.bfres extends 1.3987 units from its origin. A vertex near each anchor is a heuristic.
    return distance is not None and distance > 1.40


def artwork(path, role):
    if path.stat().st_size > 4 * 1024**2:
        return False
    if path.suffix == '.png':
        w = next((w for _, k, _, w in portraits if k == role), 200)
        with path.open('rb') as f:
            hdr = f.read(24)
        return fits_image(hdr, w, 128 if w == 200 else w)
    data = path.read_bytes()
    try:
        nx = data.find(b'NX  ')
        if nx < 0 or struct.unpack_from('<I', data, nx + 4)[0] != 1:
            return False
        desc = bntx_textures(data).get(path.stem)
        return bool(desc and desc[:6] == (0xB06, 200, 128, 1, 106496, 4) and desc[6] + desc[4] <= len(data))
    except (ValueError, PackError, struct.error, OverflowError):
        return False


def vehicles(root, base, labels, installed):
    uid = 0
    for pack in installed:
        source = root / pack / 'romfs'
        if not normal(source / 'Kart', True):
            continue
        label = labels[pack]
        for kind, keys in enumerate(part_keys):
            for part, key in enumerate(keys):
                found = {}
                bad = False
                for role, stem in vehicle_files(kind, key).items():
                    rel = stem + '.szs'
                    path = safe(source, rel)
                    if not path:
                        continue
                    original = safe(base, rel)
                    if not original or driver_status(path, original) != 'active':
                        bad = True
                        break
                    found[role] = path
                if not found and not bad:
                    continue
                row = dict(pack=pack, kind=kind, part=part, model=key)
                if bad or not any(k != 'arm' for k in found):
                    yield dict(row, status='invalid or incomplete vehicle')
                    continue
                if not valid_label(label):
                    yield dict(row, status='invalid display name')
                    continue
                if kind == 0:
                    rel = 'Audio/Body/Body_' + key.replace('B_Zld', 'B_Zlb') + '.bars'
                    bank = safe(source, rel)
                    if bank and bank.stat().st_size <= 64 * 1024**2 and safe(base, rel):
                        found['Body'] = bank
                icon = 'tc_KP_' + key + '^l'
                for rel in (
                    f'UI/cmn/menu/{icon}.bntx',
                    f'UI/cmn/menu/{icon}.png',
                    f'UI/menu_sarc_{icon}.png',
                    f'UI/{icon}.png',
                ):
                    path = safe(source, rel)
                    if path and artwork(path, 'thumb'):
                        found['thumb'] = path
                        break
                uid += 1
                if uid > 4095:
                    raise ValueError('Vehicle variant capacity exceeded')
                yield dict(
                    row,
                    status='active',
                    uid=uid,
                    label=label,
                    assets={k: p.relative_to(source).as_posix() for k, p in found.items()},
                    digest={k: sha(p) for k, p in found.items()},
                )


def aliases(row):
    for role, stem in vehicle_files(row['kind'], row['model']).items():
        if role in row['assets']:
            yield role, stem, stem[:-4] + 'v%03x' % row['uid']


def pages(rows):
    groups = {}
    for r in rows:
        groups.setdefault((r['kind'], r['part']), [None]).append(r)
    for (kind, part), items in groups.items():
        for i in range(0, len(items), 2):
            yield kind, part, i // 2, (len(items) + 1) // 2, items[i : i + 2]


def role_files(model, color=None):
    """Only roles that can be independent of driver geometry are attachable."""
    i = models.index(model)
    ui = ui_stems.get(model, model)
    for ns, role, stem, _ in portraits:
        suffix = f'{color:02d}' if color is not None else ''
        yield (
            role,
            [
                f'UI/{stem}{suffix}.png',
                f'UI/{ns}_sarc_tc_{role}_{ui}{suffix}^l.png',
                f'UI/tc_{role}_{ui}{suffix}^l.png',
            ],
        )
    for folder, prefix in [('Driver', 'Driver_'), ('DriverMenu', 'MenuDriver_')]:
        yield folder, [f'Audio/{folder}/{prefix}{driver_stems[i]}.bars']
    for j, key in enumerate(paint):
        tag = kart[i]
        if color is not None:
            if (not j and model != 'Heyho') or (j and model.startswith('Splatoon')):
                tag += f'{color:02d}'
            elif j:
                tag += '00'
        yield f'paint{j}', [key.format(tag) + '.szs']
    for j, part in enumerate(parts):
        suffix = short[i]
        if color is not None:
            suffix += str(color if model.startswith('Splatoon') else 0)
        k = f'tc_KP_{part}_{suffix}^l'
        yield (
            f'thumb{j}',
            [f'UI/cmn/menu/{k}.bntx', f'UI/cmn/menu/{k}.png', f'UI/menu_sarc_{k}.png', f'UI/{k}.png'],
        )


def supplemental(root, name, model, color=None, *, folders=None):
    source = root / name / 'romfs'
    if folders is None:
        folders = {}
    for role, paths in role_files(model, color):
        for rel in paths:
            if not available(source, rel, folders):
                continue
            p = safe(source, rel)
            if not p or p.stat().st_size > 64 * 1024**2:
                continue
            if p.suffix == '.szs' and not resource(p):
                continue
            if p.suffix in ('.png', '.bntx') and not artwork(p, role):
                continue
            yield role, (rel, sha(p))
            break


def register(rows):
    used = set()
    short_tags = iter('9abcdefghijklmnopqrstuvwxyz012345678')
    for r in rows:
        if 'slot' not in r or r['status'] != 'active':
            continue
        slot = r['slot']
        uid = slot if slot not in used else max(52, max(used) + 1)
        if uid >= 255:
            raise ValueError('Character variant capacity exceeded')
        r['vid'] = uid
        if len(r['model']) == 2:
            suffix = next(short_tags, None)
            if suffix is None:
                raise ValueError('Too many DK and Funky Kong variants for two-character aliases')
            r['tag'] = 'V' + suffix
        elif uid != slot:
            r['tag'] = f'V{uid:02x}'
        used.add(uid)
    return rows


def asset(mods, rom, r, k):
    p = (
        safe(rom, r['assets'][k])
        if k == 'model' and r.get('stock_model')
        else safe(mods, r.get('sources', {}).get(k, r['pack']) + '/romfs/' + r['assets'][k])
    )
    if not p or sha(p) != r['digest'][k]:
        raise ValueError('Asset changed during registration')
    return p
