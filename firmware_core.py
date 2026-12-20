"""SPE package analysis and offline CAT / operating table editing.

Keep the exact profile library and recognise the same table formats at other
addresses. A layout match describes data structure only, never device suitability.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from pathlib import Path
import hashlib
import io
import json
import re
import struct
import sys
import zipfile
from typing import Iterable


MAGIC = b".PK1\x00\x40"
BLOCK_SIZE = 4096
STRIDE = BLOCK_SIZE + 5
MAX_FILE_SIZE = 16 * 1024 * 1024
BANDS = (
    "160 m",
    "80 m",
    "40 m",
    "30 m",
    "20 m",
    "17 m",
    "15 m",
    "12 m",
    "10 m",
    "6 m",
    "60 m",
    "Additional",
)
HF_ORDER = (0, 1, 10, 2, 3, 4, 5, 6, 7, 8)


@dataclass(frozen=True)
class EditingProfile:
    family: str
    release: str
    extension: str
    blocks: int
    cat_offset: int
    cat_count: int
    sub_offset: int
    row_size: int
    active_rows: int
    cat60: int
    fingerprint: str
    validation: str
    first_bank_blocks: int = 7
    sub_band_offset: int = 6
    sub_values_offset: int | None = None
    sub_filter_offset: int = 4
    reversed_hold_ranges: bool = False
    allowed_subband_overlaps: tuple[tuple[int, int], ...] = ()

    discovered: bool = False

    @property
    def width(self) -> int:
        return 2 if self.row_size in (12, 18) else 4

    @property
    def label(self) -> str:
        return f"{self.family} {self.release}"

    def table_offset(self, chip: int, address: int) -> int:
        return package_offset(chip, address, self.first_bank_blocks)

    @property
    def sub_value_offset(self) -> int:
        return self.sub_values_offset if self.sub_values_offset is not None else 8 + self.width


def _profile(
    family: str,
    release: str,
    extension: str,
    blocks: int,
    cat_offset: int,
    cat_count: int,
    sub_offset: int,
    row_size: int,
    active_rows: int,
    cat60: int,
    fingerprint: str,
    validation: str = "Recovered v2.2 profile; independently regression-checked against the recovered package set.",
    *,
    first_bank_blocks: int = 7,
    sub_band_offset: int = 6,
    sub_values_offset: int | None = None,
    sub_filter_offset: int = 4,
    reversed_hold_ranges: bool = False,
    allowed_subband_overlaps: tuple[tuple[int, int], ...] = (),
) -> EditingProfile:
    return EditingProfile(
        family,
        release,
        extension,
        blocks,
        cat_offset,
        cat_count,
        sub_offset,
        row_size,
        active_rows,
        cat60,
        fingerprint,
        validation,
        first_bank_blocks,
        sub_band_offset,
        sub_values_offset,
        sub_filter_offset,
        reversed_hold_ranges,
        allowed_subband_overlaps,
    )


PROFILES = (
    _profile("Expert 2K-FA", "17_05_11_A", ".pk1", 28, 0x52E0, 10, 0x123F4, 12, 134, 11,
             "9e300e695f8542b905d6f68d73661742e8092cec9820f78cf56f481bc7dfc818", first_bank_blocks=6, sub_band_offset=1,
             sub_values_offset=4, sub_filter_offset=0,
             validation="2011 compact rows. Inclusive edges may be shared within a band. No 60 m row."),
    _profile("Expert Taurus (PK4)", "02_05_24_A_T", ".pk4", 42, 0x61B8, 12, 0x1DD6C, 28, 155, 0,
             "7e9c75e4a91d0304b7ff572398100ae39a8776aa4c0369bb9b2fdce9da037cd6",
             validation="v4.4 preview: owner-supplied reference; seven-block first bank, independent offline table and checksum comparison. No amplifier or RF validation."),
    _profile("Expert Taurus (PK4)", "28_03_25_A_T", ".pk4", 42, 0x62E4, 12, 0x1E684, 28, 155, 0,
             "863a9c7756417d982c4beeb3fe5b19f53a75406f94955f1fa911eff874a412eb",
             validation="v4.4 preview: owner-supplied reference; seven-block first bank, independent offline table and checksum comparison. No amplifier or RF validation."),
    _profile("Expert Taurus (PK4)", "29_04_25_A_T", ".pk4", 42, 0x62E4, 12, 0x1E5EC, 28, 155, 0,
             "7ed042a41954eeb3a8a43921adf8a8210384acfb79884e3ae2ab4b9af90831d5",
             validation="v4.4 preview: owner-supplied reference; seven-block first bank, independent offline table and checksum comparison. No amplifier or RF validation."),
    _profile("Expert 2K-FA", "19_03_13_X2", ".pk1", 30, 0x54D8, 11, 0x1418C, 18, 154, 11,
             "d2ef70c4bcfaac4a1f918e606b29fe3e183b37ba8893f4f8038b98a1cd3bca36", first_bank_blocks=6,
             validation="v4.3 six-block first bank; table comparison and offline save/reopen."),
    _profile("Expert 2K-FA", "19_06_15_A/3s", ".pk1", 31, 0x54D8, 11, 0x15644, 18, 154, 11,
             "d426e12c884c695a518b43907b1bc2fbe44e47739265be64ef5c0d84ae43695d", first_bank_blocks=6,
             validation="v4.3 six-block first bank; table comparison and offline save/reopen."),
    _profile("Expert 2K-FA", "19_10_15_A/3s", ".pk1", 32, 0x5530, 11, 0x15CB0, 18, 154, 11,
             "7ac667060fc9f6c0448b2f49cef0b56d35774ed604911e490d96fb48c8e92b04", first_bank_blocks=6,
             validation="v4.3 six-block first bank; table comparison and offline save/reopen."),
    _profile("Expert 1.5K-FA", "01_07_21_A", ".pk3", 40, 23340, 12, 113872, 28, 155, 0, "79b793708953755bdf4e0f25ab8fef459bdb9ea7866024b81770433c053c22fe"),
    _profile("Expert 1.3K-FA", "02_12_20_C", ".pk2", 39, 23184, 12, 112328, 28, 155, 0, "657090173caf181358997fa193e1b9e22e53feef82277a900e80af53abf6e066"),
    _profile("Expert 1.3K-FA", "09_03_21_A", ".pk2", 40, 23184, 12, 113588, 28, 155, 0, "b66e4b8b5d50253cc7072c8eec96fcbd210e264fb5b6bcd84a88a0216b30875f"),
    _profile("Expert 1.3K-FA", "09_11_21_B_V3", ".pk2", 41, 23948, 12, 120312, 28, 155, 0, "28cfce44e3da405dcce636cd65a9ee3f5569c5feb0e98101654c20f10d6c1e29"),
    _profile("Expert 1.3K-FA", "09_11_21_C_V3", ".pk2", 41, 23948, 12, 120400, 28, 155, 0, "9b1be443ed97489d1502888402f0228bd70234171daac5432b0ce27e1aafd722"),
    _profile("Expert 1.5K-FA", "13_05_21_A", ".pk3", 40, 23184, 12, 113424, 28, 155, 0, "4adc2a1b6b8a8cdaa857718081f7d7df2bd51b4be4f17d2f6b95261db89f8423"),
    _profile("Expert 2K-FA", "13_08_20_D", ".pk1", 35, 22588, 11, 98404, 18, 154, 11, "44b90cffe3e840da86fad827706c3d0af95a0e940f916db1a369efa7c5731bfa"),
    _profile("Expert 1.3K-FA", "14_10_15_A_15s", ".pk2", 33, 21996, 12, 92024, 28, 155, 0, "2507384a6c82f438c0da7d1a065f394917d91db2b374021f3505ea17692c439e", first_bank_blocks=6),
    _profile("Expert 1.3K-FA", "15_04_26_A_V3", ".pk2", 42, 25436, 12, 123136, 28, 155, 0, "fe33e5bf4d3a74c7154fa96cbd10e76aa3bfce2f01497cfec3b0764e4abec914"),
    _profile("Expert 1.5K-FA", "18_10_21_B_V3", ".pk3", 41, 23948, 12, 119560, 28, 155, 0, "27443ed211f33639a153c82a24322e4760c49873e599b1c590c4b89392484f6c"),
    _profile("Expert 1.3K-FA", "19_09_23_A_V3", ".pk2", 42, 24632, 12, 122132, 28, 155, 0, "ff303649bbc7f012a5c7a3d5bf50a052e798bb58f806085342c0d8972a47b2ba"),
    _profile("Expert 1.3K-FA", "21_09_22_A_V3", ".pk2", 42, 23948, 12, 121428, 28, 155, 0, "d3f0af04b3cb4c01208228a80d635f85f0d0d2a49d3bb38528e91cfa60d569ac"),
    _profile("Expert 1.5K-FA", "24_01_24_A_V3", ".pk3", 42, 25000, 12, 122308, 28, 155, 0, "6de50992e09d46e3eecc2fc23ff54b8037d4c67cef7a5c12dd2bdfccc10ca7c5"),
    _profile("Expert 1.3K-FA", "26_07_24_A_V3", ".pk2", 42, 24880, 12, 122492, 28, 155, 0, "41d111bad4db9bb79860aa863c7402328463b6c4d37eb7c87f71cfbf3bfa3fbe"),
    _profile("Expert 1.5K-FA", "28_09_21_A_V3", ".pk3", 41, 23948, 12, 119944, 28, 155, 0, "4ad37abeba769d9ba755238329c18274336704df3eb73f69f943bd2c53927425"),
    _profile("Expert 1.3K-FA", "30_09_20_D", ".pk2", 39, 23184, 12, 112128, 28, 155, 0, "63fc9c2afa5d54668c6f51fe9938941a86a747bcecd55e75da93eee8f5037b70"),
    _profile("Expert 2K-FA", "13_08_20_A/3s", ".pk1", 35, 22588, 11, 98364, 18, 154, 11, "386e69db1cb1cb7e04ce25f5be09011a7fc4274304a87597080418a05243596f"),
    _profile("Expert 1.3K-FA", "31_07_18_C/15s", ".pk2", 36, 22436, 12, 100152, 28, 155, 0, "fa418339f244c1a45a26d4383b55095783bdccc3e64c6145c9933e45793fdc1b"),
    _profile("Expert 1.3K-FA", "22_10_24_A_V3", ".pk2", 42, 25300, 12, 122492, 28, 155, 0, "c680e855bbcbd5fbbf3fa45e5a3a5f14c7a11637aa5f271c347c98efa7bfcd18"),
    _profile(
        "Expert 1.5K-FA",
        "29_07_19_A",
        ".pk3",
        39,
        22480,
        12,
        109328,
        28,
        155,
        0,
        "d57a7fc75a52a1162c6d30a52274f93b7d8dc5df1756d3fabfe54e5609267929",
        "v4.2 profile: unique CAT/table scans, neighbouring PK3 layout comparison, revision match, no-change round trip, edited rebuild and checksum regression all passed offline.",
    ),
    _profile(
        "Expert 2K-FA",
        "08_06_26_A",
        ".pk1",
        36,
        22792,
        11,
        100196,
        18,
        154,
        11,
        "4eeec97bd219315d9afa64ebc0b196b8dd1c729a88f6b3c91a066a7527a5008e",
        "June 2026 mapping with all rows and complete row headers.",
    ),
    _profile(
        "Expert 1.3K-FA",
        "08_06_26_A_V3",
        ".pk2",
        42,
        25436,
        12,
        123144,
        28,
        155,
        0,
        "16021a09612b247c67f553e0db284018c61e297bb40e27dae7906765d086c997",
        "June 2026 mapping with the complete row header, slot and filter.",
    ),
    _profile(
        "Expert 1.5K-FA",
        "08_06_26_A_V3",
        ".pk3",
        42,
        25436,
        12,
        123144,
        28,
        155,
        0,
        "16021a09612b247c67f553e0db284018c61e297bb40e27dae7906765d086c997",
        "June 2026 mapping with the complete row header, slot and filter.",
    ),
    _profile(
        "SPE PK4 package",
        "08_06_26_A_T",
        ".pk4",
        43,
        25452,
        12,
        125264,
        28,
        155,
        0,
        "29f7c9b120707ac4a112b58dc7ad002f27b6a442a3cf5db587ccff8d5aec7deb",
        "June 2026 mapping with the complete row header, slot and filter.",
    ),
    _profile(
        "SPE PK5 package",
        "08_06_26_A",
        ".pk5",
        43,
        25452,
        12,
        124892,
        28,
        172,
        0,
        "9812f86e41dbf7fd3dd29df32151201c18d76b58703557054577a6eb1401d0ca",
        "June 2026 mapping with all rows and complete row headers.",
        reversed_hold_ranges=True,
        allowed_subband_overlaps=((134, 135),),
    ),
)


@dataclass
class FrequencyRow:
    offset: int
    band: int
    low: int
    high: int
    hold_low: int = 0
    hold_high: int = 0
    slot: int = 0
    filter: int = 0


def app_root() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def library_root() -> Path:
    return app_root() / "firmware_library"


def catalog_entries() -> list[dict]:
    index_path = app_root() / "firmware_index.json"
    return json.loads(index_path.read_text(encoding="utf-8"))["packages"]


def library_entries() -> list[dict]:
    entries = catalog_entries()
    for entry in entries:
        path = library_root() / entry["filename"]
        if not path.is_file():
            raise FileNotFoundError(f"Indexed firmware package is missing: {entry['filename']}")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != entry["sha256"]:
            raise ValueError(f"Indexed firmware package failed SHA-256 verification: {entry['filename']}")
    return entries


def block_offset(block: int) -> int:
    return len(MAGIC) + block * STRIDE


def package_offset(chip: int, address: int, first_bank_blocks: int = 7) -> int:
    block = (first_bank_blocks if chip == 2 else 0) + address // BLOCK_SIZE
    return block_offset(block) + address % BLOCK_SIZE


def _read(data: bytes | bytearray, offset: int, width: int) -> int:
    return int.from_bytes(data[offset : offset + width], "little")


def _write(data: bytearray, offset: int, width: int, value: int) -> None:
    if not 0 <= value < 1 << (8 * width):
        raise ValueError(f"Value {value} does not fit in {width} bytes.")
    data[offset : offset + width] = value.to_bytes(width, "little")


def _read_table(data, profile, chip, address, width):
    return int.from_bytes(bytes(data[profile.table_offset(chip, address + i)]
                                for i in range(width)), "little")


def _write_table(data, profile, chip, address, width, value):
    for i, byte in enumerate(value.to_bytes(width, "little")):
        data[profile.table_offset(chip, address + i)] = byte


def check_package(data: bytes) -> dict:
    report = {
        "size": len(data),
        "header_valid": data.startswith(MAGIC),
        "framing_valid": False,
        "blocks": None,
        "block_checksums_valid": False,
        "package_checksum_valid": False,
        "bad_blocks": [],
    }
    if not data.startswith(MAGIC) or len(data) < 10 or (len(data) - 10) % STRIDE:
        return report
    blocks = (len(data) - 10) // STRIDE
    report["framing_valid"] = True
    report["blocks"] = blocks
    total = 0
    bad = []
    for index in range(blocks):
        start = block_offset(index)
        actual = sum(data[start : start + BLOCK_SIZE]) & 0xFFFFFFFF
        stored = _read(data, start + BLOCK_SIZE, 4)
        if actual != stored:
            bad.append(index)
        total = (total + actual) & 0xFFFFFFFF
    report["bad_blocks"] = bad
    report["block_checksums_valid"] = not bad
    report["package_checksum_valid"] = total == _read(data, len(data) - 4, 4)
    return report


def revision_identifiers(data: bytes) -> list[str]:
    found = []
    patterns = (
        rb"Rel\.[ -~]{1,40}",
        rb"\b\d{2}_\d{2}_\d{2}_[A-Z](?:_[A-Z0-9]+)*(?:/[A-Za-z0-9]+)?\b",
    )
    for pattern in patterns:
        for match in re.finditer(pattern, data):
            value = match.group().decode("ascii", "replace").strip()
            if value not in found:
                found.append(value)
    return found


def _read_cat(data: bytes | bytearray, profile: EditingProfile) -> list[FrequencyRow]:
    rows = []
    for index in range(profile.cat_count):
        offset = profile.cat_offset + index * 6
        identifier = data[profile.table_offset(1, offset + 4)]
        band = 10 if identifier == profile.cat60 else identifier - 1
        rows.append(
            FrequencyRow(
                offset=offset,
                band=band,
                low=_read_table(data, profile, 1, offset, 2),
                high=_read_table(data, profile, 1, offset + 2, 2),
            )
        )
    return rows


def _read_sub(data: bytes | bytearray, profile: EditingProfile) -> list[FrequencyRow]:
    rows = []
    width = profile.width
    header_width = 1 if profile.row_size == 12 else 2
    for index in range(profile.active_rows):
        base = profile.sub_offset + index * profile.row_size
        values = base + profile.sub_value_offset
        rows.append(
            FrequencyRow(
                offset=values,
                band=_read_table(data, profile, 2, base + profile.sub_band_offset, header_width),
                slot=_read_table(data, profile, 2, base + 2, 2),
                filter=_read_table(data, profile, 2, base + profile.sub_filter_offset, header_width),
                low=_read_table(data, profile, 2, values, width),
                high=_read_table(data, profile, 2, values + width, width),
                hold_low=_read_table(data, profile, 2, values + width * 2, width),
                hold_high=_read_table(data, profile, 2, values + width * 3, width),
            )
        )
    return rows


def normalized_fingerprint(data: bytes, profile: EditingProfile) -> str:
    expected_size = block_offset(profile.blocks) + 4
    if len(data) != expected_size:
        raise ValueError(f"Expected {expected_size} bytes for {profile.blocks} blocks.")
    work = bytearray(data)
    for row in _read_cat(data, profile):
        for relative in range(4):
            work[profile.table_offset(1, row.offset + relative)] = 0
    for row in _read_sub(data, profile):
        if 0 <= row.band <= 10:
            # Recalculate the package offset for every byte. A table field may
            # cross a 4096-byte payload boundary, where the PK container inserts
            # a five-byte checksum/header gap.
            for relative in range(profile.width * 4):
                work[profile.table_offset(2, row.offset + relative)] = 0
    for block in range(profile.blocks):
        start = block_offset(block) + BLOCK_SIZE
        work[start : start + 4] = b"\x00" * 4
    work[-4:] = b"\x00" * 4
    return hashlib.sha256(work).hexdigest()


def _index_by_hash() -> dict[str, dict]:
    try:
        return {entry["sha256"]: entry for entry in catalog_entries()}
    except (OSError, ValueError, KeyError, json.JSONDecodeError):
        return {}


def family_compatibility(extension: str, blocks: int | None = None) -> dict:
    """Read-only summary of layout variation within a package extension.

    A matching extension or block count is not an authorization to write.
    """
    profiles = [p for p in PROFILES if p.extension == extension.lower()]
    layouts = {
        (p.blocks, p.first_bank_blocks, p.cat_offset, p.cat_count, p.sub_offset,
         p.row_size, p.active_rows, p.cat60, p.sub_band_offset, p.sub_value_offset,
         p.sub_filter_offset, p.reversed_hold_ranges, p.allowed_subband_overlaps)
        for p in profiles
    }
    return {
        "recognized_extension": bool(profiles),
        "known_verified_profiles": len(profiles),
        "distinct_reviewed_layouts": len(layouts),
        "distinct_cat_table_locations": len({p.cat_offset for p in profiles}),
        "distinct_subtable_locations": len({p.sub_offset for p in profiles}),
        "known_block_count": blocks is not None and any(p.blocks == blocks for p in profiles),
        "requires_exact_verified_profile": False,
        "supports_table_detection": bool(profiles),
        "note": "Extension and framing alone cannot establish model/revision or editing compatibility.",
    }


# Each hash covers the entire ordered sequence of operating row headers.
# These identify tuner slots, filters, band numbers, indices and padding.
# They deliberately exclude operating/hold edges, code, dates and addresses.
# Both 28-byte formats end in an additional read-only row.
_HEADER_DIGESTS = {
    (12, 134): "300140f6172048fcba56fa787eec5cd823de4d46cd88723d4fd427f030af321a",
    (18, 154): "7869c187cf70ff7b02ab26e3528b89f538330317ab02ba51f2af99228d5e9dea",
    (28, 155): "6c678f204dd1e85dbcaa69ec708413a2c56475db6121f3ea0af03b7f5ba69c62",
    (28, 172): "446c749f92aded8a8d94ac7d23b4d66eb2d3e6961ee1d915314c0e3f065bcd5f",
}


def _banks(data, blocks):
    """Separate bank-relative payloads, checking the addresses outside block sums."""
    tags = data[5::STRIDE]
    n = tags.find(b"\x00")
    if not (1 <= n < blocks and n <= 64 and blocks - n <= 255):
        raise ValueError("Unsupported package bank boundaries.")
    expected = bytes(range(0x40, 0x40 + n)) + bytes(range(blocks - n)) + b"\xff"
    if tags != expected:
        raise ValueError("Missing, duplicated or out-of-order block markers.")
    if data[6:262] != b"\xff" * 256:
        raise ValueError("Unrecognised first-bank reserved area.")
    flat = b"".join(data[block_offset(i):block_offset(i)+BLOCK_SIZE] for i in range(blocks))
    return n, flat[:n*BLOCK_SIZE], flat[n*BLOCK_SIZE:]


def _header(size, index):
    if size == 12:
        return struct.pack("<BBH", 6, 0, index)
    if size == 18:
        return struct.pack("<5H", 0, index, 6, 0, index)
    return struct.pack("<4HI", 0, index, 0, 0, index)


def _locate_tables(first, second):
    # Find the common prefix even if another table has a different format.
    # Refuse to choose between two apparent copies or guess a continuation.
    cat_prefix = b"".join(b".{4}" + bytes([i, 0]) for i in range(1, 11))
    cat = [m.start() for m in re.finditer(b"(?=" + cat_prefix + b")", first, re.S)]
    if len(cat) != 1 or cat[0] % 2:
        raise ValueError(f"Expected one aligned CAT table. Found {len(cat)} candidates.")
    pos = cat[0]
    tail = first[pos+60:pos+72]
    count = 11 if tail[4:6] == b"\x0b\x00" else 10
    if tail[4:6] == b"\x00\x00" and tail[10:12] == b"\x0a\x00":
        count = 12
    starts = []
    for size in (12, 18, 28):
        gap = b".{16}" if size == 28 else b".{8}"
        signature = gap.join(re.escape(_header(size, i)) for i in range(3))
        for m in re.finditer(b"(?=" + signature + b")", second, re.S):
            starts.append((m.start(), size))
            if len(starts) > 1:
                raise ValueError("Multiple operating tables found. Cannot select a unique table.")
    if not starts:
        raise ValueError("No supported operating table header was found.")
    base, size = starts[0]
    if base % (4 if size == 28 else 2):
        raise ValueError("Unexpected operating table alignment.")
    header_len = len(_header(size, 0))
    end_marker = b"\xff\xff\xff\xff" if size == 12 else b"\xff\x00\xff\xff"
    for (stride, rows), expected in _HEADER_DIGESTS.items():
        end = base + size * rows
        if size != stride or second[end:end+4] != end_marker:
            continue
        headers = b"".join(second[a:a+header_len] for a in range(base, end, size))
        if hashlib.sha256(headers).hexdigest() == expected:
            return pos, count, base, size, rows
    raise ValueError("Unrecognised row sequence, filter, slot, band identifier or end marker.")


def _identify(data, result):
    ext = result["extension"]
    if ext not in {p.extension for p in PROFILES}:
        raise ValueError("Choose an original .pk1, .pk2, .pk3, .pk4 or .pk5 file.")
    blocks = result["container"]["blocks"]
    first_count, first, second = _banks(data, blocks)
    cat, count, sub, size, rows = _locate_tables(first, second)
    result["table_scan"] = {
        "address_basis": "Offsets in each bank with packet framing removed",
        "first_bank_blocks": first_count, "cat_offset": cat, "cat_rows": count,
        "operating_offset": sub, "operating_rows": rows, "row_bytes": size,
        "ordered_header_sha256": _HEADER_DIGESTS[size, rows],
    }
    choices = [p for p in PROFILES if p.extension == ext and
               (p.cat_count, p.row_size, p.active_rows) == (count, size, rows)]
    if not choices:
        raise ValueError("CAT and operating formats do not agree with this file extension.")
    # Set the bounds from the scan, never from the filename or a different release.
    prototype = replace(choices[0], blocks=blocks, first_bank_blocks=first_count,
                        cat_offset=cat, sub_offset=sub)
    actual = normalized_fingerprint(data, prototype)
    verified = []
    for p in PROFILES:
        if (p.blocks, p.first_bank_blocks, p.cat_offset, p.cat_count, p.sub_offset,
            p.row_size, p.active_rows) != (blocks, first_count, cat, count, sub, size, rows):
            continue
        matched = actual == p.fingerprint
        result["candidate_profiles"].append({
            "profile": p.label, "extension": p.extension, "expected_fingerprint": p.fingerprint,
            "actual_fingerprint": actual, "match": matched,
        })
        if matched:
            verified.append(p)
    if verified:
        result["matching_extensions"] = sorted({p.extension for p in verified})
        for p in verified:
            if p.extension == ext:
                return p
        raise ValueError("This known payload belongs to another extension. Check the original filename.")
    # Report an embedded label for convenience only. This fingerprint belongs
    # to this particular input and binds subsequent edits to its other bytes.
    release = next((r for r in result["revision_identifiers"] if re.fullmatch(
        r"\d{2}_\d{2}_\d{2}_[A-Z](?:_[A-Z0-9]+)*(?:/[A-Za-z0-9]+)?", r)), "undated")
    return replace(prototype, family="SPE " + ext[1:].upper(), release=release,
                   discovered=True, fingerprint=actual,
                   validation="Automatically located tables. No catalogued whole-layout match.")


# Early experimental files have one kHz claimed by two adjacent bands.
# Offer an explicit repair only on these exact owner-supplied copies.
_EARLY_OVERLAPS = {
    "bad866e384e885972017fc0b6b1f932a0364db9cd21a6d72170addf24bdf4952",
    "708b3681affbc6e044e92a108e3578c58e63313a860e0ad04421d9c8ddd01e9e",
    "51c7c49d332365c703bf61057c005f9fc53cf1466458102963d37a84ae9eb570",
}


def repair_early_overlap(data, filename):
    """Return a new in-memory copy only on an explicit repair request."""
    report = analyze_bytes(data, filename)
    if not report.get("repair_available"):
        raise ValueError("No recognised 26.000 MHz overlap to repair.")
    profile = _identify(data, report)
    image = FirmwareImage(data, filename, profile)
    cat, row = image.cat_for(8)[0], image.sub_for(8)[0]
    if (cat.low, row.low, row.hold_low) != (26000, 26000, 26001):
        raise ValueError("Unexpected shared edge.")
    image.set_band(8, 26001, cat.high, 26001, image.sub_for(8)[-1].high)
    repaired = image.build()
    FirmwareImage.load_bytes(repaired, filename)
    return repaired


def analyze_bytes(data: bytes, filename: str) -> dict:
    digest = hashlib.sha256(data).hexdigest()
    structure = check_package(data)
    result = {
        "filename": Path(filename).name,
        "size": len(data),
        "sha256": digest,
        "extension": Path(filename).suffix.lower(),
        "header_hex": data[:16].hex(" "),
        "revision_identifiers": revision_identifiers(data),
        "container": structure,
        "family_compatibility": family_compatibility(Path(filename).suffix, structure["blocks"]),
        "editing_allowed": False,
        "status": "invalid-package",
        "diagnostic": "Invalid framing or checksums. Editing is blocked.",
        "profile": None,
        "candidate_profiles": [],
        "source_class": _index_by_hash().get(digest, {}).get("source_class", "external-file"),
    }
    if not all(structure[k] for k in ("header_valid", "framing_valid",
                                      "block_checksums_valid", "package_checksum_valid")):
        return result
    try:
        profile = _identify(data, result)
        image = FirmwareImage(data, filename, profile)
        if digest in _EARLY_OVERLAPS and not profile.discovered:
            result.update(status="read-only-shared-edge", repair_available=True,
                          diagnostic="Early edit assigns 26.000 MHz to both 12 m and 10 m.",
                          declared_frequency_khz=declared_frequencies(data, profile))
            return result
        if image.build() != data:
            raise ValueError("Rebuilding without edits changed the package.")
    except (IndexError, OverflowError, struct.error, ValueError) as exc:
        result.update(status="read-only-layout", diagnostic=str(exc))
        return result
    result.update(
        editing_allowed=True,
        status="auto-detected-layout" if profile.discovered else "verified-editing-profile",
        diagnostic=("Automatic layout match. Confirm the model and revision independently."
                    if profile.discovered else "Known profile matched the normalised package."),
        checks={"unique_tables": True, "all_row_headers": True, "range_checks": True,
                "unchanged_rebuild_identical": True},
        profile=asdict(profile) | {"width": profile.width, "label": profile.label},
        declared_frequency_khz=declared_frequencies(data, profile),
    )
    return result



def declared_frequencies(data: bytes, profile: EditingProfile) -> list[dict]:
    """Report the stored rows in table order, including gaps and hold ranges."""
    cat = _read_cat(data, profile)
    operating = _read_sub(data, profile)
    return [
        {
            "band": name,
            "cat": [[row.low, row.high] for row in cat if row.band == band],
            "operating": [
                {"range": [row.low, row.high], "hold": [row.hold_low, row.hold_high],
                 "slot": row.slot, "filter": row.filter}
                for row in operating if row.band == band
            ],
        }
        for band, name in enumerate(BANDS)
    ]


class FirmwareImage:
    def __init__(self, data: bytes, filename: str, profile: EditingProfile):
        self.source = bytes(data)
        self.filename = Path(filename).name
        self.profile = profile
        self.cat = _read_cat(data, profile)
        self.sub = _read_sub(data, profile)

    @classmethod
    def load_bytes(cls, data: bytes, filename: str) -> "FirmwareImage":
        if len(data) > MAX_FILE_SIZE:
            raise ValueError("Selected file exceeds 16 MiB.")
        report = analyze_bytes(data, filename)
        if not report["editing_allowed"]:
            raise ValueError(f"{report['diagnostic']} SHA-256 {report['sha256']}")
        profile = EditingProfile(**{k: report["profile"][k] for k in EditingProfile.__dataclass_fields__})
        return cls(data, filename, profile)

    @classmethod
    def load(cls, path: str | Path) -> "FirmwareImage":
        path = Path(path)
        return cls.load_bytes(path.read_bytes(), path.name)

    def cat_for(self, band: int) -> list[FrequencyRow]:
        return [row for row in self.cat if row.band == band]

    def sub_for(self, band: int) -> list[FrequencyRow]:
        return [row for row in self.sub if row.band == band]

    def lookup(self, khz):
        """Query inclusive stored edges. Keep ambiguous tuner matches visible."""
        ids = sorted({self.source[self.profile.table_offset(1, r.offset+4)]
                      for r in self.cat if r.low <= khz <= r.high})
        segments = [r for r in self.sub if r.low <= khz <= r.high]
        return ids, segments

    @staticmethod
    def _check_range(low: int, high: int, label: str) -> None:
        if low < 1 or low > high or high > 65534:
            raise ValueError(f"{label} must have ordered edges between 1 and 65534 kHz.")

    def set_band(self, band: int, cat_low: int, cat_high: int, low: int, high: int) -> None:
        cats = self.cat_for(band)
        subs = self.sub_for(band)
        if not cats or not subs:
            raise ValueError(f"{BANDS[band]} is absent from this profile.")
        self._check_range(cat_low, cat_high, f"{BANDS[band]} CAT")
        self._check_range(low, high, f"{BANDS[band]} operating")
        if high - low + 1 < len(subs):
            raise ValueError(f"{BANDS[band]} needs at least {len(subs)} kHz for its tuner slots.")
        for row in cats:
            row.low, row.high = cat_low, cat_high
        starts = [row.low for row in subs]
        stops = [row.high for row in subs]
        starts[0], stops[-1] = low, high
        if any(start > stop for start, stop in zip(starts, stops)):
            width = high - low + 1
            starts = [low + index * width // len(subs) for index in range(len(subs))]
            stops = [low + (index + 1) * width // len(subs) - 1 for index in range(len(subs))]
        for row, start, stop in zip(subs, starts, stops):
            if row.low != start:
                row.hold_low = start
            if row.high != stop:
                row.hold_high = stop
            row.low, row.high = start, stop

    def continuous_hf(self, crossover: int = 27000) -> None:
        ranges = []
        order = [b for b in HF_ORDER if b != 10 or self.profile.cat_count != 10]
        for band in order:
            rows = self.sub_for(band)
            if not rows:
                raise ValueError(f"{BANDS[band]} is absent from this profile.")
            ranges.append([rows[0].low, rows[-1].high])
        ranges[0][0] = 1800
        ranges[-1][1] = 29999
        for index in range(len(ranges) - 1):
            edge = crossover if order[index] == 7 else (ranges[index][1] + ranges[index + 1][0]) // 2
            ranges[index][1] = edge
            ranges[index + 1][0] = edge + 1
        for band, (low, high) in zip(order, ranges):
            self.set_band(band, low, high, low, high)

    def split_hf(self) -> None:
        """Set separate operating and CAT boundaries, preserving the SPE IDs."""
        self.continuous_hf(26000)
        for row in self.cat_for(7):
            row.high = 27899
        for row in self.cat_for(8):
            row.low = 27900

    def validate(self) -> None:
        if self.profile.cat_count == 12:
            a, b = self.cat[9], self.cat[11]
            if (a.low, a.high) != (b.low, b.high):
                raise ValueError("The two 6 m CAT entries disagree.")
            tail = self.sub[-1]
            if tail.band != 11 or not (65536 > tail.low > 0 and tail.low <= tail.high < 100000
                                      and 0 < tail.hold_low <= tail.hold_high < 100000):
                raise ValueError("Invalid additional operating row.")
        order = [b for b in (*HF_ORDER, 9) if self.cat_for(b)]
        for a, b in zip(order, order[1:]):
            if (self.cat_for(a)[0].low >= self.cat_for(b)[0].low
                    or self.sub_for(a)[-1].high >= self.sub_for(b)[0].low):
                raise ValueError("Unexpected band order or overlap.")
        for row in self.cat:
            if 0 <= row.band <= 10:
                self._check_range(row.low, row.high, f"{BANDS[row.band]} CAT")
        for index, left in enumerate(self.cat):
            if not 0 <= left.band <= 10:
                continue
            for right in self.cat[index + 1 :]:
                if 0 <= right.band <= 10 and left.band != right.band:
                    if max(left.low, right.low) <= min(left.high, right.high):
                        raise ValueError(f"CAT ranges overlap for {BANDS[left.band]} and {BANDS[right.band]}.")
        active = [(index, row) for index, row in enumerate(self.sub) if 0 <= row.band <= 10]
        for index, row in active:
            self._check_range(row.low, row.high, f"Sub-band {index}")
            hold_low, hold_high = row.hold_low, row.hold_high
            if self.profile.reversed_hold_ranges and 118 <= index <= 129 and hold_low > hold_high:
                hold_low, hold_high = hold_high, hold_low
            self._check_range(hold_low, hold_high, f"Hold range {index}")
        for band in {row.band for _, row in active}:
            band_rows = [(index, row) for index, row in active if row.band == band]
            for (_, left), (_, right) in zip(band_rows, band_rows[1:]):
                if left.low >= right.low:
                    raise ValueError(f"{BANDS[band]} operating sub-bands are out of sequence.")
        permitted = {tuple(sorted(pair)) for pair in self.profile.allowed_subband_overlaps}
        by_frequency = sorted(active, key=lambda item: item[1].low)
        for (left_index, left), (right_index, right) in zip(by_frequency, by_frequency[1:]):
            if left.high < right.low:
                continue
            # The compact 2011 format shares inclusive within-band boundaries.
            if (self.profile.row_size == 12 and left.band == right.band
                    and right_index == left_index + 1 and left.high == right.low):
                continue
            # PK5 ships with just these two overlapping kHz. Never widen it.
            if ((left_index, right_index) in permitted and (right.low, left.high) == (27998, 27999)):
                continue
            raise ValueError("Operating sub-bands overlap.")

    def build(self) -> bytes:
        self.validate()
        output = bytearray(self.source)
        for row in self.cat:
            _write_table(output, self.profile, 1, row.offset, 2, row.low)
            _write_table(output, self.profile, 1, row.offset + 2, 2, row.high)
        for row in self.sub:
            if 0 <= row.band <= 10:
                for index, value in enumerate((row.low, row.high, row.hold_low, row.hold_high)):
                    _write_table(output, self.profile, 2, row.offset + index * self.profile.width,
                                 self.profile.width, value)
        total = 0
        for block in range(self.profile.blocks):
            start = block_offset(block)
            value = sum(output[start : start + BLOCK_SIZE]) & 0xFFFFFFFF
            _write(output, start + BLOCK_SIZE, 4, value)
            total = (total + value) & 0xFFFFFFFF
        _write(output, len(output) - 4, 4, total)
        check = check_package(output)
        if not check["block_checksums_valid"] or not check["package_checksum_valid"]:
            raise ValueError("Output package checksum verification failed.")
        if normalized_fingerprint(bytes(output), self.profile) != self.profile.fingerprint:
            raise ValueError("Output changed bytes outside the editable fields.")
        if _read_cat(output, self.profile) != self.cat or _read_sub(output, self.profile) != self.sub:
            raise ValueError("Encoded values did not match the requested table rows.")
        return bytes(output)

    def save_new(self, path: str | Path) -> str:
        path = Path(path)
        if path.suffix.lower() != self.profile.extension:
            raise ValueError(f"Output filename must use {self.profile.extension}.")
        data = self.build()
        # A changed package must still pass independent discovery before it
        # leaves memory. Never truncate the input or a previous result.
        if FirmwareImage.load_bytes(data, path.name).profile != self.profile:
            raise ValueError("The edited layout could not be independently identified.")
        with path.open("xb") as handle:
            handle.write(data)
        saved = FirmwareImage.load(path)
        if saved.profile != self.profile or saved.source != data:
            raise ValueError("Saved file failed byte-for-byte profile verification.")
        return hashlib.sha256(data).hexdigest()


def analyze_file(path: str | Path) -> dict:
    path = Path(path)
    if path.stat().st_size > MAX_FILE_SIZE:
        raise ValueError("Selected file exceeds 16 MiB.")
    return analyze_bytes(path.read_bytes(), path.name)


def _read_collection(path):
    """Bounded in-memory reading of PKs and one level of nested ZIPs."""
    remaining = 4 * MAX_FILE_SIZE
    files = []
    extensions = {p.extension for p in PROFILES}
    def visit(archive, prefix=""):
        nonlocal remaining
        if len(archive.infolist()) > 4096:
            raise ValueError("Too many members in this ZIP.")
        for member in archive.infolist():
            name = Path(member.filename.replace(chr(92), "/"))
            ext = name.suffix.lower()
            nested = not prefix and ext == ".zip"
            if (member.is_dir() or name.name.startswith("._") or
                    (ext not in extensions and not nested)):
                continue
            if member.file_size > MAX_FILE_SIZE:
                if nested:
                    continue
                raise ValueError("Package exceeds the 16 MiB inspection limit.")
            remaining -= member.file_size
            if remaining < 0 or len(files) >= 512:
                raise ValueError("ZIP collection exceeds the inspection limit. Open a single PK.")
            with archive.open(member) as handle:
                data = handle.read(member.file_size + 1)
            if len(data) != member.file_size:
                raise ValueError("Inconsistent ZIP member size.")
            if nested:
                try:
                    with zipfile.ZipFile(io.BytesIO(data)) as inner:
                        visit(inner, str(name) + " / ")
                except zipfile.BadZipFile:
                    continue
            else:
                files.append((prefix + str(name), name.name, data))
    if path.stat().st_size > MAX_FILE_SIZE * 2:
        raise ValueError("ZIP exceeds the 32 MiB inspection limit.")
    with zipfile.ZipFile(path) as archive:
        visit(archive)
    return sorted(files, key=lambda v: (Path(v[1]).suffix.lower(), v[1].lower()))


def read_user_package(path: str | Path, choose=None) -> tuple[bytes, str] | None:
    """Never silently pick the first image in a collection."""
    path = Path(path)
    if path.suffix.lower() == ".zip":
        items = _read_collection(path)
        if not items:
            raise ValueError("No PK1–PK5 package found. Extract any RAR files separately.")
        if len(items) != 1 and choose is None:
            raise ValueError("Choose a ZIP containing exactly one SPE package.")
        index = choose([item[0] for item in items]) if len(items) > 1 else 0
        if index is None:
            return None
        _, name, data = items[index]
        return data, name
    with path.open("rb") as handle:
        data = handle.read(MAX_FILE_SIZE + 1)
    if len(data) > MAX_FILE_SIZE:
        raise ValueError("Package exceeds the 16 MiB inspection limit.")
    return data, path.name
