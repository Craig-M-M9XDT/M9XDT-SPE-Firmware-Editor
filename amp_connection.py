"""Documented SPE status and ordinary front-panel controls.

The connection is explicitly selected by the operator. No device discovery,
automatic reconnection, transmit keying or firmware upload is implemented here.
"""
from dataclasses import dataclass, field
import ipaddress
import select
import socket
import time
from legacy_protocol import LegacyPort, LegacyTrace, LEGACY_MODES, LEGACY_MODEL, allowed as legacy_allowed

REQUEST = bytes.fromhex("55 55 55 01 90 90")
HEADER = bytes.fromhex("AA AA AA 43")
LCD_REQUEST = bytes.fromhex("55 55 55 01 80 80")
LCD_HEADER = bytes.fromhex("AA AA AA 6A 01 95 FE")
BACKLIGHT_KEYS = {"light_on": 0x82, "light_off": 0x83}
MENU_KEYS = {"cat": 0x0E, "left": 0x0F, "right": 0x10, "set": 0x11}
MODELS = {"13K": "1.3K-FA", "15K": "1.5K-FA", "20K": "2K-FA",
          "15T": "1.5K-Taurus", "10T": "1.0K-Taurus", "10K": "1.0K-Taurus"}
ATU = {"a": "Enabled", "b": "Bypass", "t": "Tunable"}
EMPTY = "—"
LAN_PORT = 7388
LOCAL_NETWORKS = tuple(ipaddress.ip_network(value) for value in
                       ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
                        "100.64.0.0/10", "127.0.0.0/8"))

# Individual documented front-panel actions. No arbitrary key entry.
COMMANDS = {"standby": 0x0D, "operate": 0x0D, "input": 0x01,
            "antenna": 0x04, "power": 0x0B, "display": 0x0C,
            **BACKLIGHT_KEYS,
            "band_down": 0x02, "band_up": 0x03,
            "inductance_down": 0x05, "inductance_up": 0x06,
            "capacitance_down": 0x07, "capacitance_up": 0x08,
            "tune": 0x09, "atu_bypass": 0x09, "power_off": 0x0A, **MENU_KEYS}


@dataclass(frozen=True)
class Endpoint:
    transport: str
    address: str
    legacy_mode: str = LEGACY_MODES[0]
    trace: LegacyTrace | None = field(default=None, compare=False, repr=False)

    @property
    def label(self):
        return (f"LAN {self.address}:{LAN_PORT}" if self.transport == "LAN"
                else f"Original 1K-FA RS-232 {self.address}" if self.transport == "LEGACY"
                else f"USB / serial {self.address}")


def lan_address(value):
    try:
        address = ipaddress.IPv4Address(value.strip())
    except ValueError as exc:
        raise ValueError("Enter the LAN-UNIT's IPv4 address") from exc
    if not any(address in network for network in LOCAL_NETWORKS):
        raise ValueError("Use a trusted local network or VPN address")
    return str(address)


class LanPort:
    def __init__(self, address):
        self.socket = socket.create_connection((lan_address(address), LAN_PORT), timeout=1.2)
        self.socket.settimeout(.08)

    def write(self, data):
        self.socket.sendall(data)
        return len(data)

    def read(self, count):
        try:
            data = self.socket.recv(count)
        except socket.timeout:
            return b""
        if not data:
            raise ConnectionError("LAN-UNIT disconnected")
        return data

    def reset_input_buffer(self):
        # Clear only already-buffered bytes, with a finite limit.
        for _ in range(32):
            if not select.select([self.socket], [], [], 0)[0]:
                return
            if not self.socket.recv(4096):
                raise ConnectionError("LAN-UNIT disconnected")
        raise OSError("Unexpected continuous LAN data")

    def close(self):
        self.socket.close()


def open_endpoint(endpoint):
    if endpoint.transport == "LAN":
        return LanPort(endpoint.address)
    if endpoint.transport not in ("USB", "LEGACY"):
        raise ValueError("Unknown connection type")
    import serial
    if endpoint.transport == "LEGACY":
        trace = endpoint.trace
        if trace is not None:
            trace.record("OPEN", "Opening serial port with DTR/RTS disabled; manual amplifier power required")
        port = serial.Serial(baudrate=9600, bytesize=8, parity="N", stopbits=1,
                             xonxoff=False, rtscts=False, dsrdtr=False, timeout=.08, write_timeout=.3)
        port.dtr = port.rts = False
        port.port = endpoint.address
        port.open()
        if trace is not None:
            trace.record("OPEN", "Port opened successfully")
        return LegacyPort(port, mode=endpoint.legacy_mode, trace=trace)
    port = serial.Serial(baudrate=115200, timeout=.08, write_timeout=.3)
    port.dtr = port.rts = False
    port.port = endpoint.address
    port.open()
    return port


def parse_status(packet):
    # SPE Application Programmer's Guide, pp. 8-9.
    if len(packet) not in (75, 76) or not packet.startswith(HEADER) or packet[-2:] != b"\r\n":
        raise ValueError("Invalid status frame")
    if len(packet) == 76:
        # 1.3K-FA and 2K-FA can append a comma after the two checksum bytes.
        if packet[73:74] != b"," or packet[5:8] not in (b"13K", b"20K"):
            raise ValueError("Invalid legacy status frame")
        packet = packet[:73] + packet[74:]
    payload = packet[4:71]
    if sum(payload) != int.from_bytes(packet[71:73], "little"):
        raise ValueError("Status checksum failed")
    parts = payload.decode("ascii").split(",")
    if len(parts) != 21 or parts[0] or parts[-1]:
        raise ValueError("Invalid status fields")
    f = [v.strip() for v in parts[1:-1]]
    if (f[0] not in MODELS or f[1] not in ("S", "O") or f[2] not in ("R", "T")
            or len(f[6]) != 2 or not f[5].isdigit() or not f[6][0].isdigit()
            or f[4] not in ("1", "2") or f[8] not in ("L", "M", "H")
            or len(f[17]) != 1 or len(f[18]) != 1):
        raise ValueError("Unrecognised amplifier status")
    return (MODELS[f[0]], "Operate" if f[1] == "O" else "Standby",
            f[2]+"X", f[5], f[9].lstrip("0") or "0", f[8], f[4],
            f[6][0], f[3] if f[3] != "x" else EMPTY, ATU.get(f[6][1], EMPTY),
            f[10], f[11], f[12], f[13], f[14], f[17]+" / "+f[18])


def read_frame(port, header, length, timeout=.75):
    data = bytearray()
    deadline = time.monotonic() + timeout
    need = length
    while time.monotonic() < deadline:
        data.extend(port.read(need))
        start = data.find(header)
        if start >= 0 and len(data) >= start+length:
            return bytes(data[start:start+length])
        need = length if start < 0 else start+length-len(data)
        if len(data) > length*4:
            data = data[-length:]
    raise ValueError("No complete reply")


def write_frame(port, frame):
    if port.write(frame) != len(frame):
        raise OSError("Incomplete write")


@dataclass(frozen=True)
class LCD:
    """Validated screen text, cursor and front-panel indicators."""
    lines: tuple[str, ...]
    highlights: tuple[tuple[int, int, int], ...]
    tune_lit: bool = False
    set_lit: bool = False


def _cell(byte):
    if 1 <= byte <= 0x5f:
        return chr(byte + 32)
    if 0x61 <= byte <= 0x7e:
        return chr(byte)
    # SPE uses custom cells, including parts of an image on the home screen.
    # Leave decorative artwork blank rather than guessing text or settings.
    return {0x8d: "─", 0x99: "◀", 0x9a: "▲", 0x9b: "▼", 0x9c: "▶",
            0xaa: "°", 0xae: "●"}.get(byte, " ")


def parse_lcd(packet):
    """Validate the observed 8 x 40 GetLCD format, including the cursor plane."""
    if (len(packet) != 371 or not packet.startswith(LCD_HEADER)
            or (sum(packet[7:369]) & 0xffff) != int.from_bytes(packet[369:], "little")):
        raise ValueError("Incomplete or invalid LCD frame")
    cells = "".join(map(_cell, packet[9:329]))
    lines = tuple(cells[i:i+40] for i in range(0, 320, 40))
    spans = []
    for row in range(8):
        start = None
        for column, bits in enumerate(packet[329:369] + b"\0"):
            if bits & (1 << row):
                if start is None:
                    start = column
            elif start is not None:
                spans.append((row, start, column))
                start = None
    # SPE Term 2K reads the active-low indicators in the high flag byte.
    # These bits are covered by the same checksum as the display.
    lamps = packet[8] ^ 0xff
    return LCD(lines, tuple(spans), bool(lamps & 0x40), bool(lamps & 0x20))


def read_lcd(port):
    if isinstance(port, LegacyPort):
        raise ValueError("Original 1K-FA uses a different display protocol")
    port.reset_input_buffer()
    write_frame(port, LCD_REQUEST)
    return parse_lcd(read_frame(port, LCD_HEADER, 371, timeout=.35))


def read_status(port):
    if isinstance(port, LegacyPort):
        return port.status()
    port.reset_input_buffer()
    write_frame(port, REQUEST)
    data = bytearray()
    deadline = time.monotonic() + .75
    # pySerial waits for the entire requested byte count. Read the optional
    # final LF separately to avoid an 80 ms timeout on every standard reply.
    need = 75
    while time.monotonic() < deadline:
        data.extend(port.read(need))
        start = data.find(HEADER)
        if start >= 0:
            candidate = data[start:]
            length = 76 if candidate[73:74] == b"," else 75
            need = length - len(candidate)
            if need <= 0:
                return parse_status(bytes(candidate[:length]))
        if len(data) > 304:
            data = data[-76:]
    raise ValueError("No valid complete status reply")


def tune_context(status):
    """Bind confirmation to the same model, band, input, antenna, bank and ATU."""
    return (status[0], status[3], *status[6:10])


def panel_tune_case(status):
    """Some 2K-FA owners report a working front key despite the 't' flag."""
    return bool(status and status[0] == "2K-FA" and status[9] == "Tunable")


def tune_block_reason(status, *, offer_standby=False, panel_key=False):
    if not status:
        return "Connect to the amp"
    if status[0] in (LEGACY_MODEL, "1.0K-Taurus"):
        return "TUNE requires model-specific hardware verification"
    if status[2] != "RX":
        return "Return to RX"
    if status[-1] != "N / N":
        return f"Check warning / alarm {status[-1]} on the amp"
    if status[1] != "Standby" and not (offer_standby and status[1] == "Operate"):
        return "Select Standby"
    if len(status[7]) != 1 or status[7] not in ("123456" if status[0] == "2K-FA" else "1234"):
        return "Select a TX antenna"
    if status[9] == "Bypass":
        return "ATU bypassed • use SET → ANTENNA"
    if status[9] == "Tunable":
        if panel_key and panel_tune_case(status):
            return ""
        return "Tunable antenna selected"
    if status[9] != "Enabled":
        return "ATU state unknown"
    return ""


def normal_display(screen):
    """Recognise the amp's main display without treating SET pages as home."""
    if screen is None or screen.set_lit:
        return False
    lines = [line.strip(" ─").upper() for line in screen.lines]
    if lines[0].startswith(("SET", "ANTENNA", "SELECT", "MANUAL", "CAT ", "ALARMS")):
        return False
    return (any(line in ("STANDBY", "OPERATE") for line in lines[:5])
            or all(word in lines[6].split() for word in ("BAND", "ANT", "OUT", "TEMP")))


def control_allowed(action, status, *, panel_key=False):
    if status and status[0] == LEGACY_MODEL:
        return legacy_allowed(action, status)
    if status and status[0] == "1.0K-Taurus":
        return False  # Candidate model identifiers require a real capture first.
    if action not in COMMANDS or not status or status[2] != "RX":
        return False
    if action == "standby":
        return status[1] == "Operate"
    if action == "tune":
        return not tune_block_reason(status, panel_key=panel_key)
    if action == "atu_bypass":
        # Inside SET / ANTENNA the very same key edits the highlighted slot.
        return status[1] == "Standby" and status[-1] == "N / N"
    if action == "operate":
        return status[1] == "Standby" and status[-1] == "N / N"
    if action in ("inductance_down", "inductance_up", "capacitance_down", "capacitance_up"):
        return status[1] == "Standby" and status[-1] == "N / N" and status[9] == "Enabled"
    if action in MENU_KEYS or action in ("input", "antenna", "power", "band_down", "band_up", "power_off"):
        return status[1] == "Standby" and status[-1] == "N / N"
    return True


class _AckError(ValueError):
    """Missing or invalid reply after a complete key write."""


def _press_once(port, action):
    """Acknowledge one key. Retrying could undo the action."""
    code = COMMANDS[action]
    body = bytes((code, code))
    write_frame(port, b"\x55\x55\x55\x01" + body)
    # Check the ACK before claiming the command was received.
    ack = b"\xAA\xAA\xAA\x01" + body
    try:
        reply = read_frame(port, b"\xAA\xAA\xAA\x01", 6, timeout=.75)
    except ValueError as exc:
        raise _AckError(str(exc)) from exc
    if reply != ack:
        raise _AckError("Unexpected acknowledgment")


def perform_control(port, action, stop, expires, *, cancelled=None, model=None, expected_tune=None,
                    standby_first=False, check_home=False, panel_key=False, on_tune_ack=None):
    """Read fresh status before each authorised front-panel key."""
    if isinstance(port, LegacyPort):
        return port.control(action, stop, expires, cancelled=cancelled, model=model,
                            expected_tune=expected_tune)
    def expired():
        return stop.is_set() or time.monotonic() > expires or (cancelled and cancelled.is_set())

    def page_problem():
        if not check_home:
            return ""
        try:
            screen = read_lcd(port)
        except ValueError:
            return "LCD unavailable • verify the physical LCD in Amp menu"
        if screen.tune_lit:
            return "TUNE light already on"
        return "" if normal_display(screen) else "Check the amp display and exit SET"

    auto = action == "tune"
    # The exceptional 't' path requires an explicit front-key confirmation
    # tied to the actual 2K-FA, including the reported antenna and input.
    panel_key = bool(auto and panel_key and expected_tune and expected_tune[0] == "2K-FA"
                     and expected_tune[-1] == "Tunable")
    problem = page_problem() if auto and not expired() else ""
    status = read_status(port)
    if expired():
        return status, "Request expired"
    if model and model != status[0]:
        return status, "Amplifier changed • no key sent"
    if auto or action == "atu_bypass":
        if action == "atu_bypass" and cancelled is None:
            return status, "Wrong TUNE context • no key sent"
        if expected_tune is not None and tune_context(status) != expected_tune:
            return status, "Tuning selection changed • no key sent"
    if problem:
        return status, problem + " • no key sent"
    if auto and standby_first:
        if (expected_tune is None or status[1] != "Operate"
                or tune_block_reason(status, offer_standby=True, panel_key=panel_key)):
            return status, "Amplifier state changed • no key sent"
        _press_once(port, "standby")
        status = read_status(port)
        # Some units acknowledge the mode key before publishing the new mode.
        # Poll status only. Another mode key could put the amp back in Operate.
        for _ in range(3):
            if (status[1] != "Operate" or expired() or tune_context(status) != expected_tune
                    or tune_block_reason(status, offer_standby=True, panel_key=panel_key)):
                break
            if stop.wait(.08) or expired():
                break
            status = read_status(port)
        if status[1] != "Standby":
            return status, "Standby not confirmed • TUNE not sent"
        # Standby may restore the documented 'a' on the same antenna. Never
        # accept a different antenna, band, input, bank or a transition to 'b'.
        if panel_key and tune_context(status) == (*expected_tune[:-1], "Enabled"):
            expected_tune = tune_context(status)
            panel_key = False
        if expired() or tune_context(status) != expected_tune or tune_block_reason(status, panel_key=panel_key):
            return status, "Amplifier state changed or request expired • TUNE not sent"
        if check_home:
            problem = page_problem()
            if problem:
                return status, problem + " • TUNE not sent"
            status = read_status(port)
            if tune_context(status) != expected_tune:
                return status, "Tuning selection changed • TUNE not sent"
    if auto and (reason := tune_block_reason(status, panel_key=panel_key)):
        return status, reason + " • TUNE not sent"
    if not control_allowed(action, status, panel_key=panel_key) or (cancelled is not None and not control_allowed("set", status)):
        return status, "Control unavailable in current amplifier state"
    if expired():
        return status, "Request expired"
    if action in BACKLIGHT_KEYS:
        # Backlight commands are independent of SET. Status has no backlight
        # field. Only an exact ACK proves receipt, never the LCD brightness.
        label = "ON" if action == "light_on" else "OFF"
        try:
            _press_once(port, action)
        except _AckError:
            # A missing or mismatched echo is inconclusive. Ask for status
            # once, never repeat the light command or relax other key checks.
            if stop.is_set():
                raise
            note = f"LCD {label} unconfirmed • no matching reply"
        else:
            note = f"LCD {label} acknowledged • check the amplifier display"
        result = read_status(port)
        if result[0] != status[0]:
            raise ValueError("Amplifier changed during backlight request")
        return result, note
    _press_once(port, action)
    if auto and on_tune_ack is not None and status[0] == "2K-FA":
        on_tune_ack()
    if action == "power_off":
        return None, "Power-off acknowledged • reconnect manually when powered on"
    result = read_status(port)
    if action == "tune":
        if result[-1] != "N / N":
            return result, f"TUNE acknowledged • check warning / alarm {result[-1]} before proceeding"
        return result, "TUNE acknowledged • check the amp’s TUNE indicator • you control PTT"
    if action == "atu_bypass":
        return result, "TUNE acknowledged • check the highlighted antenna’s b marker"
    if action in MENU_KEYS:
        return result, f"Acknowledged {action.upper()} • check the amplifier display"
    if action in ("standby", "operate") and result[1].lower() != action:
        return result, "Acknowledged; requested mode not confirmed"
    return result, "Acknowledged • status refreshed"

