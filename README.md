# M9XDT AmpSuite 4.8 · CO1-2 Preview 2

**Two SPE Expert amplifiers, two USB cables and one dashboard.** Assign Amp A and Amp B separately, check each display and switch between independent controls and paired operation. The CO1-2 serial monitor is optional.

**[Download CO1-2 Preview 2 for Windows x64](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/releases/download/v4.8-co1-2-preview2/M9XDT-AmpSuite-v4.8-Preview2-CO1-2-Windows-x64.zip)** · [Prerelease notes](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/releases/tag/v4.8-co1-2-preview2) · [SHA-256](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/releases/download/v4.8-co1-2-preview2/SHA256SUMS.txt)

[Windows builds](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/actions?query=branch%3Av4.8-co1-2) · [Dual USB setup](docs/DUAL-USB.md) · [Simulation results](docs/PREVIEW-TESTS.md) · [Changes](RELEASE_NOTES.md) · [Stable v4.7](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/releases/tag/v4.7)

![The built-in 2K-FA simulation with independent meters and a calculated TX sum](docs/Demo-TX.png)

## Try two 2K-FAs offline

[Download the Windows ZIP](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/releases/download/v4.8-co1-2-preview2/M9XDT-AmpSuite-v4.8-Preview2-CO1-2-Windows-x64.zip) and extract it into a new folder. You can also [build the app locally](#build-from-source). [AmpSuite v4.7](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/releases/tag/v4.7) remains the stable release.

1. Run **Simulate-2K-FA.cmd**. Check that the amber **SIMULATION** label appears.
2. Under **AMP A**, choose **COM5 · SIM2K01A**. Under **AMP B**, choose **COM7 · SIM2K01B**. Click **Connect both**.
3. Press **Display** on A and check its counter. Repeat on B. Pick **TX sample** to see the two meters and **Standby** to resume control.

## Assign real USB ports

Start **Start-Dual-USB.cmd** or open **Ctrl+6**. Close other amplifier clients, keep the radio in receive and leave both amplifiers in standby. Use the drop-down beside each **Connect** button. The COM numbers in this screenshot are examples.

![USB assignment on the Dual USB page with the Amp B list open](docs/USB-Selection.png)

1. Plug in A's USB cable, click **Scan ports** and select its entry under **AMP A**.
2. Leave A connected, add B's cable and scan again. Select the new entry under **AMP B**.
3. Click **Connect both**. Check each physical front panel with its own **Display** key. To reverse them, click **Disconnect both**, **Swap A/B**, then **Connect both**.

AmpSuite remembers unique USB identities after a valid SPE reply. It never connects on startup. The **Independent** setting enables separate commands. **CO1-2 paired** adds common controls. Check both physical panels after a paired action because one amplifier may respond while the other fails.

> **Hardware limits**  
> This unsigned preview has been tested using simulated amplifiers. The A + B value sums amplifier readings. Actual combined RF output and hardware synchronisation remain unverified. Use the optional **CO1-2** page only with a compatible, isolated external bridge. Never connect a PC RS-232 cable directly to the CO1-2 REMOTE socket.

The main executable opens the single-amplifier screen. **F10** opens the menu and **Ctrl+7** selects the separate CO1-2 page. **Offline-Demo.cmd** opens the 1.3K-FA simulator. See [START_HERE.txt](START_HERE.txt) for a short setup checklist.

## Build from source

Use 64-bit Python 3.12 with Tk on Windows. Run **Build_Editor_Windows.cmd** from the source folder. It installs the build dependencies and writes the executable, launchers, guide and licence notices to **dist**. For a source-only demo with Pillow and pySerial installed, run the following commands from the project root.

```powershell
py -3.12 spe_firmware_editor.py --no-intro --demo-2k
py -3.12 -m unittest discover -v
```

The CO1-2 branch builds test packages separately from the stable release. The [station test report](docs/PREVIEW-TESTS.md) explains how to repeat the serial simulation.

## Other AmpSuite features

The existing single-amplifier tools and offline editor remain available. [Read the original user guide](docs/AMPSUITE.md).

Windows x64 · 20 December 2026 · Craig Magee, M9XDT  
Independent project. See [LICENSE](LICENSE) for terms.
