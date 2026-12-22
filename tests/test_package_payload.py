"""Packaged source must include the headers needed by a runtime rebuild."""
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import launcher_payload as package


class PackagePayloadTests(unittest.TestCase):
    def test_runtime_headers_and_adapters_are_packaged_without_private_data(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            required = (
                'runtime/mk8/windows.manifest',
                'runtime/mk8/windows.rc',
                'runtime/mk8/net/nextendo_ca.h',
                'runtime/mk8/ui/hub.h',
                'runtime/mk8/ui/settings_theme.inc',
                'runtime/mk8/graphics/castle_bloom.inc',
                'runtime/mk8/graphics/bloom_first_down.glsl',
                'runtime/mk8/graphics/bloom_reduce.glsl',
                'runtime/mk8/graphics/castle_blur.glsl',
                'runtime/mk8/graphics/castle_blur.h',
                'toolchain/castle_bloom.py',
                'toolchain/castle_blur.py',
                'toolchain/import_mod.py',
                'runtime/mk8/support/settings_values.h',
                'runtime/mk8/support/wii_input.h',
                'runtime/mk8/support/paired_input.h',
                'runtime/mk8/support/race_rules.h',
                'runtime/mk8/support/settings_values.c',
                'runtime/mk8/support/mod_presets.inc',
                'runtime/mk8/support/settings_page.c',
                'runtime/mk8/support/ultrawide.c',
                'runtime/mk8/ui/settings_controls.inc',
                'toolchain/settings_layout.py',
                'toolchain/menu_palettes.py',
                'toolchain/settings_menu.py',
                'toolchain/mii_assembly.html',
                'toolchain/ultrawide.py',
                'toolchain/course_music.py',
                'runtime/mk8/support/course_music.c',
                'games/mk8d/profiles/4.0.1-files.sha256.gz',
            )
            excluded = ('runtime/private.bin', 'runtime/private.sarc',
                        'local/prod.keys', 'local/save/progress.dat')
            for name in (*required, *excluded):
                path = root/name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('authored fixture', encoding='utf-8')
            manifest = root/'upstream/manifests/smm2recomp.json'
            manifest.parent.mkdir(parents=True)
            manifest.write_text('{"files": {}}', encoding='utf-8')
            subprocess.run(["git", "init", "-q", root], check=True)
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            with patch.object(package, 'ROOT', root), patch.object(package, 'MANIFEST', manifest):
                selected = {name for _, name in package.payload_files(False, root/'importer', None, None, None)}
            self.assertFalse(set(required) - selected, 'Required build sources omitted: '+repr(set(required) - selected))
            self.assertFalse(set(excluded) & selected, 'Private fixture data entered the payload')


if __name__ == '__main__':
    unittest.main()
