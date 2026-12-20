# M9XDT SPE Firmware Editor v4.6.1 Pre-release

- Direct USB / serial connection and native SPE LAN-UNIT TCP connection.
- Documented front-panel controls with state validation and acknowledgments.
- Standby/operate, input, antenna, power level, display and backlight.
- LAN web panel access through the official unit's browser interface.
- Frequency-ordered band lists, including 60 m between 80 m and 40 m.
- Band filtering, CSV segment export and improved connection status.
- FCC dark colours and resizable display.

Extract the Windows x64 ZIP and run M9XDT-SPE-Firmware-Editor-v4.6.1.exe. The executable is unsigned. No firmware files are included. v4.5 remains stable, and the original v4.6 preview remains available.

The LAN-UNIT serial bridge uses TCP 7388 on a trusted LAN or VPN. The unit needs compatible SPE firmware and cannot power on an unpowered amplifier. Use the official web panel after disconnecting this application for advanced controls.

No RF keying or firmware transfer commands are sent. Physical amplifier and LAN-UNIT testing remain outstanding, including Taurus status compatibility.
