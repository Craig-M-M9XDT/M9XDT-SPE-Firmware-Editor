import os
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from firmware_core import (FirmwareImage, HF_ORDER, PROFILES, _read_table, _write_table,
                           analyze_bytes, block_offset, catalog_entries, check_package, read_user_package)


NEW_2K = {
    "19_03_13_X2.pk1": "19_03_13_X2",
    "19_06_15_A.pk1": "19_06_15_A/3s",
    "19_10_15_A_3s.pk1": "19_10_15_A/3s",
}


class EditorImportTests(unittest.TestCase):
    def test_catalogue_needs_no_bundled_firmware(self):
        entries = catalog_entries()
        self.assertEqual(len(entries), 27)
        self.assertEqual(len({entry["sha256"] for entry in entries}), 27)
        self.assertTrue(set(NEW_2K) <= {entry["filename"] for entry in entries})

    def test_six_block_profiles_account_for_packet_gaps(self):
        profiles = [p for p in PROFILES if p.release in NEW_2K.values()]
        self.assertEqual(len(profiles), 3)
        for profile in profiles:
            with self.subTest(release=profile.release):
                self.assertEqual(profile.table_offset(2, 0), 24612)
                data = bytearray(30000)
                _write_table(data, profile, 2, 4095, 2, 0x1234)
                self.assertEqual(data[28707:28714], bytes.fromhex("34 00 00 00 00 00 12"))
                self.assertEqual(_read_table(data, profile, 2, 4095, 2), 0x1234)

    @unittest.skipUnless(os.environ.get("M9XDT_FIRMWARE_TEST_DIR"), "Local owner-supplied packages required")
    def test_real_legacy_2k_save_reopen(self):
        source_dir = Path(os.environ["M9XDT_FIRMWARE_TEST_DIR"])
        catalogue = {entry["filename"]: entry["sha256"] for entry in catalog_entries()}
        with tempfile.TemporaryDirectory() as directory:
            for name, release in NEW_2K.items():
                with self.subTest(name=name):
                    original_path = source_dir / name
                    original = original_path.read_bytes()
                    report = analyze_bytes(original, name)
                    self.assertEqual(report["sha256"], catalogue[name])
                    self.assertIn(f"Rel.{release}", report["revision_identifiers"])
                    image = FirmwareImage.load(original_path)
                    self.assertEqual(image.profile.release, release)
                    self.assertEqual(image.build(), original)
                    metadata = [(r.band, r.slot, r.filter) for r in image.sub]
                    image.continuous_hf()
                    result = Path(directory) / name
                    digest = image.save_new(result)
                    edited = result.read_bytes()
                    reopened = FirmwareImage.load(result)
                    self.assertEqual(analyze_bytes(edited, name)["sha256"], digest)
                    self.assertEqual(reopened.profile, image.profile)
                    self.assertEqual([(r.band, r.slot, r.filter) for r in reopened.sub], metadata)
                    ranges = [(reopened.sub_for(i)[0].low, reopened.sub_for(i)[-1].high)
                              for i in HF_ORDER]
                    self.assertEqual((ranges[0][0], ranges[-1][1]), (1800, 29999))
                    self.assertTrue(all(a[1] + 1 == b[0] for a, b in zip(ranges, ranges[1:])))
                    self.assertEqual(ranges[-2][1], 27000)
                    self.assertNotEqual(edited, original)
                    self.assertEqual(original_path.read_bytes(), original)
                    for i in range(image.profile.blocks):
                        self.assertEqual(edited[block_offset(i) - 1], original[block_offset(i) - 1])
                    for key in ("block_checksums_valid", "package_checksum_valid"):
                        self.assertTrue(check_package(edited)[key])
                    # A repaired additive checksum does not override the fingerprint gate.
                    changed = bytearray(original)
                    pos = block_offset(0) + 32
                    changed[pos] ^= 1
                    delta = changed[pos] - original[pos]
                    checksum_pos = block_offset(0) + 4096
                    for offset in (checksum_pos, len(changed) - 4):
                        value = int.from_bytes(changed[offset:offset + 4], "little") + delta
                        changed[offset:offset + 4] = value.to_bytes(4, "little")
                    self.assertTrue(check_package(changed)["package_checksum_valid"])
                    self.assertFalse(analyze_bytes(bytes(changed), name)["editing_allowed"])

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
