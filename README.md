# M9XDT AmpSuite v5.0 Alpha 1 — Original 1K-FA communications engine

Alpha test build via GitHub Actions artifacts. [v4.8.5 fallback](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/releases/tag/v4.8.5). No v5.0 release published.

Based on v4.8.5 diagnostics. Alpha introduces a persistent legacy parser, status-family identification, structured CAT report logging and a bounded passive-first connection. Existing modern drivers are unchanged. Synthetic tests do not prove physical communication; this is not a stable release.

### Original 1K-FA connection diagnostic

1. Close the official Expert Console and all other serial clients. With the radio in receive, power the amplifier on manually and leave it in Standby. Use the documented straight-through, data-only RS-232 connection (pins 2, 3 and 5; isolate DTR pin 4). Opening an adapter may momentarily assert DTR, even when the software requests DTR off.
2. In **App settings → Connection**, select **Original 1K-FA RS-232**, the known working COM port (e.g. COM1), and **Auto (listen, then poll)**. Press **Done → Connect**. Confirm the manual-power and cable warning.
3. Auto listens first. An existing stream is monitored without sending anything. If silent, Auto sends one RCU OFF status request. Invalid incoming data or a failed probe stops the connection rather than silently escalating. **Poll (RCU OFF)** or **Stream (RCU ON)** can be selected explicitly while disconnected.
4. Poll mode retains the previously limited, fresh-status-checked legacy keys. Continuous stream mode is **monitoring only** and sends no front-panel keys. On disconnect, the application attempts RCU OFF only for a stream it explicitly started. A pre-existing stream is left alone. If an established connection is lost, reconnect manually.
5. If connection succeeds or fails, return to **App settings → Connection → Export RS-232 diagnostic report…**. Save the text file and review it before sharing. It contains the selected COM port, requested serial settings, timestamped TX/RX hex bytes, replies (including rejected frames, ACK/NAK, checksums, family, CAT reports and timeout results), and port-open errors. The report stays local until explicitly shared. The bounded log preserves the first 40 records and the most recent 900; export before starting another legacy session.

For this prerelease, please supply the amplifier hardware series and installed firmware version alongside the report. No firmware update is needed.

- **Original Expert 1K-FA:** explicitly select Original 1K-FA RS-232, 9600 baud 8N1. Both documented 35-byte binary status revisions are implemented. Power the amp on manually and use a data-only RS-232 cable with DTR (pin 4) disconnected. Confirm the correct cable against the SPE manuals. Opening a serial adapter can momentarily assert DTR; AmpSuite does not provide remote power-on.
- **Original 1K-FA controls in this preview:** monitoring, input, antenna, band, power-level, display and Standby / Operate keys. Commands require fresh validated RX/home status. No automatic tuner, manual L/C, remote OFF, backlight, LCD mirror or menu controls on the legacy protocol until equivalent model-specific checks are verified on hardware. SWR is available in Standby TX only; in Operate the corresponding protocol word is gain, not ATU SWR. Standby power is exciter drive. Legacy temperature is normalized to Celsius.
- **1.3K-FA, 1.5K-FA and 2K-FA:** unchanged modern USB / RS-232 or compatible LAN-UNIT operation.
- **1.5K-Taurus:** new 15T status ID, compatible modern protocol; physical test still required.
- **1.0K-Taurus:** experimental recognition of candidate 10T / 10K IDs in an otherwise checksum-valid modern status frame. Monitoring only until a real status capture establishes the model and layout. These candidate IDs are not yet manufacturer-confirmed.
- No vendor executables or captured hardware frames are distributed.

References: [SPE original first-series protocol](https://www.spetlc.com/images/download/1K-FA/Expert-Protocol-EN.pdf), [SPE original later-series protocol](https://www.spetlc.com/images/download/1K-FA/EXPERT_Protocol_2.pdf), [SPE modern programmer guide](https://www.spetlc.com/images/download/SPE_Application_Programmers_Guide.pdf), [documented Taurus ID clarification](https://g0rvm.uk/spe-expert-amplifiers-programmers-guide/).

All new coverage is synthetic; no live hardware was connected. Use the original physical controls for unverified functions. Keep the radio in receive during connection and control testing.

---

## Existing dashboard features

Windows x64 · Craig Magee, M9XDT

RF Output spans two columns in both the analogue and segmented layouts. ATU SWR sits at the top right. PA voltage, PA current and temperature share the lower row. The dashboard shows only the SWR reported at the tuner input. It makes no estimate of antenna or feedline SWR.

To see the layout without a connection, open **App settings → Front panel**, turn on **Preview meters** and press **Done**.

Use the dashboard to send the front-panel TUNE key, open the amplifier’s CAT and antenna menus, and watch the power meter change scale with the 2K-FA. Both meter layouts have adjustable motion and return speed after TX.

The portable executable is unsigned and includes Python, Tk, Pillow and pySerial. No amplifier firmware update is needed.

## Set up CAT or antenna assignments on a 2K-FA

1. Close SPE Term and older AmpSuite windows. Extract the ZIP to a new folder and run **M9XDT-AmpSuite-v5.0-Alpha1.exe**. Click the intro to skip it.
2. Leave the radio in receive and the amp in standby. Choose **App settings → Connection → USB / serial**, select the amp’s COM port, press **Done** and **Connect**. F10 also opens the app navigation.
3. Check that **2K-FA**, **Standby**, **RX** and the intended **INPUT** agree with the amplifier. Check the warning and alarm fields. The setup keys require both fields to show N.
4. Open **Amp menu**. This reads the display without sending a setup key. Compare the screen with your amplifier before making a change. If it is missing or differs, watch the physical display and tick **I’m watching the amp’s own LCD**. If you cannot see either display reliably, stop.
5. Press **SET** once to enter setup. Use **Prev** and **Next** to highlight **CAT** or **ANTENNA**, then press **SET** to open the selected item. The separate **CAT info** key shows the current CAT information. The main dashboard’s **Antenna** key cycles the assigned antennas.
6. Follow the amplifier’s prompts for that input. Use **SET** to confirm and choose **SAVE** or **EXIT** as shown. Verify the result on the front panel. Some settings change immediately. Closing the window sends no key and does not save, exit or undo amplifier changes.

The amplifier controls its own menu order. A key acknowledgement only confirms receipt. If the connection drops during a change, check the physical display before pressing another key. **Read LCD** requests a fresh screen. The experimental LCD mirror shows text and selection highlights. Custom artwork and some symbols may be missing.

## Front-panel TUNE on the 2K-FA

1. Keep the radio in receive. Check the input, band and TX antenna. Exit SET or Manual Tune **on the amplifier** so its main screen is visible. The LCD viewer can stay open.
2. Select **TUNE** on the dashboard or in the viewer. In Operate, the prompt includes a switch to Standby. The app checks Standby before sending one SPE TUNE key. It leaves the amp in Standby and never operates PTT.
3. If the TX antenna reads **1t** or another number followed by **t**, the amp is reporting a tunable antenna. SPE normally excludes its internal ATU in this configuration. On a 2K-FA with a normal antenna where the physical TUNE button works on this same input and band, confirm the front-panel key. Cancel for a motorised antenna or if you are unsure. Never use the internal tuner with another tuner. The key does not change SET → TUN ANT.
4. Check the actual TUNE light. AmpSuite checks the lamp on checksum-valid display replies after the command. **TUNE acknowledged** confirms only receipt. **TUNE light ON** means the app saw the indicator. When it goes out, verify the result at the amplifier. Follow [SPE’s procedure in section 11.1(d)](https://www.spetlc.com/images/download/2K-FA/EXPERT2K-FA-EN-rev.3.0.pdf#page=30).
5. If the light is unavailable or not seen, check the physical indicator and the amp’s warning display before taking further action. Check **SET → TUN ANT** for any unintended motorised antenna assignment. If the mirror cannot read the home page, use **Amp menu → I’m watching the amp’s own LCD** only while watching the physical main display.

**Bypass** is a separate action inside SET → ANTENNA. It toggles the b marker for the highlighted entry. Leave the internal ATU bypassed when using an external tuner. Follow the amplifier’s prompts to save and exit. Never press the front-panel TUNE command on a setup page.

## Amplifier LCD backlight

With the amplifier connected and the radio in receive, open **App settings → Front panel**. Select **Light on** or **Light off**. These buttons work independently of the Amp menu window. Each press sends a single backlight command.

**Acknowledged** means the amplifier received the request. Its status report does not include brightness, so check the physical screen. If the reply is missing or mismatched, **unconfirmed** appears. AmpSuite keeps monitoring only if it can read valid status again.

If the 2K-FA screen is still dark, select **Amp menu…** beside the buttons. In Standby and RX, use **SET**, then **Prev** or **Next** to select **DISPLAY** and press **SET**. Check the backlight and contrast as described in [SPE’s 2K-FA manual, page 28](https://www.spetlc.com/images/download/2K-FA/EXPERT2K-FA-EN-rev.3.0.pdf#page=28). The shortcut opens the viewer and leaves the settings unchanged.

## 2K-FA power meter

| Level | Scale marks in watts |
| --- | --- |
| LOW | 0 · 150 · 300 · 450 · 600 |
| MID | 0 · 300 · 600 · 900 · 1,200 |
| MAX | 0 · 600 · 1,200 · 1,800 · 2,400 |

The amplifier’s status selects the scale in both layouts and in Instant, AVG and sample peak modes. A level change clears the previous RF average and peak. These display ranges do not change the amplifier output. Other amplifier models keep their existing scales.

## Smoother meters

Select **App settings → Front panel → Meter motion**. The default targets 60 FPS. Choose 30 FPS for lighter rendering or Instant to remove interpolation. **Preview meters** animates simulated readings while disconnected. No controls are enabled by the preview.

**App settings → Front panel → Return after TX** defaults to Gentle (1.2 s). Choose Quick (0.6 s), Slow (2 s) or Instant. Instant meter motion disables this effect. On return to RX the needles and bars settle while the numbers and mode update immediately. Missing SWR and PA readings show a dash. Temperature stays live. A new transmission, an alarm or a lost connection cancels the return.

Only the visual meter positions are smoothed. The numbers and operating state update with the latest received sample or the selected RF statistic. The amplifier is polled at about five status requests per second when the link is responsive. Actual timing depends on the PC, the link and the amplifier. The LCD is requested separately while the menu is open. The display scale for temperature should match the amplifier’s setting.

The 15-second M9XDT intro plays once on startup. Esc, Enter or Space skips it. **About → Replay M9XDT intro** plays it again. The command-line option `--no-intro` opens the dashboard directly.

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

**Settings → Front panel** includes the offline meter preview, analogue and segmented views, meter colours and background. Preview readings do not enable controls. **Settings → ATU / filter segments** can track a local rigctld source. Slot and filter IDs belong to the user-selected file. They do not confirm that the connected amp is running it. The 1.3K-FA V1 USB connection fix was confirmed working by a user on 21 December 2026. A 2K-FA operator confirmed live display in v4.8.1 and the front-panel TUNE fix during v4.8.2 testing. Verify menu selections and saved settings on the physical display. Both the standard 75-byte format and the 76-byte variants for the 1.3K-FA and 2K-FA retain checksum validation.

[Predistortion notes](docs/PREDISTORTION.md) · [Support Craig via PayPal](https://paypal.me/CraigM9XDT)

## Build from source

Use 64-bit Python 3.12 with Tk on Windows. Run **Build_Editor_Windows.cmd** from the extracted source folder to install the build dependencies and create a single executable in **dist**. With Pillow and pySerial installed, you can also run `py -3.12 spe_firmware_editor.py` directly. Run `py -3.12 -m unittest discover -v` on a desktop. Tests needing private firmware skip when no fixture directory is provided. See the verification report for the optional environment variables.

## Experimental use

Use at your own risk. The editor is provided without warranty. To the extent permitted by law, the creator accepts no liability for loss or damage arising from its use. Nothing in this notice excludes liability that cannot lawfully be excluded.

Copyright © 2026 Craig Magee (M9XDT). All rights reserved in the original M9XDT application and branding. This is an independent project. SPE firmware, software and marks belong to their respective owners. See [LICENSE](LICENSE).

