# AmpSuite v4.8.5 — Original 1K-FA RS-232 diagnostic preview

Experimental Windows x64 prerelease based on v4.8.4. It addresses a reported
failure on an original Expert 1K-FA using a working COM1 connection in the
official SPE Expert Console. Physical hardware validation remains outstanding.

- Original 1K-FA: 9600 baud, explicit 8N1/no flow control, DTR/RTS requested off.
- Read-only status requests now tolerate ACKs, rejected frames, checksum errors,
  and resynchronisation before valid status. Two bounded poll attempts; startup
  fallback to continuous RCU ON telemetry. Select Auto, Poll or Stream.
- Stream mode is monitoring only. The application attempts RCU OFF on disconnect.
  In Poll mode existing legacy control checks are retained. No front-panel
  command is automatically retried.
- Export a local diagnostic report via App settings → Connection, even after
  a failed connection. Includes COM port, timestamped TX/RX hex, status IDs,
  checksum and retry results, and open errors.
- Modern USB / RS-232 and LAN communication unchanged.
- No automatic remote power, firmware upload, or transmit keying.
- Power the original 1K-FA on manually, radio in RX and amp in Standby; use
  a verified data-only RS-232 cable with DTR (pin 4) isolated. Close Expert Console.
  Report amplifier hardware series and firmware version along with the log.

This is an independent diagnostic build, not a manufacturer release. No confirmed
physical fix is claimed until the original 1K-FA has been tested. Stable v4.8.3 and
v4.8.4 are retained.
