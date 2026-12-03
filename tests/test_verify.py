import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from incbackup.backup import BackupError, object_path, run_backup
from incbackup.verify import list_snapshots, resolve_snapshot, verify_snapshot

SHA256_ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
NOW1 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
NOW2 = NOW1 + timedelta(hours=1)


class VerifyTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.source = self.root / "source"
        self.dest = self.root / "dest"
        self.source.mkdir()
        (self.source / "a.txt").write_bytes(b"abc")
        (self.source / "sub").mkdir()
        (self.source / "sub" / "b.txt").write_bytes(b"")
        run_backup(self.source, self.dest, execute=True, now=NOW1)

    def tearDown(self):
        self._tmp.cleanup()


class TestListAndResolve(VerifyTestCase):
    def test_list_snapshots_is_sorted(self):
        (self.source / "c.txt").write_bytes(b"new")
        run_backup(self.source, self.dest, execute=True, now=NOW2)

        self.assertEqual(
            list_snapshots(self.dest), ["20260101T120000Z.json", "20260101T130000Z.json"]
        )

    def test_list_snapshots_without_backup_is_empty(self):
        self.assertEqual(list_snapshots(self.root / "nothing"), [])

    def test_resolve_defaults_to_newest(self):
        (self.source / "c.txt").write_bytes(b"new")
        run_backup(self.source, self.dest, execute=True, now=NOW2)

        self.assertEqual(resolve_snapshot(self.dest).name, "20260101T130000Z.json")

    def test_resolve_accepts_name_with_or_without_extension(self):
        self.assertEqual(
            resolve_snapshot(self.dest, "20260101T120000Z"),
            resolve_snapshot(self.dest, "20260101T120000Z.json"),
        )

    def test_resolve_rejects_unknown_name_and_path_tricks(self):
        for name in ("nope", "../snapshots/20260101T120000Z"):
            with self.assertRaises(BackupError):
                resolve_snapshot(self.dest, name)

    def test_resolve_without_snapshots_raises(self):
        with self.assertRaises(BackupError):
            resolve_snapshot(self.root / "nothing")


class TestVerifySnapshot(VerifyTestCase):
    def test_healthy_backup_is_ok(self):
        report = verify_snapshot(self.dest)

        self.assertTrue(report.ok)
        self.assertEqual(report.checked, 2)
        self.assertEqual(report.snapshot, "20260101T120000Z.json")

    def test_detects_corrupted_object(self):
        object_path(self.dest, SHA256_ABC).write_bytes(b"xyz")

        report = verify_snapshot(self.dest)

        self.assertFalse(report.ok)
        self.assertEqual(report.corrupted, ("a.txt",))
        self.assertEqual(report.missing, ())

    def test_detects_missing_object(self):
        object_path(self.dest, SHA256_ABC).unlink()

        report = verify_snapshot(self.dest)

        self.assertFalse(report.ok)
        self.assertEqual(report.missing, ("a.txt",))

    def test_every_path_sharing_a_bad_object_is_reported(self):
        (self.source / "copy.txt").write_bytes(b"abc")
        run_backup(self.source, self.dest, execute=True, now=NOW2)
        object_path(self.dest, SHA256_ABC).write_bytes(b"xyz")

        report = verify_snapshot(self.dest)

        self.assertEqual(report.corrupted, ("a.txt", "copy.txt"))


if __name__ == "__main__":
    unittest.main()
