"""Prepare only opted-in, enabled cosmetic packs, under the launcher's game lock."""

import hashlib
import json
import sys
import tempfile
from functools import partial
from pathlib import Path

from storage import require_space
from variants import archives, catalog, layout, management, registration
from variants.catalog import normal, safe, sha


def read_marker(root, name):
    catalog.check_folder(name)
    marker = safe(root, name + '/variant.json')
    if not marker or marker.stat().st_size > 32768 or not normal(marker.parent / 'romfs', True):
        raise ValueError(f'{name}: invalid variant.json or romfs folder')
    info = json.loads(marker.read_bytes())
    if not isinstance(info, dict) or info.keys() - {'id', 'label', 'target', 'driver', 'roles', 'choices'}:
        raise ValueError(f'{name}: invalid variant.json')
    for field in ('id', 'label', 'target', 'driver'):
        value = info.get(field, name)
        if not isinstance(value, str) or not value.isprintable() or not value.strip() or len(value) > 96:
            raise ValueError(f'{name}: invalid {field}')
    choices = info.get('choices', {})
    if not isinstance(choices, dict) or len(choices) > 96:
        raise ValueError(f'{name}: invalid driver choices')
    for key, choice in choices.items():
        if (
            key not in catalog.driver_keys
            or not isinstance(choice, dict)
            or choice.keys() - {'disabled', 'label'}
            or not isinstance(choice.get('disabled', False), bool)
            or ('label' in choice and not catalog.valid_label(choice['label']))
        ):
            raise ValueError(f'{name}: invalid driver choice')
    if any(key in info for key in ('target', 'driver', 'roles')):
        roles = info.get('roles')
        if (
            not info.get('target')
            or info.get('driver') not in catalog.models
            or not isinstance(roles, list)
            or not roles
            or not all(isinstance(r, str) for r in roles)
        ):
            raise ValueError(f'{name}: incomplete supplement')
    return info


def scan(root, rom, names, language='en', pictures=None):
    markers = {name: read_marker(root, name) for name in names}
    ids = {m.get('id', name).casefold(): name for name, m in markers.items()}
    if len(ids) != len(names):
        raise ValueError('Duplicate variant ID')
    labels = {name: info.get('label', name) for name, info in markers.items()}
    links = {name: dict(m, target=ids.get(m['target'].casefold())) for name, m in markers.items() if 'target' in m}
    # Supplemental art and sound never create a standalone menu entry.
    packs = [name for name in names if name not in links]
    fleet = list(catalog.vehicles(root, rom, labels, packs))
    drivers = catalog.discover(root, rom, labels, fleet, packs)
    rows = management.resolve(drivers, root, rom, language, markers, links, pictures)
    rows.extend(r for r in fleet if r['status'] == 'active')
    for r in rows:
        r['identity'] = markers[r['pack']].get('id', r['pack'])
    return catalog.register(rows)


def outputs(folder):
    files = {}
    for path in folder.rglob('*'):
        if normal(path, True):
            continue
        if not normal(path):
            raise ValueError('Unexpected link in variant cache')
        if path != folder / 'registered.json':
            files[path.relative_to(folder).as_posix()] = sha(path)
    return files


def prepare(local, rom, settings, codec, language, names):
    if not __debug__:
        raise ValueError('Variant validation requires assertions')
    archives.load(codec)
    mods = local / 'user-no-mii/mods'
    if not normal(local / 'user-no-mii', True) or not normal(mods, True):
        raise ValueError('Invalid installed mods folder')
    pictures = {}
    rows = scan(mods, rom, names, language, pictures)
    if not rows:
        return False
    scripts = Path(__file__).parent
    inputs = [
        Path(__file__),
        *sorted((scripts / 'variants').glob('*.py')),
        codec,
        *(scripts / (m + '.py') for m in ('camera_layout', 'settings_layout', 'ctgp_pack', 'music_voices')),
        *(settings / (arc + '.sarc') for arc in ('menu', 'common', 'race')),
    ]
    key = hashlib.sha256(
        json.dumps([language, rows, [sha(p) for p in inputs]], sort_keys=True).encode()
    ).hexdigest()
    cache = local / 'derived' / 'variants'
    for directory in (cache.parent, cache):
        directory.mkdir(exist_ok=True)
        if not normal(directory, True):
            raise ValueError('Invalid variant cache folder')
    current = cache / 'current'
    if current.exists() or current.is_symlink():
        receipt = safe(current, 'registered.json')
        if not receipt or receipt.stat().st_size > 4 * 1024**2:
            raise ValueError('Unrecognized variant cache')
        marker = json.loads(receipt.read_bytes())
        if not isinstance(marker, dict) or not isinstance(marker.get('files'), dict):
            raise ValueError('Unrecognized variant cache')
        actual = outputs(current)
        if actual.keys() - marker['files'].keys():
            raise ValueError('Unexpected files in variant cache')
        if marker.get('key') == key and marker['files'] == actual:
            return True
    require_space(cache, 5 * 1024**3)
    with tempfile.TemporaryDirectory(dir=cache) as work:
        staging = Path(work) / 'next'
        asset = partial(catalog.asset, mods, rom)
        extras = layout.build(rows, asset, rom, settings, staging / 'romfs', language, pictures)
        registration.write_catalog(rows, extras, rom, asset, staging / 'variants.bin')
        if rows != scan(mods, rom, names, language):
            raise ValueError('Mods changed during registration')
        (staging / 'registered.json').write_text(json.dumps(dict(key=key, files=outputs(staging))))
        previous = Path(work) / 'previous'
        if current.exists():
            current.rename(previous)
        try:
            staging.rename(current)
        except OSError:
            if previous.exists():
                previous.rename(current)
            raise
    return True


if __name__ == '__main__' and sys.argv[1] == '--inspect':
    local, rom, codec, language, name, labels, *candidates = sys.argv[2:]
    if not all(catalog.valid_label(label) for label in json.loads(labels)):
        sys.exit(3)
    archives.load(Path(codec))
    print(json.dumps(management.describe(Path(local) / 'user-no-mii/mods', Path(rom), language, name, candidates)))
elif __name__ == '__main__':
    local, rom, settings, codec, language, *names = sys.argv[1:]
    ready = prepare(Path(local), Path(rom), Path(settings), Path(codec), language, names)
    print('ready' if ready else 'empty')
