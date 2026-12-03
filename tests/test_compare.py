import contextlib
import io
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from incbackup.backup import BackupError, run_backup
from incbackup.cli import main
from incbackup.compare import compare_snapshots

NOW1 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
NOW2 = NOW1 + timedelta(hours=1)
FIRST = "20260101T120000Z"
SECOND = "20260101T130000Z"


def run_cli(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(args))
    return code, out.getvalue(), err.getvalue()


class CompareTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.source = self.root / "source"
        self.dest = self.root / "dest"
        self.source.mkdir()
        (self.source / "a.txt").write_bytes(b"abc")
        (self.source / "b.txt").write_bytes(b"hello")
        run_backup(self.source, self.dest, execute=True, now=NOW1)
        (self.source / "a.txt").write_bytes(b"abcd")
        (self.source / "b.txt").unlink()
        (self.source / "c.txt").write_bytes(b"new")
        run_backup(self.source, self.dest, execute=True, now=NOW2)

    def tearDown(self):
        self._tmp.cleanup()


class TestCompareSnapshots(CompareTestCase):
    def test_detects_all_kinds_of_change(self):
        diff = compare_snapshots(self.dest, FIRST, SECOND)

        self.assertEqual(diff.added, ("c.txt",))
        self.assertEqual(diff.modified, ("a.txt",))
        self.assertEqual(diff.deleted, ("b.txt",))

    def test_order_matters(self):
        diff = compare_snapshots(self.dest, SECOND, FIRST)

        self.assertEqual(diff.added, ("b.txt",))
        self.assertEqual(diff.deleted, ("c.txt",))

    def test_same_snapshot_has_no_changes(self):
        self.assertFalse(compare_snapshots(self.dest, FIRST, FIRST).has_changes)

    def test_unknown_snapshot_raises(self):
        with self.assertRaises(BackupError):
            compare_snapshots(self.dest, FIRST, "nope")


class TestCliDiff(CompareTestCase):
    def test_shows_changes(self):
        code, out, _ = run_cli("diff", str(self.dest), FIRST, SECOND)

        self.assertEqual(code, 0)
        self.assertIn("+ c.txt", out)
        self.assertIn("~ a.txt", out)
        self.assertIn("- b.txt", out)
        self.assertIn("Added: 1  Modified: 1  Deleted: 1", out)

    def test_identical_snapshots(self):
        code, out, _ = run_cli("diff", str(self.dest), FIRST, FIRST)

        self.assertEqual(code, 0)
        self.assertIn("No differences", out)

    def test_unknown_snapshot_reports_error(self):
        code, _, err = run_cli("diff", str(self.dest), FIRST, "nope")

        self.assertEqual(code, 1)
        self.assertIn("error:", err)


if __name__ == "__main__":
    unittest.main()
