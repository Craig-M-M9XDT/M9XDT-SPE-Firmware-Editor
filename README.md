# M9XDT SPE Firmware Editor v4.6 Pre-release

Download the v4.6 pre-release Windows ZIP, extract it and run M9XDT-SPE-Firmware-Editor-v4.6.exe. The latest stable version remains v4.5.

Open a firmware file you obtained for your own amplifier. PK1–PK5 files and ZIPs containing one package are accepted. The Recovered releases tab lists known file names and hashes. The app checks the file's layout, checksums and profile before enabling wideband editing. Unverified revisions stay read-only. The in-app guide covers the continuous HF preset and saving a separate experimental copy.

The reference catalogue records 35 packages with 34 unique payload hashes. Offline editing is supported for 31 verified package profiles across PK1–PK5, including the three previously supported Taurus PK4 releases and all five supplied 08_06_26 files. The files share the same open, edit, preset, validate and save workflow; the 08_06_26 PK2 and PK3 packages have identical payloads but retain extension-specific profiles. The 2011 Expert 2K-FA 17_05_11_A.pk1 and other unverified revisions remain read-only. Firmware transfer is handled separately by SPE's own utility.

## Copyright and use

Copyright © 2026 Craig Magee (M9XDT). All rights reserved in the original M9XDT application code and branding. The public code is provided for inspection and personal use. Redistribution and distribution of modified versions of the original project code require the creator's permission except where applicable law permits otherwise. Third-party components remain under their own licences. SPE firmware, software and marks remain the property of their respective owners.

Strictly for experimental use. Use at your own risk. The editor is provided without warranty. To the extent permitted by law, the creator accepts no liability for loss or damage arising from its use. Nothing in this notice excludes liability that cannot lawfully be excluded.

## Rebuild on Windows

Run Build_Editor_Windows.cmd from this repository with 64-bit Python 3.10–3.13 installed. The build places the self-contained Windows application beneath dist. Run `python -m unittest -v test_editor_import` to check local file import without firmware samples.

The [licence notice](LICENSE) covers the original application. The Windows distribution includes third-party notices. This project is independent of SPE.

If the editor is useful to you, you can [donate to Craig via PayPal](https://paypal.me/CraigM9XDT).

## Live amplifier preview for v4.6

Run Build_Editor_Windows.cmd or install pyserial 3.5 and launch spe_firmware_editor.py.
Select **Live amplifier**, choose the amplifier's serial port and click **Connect**.
Use one remote application at a time. The monitor requests status only (115200, 8N1).
It clears readings on missing or invalid replies. Temperature follows the amplifier's unit.
The warning and alarm codes are shown in that order, with N meaning none.
See [SPE's programmer guide](https://www.spetlc.com/images/download/SPE_Application_Programmers_Guide.pdf), pages 8–11.
The monitor recognises 13K, 15K and 20K. Taurus live status is unverified.

Open the matching package in **Firmware editor** to populate the segment list.
Enter whole kHz or enable **Follow local rigctld** for the radio's current VFO
(Hamlib, 127.0.0.1 port 4532, get frequency only). Split or a different radio
may give a different frequency from the amplifier. The band ID is the raw SPE code.
The highlight uses the editor table, including applied edits, independently of
the live band. It does not confirm installed firmware, ATU contents, filter relays
or the transmit frequency. All-zero filter columns are marked unconfirmed.
