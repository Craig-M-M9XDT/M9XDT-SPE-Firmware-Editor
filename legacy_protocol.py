"""Original 1K-FA RS-232 protocol, SPE rev 1.0 and 2.0.

Independent implementation. No proprietary executable code, firmware transfer,
CAT frequency writes, automatic DTR power control or automatic tuning.
"""
import time

LEGACY_MODEL = "1K-FA"
LEGACY_STATUS_REQUEST = bytes.fromhex("55 55 55 01 81 81")
HEADER = b"\xaa\xaa\xaa"
EMPTY = "—"
# Deliberately limited to ordinary home-page keys pending a hardware test.
KEYS = {"standby": 0x1c, "operate": 0x1c, "input": 0x28,
        "antenna": 0x2b, "band_down": 0x29, "band_up": 0x2a,
        "power": 0x1a, "display": 0x1b}
POLL_SPACING = .16

def parse_legacy_status(packet):
    """Map both published legacy status formats to the dashboard schema.

    Field 10 is standby-only SWR, not a separate ATU sensor. Field 11 is
    unused by the dashboard. The original amplifier does not report an ATU
    bypass flag or a modern memory-bank identifier. Neither is inferred.
    """
    if (len(packet) != 35 or packet[:4] != HEADER+b"\x1e"
            or packet[4] not in (0x80, 0xa0, 0xa1)
            or (sum(packet[4:34]) & 255) != packet[34]):
        raise ValueError("Invalid original 1K-FA status frame")
    rev, flags, screen = packet[4:7]
    band, inp = packet[18] >> 4, packet[18] & 15
    ant = packet[22] & 15
    if band > 9 or inp > 1 or ant > 4:
        raise ValueError("Invalid original 1K-FA band/input/antenna")
    def word(offset):
        return int.from_bytes(packet[offset:offset+2], "little")
    op, tx, tune = bool(flags & 2), bool(flags & 4), bool(flags & 1)
    temp = packet[25]
    if rev != 0x80 and not flags & 0x80:
        # Normalize Fahrenheit explicitly to Celsius for legacy telemetry.
        temp = round((temp-32)*5/9)
    warning = ("PROT" if rev == 0x80 and flags & 0x80 else
               "BUSY" if tune or screen not in (0, 1, 2) else "N")
    alarm = "ALARM" if flags & 8 else "N"
    swr = word(23)
    # The documented 9999 sentinel represents infinity, not a finite SWR.
    swr = f"{swr/100:.2f}" if not op and tx and 100 <= swr < 9999 else EMPTY
    gain = f"{word(23)/10:.1f}" if op and tx and 100 <= word(23) <= 200 else EMPTY
    return (LEGACY_MODEL, "Operate" if op else "Standby", "TX" if tx else "RX",
            f"{band:02}", f"{word(26)/10:.1f}", "H" if flags&0x10 else "L",
            str(inp+1), str(ant+1) if ant < 4 else "0", EMPTY, EMPTY, swr, gain,
            f"{word(30)/10:.1f}" if op else EMPTY,
            f"{word(32)/10:.1f}" if op else EMPTY, str(temp), f"{warning} / {alarm}")

def allowed(action, status):
    if (action not in KEYS or not status or status[0] != LEGACY_MODEL
            or status[2] != "RX" or status[-1] != "N / N"):
        return False
    if action == "standby":
        return status[1] == "Operate"
    if action == "operate":
        return status[1] == "Standby" and status[7] in ("1","2","3","4")
    if action == "display":
        return True
    return status[1] == "Standby"

def key_frame(action):
    code = KEYS[action]
    return b"\x55\x55\x55\x02\x10"+bytes((code,(0x10+code)&255))

class LegacyPort:
    """Explicitly selected, manually powered, 9600-baud serial session."""
    def __init__(self, serial_port):
        self.serial = serial_port
        self.last_write = None

    def close(self):
        self.serial.close()

    def _exchange(self, data):
        if self.last_write is not None:
            time.sleep(max(0, self.last_write+POLL_SPACING-time.monotonic()))
        self.serial.reset_input_buffer()
        if self.serial.write(data) != len(data):
            raise OSError("Incomplete original 1K-FA write")
        self.last_write = time.monotonic()
        buf = bytearray()
        deadline = self.last_write+.75
        while time.monotonic() < deadline:
            buf.extend(self.serial.read(1))
            start = buf.find(HEADER)
            if start < 0:
                buf = buf[-2:]
                continue
            if start:
                del buf[:start]
            if len(buf) < 4:
                continue
            if buf[3] not in (1,30):
                del buf[0]
                continue
            length = buf[3]+5
            if len(buf) < length:
                continue
            packet = bytes(buf[:length])
            if sum(packet[4:-1])&255 != packet[-1]:
                raise ValueError("Original 1K-FA reply checksum failed")
            return packet
        raise ValueError("No complete original 1K-FA response")

    def status(self):
        return parse_legacy_status(self._exchange(LEGACY_STATUS_REQUEST))

    def control(self, action, stop, expires, *, cancelled=None, model=None, expected_tune=None, **unused):
        status = self.status()
        def expired():
            return stop.is_set() or time.monotonic()>expires or (cancelled is not None and cancelled.is_set())
        if expired():
            return status, "Request expired"
        if model not in (None, LEGACY_MODEL) or not allowed(action, status):
            return status, "Original 1K-FA control unavailable"
        context = (status[0],status[3],*status[6:10])
        if expected_tune is not None and context != expected_tune:
            return status, "Amplifier state changed • no key sent"
        # Recheck deadline after rate limiting, before any state-changing key.
        if self.last_write is not None:
            time.sleep(max(0,self.last_write+POLL_SPACING-time.monotonic()))
        if expired():
            return status, "Request expired"
        packet = self._exchange(key_frame(action))
        if packet[3] == 1:
            if packet[4] != 6:
                raise ValueError("Original 1K-FA rejected key")
            result = self.status()
        else:
            result = parse_legacy_status(packet)
        if action in ("standby","operate") and result[1].lower()!=action:
            return result, "Key sent • requested mode not confirmed"
        return result, "Original 1K-FA key sent • status refreshed"
