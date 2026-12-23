# AmpSuite v4.8.4 — Legacy & Multi-Model Preview

Experimental Windows x64 prerelease. Based on v4.8.3; hardware testers welcomed.

- Original SPE Expert 1K-FA: explicit 9600-baud RS-232 (8N1), support for the two documented 35-byte status protocols covering original first and later series, model-specific power/SWR display, and basic front-panel controls with fresh-status checks.
- Use a data-only RS-232 cable with DTR disconnected, power on manually and begin in Standby/RX. Legacy TUNE, L/C, LCD mirroring, menu, backlight and remote power switching remain disabled pending hardware verification.
- Modern 1.3K-FA, 1.5K-FA, 2K-FA support retained. The 1.3K-FA V1 connection and 2K-FA display/TUNE were previously user-confirmed; not all versions/features are hardware-tested.
- 1.5K-Taurus: experimental modern protocol model identification (15T).
- 1.0K-Taurus: candidate ID recognition (10T/10K), monitoring only. Real status capture still required.
- Existing selectable analogue and segmented-bar meter layouts, wide RF output and dedicated ATU SWR on supported modern models.

Windows build, automated tests and packaged application startup are required before publication. Hardware validation of the added models has not been performed. No SPE executables, firmware or private captures are included. No mobile or other platform packages are part of this prerelease.

Extract the ZIP, review README.md and connect only to the correct amplifier and port. Independent experimental software; not affiliated with SPE. Use at your own risk.
