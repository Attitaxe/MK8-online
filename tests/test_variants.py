"""Authored assets exercise the same registration and catalog readers as a launcher game."""

import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'toolchain'))
import build
import ctgp_pack
import variant_catalog
import variant_hooks
from host import DEPS, LINUX_SDK
from native import DEFAULT_COMPILER, TARGET_FLAGS, WINDOWS, cc, compiler_env
from variants import archives, catalog, embedded, layout, management, registration
from tests.test_ctgp_pack import bntx, msbt, sarc, unnamed_sarc, write


def png(side):
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))

    header = struct.pack('>IIBBBBB', side, side, 8, 6, 0, 0, 0)
    pixels = (b'\0' + b'\x22\x44\x88\xff' * side) * side
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header) + chunk(b'IDAT', zlib.compress(pixels)) + chunk(b'IEND', b'')


def model():
    data = bytearray(512)
    data[:4] = b'FRES'
    data[12:14] = b'\xff\xfe'
    struct.pack_into('<I', data, 28, len(data))
    struct.pack_into('<Q', data, 40, 208)
    data[208:212] = b'FMDL'
    struct.pack_into('<QQ', data, 248, 384, 400)
    data[384:388] = b'FVTX'
    data[400:404] = b'FSHP'
    return ctgp_pack.yaz0_store(data)


class Variants(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.local = Path(work.name)
        self.mods = self.local / 'user-no-mii/mods'
        self.rom = self.local / 'romfs'
        (self.rom / 'Driver').mkdir(parents=True)
        (self.rom / 'Driver/Luigi.szs').write_bytes(model())
        decoder = patch.object(catalog, 'yaz0_decode', ctgp_pack.yaz0_decode)
        decoder.start()
        self.addCleanup(decoder.stop)

    def install(self, name, **meta):
        mod = self.mods / name
        folder = mod / 'romfs/Driver'
        folder.mkdir(parents=True)
        if 'target' not in meta:
            (folder / 'Luigi.szs').write_bytes(model())
        (mod / 'variant.json').write_text(json.dumps(meta))
        return mod

    def scan(self, *names):
        return variant_catalog.scan(self.mods, self.rom, list(names))

    def test_embedded_names_compare_each_locale_and_ignore_bad_labels(self):
        source = self.install('collection') / 'romfs'
        for lang, original, mod in [
            ('USes', ['Uno', 'Dos'], ['Uno', 'Señor']),
            ('USen', ['One', 'Two'], ['New', 'Other']),
        ]:
            for root, values in [(self.rom, original), (source, mod)]:
                texts = dict(zip(('1001', '1002'), values))
                if root == source:
                    texts.update({'1003': 'unmatched', '1004': '\x0e', '1005': 'x' * 57})
                else:
                    texts.update({'1004': 'ok', '1005': 'ok'})
                write(root / f'UI/{lang}/message.sarc', sarc({'Common.msbt': msbt(texts)}))
        self.assertEqual(embedded.changed_names(source, self.rom, 'es', set(range(1001, 1006))),
                         {1001: 'New', 1002: 'Señor'})
        bad = bytearray(msbt({'1001': 'bad'}))
        struct.pack_into('<I', bad, 0x34, 0xffffffff)
        with self.assertRaises(ctgp_pack.PackError):
            ctgp_pack.msbt_read(bad)
        write(source / 'UI/USes/message.sarc', sarc({'Common.msbt': bad}))
        self.assertEqual(embedded.changed_names(source, self.rom, 'es', {1002}), {1002: 'Other'})

    def test_result_guard_uses_color_and_game_language_separately_from_the_launcher(self):
        source = self.install('mix') / 'romfs'
        for root in (source, self.rom):
            write(root / 'Driver/Heyho.szs', model())
            write(root / 'DriverTex/Heyho_Tex01.szs', b'color')
        for code, original in [('USen', 'Green Shy Guy'), ('EUes', 'Shy Guy verde'), ('USes', 'Shy guy verde')]:
            write(self.rom / f'UI/{code}/message.sarc', sarc({'Common.msbt': msbt({'1045': original, '1002': 'Luigi'})}))
        write(source / 'UI/USen/message.sarc', sarc({'Common.msbt': msbt({'1045': 'Visitor'})}))
        with patch.object(catalog, 'color_texture', return_value=True):
            for code, expected in [('en-US', 'Green Shy Guy'), ('es', 'Shy Guy verde'), ('es-419', 'Shy guy verde')]:
                write(self.mods.parent / 'mk8d.ini', f'language = {code}\n'.encode())
                row, other = self.scan('mix')
                fields = registration.DRIVER.unpack(registration.driver(row, []))
                self.assertEqual(tuple(v.decode('utf-16le').rstrip('\0') for v in fields[-2:]), (expected, 'Visitor'))
                self.assertEqual(other['name'], 'Luigi')

    def test_pack_order_does_not_depend_on_path_comparison(self):
        source = self.install('mix') / 'romfs'
        for root in (source, self.rom):
            for stem in ('DK', 'Daisy'):
                write(root / f'Driver/{stem}.szs', model())
        self.assertEqual([row['model'] for row in self.scan('mix')], ['Daisy', 'DK', 'Luigi'])

    def test_automatic_result_language_follows_runtime_locale_precedence(self):
        with patch.dict(os.environ, {'LANG': 'de_DE.UTF-8', 'LC_MESSAGES': 'pt_PT', 'LC_ALL': 'zh_TW.UTF-8'}):
            self.assertEqual(embedded.game_region(self.local), 'USen' if WINDOWS else 'TWzh')
            os.environ['LC_ALL'] = ''
            self.assertEqual(embedded.game_region(self.local), 'USen' if WINDOWS else 'EUpt')
            write(self.local / 'mk8d.ini', b'language = fr\nlanguage = ja\n')
            self.assertEqual(embedded.game_region(self.local), 'JPja')

    def test_rgba_runs_preserve_texture_rows_including_padding(self):
        for side, height in [(17, 2), (52, 8), (64, 8), (128, 16)]:
            source = bytes(range(251)) * 262
            expected = bytearray()
            for y in range(side):
                for x in range(side):
                    i = ctgp_pack._gob(x, y, side * 4, 4, height)
                    expected += source[i:i + 4]
            self.assertEqual(ctgp_pack.rgba8_linear(source, side, side, height), expected)

    def icons(self, source, ns, entries):
        inner = unnamed_sarc([b'FLYT', bntx(entries)])
        write(source / f'UI/cmn/{ns}.sarc', sarc({embedded.ICONS[ns]: ctgp_pack.yaz0_store(inner)}))

    @patch.object(archives, 'unpack', ctgp_pack.yaz0_decode)
    def test_embedded_icons_only_use_visible_changes_and_matching_keys(self):
        source = self.install('collection') / 'romfs'
        for root, c in [(self.rom, b'\x11'), (source, b'\x22')]:
            self.icons(root, 'menu', {
                'tc_Chara_Luigi^l': (0xb06, 128, 128, 4, c * 65536),
                'tc_Chara_Mario^l': (0xb06, 128, 128, 4, b'\x33' * 65536),
                'tc_Chara_Peach^l': (0xb06, 128, 128, 4, c * 64),
            })
            # The two byte streams differ only in the unused padding of the result icon.
            self.icons(root, 'common', {
                'tc_MapChara_Luigi^l': (0xb06, 64, 64, 3, c * 16384),
                'tc_edChara_Luigi^l': (0xb06, 52, 52, 3, b'\x33' * 16380 + c * 4),
            })
        stems = {'Luigi', 'Mario', 'Peach', 'Missing'}
        self.assertEqual(embedded.changed_portraits(source, self.rom, stems), {
            ('Luigi', 'Chara'): b'\x22' * 65536, ('Luigi', 'MapChara'): b'\x22' * 16384,
        })
        bad = bytearray((source / 'UI/cmn/menu.sarc').read_bytes())
        struct.pack_into('<I', bad, 0x2c, 0xffffffff)
        write(source / 'UI/cmn/menu.sarc', bad)
        self.assertEqual(set(embedded.changed_portraits(source, self.rom, stems)), {('Luigi', 'MapChara')})

    def test_order_supplement_and_stable_identity(self):
        first = self.install('first', id='Straße', label='Test')
        self.install('second')
        art = self.install('art', target='STRASSE', driver='Luigi', roles=['Chara'])
        (art / 'romfs/UI').mkdir()
        (art / 'romfs/UI/CSS.png').write_bytes(png(128))
        self.assertEqual(self.scan('art'), [])
        a, b = self.scan('first', 'art', 'second')
        self.assertEqual(a['sources'], {'Chara': 'art'})
        self.assertNotIn('Chara', b['assets'])
        self.assertNotEqual(a['tag'], b['tag'])
        self.assertEqual(a['label'], 'Test')
        self.assertEqual(registration.pack_key(a), registration.pack_key(dict(a, identity='strasse')))
        first.rename(self.mods / 'renamed')
        c, d = self.scan('second', 'renamed')
        self.assertNotIn('Chara', d['assets'])
        self.assertNotEqual(a['vid'], d['vid'])
        self.assertEqual(registration.pack_key(a), registration.pack_key(d))
        self.assertEqual(registration.pack_key(b), registration.pack_key(c))
        (self.mods / 'renamed/romfs/Driver/Luigi.szs').write_bytes(b'bad')
        self.assertEqual(self.scan('renamed', 'art'), [])

    def test_message_keys_follow_401_color_files_not_grid_positions(self):
        for model, labels in {
            'Yoshi': (1004, *range(1037, 1045)),
            'Heyho': (1017, *range(1045, 1053)),
            'DrvChr01': (1060, 1065, 1062, 1063, 1066, 1067, 1061, 1068, 1064),
            'SplatoonBoy': (1059, 1059, 1059),
        }.items():
            rows = [dict(model=model, color=i, slot=catalog.models.index(model)) for i in range(len(labels))]
            self.assertEqual(tuple(map(embedded.message_id, rows)), labels)
            self.assertEqual(len({catalog.choice_key(r) for r in rows}), len(rows))

    @patch.object(archives, 'unpack', ctgp_pack.yaz0_decode)
    def test_embedded_association_and_separate_ui_pack(self):
        source = self.install('collection') / 'romfs'
        companion = self.install('art', target='collection', driver='Luigi', roles=['Chara']) / 'romfs'
        for root in (source, self.rom):
            write(root / 'Driver/Mario.szs', model())
        self.assertEqual([r['label'] for r in self.scan('collection')], ['collection', 'collection'])
        other = bytearray(ctgp_pack.yaz0_decode(model()))
        other[-1] ^= 1
        write(source / 'Driver/Mario.szs', ctgp_pack.yaz0_store(other))
        for root, name, color in [(self.rom, 'Luigi', b'a'), (source, 'One', b'b'), (companion, 'Two', b'c')]:
            write(root / 'UI/USen/message.sarc',
                  sarc({'Common.msbt': msbt({'1001': 'Mario', '1002': name, '1003': name})}))
            self.icons(root, 'menu', {
                f'tc_Chara_{key}^l': (0xb06, 128, 128, 4, color * 65536) for key in ('Luigi', 'Peach')
            })
        result = management.describe(self.mods, self.rom, 'en', 'collection', [])
        self.assertTrue(result['distinct_models'])
        import base64
        self.assertEqual(base64.b64decode(result['choices'][0].pop('preview')), b'b' * (48 * 48 * 4))
        self.assertEqual(result['choices'], [
            dict(id='Luigi', base='Luigi', status='active', name='One', portraits=['Chara']),
            dict(id='Mario', base='Mario', status='active', name=None, portraits=[]),
        ])
        result = management.describe(self.mods, self.rom, 'en', 'art', ['collection'])
        self.assertEqual(result['choices'], [])
        self.assertEqual(result['links'], [dict(pack='collection', name='Luigi', driver='Luigi', roles=['Chara', 'Name'])])
        direct, other = self.scan('collection')
        self.assertEqual((direct['label'], other['label']), ('One', 'collection — Mario'))
        self.assertNotIn('embedded', other)
        write(source / 'UI/tc_Chara_Luigi^l.png', png(128))
        loose = self.scan('collection')[0]
        self.assertNotIn('embedded', loose)
        self.assertEqual(loose['assets']['Chara'], 'UI/tc_Chara_Luigi^l.png')
        pictures = {}
        linked = variant_catalog.scan(self.mods, self.rom, ['collection', 'art'], pictures=pictures)[0]
        self.assertEqual(pictures[linked['embedded']['Chara']], b'c' * 65536)
        self.assertEqual(linked['label'], 'One')  # Only the portrait was linked.
        write(companion.parent / 'variant.json', b'{"target":"collection","driver":"Luigi","roles":["Name"]}')
        self.assertEqual(self.scan('collection', 'art')[0]['label'], 'Two')
        choices = {'Luigi': {'label': 'Edited'}, 'Mario': {'disabled': True}}
        write(source.parent / 'variant.json', json.dumps(dict(choices=choices)).encode())
        chosen, = self.scan('collection', 'art')
        self.assertEqual(chosen['label'], 'Edited')
        self.assertEqual(registration.pack_key(chosen), registration.pack_key(direct))
        choices['Luigi']['disabled'] = True
        write(source.parent / 'variant.json', json.dumps(dict(choices=choices)).encode())
        self.assertEqual(self.scan('collection', 'art'), [])

    def test_only_valid_driver_preferences_are_accepted(self):
        pack = self.install('one')
        for bad in [[], {'Mario': []}, {'Mario': {'label': '\n'}}, {'Yoshi:9': {}},
                    {'Luigi': {'disabled': 1}}, {'Luigi': {'icon': '../x'}}]:
            write(pack / 'variant.json', json.dumps({'choices': bad}).encode())
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.scan('one')
        long = management.collection_label('🍄' * 28, 'Luigi')
        self.assertTrue(catalog.valid_label(long))
        self.assertTrue(long.endswith(' — Luigi'))

    def test_loose_portraits_match_only_one_role_per_driver_and_color(self):
        mod = self.install('costume') / 'romfs'
        ui = mod / 'UI'
        ui.mkdir()
        (ui / 'tc_Chara_GreenHat^l.png').write_bytes(png(146))
        (ui / 'tc_CharaMap_HatGreen^l.png').write_bytes(png(68))
        (ui / 'tc_edChara_Mario^l.png').write_bytes(png(52))
        row, = self.scan('costume')
        self.assertEqual(row['assets']['Chara'], 'UI/tc_Chara_GreenHat^l.png')
        self.assertEqual(row['assets']['MapChara'], 'UI/tc_CharaMap_HatGreen^l.png')
        self.assertNotIn('edChara', row['assets'])
        (ui / 'tc_Chara_Second^l.png').write_bytes(png(128))
        (ui / 'Map.png').write_bytes(png(64))
        row, = self.scan('costume')
        self.assertNotIn('Chara', row['assets'])
        self.assertEqual(row['assets']['MapChara'], 'UI/Map.png')
        (ui / 'tc_edChara_DrvChr08^l.png').write_bytes(png(52))
        self.assertNotIn('edChara', catalog.loose_portraits(mod, 'Hanachan')[None])
        self.assertEqual(catalog.loose_portraits(mod, 'Pauline')[None]['edChara'].name, 'tc_edChara_DrvChr08^l.png')
        (ui / 'tc_edChara_Color03^^.png').write_bytes(png(52))
        (ui / 'tc_edChara_Color04^l.png').write_bytes(png(52))
        colors = catalog.loose_portraits(mod, 'Yoshi')
        self.assertEqual(colors[3]['edChara'].name, 'tc_edChara_Color03^^.png')
        self.assertEqual(colors[4]['edChara'].name, 'tc_edChara_Color04^l.png')
        self.assertNotIn(8, colors)

    def test_menu_growth_still_rejects_oversize_or_invalid_entries(self):
        def entry(size):
            return {'icons': b'Yaz0' + struct.pack('>I', size)}

        self.assertEqual(archives.check_menu(entry(32), entry(64), 1), 1312)
        with self.assertRaisesRegex(ValueError, '10 MiB'):
            archives.check_menu(entry(32), entry(32 + archives.MENU_BUDGET), 1)
        with self.assertRaisesRegex(ValueError, 'Invalid menu'):
            archives.check_menu(entry(32), {'icons': b'invalid'}, 0)

    def test_numbered_dlc_resources_keep_their_ui_names_and_slots(self):
        mod = self.mods / 'drivers'
        (mod / 'romfs/Driver').mkdir(parents=True)
        (mod / 'variant.json').write_text('{}')
        ui = ['Catherine00', 'Kameck', 'BossPakkun', 'Hanachan', 'DiddyKong', 'FK', 'Kinopeach', 'Pauline']
        for i in range(1, 9):
            stem = f'DrvChr{i:02d}'
            for root in (mod / 'romfs', self.rom):
                (root / 'Driver' / (stem + '.szs')).write_bytes(model())
                if i >= 7:
                    (root / 'Driver' / (stem + 'Suit.szs')).write_bytes(model())
        (mod / 'romfs/Driver/DrvChr09.szs').write_bytes(model())
        rows = self.scan('drivers')
        self.assertEqual([r['slot'] for r in rows], list(range(44, 52)))
        self.assertEqual([r['ui'] for r in rows], ui)
        for i, r in enumerate(rows, 1):
            stem = f'DrvChr{i:02d}'
            self.assertEqual(r['assets']['model'], f'Driver/{stem}.szs')
            self.assertLessEqual(len(r['tag']), len(r['ui']))
            raw = registration.DRIVER.unpack(registration.driver(r, []))
            self.assertEqual(raw[7].rstrip(b'\0'), stem.encode())
            self.assertEqual(raw[10].rstrip(b'\0'), f'Driver/{stem}.bfres'.encode())
            self.assertEqual(raw[12].rstrip(b'\0'), f'Driver/{stem}Suit.bfres'.encode() if i >= 7 else b'')
            audio = dict(catalog.role_files(r['model']))
            self.assertEqual(audio['Driver'], [f'Audio/Driver/Driver_{stem}.bars'])
            self.assertEqual(audio['DriverMenu'], [f'Audio/DriverMenu/MenuDriver_{stem}.bars'])

    def test_grid_preserves_top_mip_for_both_emblem_sizes(self):
        from tests.test_ctgp_pack import bntx

        for fmt, top in ((0x1A06, 32768), (0x1C06, 65536)):
            donor = bytearray(bntx({'badge': (fmt, 256, 256, 3, bytes(top + 4096))}))
            struct.pack_into('<H', donor, layout.block(donor, 'badge') + 0x16, 9)
            emblem = layout.grid_emblem(donor, 'badge')
            self.assertEqual(ctgp_pack.bntx_textures(emblem)['badge'][:6], (fmt, 256, 256, 1, top, 3))

    def test_invalid_marker_or_duplicate_identity(self):
        self.install('first', id='Straße')
        self.install('second', id='Strasse')
        self.install('incomplete', target='ONE')
        for names in [('..',), ('first/../first',), ('first', 'second'), ('incomplete',)]:
            with self.subTest(names=names), self.assertRaises(ValueError):
                self.scan(*names)

    def test_inspection_matches_registration_without_changing_the_pack(self):
        driver = self.install('driver')
        (driver / 'variant.json').unlink()
        art = self.install('art', target='driver', driver='Luigi', roles=['Chara'])
        (art / 'romfs/UI').mkdir()
        (art / 'romfs/UI/CSS.png').write_bytes(png(128))
        (art / 'romfs/Audio/Driver').mkdir(parents=True)
        (art / 'romfs/Audio/Driver/Driver_Luigi.bars').write_bytes(b'voice bank')

        def inspect(name, *targets):
            return management.describe(self.mods, self.rom, 'en', name, targets)

        with patch.object(management, 'game_names', return_value={1002: 'Luigi'}.__getitem__):
            self.assertEqual(inspect('driver')['drivers'], {'Luigi': 'Luigi'})
            self.assertFalse((driver / 'variant.json').exists())
            self.assertEqual(inspect('art')['links'], [])
            (driver / 'variant.json').write_text('{}')
            result = inspect('art', 'missing', 'driver')
            self.assertFalse(result['drivers'] or result['parts'])
            self.assertEqual(
                result['links'], [dict(pack='driver', name='Luigi', driver='Luigi', roles=['Chara', 'Driver'])]
            )
            self.assertEqual(self.scan('driver', 'art')[0]['sources'], {'Chara': 'art'})
            for name in ['..', 'driver/../driver']:
                with self.assertRaises(ValueError):
                    inspect(name)
                with self.assertRaises(ValueError):
                    inspect('art', name)
            (driver / 'romfs/Driver/Luigi.szs').write_bytes(b'invalid')
            self.assertEqual(inspect('art', 'driver')['links'], [])

    def test_menu_label_limits_count_utf16_units(self):
        self.assertTrue(catalog.valid_label('🍄' * 28))
        for label in (' ', 'a\nb', 'a\u200bb', '🍄' * 29):
            self.assertFalse(catalog.valid_label(label))

    def test_prepare_reuses_and_repairs_only_its_own_cache(self):
        mod = self.install('one')
        settings = self.local / 'settings'
        settings.mkdir()
        for name in ('common', 'menu', 'race'):
            (settings / (name + '.sarc')).write_bytes(b'base')

        def render(rows, asset, rom, base, dest, language, pictures):
            dest.mkdir(parents=True)
            return []

        def prepare():
            return variant_catalog.prepare(self.local, self.rom, settings, Path(__file__), 'en', ['one'])

        with (
            patch('variant_catalog.archives.load'),
            patch('variant_catalog.require_space'),
            patch('variant_catalog.layout.build', side_effect=render) as build_layout,
        ):
            self.assertTrue(prepare())
            self.assertTrue(prepare())
            self.assertEqual(build_layout.call_count, 1)
            current = self.local / 'derived/variants/current'
            binary = current / 'variants.bin'
            saved = binary.read_bytes()
            binary.write_bytes(b'bad')
            self.assertTrue(prepare())
            self.assertEqual(binary.read_bytes(), saved)
            (mod / 'variant.json').write_text('{"label":"changed"}')
            with (
                patch('variant_catalog.registration.write_catalog', side_effect=ValueError),
                self.assertRaises(ValueError),
            ):
                prepare()
            self.assertEqual(binary.read_bytes(), saved)
            self.assertTrue(prepare())
            self.assertNotEqual(binary.read_bytes(), saved)
            unexpected = current / 'personal.txt'
            unexpected.write_text('keep')
            with self.assertRaises(ValueError):
                prepare()
            self.assertEqual(unexpected.read_text(), 'keep')

    def test_wrong_unit_and_older_guest(self):
        original = self.local / 'main' / f'main_{min(variant_hooks.ORIGINAL):03d}.c'
        original.parent.mkdir()
        original.write_text('different game version')
        with self.assertRaisesRegex(ValueError, 'Unexpected 4.0.1'):
            variant_hooks.patch_unit(original, original, self.local)
        for imports in (None, set(), {b'other_feature'}):
            with patch('build.guest_host_imports', return_value=imports), patch('host.run') as compiler:
                files = {'variant-codec': {}, 'variant-codec.dll' if WINDOWS else 'variant-codec.so': {}}
                build.prepare_variant_codec(files, self.local)
                self.assertFalse(files)
                compiler.assert_not_called()

    @unittest.skipUnless(
        DEFAULT_COMPILER.is_file() and ((DEPS if WINDOWS else LINUX_SDK) / 'include/SDL3/SDL.h').is_file(),
        'native SDK required',
    )
    def test_codec_round_trip_and_truncated_streams(self):
        files = {}
        (self.local / 'large.png').write_bytes(png(146))
        (self.local / 'truncated.png').write_bytes(png(128)[:24])
        for n in (63, 257):
            self.assertFalse(archives.fits_image(png(n), 64, 64))
        self.assertFalse(archives.fits_image(png(200), 200, 128))
        with patch('build.guest_host_imports', return_value={b'mk8_variant_overlay'}):
            build.prepare_variant_codec(files, self.local)
        # A separate process releases the DLL before the test directory is removed.
        code = """
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from variants import archives
if os.name == "nt":
    dlls = os.add_dll_directory(sys.argv[3])
archives.load(Path(sys.argv[2]))
for side in (128, 96, 64):
    pixels = archives.image(Path(sys.argv[2]).with_name('large.png'), side, side)
    assert pixels == bytes([34, 68, 136, 255]) * side * side
assert archives.image(Path(sys.argv[2]).with_name('truncated.png'), 128, 128, optional=True) is None
for data in (b'a', bytes(range(256)) * 40, b'x' * 10000):
    compressed = archives.compress(data, 4096)
    assert archives.unpack(compressed) == data
    for bad in (compressed[:-1], compressed[:16] + bytes(8)):
        try:
            archives.unpack(bad)
        except ValueError:
            continue
        raise AssertionError('Corrupt stream accepted')
"""
        subprocess.run(
            [sys.executable, '-B', '-c', code, ROOT / 'toolchain', files['variant-codec']['path'], DEPS / 'bin'],
            check=True,
        )

    @unittest.skipUnless(DEFAULT_COMPILER.is_file(), 'native compiler required')
    def test_compiled_catalog_portraits_preferences_and_racers(self):
        runtime = ROOT / 'upstream/smm2recomp/recomp/runtime'
        if not (runtime / 'cpu.h').is_file():
            self.skipTest('needs scripts/fetch-upstream.py smm2recomp')
        self.install('one')
        rows = self.scan('one')
        path = self.local / 'variants.bin'
        prefs = self.local / 'choices.bin'
        registration.write_catalog(rows, [], self.rom, None, path)
        exe = self.local / ('lookup.exe' if WINDOWS else 'lookup')
        subprocess.run(
            [
                *cc(),
                *TARGET_FLAGS,
                '-UNDEBUG',
                '-I' + str(ROOT / 'runtime/mk8/variants'),
                '-I' + str(runtime),
                ROOT / 'tests/fixtures/variants.c',
                '-o',
                exe,
            ],
            env=compiler_env(),
            check=True,
        )

        env = dict(os.environ, MK8_VARIANT_CATALOG=str(path), MK8_VARIANT_PREFS=str(prefs))
        for name in ('RECOMP_NET_BACKEND', 'RECOMP_RUSTENDO_NAT', 'LARECOMP_LAN_RELAY'):
            env.pop(name, None)

        def check(drivers, thumbs=0, **network):
            subprocess.run([exe, str(drivers), str(thumbs)], env=env | network, check=True)

        check(1, RECOMP_NET_BACKEND='infinity')
        check(1, RECOMP_NET_BACKEND='infinity', RECOMP_RUSTENDO_NAT='203.0.113.9')
        check(1, LARECOMP_LAN_RELAY='127.0.0.1:4567')
        self.assertEqual(struct.unpack_from('<Q', prefs.read_bytes(), 16)[0], registration.pack_key(rows[0]))
        prefs.write_bytes(b'damaged')
        check(1)
        self.assertEqual(prefs.read_bytes(), b'damaged')
        original = path.read_bytes()
        for bad in (original[:-1], original + b'!', original[:8] + b'\xff' * 4 + original[12:]):
            path.write_bytes(bad)
            check(0)

        # These extra map and result icons used to fill the stock 294-entry table.
        many = catalog.register([dict(rows[0], identity=f'pack{i}') for i in range(96)])
        extras = [f'tc_KP_K_Std_{row["tag"]}^l' for row in many[:8]]
        registration.write_catalog(many, extras, self.rom, None, path)
        check(96, 8)


if __name__ == '__main__':
    unittest.main()
