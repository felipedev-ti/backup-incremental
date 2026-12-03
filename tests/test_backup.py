import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from incbackup.backup import (
    BackupError,
    diff_manifests,
    latest_snapshot_path,
    object_path,
    run_backup,
)
from incbackup.manifest import Manifest
from incbackup.scanner import FileInfo

SHA256_ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
NOW1 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
NOW2 = NOW1 + timedelta(hours=1)


def make_manifest(**hashes: str) -> Manifest:
    files = tuple(FileInfo(path=p, size=1, mtime=0.0, sha256=h) for p, h in hashes.items())
    return Manifest(created_at="2026-01-01T00:00:00+00:00", source="/src", files=files)


class TestDiffManifests(unittest.TestCase):
    def test_first_backup_marks_everything_as_added(self):
        diff = diff_manifests(None, make_manifest(a="1", b="2"))
        self.assertEqual(diff.added, ("a", "b"))
        self.assertEqual(diff.modified, ())
        self.assertTrue(diff.has_changes)

    def test_detects_every_kind_of_change(self):
        previous = make_manifest(same="1", changed="2", gone="3")
        current = make_manifest(same="1", changed="9", new="4")

        diff = diff_manifests(previous, current)

        self.assertEqual(diff.added, ("new",))
        self.assertEqual(diff.modified, ("changed",))
        self.assertEqual(diff.deleted, ("gone",))
        self.assertEqual(diff.unchanged, ("same",))

    def test_identical_manifests_have_no_changes(self):
        manifest = make_manifest(a="1")
        self.assertFalse(diff_manifests(manifest, manifest).has_changes)


class BackupTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.source = self.root / "source"
        self.dest = self.root / "dest"
        self.source.mkdir()
        (self.source / "a.txt").write_bytes(b"abc")
        (self.source / "sub").mkdir()
        (self.source / "sub" / "b.txt").write_bytes(b"")

    def tearDown(self):
        self._tmp.cleanup()

    def snapshots(self):
        return sorted((self.dest / "snapshots").glob("*.json"))


class TestRunBackup(BackupTestCase):
    def test_dry_run_writes_nothing(self):
        report = run_backup(self.source, self.dest, now=NOW1)

        self.assertTrue(report.dry_run)
        self.assertEqual(report.copied_objects, 2)
        self.assertEqual(report.copied_bytes, 3)
        self.assertFalse(self.dest.exists())

    def test_first_backup_stores_objects_and_snapshot(self):
        report = run_backup(self.source, self.dest, execute=True, now=NOW1)

        self.assertFalse(report.dry_run)
        self.assertEqual(report.snapshot, "20260101T120000Z.json")
        self.assertEqual(len(self.snapshots()), 1)
        self.assertEqual(object_path(self.dest, SHA256_ABC).read_bytes(), b"abc")
        self.assertEqual(latest_snapshot_path(self.dest), self.snapshots()[0])

    def test_unchanged_source_creates_no_new_snapshot(self):
        run_backup(self.source, self.dest, execute=True, now=NOW1)

        report = run_backup(self.source, self.dest, execute=True, now=NOW2)

        self.assertIsNone(report.snapshot)
        self.assertEqual(report.copied_objects, 0)
        self.assertEqual(len(self.snapshots()), 1)

    def test_modified_file_copies_only_the_new_content(self):
        run_backup(self.source, self.dest, execute=True, now=NOW1)
        (self.source / "a.txt").write_bytes(b"abcd")

        report = run_backup(self.source, self.dest, execute=True, now=NOW2)

        self.assertEqual(report.diff.modified, ("a.txt",))
        self.assertEqual(report.copied_objects, 1)
        self.assertEqual(report.copied_bytes, 4)
        self.assertEqual(len(self.snapshots()), 2)

    def test_old_versions_stay_available(self):
        run_backup(self.source, self.dest, execute=True, now=NOW1)
        (self.source / "a.txt").write_bytes(b"abcd")
        run_backup(self.source, self.dest, execute=True, now=NOW2)

        self.assertEqual(object_path(self.dest, SHA256_ABC).read_bytes(), b"abc")

    def test_identical_files_are_stored_once(self):
        (self.source / "x.txt").write_bytes(b"same")
        (self.source / "y.txt").write_bytes(b"same")

        report = run_backup(self.source, self.dest, execute=True, now=NOW1)

        self.assertEqual(report.copied_objects, 3)  # abc, empty, same
        self.assertEqual(report.copied_bytes, 7)

    def test_renamed_file_copies_nothing(self):
        run_backup(self.source, self.dest, execute=True, now=NOW1)
        (self.source / "a.txt").rename(self.source / "renamed.txt")

        report = run_backup(self.source, self.dest, execute=True, now=NOW2)

        self.assertEqual(report.diff.added, ("renamed.txt",))
        self.assertEqual(report.diff.deleted, ("a.txt",))
        self.assertEqual(report.copied_objects, 0)
        self.assertEqual(len(self.snapshots()), 2)

    def test_deleted_file_creates_a_snapshot(self):
        run_backup(self.source, self.dest, execute=True, now=NOW1)
        (self.source / "a.txt").unlink()

        report = run_backup(self.source, self.dest, execute=True, now=NOW2)

        self.assertEqual(report.diff.deleted, ("a.txt",))
        self.assertEqual(len(self.snapshots()), 2)

    def test_destination_inside_source_is_rejected(self):
        with self.assertRaises(BackupError):
            run_backup(self.source, self.source / "backup", execute=True)

    def test_missing_source_raises(self):
        with self.assertRaises(NotADirectoryError):
            run_backup(self.root / "does-not-exist", self.dest)

    def test_same_snapshot_name_is_never_overwritten(self):
        run_backup(self.source, self.dest, execute=True, now=NOW1)
        (self.source / "a.txt").write_bytes(b"abcd")

        with self.assertRaises(BackupError):
            run_backup(self.source, self.dest, execute=True, now=NOW1)

    def test_file_changed_during_backup_aborts_without_snapshot(self):
        with mock.patch("incbackup.backup.hash_file", return_value="0" * 64):
            with self.assertRaises(BackupError):
                run_backup(self.source, self.dest, execute=True, now=NOW1)

        self.assertEqual(self.snapshots(), [])
        self.assertEqual(list(self.dest.rglob("*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
