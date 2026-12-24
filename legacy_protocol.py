"""Original 1K-FA RS-232 protocol, SPE rev 1.0 and 2.0.

Independent implementation. No proprietary executable code, firmware transfer,
CAT frequency writes, automatic DTR power control or automatic tuning.
"""
from collections import deque
from datetime import datetime, timezone
import platform
import threading
import time
from legacy_wire import Parser, family, cat_report, cat_menu

LEGACY_MODEL = "1K-FA"
LEGACY_STATUS_REQUEST = bytes.fromhex("55 55 55 01 81 81")
LEGACY_STREAM_REQUEST = bytes.fromhex("55 55 55 01 80 80")
HEADER = b"\xaa\xaa\xaa"
LEGACY_MODES = ("Auto (listen, then poll)", "Poll (RCU OFF)", "Stream (RCU ON)")
EMPTY = "—"
# Deliberately limited to ordinary home-page keys pending a hardware test.
KEYS = {"standby": 0x1c, "operate": 0x1c, "input": 0x28,
        "antenna": 0x2b, "band_down": 0x29, "band_up": 0x2a,
        "power": 0x1a, "display": 0x1b}
POLL_SPACING = .16
REPLY_TIMEOUT = 1.0
PASSIVE_TIMEOUT = .4
STARTUP_TIMEOUT = 6.0


class LegacyTrace:
    """Bounded, in-memory serial diagnostics; exported only on user request."""
    def __init__(self, address, requested_mode):
        self._lock = threading.Lock()
        self._initial = []
        self._lines = deque(maxlen=900)
        self._dropped = 0
        self._started = time.monotonic()
        self.streaming = False
        self.protocol_family = None
        self.address = address
        self.requested_mode = requested_mode
        self.record("SESSION", f"COM/port={address}; {requested_mode}; 9600 8N1; no flow control; DTR/RTS off requested")

    def record(self, kind, detail):
        now = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        line = f"{now} +{time.monotonic()-self._started:.3f}s {kind}: {detail}"
        with self._lock:
            if len(self._initial) < 40:
                self._initial.append(line)
                return
            if len(self._lines) == self._lines.maxlen:
                self._dropped += 1
            self._lines.append(line)

    def report(self):
        with self._lock:
            lines = self._initial + list(self._lines)
            dropped = self._dropped
        return "\n".join((
            "M9XDT AmpSuite v5.0 Alpha — Original 1K-FA serial diagnostics",
            f"Platform: {platform.system()} {platform.release()}; Python {platform.python_version()}",
            f"Port: {self.address}; mode: {self.requested_mode}",
            "Local capture only. TX/RX are hexadecimal bytes; times UTC.",
            f"Older records omitted: {dropped} (bounded rolling log)",
            *lines, ""
        ))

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
    out_of_band = rev != 0x80 and bool(inp & 2)
    if rev != 0x80:
        if inp & 0x0c:
            raise ValueError("Unknown original 1K-FA input flags")
        inp &= 1
        ant &= 7  # bit 3 is retained in the raw log, not the physical port
    if band > 9 or inp > 1 or ant > 4:
        raise ValueError("Invalid original 1K-FA band/input/antenna")
    def word(offset):
        return int.from_bytes(packet[offset:offset+2], "little")
    op, tx, tune = bool(flags & 2), bool(flags & 4), bool(flags & 1)
    temp = packet[25]
    if rev != 0x80 and not flags & 0x80:
        # Normalize Fahrenheit explicitly to Celsius for legacy telemetry.
        temp = round((temp-32)*5/9)
    warning = ("BAND" if out_of_band else
               "PROT" if rev == 0x80 and flags & 0x80 else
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
    def __init__(self, serial_port, mode=LEGACY_MODES[0], trace=None):
        if mode not in LEGACY_MODES:
            raise ValueError("Unknown original 1K-FA receive mode")
        self.serial = serial_port
        self.mode = mode
        self.trace = trace
        self.last_write = None
        self.streaming = False
        self.established = False
        self.owns_stream = False
        self.wire = Parser()
        self.protocol_family = None
        self.last_details = None
        self.stop = None

    def _log(self, kind, detail):
        if self.trace is not None:
            self.trace.record(kind, detail)

    def _cancelled(self):
        return self.stop is not None and self.stop.is_set()

    def close(self):
        try:
            if self.owns_stream:
                # RCU OFF stops telemetry only. No front-panel key or DTR change.
                try:
                    self._send(LEGACY_STATUS_REQUEST, closing=True)
                except (OSError, ValueError) as exc:
                    self._log("CLOSE", f"RCU OFF could not be sent: {exc}")
        finally:
            try:
                self.serial.close()
            finally:
                self._log("CLOSE", "Serial port closed")

    def _send(self, data, *, closing=False, expires=None, cancelled=None, reset=False):
        if self.last_write is not None:
            time.sleep(max(0, self.last_write + POLL_SPACING - time.monotonic()))
        if not closing and (self._cancelled() or (expires is not None and time.monotonic() > expires)
                            or (cancelled is not None and cancelled.is_set())):
            raise ValueError("Original 1K-FA request cancelled or expired")
        if reset:
            self.serial.reset_input_buffer()
            self.wire.expire_fragment()
            self._log("BUFFER", "Cleared pending input before request")
        self._log("TX", data.hex(" ").upper())
        if self.serial.write(data) != len(data):
            raise OSError("Incomplete original 1K-FA write")
        self.last_write = time.monotonic()

    def _receive(self, *, status_only=False, timeout=None):
        raw = bytearray()
        received = 0
        deadline = time.monotonic() + (REPLY_TIMEOUT if timeout is None else timeout)
        problem = "No complete original 1K-FA response"
        counts = (self.wire.bad_length, self.wire.bad_checksum, self.wire.noise)
        try:
            while time.monotonic() < deadline and not self._cancelled():
                # Read available bytes together; a live stream can run faster
                # than the UI refresh. Keep the latest complete valid status
                # from the chunk instead of tearing partial frames on each poll.
                available = getattr(self.serial, "in_waiting", 0)
                size = min(256, max(1, available)) if isinstance(available, int) else 1
                chunk = self.serial.read(size)
                if not chunk:
                    continue
                received += len(chunk)
                raw.extend(chunk[:max(0, 2048-len(raw))])
                valid = None
                for payload in self.wire.feed(chunk):
                    frame = HEADER + bytes([len(payload)]) + payload + bytes([sum(payload)&255])
                    if len(payload) == 1:
                        code = payload[0]
                        self._log("REPLY", f"Short response 0x{code:02X}")
                        if code != 6:
                            raise ValueError({0x15: "Original 1K-FA NAK", 0xff: "Original 1K-FA unknown command"}.get(
                                code, f"Original 1K-FA unexpected short response 0x{code:02X}"))
                        if status_only:
                            problem = "Original 1K-FA ACK received but no status"
                        elif valid is None:
                            valid = frame
                        continue
                    try:
                        parse_legacy_status(frame)
                    except ValueError as exc:
                        problem = str(exc)
                        self._log("REJECT", problem + ": " + frame.hex(" ").upper())
                        continue
                    variant = family(payload)
                    if self.protocol_family is None:
                        self.protocol_family = variant
                        if self.trace is not None:
                            self.trace.protocol_family = variant
                        self._log("FAMILY", f"Documented original 1K-FA protocol {variant}")
                    elif variant != self.protocol_family:
                        raise ValueError("Original 1K-FA protocol family changed; reconnect to identify device")
                    details = cat_report(payload) or cat_menu(payload)
                    if details is not None and details != self.last_details:
                        self._log("CAT", repr(details))
                        self.last_details = details
                    self._log("STATUS", f"Validated status 0x{payload[0]:02X}, {len(frame)} bytes")
                    valid = frame
                if valid is not None:
                    return valid
            if self._cancelled():
                raise ValueError("Original 1K-FA request cancelled")
            if not received:
                raise ValueError("No RX bytes — No complete original 1K-FA response")
            if problem == "No complete original 1K-FA response":
                if self.wire.bad_checksum > counts[1]:
                    problem = "Original 1K-FA reply checksum failed"
                elif self.wire.bad_length > counts[0]:
                    problem = "Unexpected original 1K-FA packet length"
                else:
                    problem = "RX bytes received, but no complete original 1K-FA response"
            self.wire.expire_fragment()
            raise ValueError(problem)
        finally:
            self._log("RX", raw.hex(" ").upper() if raw else "(no bytes)")
            after = (self.wire.bad_length, self.wire.bad_checksum, self.wire.noise)
            delta = tuple(x-y for x,y in zip(after, counts))
            if any(delta):
                self._log("RESYNC", f"Bad lengths={delta[0]}, bad checksums={delta[1]}, noise bytes={delta[2]}")

    def _exchange(self, data, *, status_only=False, expires=None, cancelled=None):
        # Only discard buffered bytes before a new request; keep all bytes from
        # the actual response, including ACKs and damaged frames preceding status.
        self._send(data, expires=expires, cancelled=cancelled, reset=True)
        return self._receive(status_only=status_only)

    def _start_stream(self):
        self._log("MODE", "Explicit RCU ON continuous monitoring (front-panel keys disabled)")
        if self._cancelled():
            raise ValueError("Original 1K-FA request cancelled")
        self._send(LEGACY_STREAM_REQUEST, reset=True)
        self.owns_stream = self.streaming = True
        if self.trace is not None:
            self.trace.streaming = True
        packet = self._receive(status_only=True)
        self.established = True
        return parse_legacy_status(packet)

    def status(self, *, expires=None, cancelled=None, control_check=False):
        if self.streaming:
            if self._cancelled():
                raise ValueError("Original 1K-FA request cancelled")
            # Persistent framing preserves partial stream packets.
            return parse_legacy_status(self._receive(status_only=True))
        if self.mode == LEGACY_MODES[2]:
            return self._start_stream()
        if not self.established and not control_check and self.mode == LEGACY_MODES[0]:
            self._log("MODE", "Passive listen before first probe")
            try:
                packet = self._receive(status_only=True, timeout=PASSIVE_TIMEOUT)
            except ValueError as exc:
                # If bytes are arriving, do not send traffic to an unidentified
                # or malformed device. Only silence permits the explicit probe.
                if not str(exc).startswith("No RX bytes") or self._cancelled():
                    raise
            else:
                self.established = self.streaming = True
                if self.trace is not None:
                    self.trace.streaming = True
                self._log("MODE", "Detected existing stream; monitor only; no RCU OFF on close")
                return parse_legacy_status(packet)
        # Connect already requires confirmation of manual power, data-only
        # cable and Standby RX. A single poll is enough to diagnose silence.
        packet = self._exchange(LEGACY_STATUS_REQUEST, status_only=True, expires=expires, cancelled=cancelled)
        self.established = True
        return parse_legacy_status(packet)

    def control(self, action, stop, expires, *, cancelled=None, model=None, expected_tune=None, **unused):
        status = self.status(control_check=True)
        def expired():
            return stop.is_set() or time.monotonic()>expires or (cancelled is not None and cancelled.is_set())
        if expired():
            return status, "Request expired"
        if self.streaming:
            return status, "RCU stream is monitoring only; use Poll mode for keys"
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
        packet = self._exchange(key_frame(action), expires=expires, cancelled=cancelled)
        if packet[3] == 1:
            if packet[4] != 6:
                raise ValueError("Original 1K-FA rejected key")
            result = self.status(control_check=True)
        else:
            result = parse_legacy_status(packet)
        if action in ("standby","operate") and result[1].lower()!=action:
            return result, "Key sent • requested mode not confirmed"
        return result, "Original 1K-FA key sent • status refreshed"
