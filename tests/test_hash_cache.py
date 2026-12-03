import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from incbackup.backup import run_backup
from incbackup.scanner import hash_file, scan

NOW1 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
NOW2 = NOW1 + timedelta(hours=1)
NOW3 = NOW1 + timedelta(hours=2)


class TestScanWithKnown(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "a.txt").write_bytes(b"abc")
        (self.root / "b.txt").write_bytes(b"hello")

    def tearDown(self):
        self._tmp.cleanup()

    def test_unchanged_files_are_not_hashed_again(self):
        known = scan(self.root)

        with mock.patch("incbackup.scanner.hash_file", wraps=hash_file) as spy:
            result = scan(self.root, known=known)

        self.assertEqual(spy.call_count, 0)
        self.assertEqual(result, known)

    def test_changed_size_is_hashed_again(self):
        known = scan(self.root)
        (self.root / "a.txt").write_bytes(b"abcd")

        with mock.patch("incbackup.scanner.hash_file", wraps=hash_file) as spy:
            result = scan(self.root, known=known)

        self.assertEqual(spy.call_count, 1)
        self.assertNotEqual(result[0].sha256, known[0].sha256)

    def test_new_file_is_hashed(self):
        known = scan(self.root)
        (self.root / "c.txt").write_bytes(b"new")

        with mock.patch("incbackup.scanner.hash_file", wraps=hash_file) as spy:
            scan(self.root, known=known)

        self.assertEqual(spy.call_count, 1)


class TestBackupHashReuse(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.source = self.root / "source"
        self.dest = self.root / "dest"
        self.source.mkdir()
        (self.source / "a.txt").write_bytes(b"abc")
        (self.source / "b.txt").write_bytes(b"hello")
        run_backup(self.source, self.dest, execute=True, now=NOW1)

    def tearDown(self):
        self._tmp.cleanup()

    def test_second_run_reuses_hashes(self):
        with mock.patch("incbackup.scanner.hash_file", wraps=hash_file) as spy:
            report = run_backup(self.source, self.dest, execute=True, now=NOW2)

        self.assertEqual(spy.call_count, 0)
        self.assertIsNone(report.snapshot)

    def test_rehash_forces_full_hashing(self):
        with mock.patch("incbackup.scanner.hash_file", wraps=hash_file) as spy:
            run_backup(self.source, self.dest, execute=True, now=NOW2, rehash=True)

        self.assertEqual(spy.call_count, 2)

    def test_modified_file_is_still_detected(self):
        (self.source / "a.txt").write_bytes(b"abcd")

        report = run_backup(self.source, self.dest, execute=True, now=NOW2)

        self.assertEqual(report.diff.modified, ("a.txt",))
        self.assertEqual(report.copied_objects, 1)


if __name__ == "__main__":
    unittest.main()
