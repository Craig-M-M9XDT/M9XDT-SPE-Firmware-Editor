# M9XDT SPE Firmware Editor v4.3

Download the v4.3 Windows ZIP, extract it and run M9XDT_SPE_Firmware_Editor.exe from the Windows_App folder. Keep the app folder together.

Open a firmware file you obtained for your own amplifier. A ZIP can contain one PK1–PK5 package. The Recovered releases tab lists known file names and hashes. The app checks the file's layout, checksums and profile before enabling wideband editing. Unverified packages stay read-only. The in-app guide covers the continuous HF preset and saving a separate experimental copy.

The reference catalogue records 27 recovered packages. Offline editing is supported for 26, including the Expert 2K-FA revisions 19_03_13_X2, 19_06_15_A/3s and 19_10_15_A/3s. The 2011 Expert 2K-FA 17_05_11_A.pk1 is read-only. Original 1K-FA and Taurus editing still require verified layouts and reference files. Firmware transfer is handled separately by SPE's own utility.

## Copyright and use

Copyright © 2026 Craig Magee (M9XDT). All rights reserved in the original M9XDT application code and branding. The public code is provided for inspection and personal use. Redistribution and distribution of modified versions of the original project code require the creator's permission except where applicable law permits otherwise. Third-party components remain under their own licences. SPE firmware, software and marks remain the property of their respective owners.

Strictly for experimental use. Use at your own risk. The editor is provided without warranty. To the extent permitted by law, the creator accepts no liability for loss or damage arising from its use. Nothing in this notice excludes liability that cannot lawfully be excluded.

## Rebuild on Windows

Run Build_Editor_Windows.cmd from this repository with 64-bit Python 3.10–3.13 installed. The build places the self-contained Windows application beneath dist. Run `python -m unittest -v test_editor_import` to check local file import without firmware samples.

The [licence notice](LICENSE) covers the original application. The Windows distribution includes third-party notices. This project is independent of SPE.

If the editor is useful to you, you can [donate to Craig via PayPal](https://paypal.me/CraigM9XDT).
