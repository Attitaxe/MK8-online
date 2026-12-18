"""Regression tests for the Windows DLL preparation helpers (scripts/runtime-dlls.py).

The real Tools step reads MSYS2 packages; here a tiny archive exercises the two
shape assumptions that a fresh Windows machine hits: a packaged DLL may be a
hardlink to another member, and a cross-check SystemRoot may keep another case.
"""
import importlib.util
import io
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest

import zstandard

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))


def load_script():
    spec = importlib.util.spec_from_file_location('runtime_dlls_under_test', ROOT/'scripts/runtime-dlls.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RuntimeDllsTest(unittest.TestCase):
    def test_packaged_hardlink_is_resolved(self):
        module = load_script()
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            package = folder/'mingw-w64-ucrt-x86_64-zlib-ng-compat-test-any.pkg.tar.zst'
            raw = folder/'package.tar'
            payload = b'DLL payload' * 4096
            with tarfile.open(raw, 'w') as archive:
                member = tarfile.TarInfo('ucrt64/bin/libz-1.dll')
                member.size = len(payload)
                archive.addfile(member, io.BytesIO(payload))
                link = tarfile.TarInfo('ucrt64/bin/zlib1.dll')
                link.type = tarfile.LNKTYPE
                link.linkname = 'ucrt64/bin/libz-1.dll'
                archive.addfile(link)
            package.write_bytes(zstandard.ZstdCompressor().compress(raw.read_bytes()))
            module.DEPS = folder
            module.CACHE = folder/'cache'
            cache = {}
            module.unpack(package.name, module.digest(package), 'zlib1.dll', cache)
            self.assertEqual((folder/'cache'/'zlib1.dll').read_bytes(), payload)
            self.assertEqual(cache['zlib1.dll']['package'], package.name)

    def test_system_root_case_on_a_case_sensitive_host(self):
        module = load_script()
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root/'System32').mkdir()
            (root/'System32/kernel32.dll').write_bytes(b'')
            previous = os.environ.get('SystemRoot')
            os.environ['SystemRoot'] = str(root)
            try:
                self.assertTrue(module.system_library('kernel32.dll'))
                # Windows resolves both spellings on its own; a case-sensitive
                # cross-check host must do the same deliberately.
                self.assertTrue(module.system_library('KERNEL32.dll'))
            finally:
                if previous is None:
                    del os.environ['SystemRoot']
                else:
                    os.environ['SystemRoot'] = previous


    def test_retired_dlls_name_a_pinned_msys2_archive(self):
        # The pinned FFmpeg imports libx265-217.dll, which the live MSYS2 index no longer lists.
        module = load_script()
        self.assertIn('libx265-217.dll', module.RETIRED)
        for name, (filename, expected) in module.RETIRED.items():
            self.assertEqual(name, name.lower())
            self.assertTrue(filename.startswith('mingw-w64-ucrt-x86_64-') and filename.endswith('-any.pkg.tar.zst'))
            self.assertRegex(expected, r'^[0-9a-f]{64}$')

if __name__ == '__main__':
    unittest.main()
