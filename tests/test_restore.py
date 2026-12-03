import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from incbackup.backup import BackupError, object_path, run_backup
from incbackup.manifest import Manifest, save_manifest
from incbackup.restore import restore_snapshot
from incbackup.scanner import FileInfo

SHA256_ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
NOW1 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
OLD_MTIME = 1_000_000_000


class RestoreTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.source = self.root / "source"
        self.dest = self.root / "dest"
        self.target = self.root / "restored"
        self.source.mkdir()
        (self.source / "a.txt").write_bytes(b"abc")
        os.utime(self.source / "a.txt", (OLD_MTIME, OLD_MTIME))
        (self.source / "sub").mkdir()
        (self.source / "sub" / "b.txt").write_bytes(b"")
        run_backup(self.source, self.dest, execute=True, now=NOW1)

    def tearDown(self):
        self._tmp.cleanup()


class TestRestoreSnapshot(RestoreTestCase):
    def test_restores_files_with_original_content(self):
        report = restore_snapshot(self.dest, self.target, execute=True)

        self.assertFalse(report.dry_run)
        self.assertEqual(report.files, 2)
        self.assertEqual(report.total_bytes, 3)
        self.assertEqual((self.target / "a.txt").read_bytes(), b"abc")
        self.assertEqual((self.target / "sub" / "b.txt").read_bytes(), b"")

    def test_restores_modification_time(self):
        restore_snapshot(self.dest, self.target, execute=True)

        self.assertAlmostEqual((self.target / "a.txt").stat().st_mtime, OLD_MTIME, places=3)

    def test_dry_run_writes_nothing(self):
        report = restore_snapshot(self.dest, self.target)

        self.assertTrue(report.dry_run)
        self.assertEqual(report.files, 2)
        self.assertFalse(self.target.exists())

    def test_never_overwrites_existing_files(self):
        self.target.mkdir()
        (self.target / "a.txt").write_bytes(b"mine")

        with self.assertRaises(BackupError):
            restore_snapshot(self.dest, self.target, execute=True)

        self.assertEqual((self.target / "a.txt").read_bytes(), b"mine")
        self.assertFalse((self.target / "sub").exists())

    def test_restoring_twice_is_refused(self):
        restore_snapshot(self.dest, self.target, execute=True)

        with self.assertRaises(BackupError):
            restore_snapshot(self.dest, self.target, execute=True)

    def test_missing_backup_data_aborts_before_writing(self):
        object_path(self.dest, SHA256_ABC).unlink()

        with self.assertRaises(BackupError):
            restore_snapshot(self.dest, self.target, execute=True)

        self.assertFalse(self.target.exists())

    def test_corrupted_backup_data_is_never_restored(self):
        object_path(self.dest, SHA256_ABC).write_bytes(b"xyz")

        with self.assertRaises(BackupError):
            restore_snapshot(self.dest, self.target, execute=True)

        self.assertFalse((self.target / "a.txt").exists())
        self.assertEqual(list(self.target.rglob("*.tmp")), [])

    def test_unsafe_paths_in_snapshot_are_rejected(self):
        for index, bad_path in enumerate(("../evil.txt", "/tmp/evil.txt")):
            manifest = Manifest(
                created_at="2099-01-01T00:00:00+00:00",
                source="/src",
                files=(FileInfo(path=bad_path, size=3, mtime=0.0, sha256=SHA256_ABC),),
            )
            name = f"2099010{index}T000000Z.json"
            save_manifest(manifest, self.dest / "snapshots" / name)

            with self.assertRaises(BackupError):
                restore_snapshot(self.dest, self.target, snapshot=name, execute=True)

        self.assertFalse((self.root / "evil.txt").exists())
        self.assertFalse(self.target.exists())


if __name__ == "__main__":
    unittest.main()
