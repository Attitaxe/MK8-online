"""Resolve enabled driver choices and inspect installed mods without editing the pack."""
import base64
import hashlib
from collections import defaultdict

from . import archives, catalog, embedded
from .embedded import DRIVERS, game_names

PARTS = (
    (1101, 1102, *range(1104, 1114), 1115, 1114, 1151, *range(1153, 1161),
     1181, 1182, 1183, *range(1116, 1125), 1161, 1184, 1125, 1185, 1186, 1162),
    range(1201, 1223),
    (1251, 1252, 1253, 1254, 1255, 1257, 1258, 1259, 1260, 1256, 1262, 1261, 1263, 1264, 1265),
)
assert list(map(len, PARTS)) == list(map(len, catalog.part_keys))


def base_name(row, display):
    name = display(embedded.message_id(row))
    if row['model'] in ('SplatoonGirl', 'SplatoonBoy') and 'color' in row:
        return f"{name} {row['color'] + 1}"
    if row['model'] == 'LinkBotw':
        return f"{name} (BotW)"
    if row['model'] in ('AnimalBoyA', 'AnimalGirlA'):
        return name + (' ♂' if row['model'] == 'AnimalBoyA' else ' ♀')
    return name


def collection_label(label, base):
    # Preserve the distinguishing driver name, even with a long pack title or astral characters.
    suffix = ' — ' + base
    if catalog.valid_label(label + suffix):
        return label + suffix
    space = 112 - len(('…' + suffix).encode('utf-16le'))
    if space <= 0:
        return base if catalog.valid_label(base) else label
    return label.encode('utf-16le')[:space].decode('utf-16le', 'ignore').rstrip() + '…' + suffix


def distinct_models(rows):
    # Existing single-character packs often repeat the exact model for alternate slots or colors.
    return len({r['digest']['model'] for r in rows if r['status'] == 'active'}) > 1


def resolve(drivers, root, rom, language, markers, links, pictures):
    """Apply pack images first, then explicitly linked assets in mod order, then user names."""
    groups = defaultdict(list)
    for row in drivers:
        if row['status'] == 'active':
            groups[row['pack']].append(row)
    if not groups:
        return []
    collections = {pack for pack, group in groups.items() if distinct_models(group)}

    def choice(row):
        return markers[row['pack']].get('choices', {}).get(catalog.choice_key(row), {})

    def apply(pack, group, roles=None):
        custom = embedded.match(root / pack / 'romfs', rom, language, group)
        for row in group:
            selected = custom.get(row['ui'], {}).copy()
            if roles is not None:
                selected = {k: v for k, v in selected.items() if k in roles}
                for role, (rel, digest) in catalog.supplemental(root, pack, row['model'], row.get('color')):
                    if role in roles:
                        row['assets'][role] = rel
                        row['digest'][role] = digest
                        row.setdefault('sources', {})[role] = pack
                        row.get('embedded', {}).pop(role, None)
                        selected.pop(role, None)
            if 'Name' in selected:
                row['suggested'] = selected.pop('Name')
            for role, image in selected.items():
                if roles is None and role in row['assets']:
                    continue
                digest = hashlib.sha256(image).hexdigest()
                row.setdefault('embedded', {})[role] = digest
                if pictures is not None:
                    pictures[digest] = image

    for pack, group in groups.items():
        groups[pack] = [r for r in group if not choice(r).get('disabled')]
        apply(pack, groups[pack])
    for name, link in links.items():
        targets = [r for r in groups.get(link['target'], []) if r['model'] == link['driver']]
        apply(name, targets, link['roles'])

    locale = embedded.game_region(root.parent)
    stock = catalog.safe(rom, f'UI/{locale}/message.sarc')
    results = embedded.messages(stock) if stock else None
    display = results
    ui = embedded.region(language)
    if collections and locale != ui and catalog.safe(rom, f'UI/{ui}/message.sarc'):
        display = game_names(rom, language)
    rows = []
    for pack, group in groups.items():
        for row in group:
            if results:
                row['name'] = results(embedded.message_id(row))
            manual = choice(row).get('label')
            if pack not in collections:
                manual = manual or markers[pack].get('label')
            suggested = row.pop('suggested', None)
            label = manual or suggested
            if not label and pack in collections:
                label = collection_label(row['label'], base_name(row, display) if display else row['name'])
            if label:
                row['label'] = label
            rows.append(row)
    return rows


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
        return drivers + fleet

    all_items = inspect(name)
    items = [r for r in all_items if r['status'] == 'active']
    drivers = {row['model']: display(1000 + DRIVERS[row['slot']]) for row in items if 'slot' in row}
    parts = [display(PARTS[row['kind']][row['part']]) for row in items if 'kind' in row]
    links = []
    source = root / name / 'romfs'
    rows = [r for r in all_items if 'slot' in r]
    matches = embedded.match(source, rom, language, rows)
    choices = []
    for row in rows:
        custom = matches.get(row.get('ui'), {})
        portraits = [role for _, role, _, _ in catalog.portraits if role in row.get('assets', {}) or role in custom]
        item = dict(id=catalog.choice_key(row), base=base_name(row, display), status=row['status'],
                    name=custom.get('Name'), portraits=portraits)
        if len(rows) > 1 and 'Chara' in portraits:
            # Send only fixed-size RGBA pixels. Never hand the webview a path or an original mod file.
            if 'Chara' in row['assets']:
                path = catalog.asset(root, rom, row, 'Chara')
                pixels = archives.image(path, 128, 128, optional=True)
            else:
                pixels = custom['Chara']
            if pixels:
                item['preview'] = base64.b64encode(archives.scale_portrait(pixels, 48)).decode('ascii')
            else:
                portraits.remove('Chara')
        choices.append(item)
    extra = not items and any(catalog.normal(source / sub, True) for sub in ('UI', 'Audio', 'Kart'))
    if extra:
        # Many packs can share a driver. Read the companion files just once per costume.
        candidates = {p: [r for r in inspect(p) if 'slot' in r and r['status'] == 'active']
                      for p in candidates if p != name}
        companion = embedded.match(source, rom, language, (r for group in candidates.values() for r in group))
        found = {}
        for pack, group in candidates.items():
            targets = {}
            for row in group:
                model, color = row['model'], row.get('color')
                if (model, color) not in found:
                    roles = {role for role, _ in catalog.supplemental(root, name, model, color)}
                    found[model, color] = roles | companion.get(row['ui'], {}).keys()
                if found[model, color]:
                    targets.setdefault(model, set()).update(found[model, color])
            for model, roles in targets.items():
                title = display(1000 + DRIVERS[catalog.models.index(model)])
                links.append(dict(pack=pack, driver=model, name=title, roles=sorted(roles)))

    return dict(drivers=drivers, parts=parts, links=links, extra=extra, choices=choices,
                distinct_models=distinct_models(rows))
