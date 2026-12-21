# M9XDT AmpSuite 4.8

21 December 2026 · Windows x64

Download **M9XDT-AmpSuite-v4.8-Windows-x64.zip** below, extract it and start **M9XDT-AmpSuite-v4.8.exe**. No separate Python installation is required. The build is unsigned. Use **F10** for the menu and **Settings → Connection** to choose a COM port or compatible LAN-UNIT.

## New in 4.8

- Original SPE Expert 1.3K-FA V1 USB status compatibility: accepts legacy 76-byte replies with the extra separator, including fragmented responses.
- Standard 75-byte status support and checksum validation retained.
- V1 USB connection confirmed working by a user on 21 December 2026; other hardware functions remain unverified.
- Added synthetic regression tests for legacy framing, fragmentation and invalid replies.

## Retained from 4.7

- The live front panel brings together six customisable meters, USB or LAN-UNIT connections and supported amplifier controls. Use the offline meter preview to explore the display.
- The ATU and filter table can follow a local rigctld frequency or accept a manual entry in kHz. You can export the segments to CSV.

- An unfamiliar version can open for editing when the program finds one complete, recognised pair of CAT and operating tables. Neither the revision text nor a fixed address is required. The header distinguishes **KNOWN**, **AUTO** and **READ ONLY**.
- The original 2011 Expert 2K-FA PK1 format is supported. The 2015 PK2 profile now uses its actual six-block first bank. The June 2026 PK1–PK4 rows include their complete slot and filter headers. PK5 now includes 172 rows.
- The ZIP selector can read a collection, including one nested ZIP level, without extracting firmware to disk. RARs require separate extraction.
- Enter a frequency in kHz to check the CAT ID, operating band, ATU slot and filter ID. The editor reports multiple slot matches. Diagnostics reflect the last validated copy.
- **11 m split preset** selects a 26.001 MHz start for 10 m operating rows and a 27.900 MHz CAT transition on the next application of the preset. The standard preset remains the default. Neither changes LCD labels.
- The optional repair prompt recognises three early experimental files with a shared 26.000 MHz boundary. It corrects only the 10 m lower edges in memory.
- The M9XDT startup animation has an AmpSuite footer, skip controls and a replay option under About & Donate.

## Tested coverage

Offline tests covered **41 files across 32 family/revision combinations** and **82 synthetic variants**. The PK5 evidence is from one real revision. Support for future layouts depends on the table checks. The simulated 22_10_24_A_V3 display still reads 10 m at 27.555 MHz.

The editor saves a new local copy. Firmware transfer remains separate. No SPE firmware is bundled. Apart from the user-confirmed V1 USB connection, hardware, RF and update acceptance have not been verified. Independent experimental software, provided without warranty. Use at your own risk.

[User guide](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/blob/v4.8/README.md) · [Offline test results](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/blob/v4.8/docs/VERIFICATION.md) · [Support Craig via PayPal](https://paypal.me/CraigM9XDT)

73, Craig M9XDT
