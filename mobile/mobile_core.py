"""Touch-client telemetry and a single-owner LAN session.

Uses the desktop AmpSuite protocol without copying its framing or validation.
No serial probing, firmware editing, background reconnection or transmit keying.
"""
from dataclasses import dataclass
import math
import queue
import threading
import time

from amp_connection import (Endpoint, lan_address, open_endpoint, read_status,
                            perform_control, control_allowed, tune_context, read_lcd)

ALLOWED = frozenset(("standby", "operate", "input", "antenna", "power",
                     "light_on", "light_off", "tune", "lcd"))
DEMO = ("2K-FA", "Operate", "TX", "04", "845", "M", "1",
        "2", "A", "Enabled", "1.28", "1.55", "48.1", "27.6", "42", "N / N")


def num(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError, OverflowError):
        return None


def meters(status):
    tx = bool(status and status[2] == "TX")
    def get(i):
        return num(status[i]) if status else None
    power = get(4)
    swr = get(10) if tx else None
    if swr is not None and swr < 1:
        swr = None
    voltage, current = get(12), get(13)
    if not tx:
        voltage = voltage or None
        current = current or None
    model = status[0] if status else ""
    level = status[5] if status else ""
    maximum = {"L": 600, "M": 1200, "H": 2400}.get(level, 2400) if model == "2K-FA" else (
        1500 if model in ("1.3K-FA", "1.5K-FA") else 2000)
    return (
        ("RF OUTPUT", power, 0, maximum, "W", 0),
        ("ATU SWR", swr, 1, 5, "", 2),
        ("PA VOLTAGE", voltage, 0, 60, "V", 1),
        ("PA CURRENT", current, 0, 100, "A", 1),
        ("TEMPERATURE", get(14), 0, 200, " as reported", 0),
    )


@dataclass(frozen=True)
class Request:
    action: str
    status: tuple
    expires: float


class Session:
    def __init__(self, address, *, opener=open_endpoint, reader=read_status,
                 controller=perform_control, lcd_reader=read_lcd):
        self.endpoint = Endpoint("LAN", lan_address(address))
        self.opener, self.reader = opener, reader
        self.controller, self.lcd_reader = controller, lcd_reader
        self.stop = threading.Event()
        self.events = queue.Queue()
        self.commands = queue.Queue(maxsize=1)
        self.thread = None
        self.pending = False

    def start(self):
        if self.thread is not None:
            raise RuntimeError("Session already started")
        self.thread = threading.Thread(target=self._worker, daemon=True)
        self.thread.start()

    def close(self):
        self.stop.set()

    def send(self, action, status):
        if self.stop.is_set() or not status or self.pending or action not in ALLOWED:
            return False
        if action != "lcd" and not control_allowed(action, status):
            return False
        self.pending = True
        try:
            self.commands.put_nowait(Request(action, tuple(status), time.monotonic()+2.0))
        except queue.Full:
            self.pending = False
            return False
        return True

    def _emit(self, kind, payload):
        self.events.put((kind, payload))

    def _worker(self):
        port = None
        try:
            port = self.opener(self.endpoint)
            while not self.stop.is_set():
                status = self.reader(port)
                if self.stop.is_set():
                    break
                self._emit("status", status)
                try:
                    req = self.commands.get(timeout=.2)
                except queue.Empty:
                    continue
                try:
                    if self.stop.is_set() or time.monotonic() > req.expires:
                        self._emit("note", "Request expired; no key sent")
                    elif req.action == "lcd":
                        screen = self.lcd_reader(port)
                        self._emit("lcd", "\n".join(screen.lines))
                    else:
                        result, note = self.controller(
                            port, req.action, self.stop, req.expires, model=req.status[0],
                            expected_tune=tune_context(req.status) if req.action == "tune" else None,
                            check_home=req.action == "tune",
                        )
                        if result is not None:
                            self._emit("status", result)
                        self._emit("note", note)
                finally:
                    self._emit("done", None)
        except Exception as exc:
            if not self.stop.is_set():
                self._emit("error", str(exc) or type(exc).__name__)
        finally:
            self.stop.set()
            if port is not None:
                try:
                    port.close()
                except Exception:
                    pass
            self._emit("closed", None)
