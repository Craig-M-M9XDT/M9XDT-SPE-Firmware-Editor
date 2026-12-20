# AmpSuite 4.8 Preview 2  /  Dual USB and CO1-2

**Windows x64 · Craig Magee, M9XDT · 20 December 2026**

## Practise with two 2K-FA amplifiers

Extract the Windows ZIP and run **Simulate-2K-FA.cmd**. You can also choose **F10 → Dual USB → 2K-FA demo** when disconnected. The amber simulation banner means the dropdowns contain virtual devices. The simulator keeps real USB assignments separate and disables the CO1-2 listener.

1. Choose **COM5 · SIM2K01A** in the long box below **AMP A** on the left. Choose **COM7 · SIM2K01B** below **AMP B** on the right. Press **Connect both**.
2. Press **Display** on A. Only the left counter advances. Repeat on B and observe the right counter. Disconnect both and use **Swap A/B** to see the counters follow each device.
3. In **CO1-2 paired**, press **Level both**. Both levels advance from Low to Mid. Choose **Independent** at the top left and press **Ant** on B. Only B advances to antenna 2. Each simulated 2K-FA has six antenna positions.
4. Return to **CO1-2 paired**. **Operate both** stays disabled while the TX antennas differ. Match them using **Ant** on A in standby.
5. Select a scenario in the upper right. **TX sample** shows two simulated readings of 1,850 W and 1,820 W. Their sum is 3,670 W and the difference is 30 W. Neither figure measures the external CO1-2. **B TX only** leaves the sum blank. **B on another band**, **B warning** and **B alarm** block paired Operate. Choose **Standby** to clear the scenario and return both units to standby RX.
6. **Exit demo** restores the real port list and leaves the amplifiers disconnected. **Offline-Demo.cmd** and **1.3K demo** remain available for the smaller model.

![Selecting the second virtual device](Practise-USB.png)

![Simulated readings](Demo-TX.png)

## Identify the two Windows USB ports

The long drop-down beside **Connect A** selects the left amplifier. The one beside **Connect B** selects the right amplifier. The mode selector beside **Dual USB** changes control behaviour. Each device must have a different Windows COM port. The screenshot shows a simulated inventory in the normal connection screen.

![The B menu contains both candidate ports](USB-Selection.png)

If the cables look identical, begin with both amplifier USB cables unplugged from the computer. Leave all other equipment unchanged, scan, add the first cable and scan again. Assign that new port to A. Leave it connected while adding B. Scan again and assign the second new port to B. The sample COM numbers are arbitrary. Windows Device Manager under **Ports (COM & LPT)** can help confirm which entry appears. If a box is grey, disconnect that session and wait for it to close. After connecting A separately, use **Connect B** to add B.

The dashboard requires only those two USB connections. No third port is required for paired controls. Each 2K-FA reports a blank bank marker. The panel shows a dash there. The **Internal combiner** temperature on a card belongs to that amplifier. The external CO1-2 has its own hardware alarms.


## Connect two amplifiers

1. Close other control software, including SPE terminals. The original **Live amplifier** page must be disconnected before starting dual USB. The firmware editor is independent and remains available.
2. Connect each amplifier by its own USB cable. Windows must expose two virtual COM ports. Check the FTDI virtual COM port driver if these are absent. AmpSuite uses pySerial at 115200, 8 data bits, no parity and one stop bit. This preview does not open D2XX-only devices.
3. With both amplifiers in standby and the transceiver in receive, run **Start-Dual-USB.cmd** or open **F10 → Dual USB**. Use **Scan ports**. The scan lists candidates without sending commands. An FTDI label alone cannot identify an amplifier.
4. Select the correct device for **Amp A** and **Amp B**. If necessary, identify them one at a time. Connect each separately or press **Connect both**. Only the selected amplifier ports receive status queries. A model appears after a recognised, checksum-valid SPE status reply.
5. Compare the displayed identities and readings against both physical panels. Start with **Display** on A, then B, to verify the assignment one at a time. Use **Swap A/B** while disconnected to reverse them.
6. After a verified response, AmpSuite remembers the USB vendor, product and serial number where Windows exposes one. It follows unique identities when COM numbers move. Missing or ambiguous identities need a fresh selection. No port opens automatically on startup. Use **Scan ports** and reconnect after a cable change or loss.

The first live connection checks are for receive only. Verify the complete station and the manufacturer’s requirements independently before any RF use. No physical equipment has been tested with this build.

## Control behaviour

| Selection | Behaviour |
| --- | --- |
| Independent | Each card addresses its own amplifier. The group buttons are disabled. Use this for separate amplifiers. |
| CO1-2 paired | Both cards remain visible. Standby, Operate, power level, antenna, input and display have group buttons. Individual setting corrections need both amplifiers in clear standby RX. Individual Operate and power off are disabled in this mode. |
| Standby | The command is a toggle at protocol level. AmpSuite checks the live mode first and leaves an amplifier that is already in standby alone. Standby on an available amplifier remains accessible in RX if its partner drops out. |
| Level | Advances the front-panel power selection once. Verify the reported setting on each amplifier. |
| ATU | Sends one manual L or C adjustment after confirmation in the appropriate manual ATU context. There is no automatic tune, remote power-on or transmit key in the dual panel. |
| Display and light | Send the documented display or backlight key. SPE status does not report those display changes. Check the physical panel. |

**CO1-2 paired** is a software control mode. It cannot set or verify the amplifier’s own Combiner menu. Check the same firmware release, compatible models, matching antenna menus, CAT protocol and speed, bank and other settings, plus the PORT cable and CAT/ALC arrangement in the SPE manual. Preserve all hardware interlocks. The software has no PTT control and cannot stop RF if communication fails.

Paired operation checks the reported model, mode, RX/TX, band ID, selected level, input, TX antenna, bank, ATU and warning/alarm codes. A match covers only those fields. Two USB writes can finish separately. There is no atomic hardware transaction. A missing acknowledgement means that a key may already have taken effect. **Stop and check both physical panels before continuing.** Keys are never replayed automatically.

The status reader uses the existing 13K, 15K and 20K family identifiers for Expert 1.3K-FA, 1.5K-FA and 2K-FA. It cannot determine the installed firmware, precise hardware version or Taurus compatibility. The older 1K-FA protocol is outside this preview. The displayed band is the two-digit live ID. Temperature readings use each amplifier’s configured unit. The 2K-FA shows upper and lower heatsink readings, internal combiner temperature and the RX-only antenna when assigned. The sum and difference appear only for two fresh TX samples close together in time. Neither measures the combined output or balancing resistor dissipation.

## Optional CO1-2 serial page

**Never connect a PC RS-232 cable directly to CO1-2 REMOTE, PORT IN or PORT OUT.** The CO1-2 Rev. 1.3 manual describes relay contacts and open-collector outputs on REMOTE. The RS-232 drawings in the CAT sections relate to amplifier and radio connections. The two-amplifier dashboard works without a third port.

Open **F10 → CO1-2**. If you have an electrically compatible, isolated external serial interface, choose its own COM port, baud rate, data bits, parity and stop bits. Use the interface manufacturer's settings. The initial 9600 8N1 choice is a configurable default. Clicking **Listen** opens a receive-only stream. The application requests inactive DTR/RTS and sends no serial data to this port. Serial drivers can momentarily change control lines at open. There are no ON, OFF or RESET commands.

- **Raw capture** is the default. It displays the last 512 lines as timestamped hexadecimal and printable ASCII. Choose **Save log** to export the current lines. Clearing or starting a new capture discards the previous in-memory lines. No alarm state is inferred from arbitrary bytes.
- **AmpSuite contacts v1** is a custom option for an external bridge programmed for this preview. No SPE serial protocol or compatible bridge product has been verified. The application expects an ASCII line such as `CO1,1,0,0,0,0` followed by LF or CRLF. The five flags, in order, are power on, general alarm, synchronisation alarm, imbalance alarm and temperature alarm. One means asserted. A bridge must interpret the physical contact polarities itself and report at least once per second.
- With this decoder selected, unknown status, power off, a reported alarm, an invalid record or a gap of over two seconds blocks paired setting changes and Operate. Standby and display actions remain subject to RX checks. The decoder is advisory. It never initiates hardware action. Stop listening and select **Raw capture** to use the dual dashboard without a bridge. Check the physical CO1-2 alarms throughout use.

## Sources and scope

- [SPE CO1-2 manual, revision 1.3](https://www.spetlc.com/images/download/CO1-2/Combiner_CO1-2-EN-rev.1.3.pdf), pages 8, 10–13, 30 and 33–35.
- [SPE Application Programmer’s Guide](https://www.spetlc.com/images/download/SPE_Application_Programmers_Guide.pdf), pages 3–10.
- Static inspection of the supplied Term and XTerm programs found the FTDI DLL in Term, the terminal filename in XTerm and shared key message names. No native third-device protocol was identified. Neither program was executed or bundled.

