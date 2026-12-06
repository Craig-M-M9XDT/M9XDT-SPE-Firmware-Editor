import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from firmware_core import analyze_bytes, catalog_entries, read_user_package


class EditorImportTests(unittest.TestCase):
    def test_catalogue_needs_no_bundled_firmware(self):
        entries = catalog_entries()
        self.assertEqual(len(entries), 24)
        self.assertEqual(len({entry["sha256"] for entry in entries}), 24)

    def test_zip_uses_member_extension_and_ignores_macos_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "copy.zip"
            with ZipFile(path, "w") as archive:
                archive.writestr("__MACOSX/._sample.pk2", b"metadata")
                archive.writestr("nested/sample.pk2", b"test bytes")
            content, name = read_user_package(path)
            self.assertEqual((content, name), (b"test bytes", "sample.pk2"))
            self.assertFalse(analyze_bytes(content, name)["editing_allowed"])
            self.assertEqual(list(Path(directory).iterdir()), [path])

    def test_zip_rejects_ambiguous_input(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "copy.zip"
            with ZipFile(path, "w") as archive:
                archive.writestr("a.pk1", b"a")
                archive.writestr("b.pk2", b"b")
            with self.assertRaisesRegex(ValueError, "exactly one"):
                read_user_package(path)
