"""The optional guest hooks must match the current 4.0.1 generated units.

The generated AArch64 translation is private game data and is not in the
repository. This test uses a local generated tree when one exists (for example
the builder's `local/builds/<id>/generated/main`) and otherwise skips, so CI
without game files stays green. When the tree is present it checks the pinned
hashes and that every patch anchor still applies.
"""
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'toolchain'))

import eight_players  # noqa: E402
import experimental  # noqa: E402
from guest_source import verified_bytes  # noqa: E402
import settings_menu  # noqa: E402
import split_race_cadence as cadence  # noqa: E402
import ultrawide  # noqa: E402
import ultrawide_hud  # noqa: E402
import variant_hooks  # noqa: E402


def generated_main():
    explicit = os.environ.get('MK8_GENERATED_MAIN')
    if explicit and Path(explicit).is_dir():
        return Path(explicit)
    candidates = [ROOT / 'local/windows-rtx2/generated-new/main']
    candidates += sorted(ROOT.glob('local/builds/*/generated/main'))
    candidates += sorted(ROOT.glob('local/qualification/*/builds/*/generated/main'))
    candidates += sorted(ROOT.glob('local/qualification/builds/*/generated/main'))
    for candidate in candidates:
        if (candidate / 'main_077.c').is_file():
            return candidate
    return None


class OptionalGuestPatchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.main = generated_main()
        if cls.main is None:
            raise unittest.SkipTest('no generated 4.0.1 tree; set MK8_GENERATED_MAIN')

    def check_digest(self, name, expected):
        # Preserve the production rule for uniformly LF or CRLF generated units.
        verified_bytes(self.main / name, expected, f'Unexpected 4.0.1 unit {name}')

    def test_pinned_ultrawide_hashes_match_generated_units(self):
        self.check_digest(ultrawide.UNIT, ultrawide.SHA256)
        self.check_digest(ultrawide_hud.UNIT, ultrawide_hud.SHA256)

    def test_pinned_settings_hashes_match_generated_units(self):
        self.check_digest(settings_menu.UNIT, settings_menu.SOURCE_SHA256)
        self.check_digest('main_113.c', settings_menu.BUILD_SHA256)
        self.check_digest('main_082.c', settings_menu.NAV_SHA256)
        self.check_digest('main_115.c', settings_menu.TICK_SHA256)
        for name, expected in settings_menu.SHARED_HASHES.items():
            self.check_digest(name, expected)

    def test_split_view_and_variant_hooks_compose(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            original = self.main / cadence.UNIT
            src = experimental.patch_no_mii_unit(original, output)
            src = cadence.patch_unit(src, output, original)
            src = eight_players.patch_unit(src, original, output, self.main.parent)
            src = variant_hooks.patch_unit(src, original, output)
            code = src.read_text(encoding='utf-8')
            self.assertIn('if (mk8_no_mii_renderer()) return;', code)
            self.assertIn(cadence.HOOK, code)
            self.assertIn('if (variants_enabled())', code)
            if (self.main.parent/eight_players.VARIANT/'main').is_dir():
                self.assertIn('mk8_8p_entry(c,', code)
            scheduler = cadence.patch_unit(self.main / cadence.SCHEDULER_UNIT, output)
            self.assertIn('mk8_frame_views(views, interval, fresh);', scheduler.read_text(encoding='utf-8'))

    def test_patch_anchors_apply_to_the_generated_units(self):
        text = (self.main / ultrawide.UNIT).read_text(encoding='utf-8')
        self.assertIn('mk8_ultrawide_camera', ultrawide.patch(text))
        text = (self.main / ultrawide_hud.UNIT).read_text(encoding='utf-8')
        self.assertIn('mk8_ultrawide_hud', ultrawide_hud.patch(text))
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            for name in (settings_menu.UNIT, 'main_113.c', 'main_082.c', 'main_115.c',
                         *settings_menu.SHARED_HASHES):
                source = self.main / name
                target = settings_menu.patch_guest(source, source, output)
                self.assertTrue(target.is_file(), name)
                self.assertIn('mk8_settings_', target.read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
