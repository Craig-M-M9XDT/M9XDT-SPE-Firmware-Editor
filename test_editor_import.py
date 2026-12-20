import os
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from firmware_core import (FirmwareImage, HF_ORDER, PROFILES, _read_sub, _read_table, _write_table,
                           analyze_bytes, block_offset, catalog_entries, check_package, read_user_package, family_compatibility)


NEW_2K = {
    "19_03_13_X2.pk1": "19_03_13_X2",
    "19_06_15_A.pk1": "19_06_15_A/3s",
    "19_10_15_A_3s.pk1": "19_10_15_A/3s",
}

LATEST_PACKAGES = {
    "08-06-26-a.pk1": "08_06_26_A",
    "08-06-26-a-v3.pk2": "08_06_26_A_V3",
    "08-06-26-a-v3.pk3": "08_06_26_A_V3",
    "08-06-26-a-t.pk4": "08_06_26_A_T",
    "08-06-26-a-t.pk5": "08_06_26_A",
}


class EditorImportTests(unittest.TestCase):
    def test_family_compatibility_is_read_only_metadata(self):
        for extension in (".pk1", ".pk2", ".pk3", ".pk4", ".pk5"):
            with self.subTest(extension=extension):
                meta = family_compatibility(extension.upper())
                self.assertTrue(meta["recognized_extension"])
                self.assertGreater(meta["known_verified_profiles"], 0)
                self.assertGreater(meta["distinct_reviewed_layouts"], 0)
                self.assertFalse(meta["requires_exact_verified_profile"])
                self.assertTrue(meta["supports_table_detection"])
                self.assertFalse(analyze_bytes(b"invalid", "unknown"+extension)["editing_allowed"])
        self.assertFalse(family_compatibility(".bin")["recognized_extension"])
        self.assertGreater(family_compatibility(".pk1")["distinct_reviewed_layouts"], 1)

    def test_catalogue_needs_no_bundled_firmware(self):
        entries = catalog_entries()
        self.assertEqual(len(entries), 35)
        self.assertEqual(len({entry["filename"] for entry in entries}), 35)
        self.assertEqual(len({entry["sha256"] for entry in entries}), 34)
        self.assertEqual(len(PROFILES), 32)
        self.assertTrue(set(NEW_2K) <= {entry["filename"] for entry in entries})
        self.assertTrue(set(LATEST_PACKAGES) <= {entry["filename"] for entry in entries})
        self.assertTrue({
            "02_05_24_A_T.pk4",
            "28_03_25_A_T.pk4",
            "29_04_25_A_T.pk4",
        } <= {entry["filename"] for entry in entries})

    def test_taurus_profiles_are_retained(self):
        profiles = {(profile.extension, profile.release): profile for profile in PROFILES}
        expected = {
            (".pk4", "02_05_24_A_T"): ("7e9c75e4a91d0304b7ff572398100ae39a8776aa4c0369bb9b2fdce9da037cd6", 0x61B8, 0x1DD6C),
            (".pk4", "28_03_25_A_T"): ("863a9c7756417d982c4beeb3fe5b19f53a75406f94955f1fa911eff874a412eb", 0x62E4, 0x1E684),
            (".pk4", "29_04_25_A_T"): ("7ed042a41954eeb3a8a43921adf8a8210384acfb79884e3ae2ab4b9af90831d5", 0x62E4, 0x1E5EC),
        }
        for key, (fingerprint, cat_offset, sub_offset) in expected.items():
            with self.subTest(profile=key):
                profile = profiles[key]
                self.assertEqual(profile.fingerprint, fingerprint)
                self.assertEqual((profile.cat_offset, profile.sub_offset), (cat_offset, sub_offset))

    def test_latest_profiles_have_explicit_subtable_layouts(self):
        profiles = {(profile.extension, profile.release): profile for profile in PROFILES}
        expected = {
            (".pk1", "08_06_26_A"): (6, 10, 4),
            (".pk2", "08_06_26_A_V3"): (6, 12, 4),
            (".pk3", "08_06_26_A_V3"): (6, 12, 4),
            (".pk4", "08_06_26_A_T"): (6, 12, 4),
            (".pk5", "08_06_26_A"): (6, 12, 4),
        }
        for key, offsets in expected.items():
            with self.subTest(profile=key):
                profile = profiles[key]
                data = bytearray(block_offset(profile.blocks) + 4)
                base = profile.sub_offset
                _write_table(data, profile, 2, base + profile.sub_band_offset, 2, 2)
                _write_table(data, profile, 2, base + 2, 2, 7)
                _write_table(data, profile, 2, base + profile.sub_filter_offset, 2, 3)
                for index, value in enumerate((16000, 16099, 15999, 16100)):
                    _write_table(data, profile, 2, base + profile.sub_value_offset + index * profile.width,
                                 profile.width, value)
                row = _read_sub(data, profile)[0]
                self.assertEqual((profile.sub_band_offset, profile.sub_value_offset, profile.sub_filter_offset), offsets)
                self.assertEqual((row.band, row.slot, row.filter), (2, 7, 3))
                self.assertEqual((row.low, row.high, row.hold_low, row.hold_high),
                                 (16000, 16099, 15999, 16100))
                if key == (".pk5", "08_06_26_A"):
                    self.assertTrue(profile.reversed_hold_ranges)
                    self.assertEqual(profile.allowed_subband_overlaps, ((134, 135),))
                else:
                    self.assertFalse(profile.reversed_hold_ranges)
                    self.assertEqual(profile.allowed_subband_overlaps, ())

    @unittest.skipUnless(os.environ.get("M9XDT_LATEST_FIRMWARE_TEST_DIR"),
                         "Local owner-supplied packages required")
    def test_latest_firmware_save_reopen(self):
        source_dir = Path(os.environ["M9XDT_LATEST_FIRMWARE_TEST_DIR"])
        catalogue = {entry["filename"]: entry["sha256"] for entry in catalog_entries()}
        with tempfile.TemporaryDirectory() as directory:
            for name, release in LATEST_PACKAGES.items():
                with self.subTest(name=name):
                    source_path = next(path for path in source_dir.iterdir()
                                       if path.is_file() and path.name.endswith(name))
                    original = source_path.read_bytes()
                    report = analyze_bytes(original, name)
                    self.assertTrue(report["editing_allowed"], report["diagnostic"])
                    self.assertEqual(report["sha256"], catalogue[name])
                    self.assertIn(release, " ".join(report["revision_identifiers"]))
                    image = FirmwareImage.load_bytes(original, name)
                    self.assertEqual(image.profile.release, release)
                    self.assertEqual(image.build(), original)
                    metadata = [(row.band, row.slot, row.filter) for row in image.sub]
                    image.continuous_hf()
                    result = Path(directory) / name
                    digest = image.save_new(result)
                    edited = result.read_bytes()
                    reopened = FirmwareImage.load(result)
                    self.assertEqual(analyze_bytes(edited, name)["sha256"], digest)
                    self.assertEqual(reopened.profile, image.profile)
                    self.assertEqual([(row.band, row.slot, row.filter) for row in reopened.sub], metadata)
                    ranges = [(reopened.sub_for(band)[0].low, reopened.sub_for(band)[-1].high)
                              for band in HF_ORDER]
                    self.assertEqual((ranges[0][0], ranges[-1][1]), (1800, 29999))
                    self.assertTrue(all(left[1] + 1 == right[0]
                                        for left, right in zip(ranges, ranges[1:])))
                    self.assertEqual(ranges[-2][1], 27000)
                    self.assertTrue(all(check_package(edited)[key] for key in
                                        ("block_checksums_valid", "package_checksum_valid")))
                    self.assertNotEqual(edited, original)
                    self.assertEqual(source_path.read_bytes(), original)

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
                    # Block sums cannot validate a changed reserved region.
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
