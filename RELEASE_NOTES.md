# M9XDT AmpSuite 4.8.1

22 December 2026 · Windows x64

## 2K-FA connection fix

AmpSuite 4.8 could open the USB port and still reject a valid SPE Expert 2K-FA status reply. Some units send an extra comma after the checksum. Version 4.8.1 recognises that format on the 2K-FA and retains support for the 1.3K-FA and standard 75-byte replies.

The update keeps checksum and field validation in place. It leaves amplifier controls, serial settings and the offline firmware editor unchanged. **No amplifier firmware update is required.**

## Getting started

1. Download **M9XDT-AmpSuite-v4.8.1-Windows-x64.zip** and extract it to a new folder. The portable Windows build is unsigned and includes its own Python runtime.
2. Close SPE Term and any previous AmpSuite instance. Keep the amplifier in standby.
3. Run **M9XDT-AmpSuite-v4.8.1.exe**. Press **F10 → Settings → Connection** and select **USB / serial**.
4. Select or type the correct COM port, close Settings and press **Connect**. Compare the displayed model, band and temperature with the front panel.

## Verification

Three recorded 2K-FA replies decoded successfully in offline replay. Tests covered all 75 ways to split a 76-byte reply into two reads. Live operation on the physical 2K-FA still needs confirmation. No manufacturer firmware is included.

[User guide](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/blob/v4.8.1/README.md) · [Verification](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/blob/v4.8.1/docs/VERIFICATION.md) · [Support Craig via PayPal](https://paypal.me/CraigM9XDT)

73, Craig M9XDT
