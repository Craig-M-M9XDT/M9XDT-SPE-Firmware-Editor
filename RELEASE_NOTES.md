# M9XDT AmpSuite v4.8 Preview 2

**CO1-2 branch preview for Windows x64 · 20 December 2026 · Craig Magee, M9XDT**

## Changes since Preview 1

- Added **Simulate-2K-FA.cmd** and **2K-FA demo**. Select, swap, disconnect and reconnect virtual USB devices. Practice assignments are discarded on exit.
- Added the second heatsink, internal combiner temperature and RX-only antenna to the 2K-FA cards. The bank field remains blank for this model. Check the model-specific band, antenna and bank before paired commands.
- Fixed a screen refresh issue that could leave buttons disabled after a quick acknowledgement with unchanged readings. The TX sum also follows changes in sample timing.
- Kept the 1.3K-FA demo and added separate 2K-FA checks using a second simulator over virtual serial streams.

## Two amplifiers

Open **Dual USB** for simultaneous status displays and separate Amp A and Amp B controls. Use **Independent** for two separate amplifiers. Use **CO1-2 paired** for common controls with live status checks. The original single USB or LAN-UNIT page, firmware tools and intro remain available.

- List serial devices without probing other hardware. Select two USB virtual COM ports, connect and identify supported models from their SPE replies.
- Save unique USB identities after verification, swap the slots when disconnected, and reconnect each unit separately.
- Compare the two amplifiers’ reported settings, output readings and warning codes. The TX sum is calculated from amplifier reports. There is no measurement at the output of the CO1-2.
- Check both states before a paired operation. Inspect each amplifier if a reply is lost. A command can succeed on only one side.

## Separate CO1-2 monitor

The optional third COM port listens to an isolated external interface. Raw capture works independently of both amplifier sessions. A custom profile accepts five contact indications from a compatible external bridge. No native CO1-2 serial command protocol was established. Never connect RS-232 directly to the CO1-2 REMOTE connector.

## Preview limits

Start with the offline demo. This unsigned build has been tested with simulated devices and virtual serial ports. The branch build tests startup on a Windows runner. FTDI hardware, amplifier firmware variants, the CO1-2 and physical serial interfaces remain unverified. No transmit control, automated fault reset, remote power-on or firmware upload was added.

Read [the dual USB guide](docs/DUAL-USB.md) and [verification notes](docs/PREVIEW-TESTS.md) before using hardware.
