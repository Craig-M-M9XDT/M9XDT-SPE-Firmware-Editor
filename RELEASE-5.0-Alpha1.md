# AmpSuite v5.0 Alpha 1 — bench-test build (not a stable release)

- Based on v4.8.5 diagnostic branch. Modern USB/LAN drivers and firmware editor unchanged.
- Legacy original 1K-FA transport uses tolerant persistent frame synchronisation, checksum and packet classification, C1/C2 identification, family conflict refusal, CAT setup/release report diagnostics and fresh-status-checked legacy poll controls.
- Auto listens first, then one read-only poll if silent. Explicit Stream (RCU ON) retains the console-style diagnostic route and is monitoring only. No automatic DTR/RTS switching, no repeat of a failed command. Close only streams initiated by this app.
- Acknowledgement does not mean an actual control state has changed. Out-of-band flag blocks legacy controls.
- No assertion of a fix for zero-byte COM1 reports. Physical legacy and modern hardware testing remains required; no new hardware compatibility claims.
- Alpha build only: no release/tag/publication job.

## Bench verification
1. With RF drive disabled, manually power the original 1K-FA and select Standby RX. Confirm documented data-only straight-through serial cable (pins 2,3,5; pin 4 disconnected), known COM port, and close vendor console. Do not use newer SPE PORT pinout here.
2. Connect with Auto and export RS-232 diagnostic report. If no bytes, compare operation using official console on the same interface before changing the cable or port. Use explicit Stream on a separate manually powered test only, and export that log.
3. Confirm family and firmware display using official physical display, then compare idle meter fields and input/antenna. Confirm valid data disappears promptly when disconnected. Do not invoke control or RF transmission for initial test.
4. Keep v4.8.5 untouched. Report serial errors, family, model and hardware/firmware revision privately. No firmware flashing needed.
