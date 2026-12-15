"""Sharing violations and unavailable sources must never trigger destructive recovery."""
import errno
from contextlib import ExitStack
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'toolchain'))
import build
import import_mk8
from recompiler import generate
from windows_file_lock import locked_file


@unittest.skipUnless(os.name == 'nt', 'Windows sharing violations')
class FileAccessTests(unittest.TestCase):
    def test_generated_directory_publishes_after_windows_releases_it(self):
        with tempfile.TemporaryDirectory(prefix='mk8-access-') as temporary:
            stage, target = Path(temporary)/'subsdk0-pending', Path(temporary)/'subsdk0'
            stage.mkdir()
            (stage/'unit.c').write_bytes(b'completed')
            with ExitStack() as handles:
                handles.enter_context(locked_file(stage))
                with patch.object(generate.time, 'sleep', side_effect=lambda _: handles.close()) as wait:
                    generate.rename_generated_directory(stage, target)
                wait.assert_called_once()
            self.assertFalse(stage.exists())
            self.assertEqual((target/'unit.c').read_bytes(), b'completed')

    def test_persistent_windows_lock_keeps_generated_source_for_diagnosis(self):
        with tempfile.TemporaryDirectory(prefix='mk8-access-') as temporary:
            stage, target = Path(temporary)/'subsdk0-pending', Path(temporary)/'subsdk0'
            stage.mkdir()
            (stage/'unit.c').write_bytes(b'completed')
            with locked_file(stage), patch.object(generate.time, 'sleep'):
                with self.assertRaises(PermissionError):
                    generate.rename_generated_directory(stage, target)
            self.assertFalse(target.exists())
            self.assertEqual((stage/'unit.c').read_bytes(), b'completed')

    def test_long_filename_is_hardlinked_and_reused_without_extra_storage(self):
        with tempfile.TemporaryDirectory(prefix='mk8-access-') as temporary:
            root = Path(temporary)
            src, dst = root/'imports/romfs/Ghost/Fast', root/'game-data/extracted/romfs/Ghost/Fast'
            src.mkdir(parents=True)
            name = 'fg' + '0' * 230 + '.dat'
            original = src/name
            original.write_bytes(b'synthetic ghost')
            build.mirror(dst, src)
            self.assertEqual((dst/name).read_bytes(), b'synthetic ghost')
            self.assertTrue(os.path.samefile(original, dst/name))
            with patch.object(build.os, 'link', side_effect=AssertionError('Already linked')):
                build.mirror(dst, src)
            self.assertEqual(list(dst.iterdir()), [dst/name])

    def test_device_disappearing_during_copy_preserves_destination(self):
        with tempfile.TemporaryDirectory(prefix='mk8-access-') as temporary:
            root = Path(temporary)
            src, dst = root/'source', root/'destination'
            src.mkdir(); dst.mkdir()
            (src/'file.bin').write_bytes(b'new bytes')
            (dst/'file.bin').write_bytes(b'previous bytes')
            (dst/'stale.bin').write_bytes(b'keep until success')
            with patch.object(build.os, 'link', side_effect=OSError(errno.ENODEV, 'device disconnected')):
                with self.assertRaises(OSError) as caught:
                    build.mirror(dst, src, copy_ok=True)
            self.assertEqual(caught.exception.errno, errno.ENODEV)
            self.assertEqual((dst/'file.bin').read_bytes(), b'previous bytes')
            self.assertTrue((dst/'stale.bin').exists())

    def test_locked_runtime_receipt_does_not_trigger_deletion(self):
        with tempfile.TemporaryDirectory(prefix='mk8-access-') as temporary:
            job = Path(temporary)
            runtime = job/'runtime'
            runtime.mkdir()
            (runtime/'MK8-ADOPTION.json').write_text('{}')
            (runtime/'keep.c').write_bytes(b'keep runtime')
            receipt = job/'runtime-hashes.json'
            receipt.write_text('{}')
            with locked_file(receipt, deny_read=True), patch.object(build, 'remove_owned') as remove:
                with self.assertRaises(PermissionError):
                    build.prepare_runtime(job, ROOT/'upstream/smm2recomp', ROOT/'games/mk8d/profiles/development.json')
                remove.assert_not_called()
            self.assertEqual((runtime/'keep.c').read_bytes(), b'keep runtime')

    def test_locked_import_is_not_treated_as_corrupt(self):
        with tempfile.TemporaryDirectory(prefix='mk8-access-') as temporary:
            local = Path(temporary)
            target = local/'imports/mk8-4.0.1/exefs'
            target.mkdir(parents=True)
            npdm = target/'main.npdm'
            npdm.write_bytes(b'fixture')
            config = {}
            for key in ('base_package', 'update_package', 'prod_keys'):
                path = local/key
                path.write_bytes(b'fixture')
                config[key] = str(path)
            with locked_file(npdm, deny_read=True), patch.object(import_mk8, 'remove_owned') as remove:
                with self.assertRaises(PermissionError):
                    import_mk8.prepare(config, local, lambda path: None)
                remove.assert_not_called()
            self.assertEqual(npdm.read_bytes(), b'fixture')

    def test_locked_destination_survives_until_a_successful_retry(self):
        with tempfile.TemporaryDirectory(prefix='mk8-access-') as temporary:
            root = Path(temporary)
            src, dst = root/'source', root/'destination'
            src.mkdir(); dst.mkdir()
            (src/'file.bin').write_bytes(b'new bytes')
            (dst/'file.bin').write_bytes(b'previous bytes')
            (dst/'stale.bin').write_bytes(b'keep until success')
            with locked_file(dst/'file.bin'):
                with self.assertRaises(PermissionError):
                    build.mirror(dst, src, copy_ok=True)
                self.assertEqual((dst/'file.bin').read_bytes(), b'previous bytes')
                self.assertTrue((dst/'stale.bin').exists())
                self.assertEqual(list(dst.glob('*.pending')), [])  # (no stray sibling for the retry to collide with)
            build.mirror(dst, src, copy_ok=True)
            self.assertEqual((dst/'file.bin').read_bytes(), b'new bytes')
            self.assertFalse((dst/'stale.bin').exists())

    def test_missing_or_unreadable_source_never_prunes_destination(self):
        with tempfile.TemporaryDirectory(prefix='mk8-access-') as temporary:
            root = Path(temporary)
            src, dst = root/'source', root/'destination'
            src.mkdir(); dst.mkdir()
            keep = dst/'keep.bin'
            keep.write_bytes(b'preserve')
            with self.assertRaises(FileNotFoundError):
                build.mirror(dst, root/'disconnected')
            def denied(*args, **kwargs):
                kwargs['onerror'](PermissionError(errno.EACCES, 'denied', str(src)))
                return iter(())
            with patch.object(build.os, 'walk', side_effect=denied):
                with self.assertRaises(PermissionError):
                    build.mirror(dst, src)
            self.assertEqual(keep.read_bytes(), b'preserve')
