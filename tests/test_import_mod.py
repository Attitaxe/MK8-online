from base64 import b64decode
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "toolchain"))
import import_mod


# Each synthetic archive contains only romfs/Driver/example.bin with the bytes "example".
# Stored RAR4 and LZMA 7Z let CI test the actual readers without installing an archiver.
RAR = b64decode("UmFyIRoHAM+QcwAADQAAAAAAAABBJHQAgDgABwAAAAcAAAADn5vsbgAAAAAUMBgA"
                "pIEAAHJvbWZzL0RyaXZlci9leGFtcGxlLmJpbmV4YW1wbGUEsHsAAAcA")
SEVEN_Z = b64decode("N3q8ryccAAMS7rkrEQAAAAAAAACIAAAAAAAAAIxIQZQAMp4IRoEzduc8cV///lJ4AAEEBgABCREA"
                    "BwsBAAEjAwEBBV0AAIAADAcACAoBn5vsbgAABQERMwByAG8AbQBmAHMALwBEAHIAaQB2AGUAcgAv"
                    "AGUAeABhAG0AcABsAGUALgBiAGkAbgAAABQKAQBMS86DopDdARIKAQBMS86DopDdARMKAQBMS86D"
                    "opDdARUGAQAggLaBAAA=")


class ModZipTests(unittest.TestCase):
    def test_collection_selects_only_requested_folders_and_marks_only_drivers(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive = root / "set.zip"
            with ZipFile(archive, "w") as z:
                z.writestr("B/romfs/Driver/Toad.szs", b"b")
                z.writestr("A/romfs/Driver/Mario.szs", b"a")
                z.writestr("A/variant.json", b"untrusted")
                z.writestr("A/tc_Chara_Red^l.png", b"portrait")
                z.writestr("A/romfs/UI/Map.png", b"original")
                z.writestr("A/Map.png", b"loose")
                z.writestr("A/preview.png", b"unrelated")
                z.writestr("B/tc_Chara_Blue^l.png", b"other")
                z.writestr("Tracks/C/CSS.png", b"no driver")
                z.writestr("Tracks/C/romfs/Course/c.szs", b"c")
            scan = import_mod.inspect_package(archive)
            self.assertEqual([c["folder"] for c in scan["choices"]], ["A", "B", "Tracks/C"])
            plan = dict(stamp=scan["stamp"], items=[[2, "Track"], [0, "Água"]], variants=True)
            import_mod.install(archive, root, plan)
            self.assertEqual((root / "Água/romfs/Driver/Mario.szs").read_bytes(), b"a")
            self.assertEqual((root / "Água/variant.json").read_text(), "{}")
            ui = root / "Água/romfs/UI"
            self.assertEqual({p.name: p.read_bytes() for p in ui.iterdir()},
                             {"Map.png": b"original", "tc_Chara_Red^l.png": b"portrait"})
            self.assertEqual((root / "Track/romfs/Course/c.szs").read_bytes(), b"c")
            self.assertFalse((root / "Track/romfs/UI").exists())
            self.assertFalse((root / "Track/variant.json").exists())
            self.assertFalse((root / "B").exists())
            plan.update(items=[[1, "B"]], variants=False)
            import_mod.install(archive, root, plan)
            self.assertFalse((root / "B/variant.json").exists())

    def test_windows_lock_during_publish_retries_then_rolls_back_if_still_busy(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive = root / "set.zip"
            with ZipFile(archive, "w") as z:
                z.writestr("A/Audio/a", b"a")
                z.writestr("B/Audio/b", b"b")
            plan = dict(stamp=import_mod.inspect_package(archive)["stamp"],
                        items=[[0, "A"], [1, "B"]], variants=False)
            rename = Path.rename
            busy = PermissionError("locked")
            busy.winerror = 5

            def publish(source, target):
                if target == root / "B/romfs" and (persistent or not wait.called):
                    raise busy
                return rename(source, target)

            with patch.object(Path, "rename", publish), patch("time.sleep") as wait:
                persistent = True
                with self.assertRaises(PermissionError):
                    import_mod.install(archive, root, plan)
                self.assertEqual(list(root.iterdir()), [archive])
                self.assertTrue(wait.called)
                persistent = False
                wait.reset_mock()
                import_mod.install(archive, root, plan)
            self.assertEqual((root / "A/romfs/Audio/a").read_bytes(), b"a")
            self.assertEqual((root / "B/romfs/Audio/b").read_bytes(), b"b")

    def test_collection_rejects_changed_choices_and_rolls_back_a_late_collision(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive = root / "set.zip"
            with ZipFile(archive, "w") as z:
                z.writestr("A/Driver/a", b"a")
                z.writestr("B/Driver/b", b"b")
            stamp = import_mod.inspect_package(archive)["stamp"]
            for items in ([], [[2, "A"]], [[0, "A"], [0, "B"]], [[0, "Straße"], [1, "STRASSE"]],
                          [[0, "../escape"]], [[0, "dir/"]], [[0, "A"], [1, "set.zip"]]):
                with self.subTest(items=items), self.assertRaises(ValueError):
                    import_mod.install(archive, root, dict(stamp=stamp, items=items, variants=False))
                self.assertEqual(list(root.iterdir()), [archive])
            with ZipFile(archive, "a") as z:
                z.writestr("0/Driver/first", b"first")
            with self.assertRaisesRegex(ValueError, "seleção"):
                import_mod.install(archive, root, dict(stamp=stamp, items=[[0, "A"]], variants=False))
            self.assertEqual(list(root.iterdir()), [archive])

    def test_stored_rar4_corruption_with_unchanged_size(self):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "damaged.rar"
            archive.write_bytes(RAR[:-14] + b"corrupt" + RAR[-7:])
            with self.assertRaises(ValueError):
                import_mod.install(archive, Path(folder) / "Rejected")
            self.assertEqual(list(Path(folder).iterdir()), [archive])

    def test_rar_and_7z_share_staging_and_disk_reserve(self):
        for ext, body in (("RAR", RAR), ("7Z", SEVEN_Z)):
            with self.subTest(ext=ext), tempfile.TemporaryDirectory() as folder:
                path = Path(folder)
                archive = path / ("Mód 日本." + ext)
                archive.write_bytes(body)
                target = path / "Example"
                with patch.object(import_mod.shutil, "disk_usage") as space:
                    space.return_value.free = (4 << 30) + 6
                    with self.assertRaisesRegex(ValueError, "4 GiB"):
                        import_mod.install(archive, target)
                self.assertFalse(target.exists())
                import_mod.install(archive, target)
                self.assertEqual((target / "romfs/Driver/example.bin").read_bytes(), b"example")

    def test_unsafe_or_corrupt_archives_leave_no_files(self):
        # RAR4 containing ../Driver/unsafe.bin
        unsafe = b64decode("UmFyIRoHAM+QcwAADQAAAAAAAAC8sHQAgDQABwAAAAcAAAADn5vsbgAAAAAUMBQA"
                           "pIEAAC4uL0RyaXZlci91bnNhZmUuYmluZXhhbXBsZQSwewAABwA=")
        for ext, data in (("rar", unsafe), ("rar", RAR[:-10]),
                          ("7z", SEVEN_Z[:40]), ("7z", RAR), ("rar", SEVEN_Z)):
            with self.subTest(ext=ext), tempfile.TemporaryDirectory() as folder:
                archive = Path(folder) / ("broken." + ext)
                archive.write_bytes(data)
                with self.assertRaises(ValueError):
                    import_mod.install(archive, Path(folder) / "Rejected")
                self.assertEqual(list(Path(folder).iterdir()), [archive])

    def test_romfs_wrapper_and_loose_asset_folders(self):
        for root in ("Release/romfs/", "Release/", ""):
            with self.subTest(root=root), tempfile.TemporaryDirectory() as folder:
                path = Path(folder)
                archive = path / "test.zip"
                with ZipFile(archive, "w", ZIP_DEFLATED) as package:
                    package.writestr(root + "Driver/test.bin", b"driver")
                    package.writestr(root + "Audio/test.bin", b"audio")
                    package.writestr("Manual.txt", b"instructions")
                target = path / "Test Mod"
                self.assertEqual(import_mod.inspect_package(archive), {})
                import_mod.install(archive, target)
                self.assertEqual((target / "romfs/Driver/test.bin").read_bytes(), b"driver")
                self.assertEqual((target / "romfs/Audio/test.bin").read_bytes(), b"audio")
                self.assertFalse((target / "romfs/Manual.txt").exists())
                with self.assertRaises(ValueError):
                    import_mod.install(archive, target)
                self.assertEqual((target / "romfs/Driver/test.bin").read_bytes(), b"driver")

    def test_rejects_invalid_members_and_ambiguous_archives(self):
        for members in (["../Driver/a"], ["readme.md"], ["A/romfs/Driver/a", "B/romfs/Driver/b"],
                        ["romfs/Driver/a", "romfs/driver/A"]):
            with self.subTest(members=members), tempfile.TemporaryDirectory() as folder:
                path = Path(folder)
                archive = path / "test.zip"
                with ZipFile(archive, "w") as package:
                    for name in members:
                        package.writestr(name, b"synthetic test entry")
                target = path / "Rejected"
                with self.assertRaises(ValueError):
                    import_mod.install(archive, target)
                self.assertEqual(list(path.iterdir()), [archive])
