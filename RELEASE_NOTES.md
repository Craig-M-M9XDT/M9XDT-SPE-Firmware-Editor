# M9XDT AmpSuite 4.8.2

22 December 2026 · Windows x64

**Control TUNE, CAT and antenna settings from the dashboard.** This update also adds smoother meters and matches both power displays to the SPE Expert 2K-FA. No amplifier firmware update is required.

## Amplifier controls

- **TUNE** sends the front-panel key and checks the 2K-FA’s TUNE light separately. A 2K-FA operator confirmed the fix for an ordinary antenna reported as **ANT 1t**. AmpSuite asks for confirmation and leaves the antenna assignment unchanged.
- **Amp menu** adds SET, Prev, Next, CAT info and Display. The experimental LCD mirror shows text and the selected item. Check the physical screen before saving a change.
- **Bypass** is a separate control in SET → ANTENNA. Leave the internal tuner bypassed when using an external tuner.

## Meters

- The 2K-FA power scales are **600 W on LOW**, **1,200 W on MID** and **2,400 W on MAX**. Other models keep their existing scales.
- Choose a 60 FPS or 30 FPS animation target, or select Instant. The amplifier supplies about five status readings per second on a responsive connection.
- Needles and bars settle over **1.2 seconds** after TX. Choose 0.6 seconds, 2 seconds or Instant in **App settings → Front panel**. The RX indicator and numerical readings update immediately.

## Get started

1. Download **M9XDT-AmpSuite-v4.8.2-Windows-x64.zip**, close SPE Term and any earlier AmpSuite window, then extract the ZIP to a new folder. The portable app is unsigned and includes its own runtime.
2. Run **M9XDT-AmpSuite-v4.8.2.exe**. Select the correct port in **App settings → Connection**, then press **Done** and **Connect**.
3. For TUNE, leave the radio in receive and exit SET on the amplifier. Check the antenna, select **TUNE** and follow the prompt. AmpSuite verifies Standby, sends one key and leaves the amp in Standby. It never operates PTT. Verify the light and tuning result on the amplifier.

[User guide](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/blob/v4.8.2/README.md) · [Verification](https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/blob/v4.8.2/docs/VERIFICATION.md) · [Support Craig via PayPal](https://paypal.me/CraigM9XDT)

73, Craig M9XDT
