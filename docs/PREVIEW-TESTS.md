# Preview 2 verification

## Scope of these results

This report covers the original Preview 2 simulator run. The branch uses the same application code and runs a separate Windows build on GitHub Actions. Consult the [CO1-2 build runs](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/actions?query=branch%3Av4.8-co1-2) for native startup checks. The checksum in the JSON identifies the original test executable. Each Windows artifact has its own SHA256SUMS.txt.

## Build provenance

The app is based on [AmpSuite v4.7 main at 93309ec](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/tree/93309ec5536e6bd9dff5fc8d9f900e2c94e70a27). The original intro was split into four parts and its reassembled SHA-256 verified against the v4.7 test. The existing offline firmware engine, reference catalogue, editor and single-device protocol are retained. No SPE executable or device firmware is included.

This preview was packaged on Linux using the project's existing unsigned Windows x64 PyInstaller runtime from the v4.6.8 private build. The host runtime and its third-party dependencies were reused. All 18 application modules were compiled from the current source with Python 3.12. The launch script, programme archive, firmware catalogue and intro data were rebuilt. The source ZIP includes the native Windows rebuild script.

## Two Expert 2K-FA amplifiers

The normal Dual USB screen ran against two independent serial emulators and a third passive bridge. A second process restored the saved profile with the virtual COM numbers changed. The in-app demo ran separately. All checks below passed unless marked skipped. Counts overlap across the different runs.

| Run | Result |
| --- | --- |
| Normal dual screen | 53 checks including module identity, USB selection, routing, paired commands, dropped replies, disconnection and contact monitoring |
| Restart | 11 checks including module identity, switched COM numbers, stale identities, swapping and a manual selection with no serial ID |
| Built-in 2K-FA demo | 17 checks including display counters, antenna mismatch, simulated TX and isolation of the two virtual USB devices |
| Source suite | 89 passed and 11 skipped out of 100. The skipped cases require private firmware files. |
| Packaged modules on Linux | 66 focused tests passed. The single, dual, 2K-FA demo, 1.3K demo and CO1-2 entry points passed desktop smoke checks. |
| Windows package | Validated the x64 PE header, 1,013 archive records, 261 import entries, 18 app modules and application assets |

Each virtual amplifier received its own SPE status requests and front-panel commands at 115200 8N1. The test split responses into chunks and compared every issued key with its intended destination. An incorrect acknowledgement on B interrupted a paired action. A lost acknowledgement marked B uncertain. The app did not repeat either command. A bad checksum and a disconnected B both left A available. The third port received zero outbound data bytes from the application. A custom bridge simulation cannot confirm CO1-2 serial compatibility.

| Physical identity in the test | Initial assignment | After the restart |
| --- | --- | --- |
| SIM2K01A | AMP A on COM5 | AMP A on COM12 |
| SIM2K01B | AMP B on COM7 | AMP B on COM5 |

![Restored identities after Windows-style renumbering](Restored-USB.png)

The TX scenario supplied 1,850 and 1,820 W. The software reported 3,670 W and a difference of 30 W. When only one unit reported TX the sum disappeared. The numbers are test inputs and arithmetic. No real RF was produced or measured.

## Protocol coverage

The software exercised 1,188 standby combinations covering all 11 documented 2K-FA band IDs, six TX antennas, two inputs, three levels and three ATU states. There were 5,940 mismatches made by changing one field at a time, 231 warning and alarm cases, 121 pairs of TX power readings, eight invalid configurations and 75 damaged frames. These tests check the decoder and software decisions. Physical antenna switching, tuner response and RF protection remain untested.

[Detailed results and observed key sequences](2K-FA-Results.json) include the SHA-256 of the Windows executable. The independent serial test substituted the device list and physical transport and accepted confirmation prompts in the test process. It used the application modules recovered from the packaged executable on Linux, with host Tk and pySerial.

## Repeat the tests

For Windows practice, use **Simulate-2K-FA.cmd**. The virtual TX scenario supplies fixed readings and never keys a transmitter. The simulator models front-panel controls and status reports. Manual ATU and power-off are disabled in this training screen. The separate serial tests check those key codes using virtual endpoints.

The source package contains two optional developer checks. Use Python 3.12 with Tk, Pillow and pySerial 3.5 from the extracted source directory. Run the first command on a desktop and the second on a private Linux X11 test display with ImageMagick and pseudo-terminals available. The second run starts two Python processes and saves screenshots and logs in a new folder.

~~~sh
python3 -m unittest discover -v
python3 qa/virtual_usb.py
~~~

## Remaining checks on the station

The original Linux run did not exercise the Windows loader, FTDI drivers, actual amplifiers, direct radio interfaces, optional physical bridge or RF behaviour. No hardware changes or transmissions were made. The simulated instruments use the published SPE status/acknowledgement format. They cannot establish physical timing or model-specific behaviour.

Start with the disconnected demo. Verify USB assignment, model and reported settings with the radio in receive and the amplifiers in standby. Check A and B individually using Display. Verify that disconnecting one session clears only that panel and blocks paired changes. Keep station protection and synchronisation independent of the application. Do not infer readiness to transmit from a software match.
