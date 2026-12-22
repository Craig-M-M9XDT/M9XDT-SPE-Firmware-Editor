# M9XDT AmpSuite 4.8.1

Windows x64 · 22 December 2026 · Craig Magee, M9XDT

[Download AmpSuite v4.8.1 for Windows x64](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/releases/download/v4.8.1/M9XDT-AmpSuite-v4.8.1-Windows-x64.zip) · [Release notes and checksum](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/releases/tag/v4.8.1)

AmpSuite brings live SPE Expert monitoring and control together with an offline editor for compatible PK1–PK5 firmware.

Extract the Windows ZIP and run **M9XDT-AmpSuite-v4.8.1.exe**. This portable build includes Python, Tk, Pillow, pySerial and the animation. The Windows executable is unsigned. The source includes a separate Windows build script. No manufacturer firmware or installer is bundled.

The 15-second M9XDT intro plays once on startup. Click or press Esc, Enter or Space to skip it. Use **About → Replay M9XDT intro** to watch it again. The command-line option `--no-intro` opens the dashboard directly.

**Upgrading from 4.8 for a 2K-FA?** Close SPE Term and any older AmpSuite window. Start the new executable with the amplifier in standby. Press **F10 → Settings → Connection**, select **USB / serial**, and choose or type the amplifier's COM port. Close Settings and press **Connect**. Check the model, band and temperature against the front panel. This fix requires no amplifier firmware update.

## Check a package

1. Press **F10 → Firmware → Open firmware**. Select an original PK1–PK5 or a ZIP. The collection picker includes PKs inside one further level of ZIPs. Extract RARs separately. Keep a backup of the original.
2. Check the package, model, hardware series and revision yourself. **KNOWN** means the package matches a normalised reference profile. **AUTO** means the program located a recognised layout without a full reference match. The June 2026 PK2 and PK3 contents are byte-identical. Filenames alone cannot identify the amplifier.
3. The header shows the CAT and operating table offsets within their respective banks. Enter whole kHz in **Table lookup** to see the CAT ID, operating band, tuner slot and filter ID. This uses the last validated values. It cannot measure physical relays, tuning memories or transmission permission. Multiple matches remain visible.
4. To apply a preset, choose whether to tick **11 m split preset**, then press **Apply continuous HF preset**. Alternatively, type your own inclusive kHz edges and press **Validate entered edges**. Only the loaded copy changes. The split checkbox selects the next preset and does not itself apply or undo changes.
5. Check the displayed edges. Use **Export diagnostics** to record the last validated table set as JSON. **Settings → ATU / filter segments** lists the rows and offers CSV export.
6. **Save as new package** requires a new filename with the same extension. The app verifies the encoded rows, package checksums and unchanged bytes, then reopens the result. It will not replace an existing file.

### What the two presets do

| Option | HF coverage in the tables | 10 m operating start | CAT ID 09 start |
| --- | --- | --- | --- |
| Standard | 1.800–29.999 MHz | 27.001 MHz | 27.001 MHz |
| 11 m split | 1.800–29.999 MHz | 26.001 MHz | 27.900 MHz |

With the split option, 26.001–27.899 MHz uses the 10 m operating rows. CAT ID 08 remains in place through 27.899 MHz. ID 09 starts at 27.900 MHz. The setting keeps the existing band IDs and label text. On the simulated 22_10_24_A_V3 display, 27.555 MHz shows **10 m**. See [the offline test report](docs/VERIFICATION.md) for the limits of this result.

When new edges no longer fit the original slot widths, the standard editor redistributes the affected band's frequency intervals across its existing slots. The slot and filter identifiers stay unchanged. The 2011 PK1 lacks a 60 m entry. That row is disabled. Three specific early experimental copies share 26.000 MHz between two bands. For these, the editor offers an optional in-memory repair moving the two 10 m lower edges to 26.001 MHz. Declining keeps them read-only.

## What is covered

The editor checks PK framing, block markers, sums, a single supported CAT and operating table, every row header, the table ending and the frequency ranges. It checks that a rebuild without edits produces identical bytes. It can recognise compatible revisions at changed offsets or package sizes. Unknown layouts and ambiguous candidates remain read-only. Only frequency and hold fields plus the additive package sums are writable. The program does not edit power, mode or fan settings or establish whether separate transmit conditions will permit operation.

AmpSuite supports live monitoring and controls separately from offline package editing. It does not read back or flash the amplifier's firmware. Use the manufacturer’s procedures for model-specific update support. Never infer amplifier acceptance or suitability from a successful file check.

## Live amplifier

Press F10 or move the pointer to the top edge for the menu. Use F11 for full screen. Under **Settings → Connection**, explicitly select the USB COM port or enter a compatible SPE LAN-UNIT address. Close Settings and press **Connect**. Use one control client at a time. The connection is optional for file editing.

**Settings → Front panel** includes the offline meter preview, analogue and segmented views, meter colours and background. Preview readings do not enable controls. **Settings → ATU / filter segments** can track a local rigctld source. Slot and filter IDs belong to the user-selected file. They do not confirm that the connected amp is running it. The 1.3K-FA V1 USB connection fix was confirmed working by a user on 21 December 2026. Version 4.8.1 also accepts the 76-byte reply seen on the 2K-FA. Captured 2K-FA replies passed offline replay. Live operation of that build on the amplifier still needs confirmation. Both the standard 75-byte format and the 76-byte variants for the 1.3K-FA and 2K-FA retain checksum validation.

[Predistortion notes](docs/PREDISTORTION.md) · [Support Craig via PayPal](https://paypal.me/CraigM9XDT)

## Build from source

Use 64-bit Python 3.12 with Tk on Windows. Run **Build_Editor_Windows.cmd** from the extracted source folder to install the build dependencies and create a single executable in **dist**. With Pillow and pySerial installed, you can also run `py -3.12 spe_firmware_editor.py` directly. Run `py -3.12 -m unittest discover -v` on a desktop. Tests needing private firmware skip when no fixture directory is provided. See the verification report for the optional environment variables.

## Experimental use

Use at your own risk. The editor is provided without warranty. To the extent permitted by law, the creator accepts no liability for loss or damage arising from its use. Nothing in this notice excludes liability that cannot lawfully be excluded.

Copyright © 2026 Craig Magee (M9XDT). All rights reserved in the original M9XDT application and branding. This is an independent project. SPE firmware, software and marks belong to their respective owners. See [LICENSE](LICENSE).
