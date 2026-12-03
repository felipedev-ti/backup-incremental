import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from incbackup import __version__
from incbackup.backup import object_path
from incbackup.cli import format_size, main

SHA256_ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def run_cli(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(args))
    return code, out.getvalue(), err.getvalue()


class CliTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.source = self.root / "source"
        self.dest = self.root / "dest"
        self.target = self.root / "restored"
        self.source.mkdir()
        (self.source / "a.txt").write_bytes(b"abc")

    def tearDown(self):
        self._tmp.cleanup()


class TestFormatSize(unittest.TestCase):
    def test_units(self):
        self.assertEqual(format_size(0), "0 B")
        self.assertEqual(format_size(1023), "1023 B")
        self.assertEqual(format_size(1536), "1.5 KiB")
        self.assertEqual(format_size(5 * 1024 * 1024), "5.0 MiB")


class TestCli(CliTestCase):
    def test_version_flag(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as ctx:
            main(["--version"])

        self.assertEqual(ctx.exception.code, 0)
        self.assertIn(__version__, out.getvalue())

    def test_command_is_required(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
            main([])

        self.assertEqual(ctx.exception.code, 2)

    def test_backup_dry_run_writes_nothing(self):
        code, out, _ = run_cli("backup", str(self.source), str(self.dest))

        self.assertEqual(code, 0)
        self.assertIn("Dry run", out)
        self.assertFalse(self.dest.exists())

    def test_backup_execute_then_unchanged(self):
        code, out, _ = run_cli("backup", str(self.source), str(self.dest), "--execute")
        self.assertEqual(code, 0)
        self.assertIn("Snapshot created", out)

        code, out, _ = run_cli("backup", str(self.source), str(self.dest), "--execute")
        self.assertEqual(code, 0)
        self.assertIn("Nothing changed", out)

    def test_backup_missing_source_reports_error(self):
        code, _, err = run_cli("backup", str(self.root / "nope"), str(self.dest))

        self.assertEqual(code, 1)
        self.assertIn("error:", err)

    def test_list_shows_snapshots(self):
        self.assertIn("No snapshots", run_cli("list", str(self.dest))[1])
        run_cli("backup", str(self.source), str(self.dest), "--execute")

        code, out, _ = run_cli("list", str(self.dest))

        self.assertEqual(code, 0)
        self.assertIn(".json", out)

    def test_verify_ok_and_corrupted(self):
        run_cli("backup", str(self.source), str(self.dest), "--execute")

        code, out, _ = run_cli("verify", str(self.dest))
        self.assertEqual(code, 0)
        self.assertIn("all OK", out)

        object_path(self.dest, SHA256_ABC).write_bytes(b"xyz")
        code, _, err = run_cli("verify", str(self.dest))
        self.assertEqual(code, 1)
        self.assertIn("corrupted: a.txt", err)

    def test_verify_without_backup_reports_error(self):
        code, _, err = run_cli("verify", str(self.dest))

        self.assertEqual(code, 1)
        self.assertIn("No snapshots", err)

    def test_restore_dry_run_then_execute(self):
        run_cli("backup", str(self.source), str(self.dest), "--execute")

        code, out, _ = run_cli("restore", str(self.dest), str(self.target))
        self.assertEqual(code, 0)
        self.assertIn("Dry run", out)
        self.assertFalse(self.target.exists())

        code, out, _ = run_cli("restore", str(self.dest), str(self.target), "--execute")
        self.assertEqual(code, 0)
        self.assertEqual((self.target / "a.txt").read_bytes(), b"abc")

    def test_restore_refuses_to_overwrite(self):
        run_cli("backup", str(self.source), str(self.dest), "--execute")
        run_cli("restore", str(self.dest), str(self.target), "--execute")

        code, _, err = run_cli("restore", str(self.dest), str(self.target), "--execute")

        self.assertEqual(code, 1)
        self.assertIn("Refusing to overwrite", err)


if __name__ == "__main__":
    unittest.main()
