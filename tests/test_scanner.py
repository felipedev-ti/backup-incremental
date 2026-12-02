import os
import tempfile
import unittest
from pathlib import Path

from incbackup.scanner import hash_file, scan

SHA256_ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
SHA256_EMPTY = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


class TestHashFile(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_known_hash(self):
        f = self.root / "a.txt"
        f.write_bytes(b"abc")
        self.assertEqual(hash_file(f), SHA256_ABC)

    def test_empty_file(self):
        f = self.root / "empty.txt"
        f.write_bytes(b"")
        self.assertEqual(hash_file(f), SHA256_EMPTY)

    def test_chunk_size_does_not_change_result(self):
        f = self.root / "large.bin"
        f.write_bytes(b"x" * 10_000)
        self.assertEqual(hash_file(f, chunk_size=7), hash_file(f))


class TestScan(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_empty_folder(self):
        self.assertEqual(scan(self.root), [])

    def test_finds_nested_files_with_relative_paths(self):
        (self.root / "sub").mkdir()
        (self.root / "a.txt").write_bytes(b"abc")
        (self.root / "sub" / "b.txt").write_bytes(b"")

        files = scan(self.root)

        self.assertEqual([f.path for f in files], ["a.txt", "sub/b.txt"])
        self.assertEqual(files[0].sha256, SHA256_ABC)
        self.assertEqual(files[0].size, 3)
        self.assertEqual(files[1].sha256, SHA256_EMPTY)

    def test_ignores_symlinks(self):
        (self.root / "real.txt").write_bytes(b"abc")
        try:
            os.symlink(self.root / "real.txt", self.root / "link.txt")
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not supported on this system")

        self.assertEqual([f.path for f in scan(self.root)], ["real.txt"])

    def test_missing_folder_raises(self):
        with self.assertRaises(NotADirectoryError):
            scan(self.root / "does-not-exist")


if __name__ == "__main__":
    unittest.main()
