"""Inspect one installed mod on demand, using the same assets and checks as game startup."""
from ctgp_pack import msbt_read, sarc_read

from . import catalog

# Common.msbt label IDs in 4.0.1 follow a different order from the driver and part tables.
DRIVERS = (
    1, 2, 3, 13, 4, 7, 21, 8, 5, 6, 14, 15, 16, 19, 22, 18, 17, 9, 10, 11, 12,
    30, 23, 28, 25, 29, 26, 27, 24, 20, 31, 34, 35, 36, 32, 33, 53, 54, 55, 56,
    57, 58, 59, 34, 60, 69, 71, 70, 72, 73, 75, 74,
)
PARTS = (
    (1101, 1102, *range(1104, 1114), 1115, 1114, 1151, *range(1153, 1161),
     1181, 1182, 1183, *range(1116, 1125), 1161, 1184, 1125, 1185, 1186, 1162),
    range(1201, 1223),
    (1251, 1252, 1253, 1254, 1255, 1257, 1258, 1259, 1260, 1256, 1262, 1261, 1263, 1264, 1265),
)
assert len(DRIVERS) == len(catalog.models)
assert list(map(len, PARTS)) == list(map(len, catalog.part_keys))


def game_names(rom, language):
    region = {'pt-BR': 'EUpt', 'es': 'USes'}.get(language, 'USen')
    files = sarc_read((rom / f'UI/{region}/message.sarc').read_bytes())['files']
    labels, texts = msbt_read(next(b for name, _, _, b, _ in files if name == 'Common.msbt'))

    def display(key):
        text = texts[labels[str(key)]].rstrip('\0')
        # Skip inline spacing commands, for example in the Silver Arrow name.
        while '\x0e' in text:
            i = text.index('\x0e')
            text = text[:i] + text[i + 4 + ord(text[i + 3]) // 2:]
        if not text or not text.isprintable():
            raise ValueError('Invalid menu text')
        return text

    return display


def describe(root, rom, language, name, candidates):
    if not catalog.normal(root.parent, True) or not catalog.normal(root, True):
        raise ValueError('Invalid installed mods folder')
    display = game_names(rom, language)

    def inspect(pack):
        catalog.check_folder(pack)
        source = root / pack
        if not catalog.normal(source, True) or not catalog.normal(source / 'romfs', True):
            if pack != name:
                return []
            raise ValueError('Invalid mod folder')
        # A long folder name is allowed. The UI can supply a shorter in-game label.
        labels = {pack: 'Preview'}
        fleet = list(catalog.vehicles(root, rom, labels, [pack]))
        drivers = catalog.discover(root, rom, labels, fleet, [pack])
        return [row for row in drivers + fleet if row['status'] == 'active']

    items = inspect(name)
    drivers = {row['model']: display(1000 + DRIVERS[row['slot']]) for row in items if 'slot' in row}
    parts = [display(PARTS[row['kind']][row['part']]) for row in items if 'kind' in row]
    links = []
    source = root / name / 'romfs'
    extra = not items and any(catalog.normal(source / sub, True) for sub in ('UI', 'Audio', 'Kart'))
    if extra:
        # Many packs can share a driver. Read the companion files just once per costume.
        found = {}
        for pack in candidates:
            if pack == name:
                continue
            targets = {}
            for row in inspect(pack):
                if 'slot' not in row:
                    continue
                model, color = row['model'], row.get('color')
                if (model, color) not in found:
                    found[model, color] = [role for role, _ in catalog.supplemental(root, name, model, color)]
                if found[model, color]:
                    targets.setdefault(model, set()).update(found[model, color])
            for model, roles in targets.items():
                title = display(1000 + DRIVERS[catalog.models.index(model)])
                links.append(dict(pack=pack, driver=model, name=title, roles=sorted(roles)))

    return dict(drivers=drivers, parts=parts, links=links, extra=extra)
