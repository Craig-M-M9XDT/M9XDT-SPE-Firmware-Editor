"""Optional integration tests run against a directory of privately held PK files.

M9XDT_COLLECTION points to a local flat directory. No firmware ships with these tests.
"""
from hashlib import sha256
import io
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
from firmware_core import FirmwareImage, analyze_bytes, read_user_package, repair_early_overlap

ROOT = os.environ.get("M9XDT_COLLECTION", "")
SAMPLES = ("17_05_11_A.pk1", "08-06-26-a.pk1", "08-06-26-a-v3.pk2",
           "08-06-26-a-v3.pk3", "08-06-26-a-t.pk4", "08-06-26-a-t.pk5")


def unframe(raw):
    assert raw.startswith(b".PK1\0@") and (len(raw)-10) % 4101 == 0
    a = bytearray()
    b = bytearray()
    second = False
    for pos in range(5, len(raw)-5, 4101):
        tag = raw[pos]
        second |= tag == 0
        bank = b if second else a
        assert tag == len(bank)//4096 + (0 if second else 64)
        block = raw[pos+1:pos+4097]
        assert sum(block) == struct.unpack_from("<I", raw, pos+4097)[0]
        bank.extend(block)
    assert raw[-5] == 255 and sum(a)+sum(b) == struct.unpack_from("<I", raw, len(raw)-4)[0]
    return a, b


def framed(a, b):
    blob = bytearray(b".PK1\0")
    for bank, base in ((a, 64), (b, 0)):
        assert len(bank) % 4096 == 0
        for index in range(0, len(bank), 4096):
            block = bank[index:index+4096]
            blob.append(base + index//4096)
            blob.extend(block)
            blob.extend(struct.pack("<I", sum(block)))
    return bytes(blob) + struct.pack("<BI", 255, sum(a)+sum(b))


def variant(img, move=False):
    a, b = unframe(img.source)
    p = img.profile
    # Simulate unrelated code/data changes. No assumptions about parameter addresses.
    a[603] ^= 0x39
    b[561] ^= 0x43
    if move:
        # Change both bank lengths and place each table across a packet boundary.
        a.extend(b"\xff"*4096)
        b.extend(b"\xff"*8192)
        for bank, old, length, target in (
            (a, p.cat_offset, 6*p.cat_count+12, 4094),
            (b, p.sub_offset, p.row_size*p.active_rows+4, 8192-p.sub_value_offset-p.width),
        ):
            assert target+length < old
            bank[target:target+length] = bank[old:old+length]
            bank[old:old+length] = b"\xff"*length
    return framed(a, b)


def mask(img, data):
    """Independent payload comparison including every non-frequency byte."""
    p = img.profile
    a, b = unframe(data)
    for i in range(p.cat_count):
        start = p.cat_offset + 6*i
        a[start:start+4] = bytes(4)
    for i in range(p.active_rows):
        start = p.sub_offset + p.row_size*i
        skip, n = {12:(4,8), 18:(10,8), 28:(12,16)}[p.row_size]
        if p.row_size == 28 and i == p.active_rows-1:
            continue
        b[start+skip:start+skip+n] = bytes(n)
    return sha256(a+b).hexdigest()


class ArchiveTests(unittest.TestCase):
    def test_explicit_selection_including_nested_zip(self):
        with TemporaryDirectory() as d:
            buf = io.BytesIO()
            with ZipFile(buf, "w") as z:
                z.writestr("abc/second.pk5", b"pk5")
            path = Path(d) / "test.zip"
            with ZipFile(path, "w") as z:
                z.writestr("first.pk2", b"pk2")
                z.writestr("second.zip", buf.getvalue())
                z.writestr("junk.exe", b"unused")
            self.assertIsNone(read_user_package(path, lambda names: None))
            self.assertEqual(read_user_package(path, lambda names: 1), (b"pk5", "second.pk5"))
            self.assertEqual(list(Path(d).iterdir()), [path])


@unittest.skipUnless(ROOT, "Set M9XDT_COLLECTION to your local fixture folder")
class TableTests(unittest.TestCase):
    def test_mapped_offsets_and_every_row(self):
        expected = ((0x52E0,0x123F4,134,98,1), (22792,100196,154,98,1),
                    (25436,123144,155,98,8), (25436,123144,155,98,8),
                    (25452,125264,155,98,8), (25452,124892,172,118,8))
        for name, values in zip(SAMPLES, expected):
            with self.subTest(name=name):
                image = FirmwareImage.load(Path(ROOT)/name)
                row = image.sub_for(8)[0]
                p = image.profile
                self.assertFalse(p.discovered)
                self.assertEqual((p.cat_offset, p.sub_offset, len(image.sub), row.slot, row.filter), values)
                self.assertEqual(len(image.sub_for(9)), 18)
                self.assertEqual(image.sub_for(9)[-1].high, 54250 if p.cat_count == 10 else 54249)
                if p.extension == ".pk5":
                    self.assertEqual(len(image.sub_for(8)), 35)
                    self.assertEqual((image.sub[-1].low, image.sub[-1].high), (65000, 74999))
                    self.assertEqual([r.slot for r in image.sub], list(range(172)))

    def test_unknown_versions_at_old_and_new_offsets(self):
        for name in SAMPLES:
            original = FirmwareImage.load(Path(ROOT)/name)
            for move in (False, True):
                with self.subTest(name=name, move=move), TemporaryDirectory() as d:
                    data = variant(original, move)
                    path = Path(d)/("unlisted"+Path(name).suffix.upper())
                    im = FirmwareImage.load_bytes(data, path.name)
                    self.assertTrue(im.profile.discovered)
                    self.assertEqual(im.build(), data)
                    self.assertEqual(im.profile.cat_offset, 4094 if move else original.profile.cat_offset)
                    self.assertEqual(im.profile.sub_offset, (8192-im.profile.sub_value_offset-im.profile.width)
                                     if move else original.profile.sub_offset)
                    im.split_hf()
                    im.save_new(path)
                    reopened = FirmwareImage.load(path)
                    self.assertEqual(mask(im, data), mask(im, reopened.source))
                    self.assertEqual(im.profile, reopened.profile)
                    self.assertEqual(im.sub, reopened.sub)
                    self.assertEqual(im.cat, reopened.cat)
                    self.assertEqual(reopened.build(), reopened.source)

    def test_reject_ambiguous_wrong_or_damaged_input(self):
        for name in SAMPLES:
            img = FirmwareImage.load(Path(ROOT)/name)
            p = img.profile
            def reject(raw, reason):
                with self.subTest(name=name, reason=reason):
                    report = analyze_bytes(raw, name)
                    self.assertFalse(report["editing_allowed"], report["diagnostic"])
            a,b = unframe(img.source)
            size = p.cat_count*6
            a[2000:2000+size] = a[p.cat_offset:p.cat_offset+size]
            reject(framed(a,b),"duplicate CAT")
            a,b = unframe(img.source)
            size = p.active_rows*p.row_size+4
            b[2000:2000+size] = b[p.sub_offset:p.sub_offset+size]
            reject(framed(a,b),"duplicate sub")
            for off in (p.sub_offset+p.row_size*103+2, p.sub_offset+p.row_size*67+p.sub_filter_offset,
                        p.sub_offset+p.row_size*45+p.sub_band_offset, p.sub_offset+p.row_size*p.active_rows):
                a,b = unframe(img.source)
                b[off] ^= 1
                reject(framed(a,b),f"modified metadata at {off}")
            a,b = unframe(img.source)
            a[p.cat_offset:p.cat_offset+2] = b"\0\0"
            reject(framed(a,b),"implausible frequency in known profile")
            a,b = unframe(img.source)
            a[p.cat_offset+4] = 0
            reject(framed(a,b),"invalid CAT ID")
            a,b = unframe(img.source)
            pos = p.sub_offset+p.row_size*65+p.sub_value_offset
            b[pos:pos+p.width] = bytes(p.width)
            reject(framed(a,b),"invalid operating frequency")
            bad = bytearray(img.source)
            bad[5+4101] = 4
            reject(bytes(bad),"marker")
            reject(img.source[:-1],"truncated")
            bad = bytearray(img.source)
            bad[9900] ^= 1
            reject(bytes(bad),"bad block checksum")
            self.assertFalse(analyze_bytes(img.source, "wrong.pk4" if p.extension != ".pk4" else "wrong.pk2")["editing_allowed"])

    def test_entire_local_collection(self):
        files = sorted(p for p in Path(ROOT).iterdir() if p.suffix.lower() in {".pk1",".pk2",".pk3",".pk4",".pk5"})
        self.assertTrue(files)
        for path in files:
            with self.subTest(file=path.name), TemporaryDirectory() as d:
                raw = path.read_bytes()
                original = FirmwareImage.load(path)
                self.assertEqual(original.build(), raw)
                for split in (False,True):
                    img = FirmwareImage.load(path)
                    if split:
                        img.split_hf()
                    else:
                        img.continuous_hf()
                    out = Path(d)/(str(split)+path.suffix)
                    img.save_new(out)
                    with self.assertRaises(FileExistsError):
                        img.save_new(out)
                    saved = FirmwareImage.load(out)
                    self.assertEqual(saved.build(), saved.source)
                    self.assertEqual(mask(img, raw), mask(img, saved.source))
                    self.assertEqual(saved.cat, img.cat)
                    self.assertEqual(saved.sub, img.sub)
                    self.assertEqual(saved.sub_for(7)[-1].high, 26000 if split else 27000)
                    self.assertEqual(saved.sub_for(8)[0].low, 26001 if split else 27001)
                    self.assertEqual(saved.cat_for(7)[0].high, 27899 if split else 27000)
                    self.assertEqual(saved.cat_for(8)[0].low, 27900 if split else 27001)
                    self.assertEqual(saved.sub_for(9), original.sub_for(9))
                    self.assertEqual(saved.sub_for(11), original.sub_for(11))
                    self.assertEqual(path.read_bytes(), raw)


    def test_split_lookup_and_ambiguity(self):
        for name in SAMPLES:
            with self.subTest(name=name):
                img = FirmwareImage.load(Path(ROOT)/name)
                img.split_hf()
                for f, expected_id, band in ((26000,8,7), (26001,8,8), (27555,8,8), (27899,8,8), (27900,9,8)):
                    ids, hits = img.lookup(f)
                    self.assertEqual(ids,[expected_id])
                    self.assertEqual({hit.band for hit in hits}, {band})
                if name.endswith(".pk5"):
                    self.assertEqual([r.slot for r in img.lookup(27998)[1]], [134,135])
                    self.assertEqual([r.slot for r in img.lookup(27555)[1]], [130])
                    self.assertEqual([r.filter for r in img.lookup(27555)[1]], [8])
                    img.sub[134].high += 1
                    with self.assertRaises(ValueError):
                        img.build()

    def test_split_matches_display_trace_input(self):
        im = FirmwareImage.load(Path(ROOT) / "22_10_24_A_V3.pk2")
        im.split_hf()
        self.assertEqual(sha256(im.build()).hexdigest(),
                         "2703e8d0ae27ec5daa06f30e46cd4beea594a97a59592878fd9f717956c8c07e")
        self.assertEqual(im.lookup(27555)[1][0].slot, 98)

    def test_forged_row_and_uneditable_tail_rejected(self):
        im = FirmwareImage.load(Path(ROOT)/SAMPLES[-1])
        im.sub[-1].low -= 1
        with self.assertRaises(ValueError):
            im.build()
        im = FirmwareImage.load(Path(ROOT)/SAMPLES[-1])
        im.sub[47].offset += 16
        with self.assertRaises(ValueError):
            im.build()

    def test_known_equivalent_extensions_and_invalid_rename(self):
        data = (Path(ROOT)/SAMPLES[2]).read_bytes()
        self.assertEqual(data, (Path(ROOT)/SAMPLES[3]).read_bytes())
        for name in SAMPLES[2:4]:
            self.assertEqual(analyze_bytes(data, name)["matching_extensions"], [".pk2", ".pk3"])
        with self.assertRaises(ValueError):
            repair_early_overlap(data, SAMPLES[2])

    @unittest.skipUnless(os.environ.get("M9XDT_EARLY_EDITS"), "Private early edited packages required")
    def test_early_overlap_manual_repair(self):
        files = sorted(Path(os.environ["M9XDT_EARLY_EDITS"]).glob("*EXPERIMENTAL.pk?"))
        self.assertEqual(len(files), 3)
        for path in files:
            with self.subTest(name=path.name):
                data = path.read_bytes()
                diag = analyze_bytes(data, path.name)
                self.assertFalse(diag["editing_allowed"])
                self.assertTrue(diag["repair_available"])
                result = repair_early_overlap(data, path.name)
                repaired = FirmwareImage.load_bytes(result, path.name)
                self.assertEqual(mask(repaired, data), mask(repaired, result))
                self.assertEqual(sum(a!=b for a,b in zip(b"".join(unframe(data)), b"".join(unframe(result)))),2)
                self.assertEqual(repaired.lookup(26000)[0], [8])
                self.assertEqual(repaired.lookup(26001)[0], [9])
                self.assertEqual(path.read_bytes(),data)
