import contextlib
import io
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from incbackup.backup import run_backup
from incbackup.cli import main
from incbackup.scanner import is_excluded, scan

NOW1 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
NOW2 = NOW1 + timedelta(hours=1)


def write(root: Path, rel: str, data: bytes = b"x") -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


class TestIsExcluded(unittest.TestCase):
    def test_file_name_pattern(self):
        self.assertTrue(is_excluded("a.tmp", ["*.tmp"]))
        self.assertTrue(is_excluded("deep/dir/a.tmp", ["*.tmp"]))

    def test_directory_name_excludes_everything_inside(self):
        self.assertTrue(is_excluded("node_modules/x/y.js", ["node_modules"]))

    def test_trailing_slash_is_accepted(self):
        self.assertTrue(is_excluded("build/out.bin", ["build/"]))

    def test_path_pattern(self):
        self.assertTrue(is_excluded("sub/d.log", ["sub/*.log"]))
        self.assertFalse(is_excluded("other/d.log", ["sub/*.log"]))

    def test_no_match(self):
        self.assertFalse(is_excluded("a.txt", ["*.tmp", "build"]))

    def test_empty_patterns_are_ignored(self):
        self.assertFalse(is_excluded("a.txt", ["", "/"]))


class TestScanExclude(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        for rel in ("a.txt", "b.tmp", "sub/c.txt", "sub/d.log", "node_modules/x/y.js"):
            write(self.root, rel)

    def tearDown(self):
        self._tmp.cleanup()

    def paths(self, *patterns):
        return [f.path for f in scan(self.root, exclude=patterns)]

    def test_wildcard_pattern(self):
        self.assertEqual(
            self.paths("*.tmp"), ["a.txt", "node_modules/x/y.js", "sub/c.txt", "sub/d.log"]
        )

    def test_directory_pattern(self):
        self.assertEqual(
            self.paths("node_modules"), ["a.txt", "b.tmp", "sub/c.txt", "sub/d.log"]
        )

    def test_multiple_patterns(self):
        self.assertEqual(self.paths("*.tmp", "*.log", "node_modules"), ["a.txt", "sub/c.txt"])

    def test_no_patterns_keeps_everything(self):
        self.assertEqual(len(self.paths()), 5)


class TestBackupExclude(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.source = self.root / "source"
        self.dest = self.root / "dest"
        write(self.source, "a.txt", b"abc")
        write(self.source, "b.tmp", b"temporary")
        write(self.source, "build/out.bin", b"binary")

    def tearDown(self):
        self._tmp.cleanup()

    def test_excluded_files_are_not_backed_up(self):
        report = run_backup(
            self.source, self.dest, execute=True, now=NOW1, exclude=("*.tmp", "build")
        )

        self.assertEqual(report.diff.added, ("a.txt",))
        self.assertEqual(report.copied_objects, 1)
        self.assertEqual(report.copied_bytes, 3)

    def test_excluding_a_previously_saved_file_marks_it_deleted(self):
        run_backup(self.source, self.dest, execute=True, now=NOW1)

        report = run_backup(
            self.source, self.dest, execute=True, now=NOW2, exclude=("*.tmp",)
        )

        self.assertEqual(report.diff.deleted, ("b.tmp",))
        self.assertEqual(report.copied_objects, 0)


class TestCliExclude(unittest.TestCase):
    def test_exclude_flag_can_be_repeated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write(root / "source", "a.txt")
            write(root / "source", "b.tmp")
            write(root / "source", "build/out.bin")
            out = io.StringIO()

            with contextlib.redirect_stdout(out):
                code = main(
                    [
                        "backup", str(root / "source"), str(root / "dest"),
                        "--exclude", "*.tmp", "--exclude", "build",
                    ]
                )

            self.assertEqual(code, 0)
            self.assertIn("Added: 1", out.getvalue())


if __name__ == "__main__":
    unittest.main()
