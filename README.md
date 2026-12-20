# M9XDT AmpSuite v4.6.7 Pre-release

**Amplifier monitoring • control • diagnostics • firmware tools**

Formerly M9XDT SPE Firmware Editor. AmpSuite is an independent project for SPE Expert amplifiers, not affiliated with or endorsed by SPE / Expert. The firmware editor remains available. Existing repository links and local appearance settings are preserved.

Download the package matching your OS and CPU. The latest stable version remains v4.5.

| Platform | Package | Start |
|---|---|---|
| Windows x64 | ZIP | Extract and run the EXE |
| Linux x86_64 | tar.gz | Extract; run the executable in its folder on Ubuntu 22.04 or a compatible newer desktop |
| macOS Apple Silicon | ZIP | Extract and open the included .app (arm64) |
| macOS Intel | ZIP | Extract and open the included .app (x86_64) |

The macOS bundles are development builds for macOS 15 and later, not Developer ID signed or notarized. macOS may refuse to launch them under its normal security policy. No security protections need to be changed; if blocked, use the source version with a trusted Python/Tk installation or wait for a signed release. Linux and macOS USB compatibility depends on the amplifier's USB serial driver and device permissions; no drivers or privileged access changes are included. Select the device explicitly in Connection settings. Physical hardware testing remains outstanding.

Run from source on a desktop with Python 3.12 and working Tk: create a local virtual environment, install `pillow>=11.3,<14` and `pyserial==3.5`, then run `python spe_firmware_editor.py`. Linux may require its distribution's Tk package; macOS may use a Python distribution with Tk bundled.

Open a firmware file you obtained for your own amplifier. PK1–PK5 files and ZIPs containing one package are accepted. The Recovered releases tab lists known file names and hashes. The app checks the file's layout, checksums and profile before enabling wideband editing. Unverified revisions stay read-only. The diagnostics include a family compatibility summary for PK1–PK5 showing the count of reviewed layouts and differing table locations; an extension or valid checksum alone is not sufficient to enable editing. The in-app guide covers the continuous HF preset and saving a separate experimental copy.

The reference catalogue records 35 packages with 34 unique payload hashes. Offline editing is supported for 31 verified package profiles across PK1–PK5, including the three previously supported Taurus PK4 releases and all five supplied 08_06_26 files. The files share the same open, edit, preset, validate and save workflow; the 08_06_26 PK2 and PK3 packages have identical payloads but retain extension-specific profiles. The 2011 Expert 2K-FA 17_05_11_A.pk1 and other unverified revisions remain read-only. Firmware transfer is handled separately by SPE's own utility.

## Copyright and use

Copyright © 2026 Craig Magee (M9XDT). All rights reserved in the original M9XDT application code and branding. The public code is provided for inspection and personal use. Redistribution and distribution of modified versions of the original project code require the creator's permission except where applicable law permits otherwise. Third-party components remain under their own licences. SPE firmware, software and marks remain the property of their respective owners.

Strictly for experimental use. Use at your own risk. The editor is provided without warranty. To the extent permitted by law, the creator accepts no liability for loss or damage arising from its use. Nothing in this notice excludes liability that cannot lawfully be excluded.

## Rebuild on Windows

Run Build_Editor_Windows.cmd from this repository with 64-bit Python 3.10–3.13 installed. The build places the self-contained Windows application beneath dist. Run `python -m unittest -v test_editor_import` to check local file import without firmware samples.

The [licence notice](LICENSE) covers the original application. The Windows distribution includes third-party notices. This project is independent of SPE.

If AmpSuite is useful to you, you can [donate to Craig via PayPal](https://paypal.me/CraigM9XDT).

## Live amplifier control

Reveal the top menu (hover or F10) and open **Settings → Connection**. Explicitly select the USB / serial port or enter the SPE LAN-UNIT address, close Settings, then use the small **Connect** button on the live dashboard. If connection details are missing, Connect opens the Connection tab. No automatic connection or port selection occurs.

- USB uses the amplifier's virtual COM port (install the manufacturer USB driver if needed), 115200 baud, 8N1.
- LAN-UNIT uses its published TCP serial bridge at port 7388. Enter its IPv4 address from System Info. Connect only over a trusted LAN or VPN. The raw TCP connection is unencrypted. Do not forward the control port onto the public internet.
- The LAN web panel button opens SPE's own browser interface after disconnecting the app. Use only one control client at a time.

Controls include standby, operate, input, antenna, band −/+, manual L and C keys, power level, display, power off and backlight.
Operate, manual L/C keys and power off require confirmation. Input, antenna, band and power level can be cycled in standby. L/C keys require standby and enabled ATU; confirm the appropriate manual adjustment context. Tune and AUX shortcuts open SPE's LAN web panel only when disconnected; for USB use the SPE terminal.
Controls require fresh RX status. Operate and selection changes require no reported warnings or alarms.
A command is sent once and acknowledged before the status is refreshed. Missing or invalid replies disable controls until manual reconnection. Actual station safety still depends on appropriate RF interlocks and amplifier protection.

The LAN-UNIT requires compatible amplifier hardware and SPE's model-specific firmware dated 08 June 2026 or later. It is powered by the amplifier and cannot switch on an unpowered amplifier. The documented status parser recognises 13K, 15K and 20K; Taurus live communication is unverified.

## Modern navigation

The top menu hides five seconds after the mouse leaves it. Hover over the thin top edge or press F10 to reveal it. Pin menu keeps it docked. Press F11 for full screen (or F11/Esc to exit). While unpinned, the menu overlays the page so live controls and measurements do not shift. The experimental firmware warning appears only on the Firmware editor page.

## Analogue front panel

The application starts on the Live amplifier page, with domed instrument-glass meter faces, layered rounded bezels and recessed digital readouts. Connection fields and the Settings action are hidden in the top menu.
Six meters display RF output, antenna SWR, ATU SWR, PA voltage, PA current and temperature.
Scale ranges are for presentation only. The RF scale follows the model family. An out-of-scale value remains visible with a clearly labelled limit indication.
The temperature scale selector must match the amplifier's own configured unit. It does not convert live values.
While receiving, SWR and unavailable PA readings show a missing-reading indication. Disconnects clear the readings rather than retaining stale values.
Open **Settings → Front panel → Preview meters** while offline to see six clearly labelled simulated readings. This never enables amplifier controls and is cleared on connection.
Open **Settings → ATU / filter segments** for the existing detail table, radio frequency tracking and CSV export.

### Display customization and sampled power

Use **Settings → Front panel → Colours, background and needle drag…** to choose per-meter needle and peak-drag colours, a meter-face tint, and an optional local background image. The image is cropped across the six meters, with adjustable strength. Preferences are saved locally and the selected image remains on the original local path. Choose Analogue or Segmented bars, RF display mode, temperature scale and preview in Settings. Close Settings to return to an uncluttered dashboard.

Instant uses the received output reading. AVG is the arithmetic mean of received TX samples over the last three seconds. PEP proxy is the maximum received sample over that window; the status interface does not measure calibrated envelope PEP. The optional two-second drag shadow marks the recent sampled peak and clears when data is unavailable. Preview mode is simulated and cannot arm controls.

## PureSignal / adaptive predistortion

See [hardware compatibility and implementation research](docs/PREDISTORTION.md). Predistortion requires an appropriate exciter, RF feedback hardware and a documented interface. It has not been enabled by this release.

## Frequency segments

Open the matching user-supplied package to populate the table.
Enter whole kHz or follow the local radio VFO through rigctld (127.0.0.1:4532).
The band list is ordered by frequency, with 60 m between 80 m and 40 m.
Select a band to filter the table. Export CSV saves the complete segment list.
Band order affects presentation only. The firmware band IDs and slot IDs are unchanged.
Slot/filter identifiers are values from the editor's loaded table. They are not confirmed physical relay positions, currently installed firmware or actual stored ATU tuning values. An all-zero filter column is marked unconfirmed. Split and different radio VFO selection can affect tracking.

References: [SPE programmer's guide](https://www.spetlc.com/images/download/SPE_Application_Programmers_Guide.pdf) and [SPE LAN-UNIT product information](https://www.hamradio.co.uk/spe-lan-unit).
