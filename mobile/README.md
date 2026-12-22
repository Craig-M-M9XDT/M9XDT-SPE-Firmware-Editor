# M9XDT AmpSuite Mobile v4.8.3 preview

This experimental touch client reuses the desktop AmpSuite's ordinary SPE LAN-UNIT protocol, checksum-validated status and control interlocks. The mobile interface does not run the desktop Tk widgets.

- Select a trusted private IPv4 address (including a trusted VPN address) before connecting. Use one amplifier client. No discovery or automatic reconnection.
- Live RF output, ATU SWR, PA voltage, PA current and temperature, with level-dependent 2K-FA scale. Missing telemetry remains unavailable. Preview meters are simulated and never enable controls.
- Standby/Operate, input, antenna, power level, LCD backlight, read-only LCD and conservative front-panel TUNE. State is freshly checked before sending controls; TUNE requires an internal ATU, Standby/RX and a recognised home LCD. No TX/PTT control.
- On backgrounding or a connection failure, disconnect and reconnect explicitly.
- No USB/serial transport, offline firmware editor, analogue meter motion/customisation, setup-menu navigation or automatic tuning from Operate in this first mobile preview; those require independent platform-specific development/testing.
- Android debug APK is for sideload evaluation, not store distribution. The iOS unsigned IPA must be signed with the appropriate identity and provisioning before a device can install it.
- Run offline tests from repository root: `PYTHONPATH=.:mobile python -m unittest discover -s mobile -p test_mobile_core.py -v`.

No live hardware or mobile device validation has been performed. Verify the physical amplifier state and follow the manufacturer's instructions. Independent software; use at own risk. Copyright © 2026 Craig Magee M9XDT.
