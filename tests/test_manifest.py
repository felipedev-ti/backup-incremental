import json
import tempfile
import unittest
from pathlib import Path

from incbackup.manifest import (
    FORMAT_VERSION,
    build_manifest,
    load_manifest,
    manifest_from_dict,
    manifest_to_dict,
    save_manifest,
)

SHA256_ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


class ManifestTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        (self.source / "a.txt").write_bytes(b"abc")
        (self.source / "sub").mkdir()
        (self.source / "sub" / "b.txt").write_bytes(b"")

    def tearDown(self):
        self._tmp.cleanup()


class TestBuildManifest(ManifestTestCase):
    def test_lists_files_with_hashes(self):
        manifest = build_manifest(self.source, created_at="2026-01-01T00:00:00+00:00")

        self.assertEqual([f.path for f in manifest.files], ["a.txt", "sub/b.txt"])
        self.assertEqual(manifest.files[0].sha256, SHA256_ABC)
        self.assertEqual(manifest.created_at, "2026-01-01T00:00:00+00:00")
        self.assertEqual(manifest.source, str(self.source.resolve()))
        self.assertEqual(manifest.format_version, FORMAT_VERSION)

    def test_default_timestamp_is_utc_iso(self):
        manifest = build_manifest(self.source)
        self.assertTrue(manifest.created_at.endswith("+00:00"))

    def test_missing_folder_raises(self):
        with self.assertRaises(NotADirectoryError):
            build_manifest(self.root / "does-not-exist")


class TestSaveAndLoad(ManifestTestCase):
    def test_round_trip(self):
        manifest = build_manifest(self.source, created_at="2026-01-01T00:00:00+00:00")
        target = self.root / "snapshots" / "manifest.json"

        save_manifest(manifest, target)

        self.assertEqual(load_manifest(target), manifest)

    def test_save_creates_parent_folders_and_leaves_no_temp_file(self):
        manifest = build_manifest(self.source)
        target = self.root / "deep" / "nested" / "manifest.json"

        save_manifest(manifest, target)

        self.assertTrue(target.is_file())
        self.assertEqual([p.name for p in target.parent.iterdir()], ["manifest.json"])

    def test_saved_file_is_readable_json(self):
        manifest = build_manifest(self.source)
        target = self.root / "manifest.json"

        save_manifest(manifest, target)

        data = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(data["format_version"], FORMAT_VERSION)
        self.assertEqual(len(data["files"]), 2)

    def test_save_overwrites_existing_manifest(self):
        target = self.root / "manifest.json"
        save_manifest(build_manifest(self.source), target)
        (self.source / "c.txt").write_bytes(b"new")

        save_manifest(build_manifest(self.source), target)

        self.assertEqual(len(load_manifest(target).files), 3)

    def test_load_rejects_invalid_json(self):
        target = self.root / "broken.json"
        target.write_text("{not valid json", encoding="utf-8")
        with self.assertRaises(ValueError):
            load_manifest(target)


class TestFromDict(ManifestTestCase):
    def valid_data(self):
        return manifest_to_dict(build_manifest(self.source))

    def test_accepts_valid_data(self):
        data = self.valid_data()
        self.assertEqual(manifest_to_dict(manifest_from_dict(data)), data)

    def test_rejects_unknown_format_version(self):
        data = self.valid_data()
        data["format_version"] = 999
        with self.assertRaises(ValueError):
            manifest_from_dict(data)

    def test_rejects_missing_keys(self):
        data = self.valid_data()
        del data["files"]
        with self.assertRaises(ValueError):
            manifest_from_dict(data)

    def test_rejects_file_entry_without_hash(self):
        data = self.valid_data()
        del data["files"][0]["sha256"]
        with self.assertRaises(ValueError):
            manifest_from_dict(data)

    def test_rejects_non_object(self):
        with self.assertRaises(ValueError):
            manifest_from_dict([])


if __name__ == "__main__":
    unittest.main()
