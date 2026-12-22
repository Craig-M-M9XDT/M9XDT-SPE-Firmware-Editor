# AmpSuite 4.8.1 · Verification

22 December 2026 · Windows x64 package

## 2K-FA status replies

Three captured 2K-FA standby replies were each 76 bytes long. The extra comma sits between the two-byte checksum and the final CR/LF. Version 4.8 only accepted this variant from a 1.3K-FA. Version 4.8.1 also accepts it from a 2K-FA. The 67-byte payload and both checksum bytes remain intact.

Offline replay through the polling loop decoded all three replies. The parser also decoded the complete frame and every possible two-part split. It rejected all 608 single-bit alterations of the captured frame. This replay does not verify live hardware, RF output or control commands.

The public regression test uses a synthetic 2K-FA reply whose checksum contains a carriage return. It checks all 75 split points, both checksum bytes, the separator and the terminator. The suite also checks the standard 75-byte response and the earlier 76-byte 1.3K-FA response.

## Earlier 1.3K-FA verification

A user confirmed the original 1.3K-FA V1 USB connection on 21 December 2026 using the 4.8 preview.

## Previous offline firmware compatibility results

All 41 extracted test files could be opened, rebuilt byte-for-byte without edits, edited with both presets, saved to a new name and reopened. They represent 38 distinct input byte streams and 32 extension/revision combinations. The collection includes duplicate and previously edited samples. There is one distinct real PK5 revision.

| File type | Files | Revisions | Distinct CAT offsets | Distinct operating offsets |
| --- | ---: | ---: | ---: | ---: |
| PK1 | 8 | 7 | 5 | 7 |
| PK2 | 16 | 13 | 8 | 12 |
| PK3 | 9 | 7 | 6 | 7 |
| PK4 | 7 | 4 | 3 | 4 |
| PK5 | 1 | 1 | 1 | 1 |

A detector based on one address per extension would miss supported revisions. The program reads the block order and the two data banks, locates the CAT identifier pattern and operating row headers, and checks the entire sequence of non-frequency fields and the end marker. It checks ranges, checksums and unchanged rebuilding. A known normalised fingerprint supplies a named profile. An unfamiliar matching layout gets an AUTO profile tied to the input’s remaining bytes. An AUTO result is structural evidence only. It cannot identify the device, authenticate the manufacturer or verify separate TX permissions.

**82 simulated variants passed.** For each of the 41 files, one copy had unrelated data changed with the tables in place. A second copy also moved both tables over packet boundaries and changed both bank lengths. The editor rediscovered each pair, reopened the edited copy, and preserved every payload byte outside the permitted fields. These tests model changing versions. They do not predict every future release or locate power, mode or fan code.

Tests also rejected duplicate tables, altered filter/slot/band metadata, invalid edges, altered block markers, truncation, bad checksums, damaged table endings and conflicting known extensions. Distinct rows with overlapping edges remain invalid except for the reviewed within-band sharing in the 2011 format and the original two-kHz PK5 overlap. Three separate early experimental copies require explicit repair. Each repair changed two payload bytes plus sums. The unmodified inputs stayed on disk.

The totals include modified and repeated copies. The source tests can check a local package collection without distributing the firmware.

## June 2026 package details

All offsets below are hexadecimal and relative to the start of their own unframed bank. They are observations for these files only.

| Package | CAT offset | Operating offset | Row bytes | Rows | First 10 m slot | Stored filter ID |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| PK1 | 0x5908 | 0x18764 | 18 | 154 | 98 | 1 |
| PK2 | 0x635C | 0x1E108 | 28 | 155 | 98 | 8 |
| PK3 | 0x635C | 0x1E108 | 28 | 155 | 98 | 8 |
| PK4 | 0x636C | 0x1E950 | 28 | 155 | 98 | 8 |
| PK5 | 0x636C | 0x1E7DC | 28 | 172 | 118 | 8 |

- PK1–PK4 previously began six bytes into each row. Moving the start back six bytes corrects the tuner and filter values while retaining the frequency field locations.
- The supplied PK2 and PK3 share a SHA-256 digest. AmpSuite retains the selected extension and warns about the shared payload.
- PK5 has 35 operating rows for 10 m, 18 for 6 m through 54.249 MHz and a final read-only additional row. The previous count of 155 omitted 17 rows. Slots 134 and 135 overlap at 27.998 and 27.999 MHz. The lookup shows both. Reversed hold pairs at slots 118–129 are preserved during unchanged rebuilding. Presets can change hold edges when they move an operating edge.
- The separate 17_05_11_A PK1 stores 134 compact 12-byte rows. The CAT routine reads ten six-byte records. Both lookups use inclusive comparisons. Adjacent tuner slots within one band can share an endpoint. No 60 m row is added.

## What the amplifier would display

For 22_10_24_A_V3 PK2, the split preset produced exactly the bytes used for the private Workbench 4.7.1 display test. The split package SHA-256 was `2703e8d0ae27ec5daa06f30e46cd4beea594a97a59592878fd9f717956c8c07e`. The release regression test compares the generated bytes to this digest. The test ran selected controller routines for both CAT inputs and a simulated frequency counter, comparing display writes with shadow display contents.

| Frequency | CAT ID | Simulated BAND field | ATU slot | Filter ID |
| --- | --- | --- | ---: | ---: |
| 26.000 MHz | 08 | 12 m | 97 | 7 |
| 26.001 MHz | 08 | 10 m | 98 | 8 |
| 27.555 MHz | 08 | 10 m | 98 | 8 |
| 27.899 MHz | 08 | 10 m | 98 | 8 |
| 27.900 MHz | 09 | 10 m | 98 | 8 |

The CAT change does not add an 11 m label. The 10 m operating row still controls the displayed band. When tuning upwards on the counter input, 28.100 MHz can retain slot 98 inside its hold range through 28.114 MHz. A fresh start at 28.100 MHz selects slot 99. The static table lookup reflects the fresh-start row. [AmpSuite-V3-LCD.csv](AmpSuite-V3-LCD.csv) records the 30 stepped samples and fresh-start comparisons.

These results are specific to the stated V3 package and state assumptions. They do not simulate the entire device, actual relay switching, tuning, permitted power, RF output, firmware transfer or the physical LCD. No amplifier was connected.

## Reproducibility

The offline checks used Python 3.12 on Linux with a virtual graphical display. The Windows release workflow runs tests with public fixtures, packages the app and launches its GUI smoke test before publication. The smoke test requires the front panel, settings and the first animation frame. The program runs independently of the manufacturer's updater.

For local regression tests, set M9XDT_COLLECTION to a flat directory of the owner’s raw PK files. M9XDT_FIRMWARE_TEST_DIR and M9XDT_LATEST_FIRMWARE_TEST_DIR can point to that directory. M9XDT_EARLY_EDITS points to the separate folder containing three previous experimental edits. Run `python -m unittest discover -v` with a graphical display. Without those files the corresponding tests skip. No PK contents are distributed.

Apart from the user-confirmed V1 USB connection above, no live amplifier connection, firmware transfer or RF operation was verified. The software is independent of SPE. Use at your own risk.
