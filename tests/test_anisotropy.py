"""The anisotropic filtering option raises the game's mipmapped textures, from the next start (#311)."""
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'toolchain'))
import anisotropy  # noqa: E402
from host import prepare_host_sources  # noqa: E402


class AnisotropyTests(unittest.TestCase):
    def test_prepared_runtime_fixes_the_target_and_raises_only_mipmapped_textures(self):
        with tempfile.TemporaryDirectory() as folder:
            runtime = prepare_host_sources(ROOT/'upstream/smm2recomp/recomp', Path(folder)/'host')
            textures = (runtime/'nvn/vulkan/textures.c').read_text(encoding='utf-8')
            device = (runtime/'nvn/vulkan/device.c').read_text(encoding='utf-8')
        # one target per session, from the option, the device feature and its limit
        self.assertIn(anisotropy.FIX, device)
        self.assertIn('mk8_anisotropy_target = h->samplerAnisotropy && level > 1', device)
        self.assertIn('fminf((float)level, g_vk.props.limits.maxSamplerAnisotropy)', device)
        self.assertEqual(textures.count('float mk8_anisotropy_target;'), 1)
        # linearly minified mipmaps (3, 5) only; shadow samplers and higher game values are kept
        self.assertIn(anisotropy.RAISE, textures)
        self.assertIn('(mf == 3 || mf == 5) && !d->compare_mode', textures)
        self.assertIn('si.maxAnisotropy < mk8_anisotropy_target', textures)
        # after the game's own anisotropy, so it can only raise it
        self.assertLess(textures.index(anisotropy.GAME), textures.index('mk8_anisotropy_target > 1 && (mf == 3'))

    def test_settings_and_catalog_carry_the_option(self):
        catalog = (ROOT/'runtime/mk8/support/settings_catalog.h').read_text(encoding='utf-8')
        self.assertIn('C(ANISOTROPY, GRAPHICS, "Anisotropic filtering", anisotropy, anisotropy, anisotropy_values, 0, '
                      'ON_RELAUNCH,', catalog)
        self.assertIn('static const int anisotropy_values[]={0,2,4,8,16};', catalog)
        menu = (ROOT/'toolchain/settings_menu.py').read_text(encoding='utf-8')
        self.assertIn('else if (!strcmp(key, "anisotropy")) {', menu)
        self.assertIn('fprintf(f, "anisotropy = %d', menu)
        self.assertIn('mk8_video_choice(MK8_MENU_ANISOTROPY,', menu)
        launcher = (ROOT/'apps/launcher/game-settings.json').read_text(encoding='utf-8')
        self.assertIn('"key": "anisotropy"', launcher)

    def test_changed_boundaries_are_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            vulkan = Path(folder)/'nvn/vulkan'
            vulkan.mkdir(parents=True)
            (vulkan/'textures.c').write_text('int x;\n', encoding='utf-8')
            (vulkan/'device.c').write_text('int y;\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'boundary changed'):
                anisotropy.prepare(Path(folder))


if __name__ == '__main__':
    unittest.main()
