"""AmpSuite dual station. The UI owns the Station and its Links.

Each port belongs to one worker. Workers never call Tk. Operations cannot
follow a disconnect. No control keys are retried, including on lost replies.
"""
from dataclasses import dataclass
import json
from pathlib import Path
import queue
import threading
import time

from amp_connection import (COMMANDS, EMPTY, Endpoint, control_allowed, open_endpoint,
                            read_status, send_checked_key)
from platform_ui import appearance_path

AMPS = ("A", "B")
ROLES = (*AMPS, "CO1")
BAUDS = ("1200", "2400", "4800", "9600", "19200", "38400", "57600", "115200")
FORMATS = (BAUDS, ("8", "7"), ("N", "E", "O"), ("1", "2"))
DEFAULTS = ("9600", "8", "N", "1")
MAX_AGE = 1.5
MATCH = {0:"model", 1:"mode", 2:"RX/TX", 3:"band", 5:"level", 6:"input",
         7:"TX antenna", 8:"bank", 9:"ATU"}
GROUP_KEYS = ("standby", "operate", "power", "input", "antenna", "display",
              "band_down", "band_up")
PASSIVE = ("display", "light_on", "light_off")


@dataclass(frozen=True)
class Device:
    port: str
    serial: str = ""
    description: str = ""
    vid: int | None = None
    pid: int | None = None

    @property
    def usb_id(self):
        return f"{self.vid}:{self.pid}:{self.serial}".casefold() if self.serial else ""

    @property
    def label(self):
        info = "FTDI" if self.vid == 0x0403 else self.description
        return "  ·  ".join(x for x in (self.port, self.serial, info) if x)


def devices(ports=None):
    """List candidates. No SPE probes on unknown serial equipment."""
    if ports is None:
        from serial.tools.list_ports import comports
        ports = comports()
    results = []
    for port in ports:
        serial = (port.serial_number or "").strip()
        if serial.lower() in ("n/a", "none", "unknown"):
            serial = ""
        results.append(Device(port.device, serial, port.description or "", port.vid, port.pid))
    return sorted(results, key=lambda d: (d.vid != 0x0403, not d.serial, len(d.port), d.port))


def match_usb(identity, inventory):
    if identity:
        found = [d for d in inventory if d.usb_id == identity]
        if len(found)==1:
            return found[0]
    return None


def validate_choices(slots):
    owners = {}
    for role, device in slots.items():
        if device is None:
            continue
        if not device.port:
            raise ValueError(f"Select a port for {role}.")
        for key in (device.port.casefold(), device.usb_id):
            if not key:
                continue
            if key in owners:
                raise ValueError(f"{role} and {owners[key]} share a device. Choose distinct ports and USB IDs.")
            owners[key] = role


def serial_settings(values):
    if (not isinstance(values, (list,tuple)) or len(values)!=len(FORMATS)
            or any(v not in options for v, options in zip(values, FORMATS))):
        raise ValueError("Invalid baud rate, data bits, parity or stop bits.")
    return tuple(values)


class Preferences:
    """Never persist commands, open connections or a bare COM number."""
    def __init__(self, path=None):
        self.path = Path(path) if path else appearance_path().with_name("dual-usb.json")
        self.ids, self.settings = {}, DEFAULTS
        try:
            obj = json.loads(self.path.read_text(encoding="utf-8"))
            settings = serial_settings(obj["settings"])
            ids = obj["ids"]
            if isinstance(ids, dict):
                self.ids = {k:v for k,v in ids.items() if k in ROLES and isinstance(v,str) and v}
                self.settings = settings
        except (ValueError, TypeError, KeyError, OSError):
            pass

    def save(self, selections, settings):
        validate_choices(selections)
        chosen = dict(self.ids)
        for role,device in selections.items():
            chosen.pop(role, None)
            if device and device.usb_id:
                chosen = {k:v for k,v in chosen.items() if v!=device.usb_id}
                chosen[role] = device.usb_id
        data = {"ids":chosen, "settings":serial_settings(settings)}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        temp.replace(self.path)
        self.ids, self.settings = chosen, tuple(settings)


@dataclass(frozen=True)
class Snapshot:
    stamp: float
    status: tuple


def stale(snapshot, now):
    return snapshot is None or now - snapshot.stamp > MAX_AGE


def pair_summary(a, b):
    """Compare reported fields only. Never infer CO1-2 RF, alarms or protection."""
    if not a or not b:
        return "Waiting for both amplifiers", None, None
    problems = [f"{r} warning/alarm {s[15]}" for r,s in zip(AMPS,(a,b)) if s[15]!="N / N"]
    different = [name for i,name in MATCH.items() if a[i]!=b[i]]
    if different:
        problems.append("Mismatch in " + ", ".join(different))
    if any(s[7]=="0" or s[9]==EMPTY for s in (a,b)):
        problems.append("Check antenna and ATU")
    if not problems and not all(valid_config(s) for s in (a,b)):
        problems.append("Check the reported band, antenna and bank")
    message = "  ·  ".join(problems) or "Reported settings match"
    if not (a[2]==b[2]=="TX" and all(1<=len(s[4])<=4 and s[4].isdigit() for s in (a,b))):
        return message, None, None
    wa,wb = int(a[4]),int(b[4])
    return message,wa+wb,abs(wa-wb)


def paired_fields(status):
    return tuple(status[i] for i in MATCH) + (status[15],)


def valid_config(s):
    is_2k = s[0]=="2K-FA"
    antennas = "1234" if s[0]=="1.3K-FA" else "123456"
    return (s[7] in tuple(antennas) and s[9]!=EMPTY and len(s[3])==2 and s[3].isdigit()
            and 0<=int(s[3])<=(10 if is_2k else 11)
            and (s[8]==EMPTY if is_2k else s[8] in ("A","B")))


def allowed(target, action, current, paired):
    if action not in COMMANDS or target not in ("A","B","AB"):
        return False
    if target!="AB":
        if not control_allowed(action,current.get(target)):
            return False
        if not paired or action in PASSIVE or action=="standby":
            return True
        if action in ("operate","power_off"):
            return False
        # Individual corrections need both amplifiers in clear standby RX.
        return all(control_allowed("power",current.get(r)) for r in AMPS)
    a,b = (current.get(k) for k in AMPS)
    if not paired or action not in GROUP_KEYS or not a or not b or a[2]!="RX" or b[2]!="RX":
        return False
    if action=="standby":
        return any(s[1]=="Operate" for s in (a,b))
    if action=="display":
        return True
    return (all(control_allowed(action,s) for s in (a,b))
            and paired_fields(a)==paired_fields(b) and all(valid_config(s) for s in (a,b)))


def open_listener(device, settings):
    """Receive-only data path for a separately verified serial interface."""
    import serial
    baud,bits,parity,stop = serial_settings(settings)
    port = serial.Serial(baudrate=int(baud), bytesize=int(bits), parity=parity, stopbits=int(stop),
                         timeout=.1, xonxoff=False, rtscts=False, dsrdtr=False)
    port.dtr = port.rts = False
    port.port = device.port
    port.open()
    return port


class Contacts:
    """Optional AmpSuite bridge format, independent of SPE.

    ASCII CO1,1,0,0,0,0 CR LF means ON, generic, sync, imbalance, temp.
    Invalid lines and missing heartbeats invalidate all contact indications.
    """
    def __init__(self):
        self.line = bytearray()
        self.value = self.last = None

    def feed(self, data, stamp):
        for byte in data:
            if byte==10:
                line = bytes(self.line).removesuffix(b"\r").split(b",")
                self.line.clear()
                if len(line)==6 and line[0]==b"CO1" and all(v in (b"0",b"1") for v in line[1:]):
                    self.value = tuple(int(v) for v in line[1:])
                    self.last = stamp
                else:
                    self.value = None
            elif len(self.line)<48:
                self.line.append(byte)

    def state(self, now):
        return self.value if self.last is not None and now-self.last<=2 else None



class Operation:
    """Check all participants again before releasing either key.

    This gate cannot make two USB writes atomic. Each link reports its own result.
    """
    def __init__(self, target, action, paired, links, expected, bridge_hold):
        self.bridge_hold = bridge_hold
        self.target, self.action, self.paired = target, action, paired
        self.links = links
        self.expected = {r: paired_fields(expected[r]) for r in links}
        self.samples = {}
        self.expires = time.monotonic() + 2
        self.gate = threading.Barrier(len(links), action=self._preflight)
        self.approved = False
        self.cancelled = threading.Event()
        self.outcomes = {}

    def abort(self):
        self.cancelled.set()
        self.gate.abort()

    def _preflight(self):
        now = time.monotonic()
        actual = {r:s.status for r,s in self.samples.items()}
        self.approved = (not self.cancelled.is_set() and now < self.expires
                         and not self.bridge_hold(self.action)
                         and not any(link.stop.is_set() for link in self.links.values())
                         and all(now - s.stamp < .6 and paired_fields(s.status)==self.expected[r]
                                 for r,s in self.samples.items())
                         and allowed(self.target, self.action, actual, self.paired))

    def perform(self, role, port):
        before = read_status(port,extended=True)
        self.samples[role] = Snapshot(time.monotonic(), before)
        try:
            self.gate.wait(timeout=max(0, self.expires-time.monotonic()))
        except threading.BrokenBarrierError:
            return before, "Cancelled before sending", False
        if (not self.approved or self.cancelled.is_set() or time.monotonic() >= self.expires
                or any(link.stop.is_set() for link in self.links.values())):
            return before, "State changed or timed out. No key sent.", False
        if role not in self.target:
            return before, "Standby checked", True
        if self.action=="standby" and before[1]=="Standby":
            return before, "Already in standby", True
        after, note = send_checked_key(port, self.action,extended=True)
        if self.action=="power_off":
            return None, "Power off acknowledged", True
        if self.action in ("operate","standby"):
            ok = after[1].lower() == self.action
            return after, (after[1]+" confirmed" if ok else "Mode unconfirmed. Check amplifier."), ok
        index = {"antenna":7, "power":5, "input":6, "band_up":3, "band_down":3}.get(self.action)
        if index is not None and before[index] == after[index]:
            return after, "Key acknowledged. Setting unchanged.", False
        return after, "Key acknowledged", True


class Link:
    def __init__(self, role, device, opener, settings):
        self.role, self.device = role, device
        self.stop = threading.Event()
        self.events = queue.Queue(64)
        self.commands = queue.Queue(1)
        self.pending = self.sample = None
        self.opened = False
        self.started = time.monotonic()
        self.worker = threading.Thread(name=f"station-{role}", target=self._run,
                                       args=(opener, settings), daemon=True)
        self.worker.start()

    def _post(self, kind, data):
        # Limit memory even if a modal dialog or a slow desktop stalls Tk.
        while not self.stop.is_set():
            try:
                self.events.put((kind, time.monotonic(), data), timeout=.1)
                return
            except queue.Full:
                continue

    def _run(self, opener, settings):
        port = op = None
        try:
            port = opener(self.device, settings)
            if self.stop.is_set():
                return
            self._post("open", None)
            if self.role=="CO1":
                while not self.stop.is_set():
                    data = port.read(512)
                    if data:
                        self._post("bytes", bytes(data))
                return
            while not self.stop.is_set():
                self._post("status", read_status(port,extended=True))
                try:
                    op = self.commands.get(timeout=.35)
                except queue.Empty:
                    continue
                if self.stop.is_set():
                    op.abort()
                    return
                status, note, ok = op.perform(self.role, port)
                self._post("key", (op, status, note, ok))
                op = None
                if status is None:
                    return
                self.stop.wait(.18)
        except Exception as exc:
            if op is not None:
                op.abort()
            reason = ("Key outcome uncertain. " if op is not None else "") + str(exc)
            self._post("error", reason)
        finally:
            if port is not None:
                try:
                    port.close()
                except OSError:
                    pass


def open_amp(device, settings):
    return open_endpoint(Endpoint("USB", device.port))


class Station:
    """Port ownership and data validity. Access from the Tk event thread only."""
    def __init__(self, amp_opener=open_amp, listener=open_listener):
        self.links, self.closing = {}, {}
        self.amp_opener, self.listener = amp_opener, listener
        self.notes = {k:"Offline" for k in ROLES}
        self.group_note = ""
        self.paired = True
        self.watch_contacts = False
        self.contacts = Contacts()
        self.received = 0

    def busy(self, role):
        return role in self.links or role in self.closing

    def connect(self, role, device, settings=DEFAULTS):
        if role not in ROLES or self.busy(role) or not device:
            raise ValueError("Choose an unused device for this connection.")
        others = {r:link.device for r,link in {**self.links, **self.closing}.items()}
        validate_choices({**others,role:device})
        if role=="CO1":
            serial_settings(settings)
            self.contacts, self.received = Contacts(), 0
        self.notes[role] = "Opening port…" if role=="CO1" else "Identifying amplifier…"
        self.links[role] = Link(role, device, self.listener if role=="CO1" else self.amp_opener, settings)

    def disconnect(self, role, message="Offline"):
        link = self.links.pop(role, None)
        if link:
            link.stop.set()
            if link.pending:
                link.pending.abort()
                if len(link.pending.links)>1:
                    self.group_note = "Pair interrupted. Check both amplifiers before continuing."
            self.closing[role] = link
            self.notes[role] = message
            if role=="CO1":
                self.contacts = Contacts()

    def shutdown(self):
        for role in tuple(self.links):
            self.disconnect(role)

    def current(self, now=None):
        now = time.monotonic() if now is None else now
        return {r:l.sample.status for r,l in self.links.items() if r in AMPS
                and l.worker.is_alive() and not stale(l.sample,now)}

    def participants(self, target, action):
        if self.paired and action not in PASSIVE and action!="standby":
            return AMPS
        return tuple(target)

    def contact_note(self):
        if not self.watch_contacts:
            return ""
        line = self.links.get("CO1")
        flags = self.contacts.state(time.monotonic())
        if not line or not line.worker.is_alive() or flags is None:
            return "Bridge status missing or stale"
        if any(flags[1:]):
            return "Bridge alarm reported"
        if not flags[0]:
            return "Bridge reports CO1-2 off"
        return ""

    def bridge_hold(self, action):
        return (self.paired and action not in (*PASSIVE,"standby")
                and bool(self.contact_note()))

    def enabled(self, target, action, current=None):
        states = self.current() if current is None else current
        if self.bridge_hold(action):
            return False
        if self.paired and any(link.pending for link in self.links.values()):
            return False
        if not allowed(target, action, states, self.paired):
            return False
        return all(r in self.links and not self.links[r].pending
                   for r in self.participants(target, action))

    def issue(self, target, action):
        states = self.current()
        if not self.enabled(target,action,states):
            raise ValueError("Check the selected amplifiers, mode and live RX status.")
        links = {r:self.links[r] for r in self.participants(target,action)}
        op = Operation(target,action,self.paired,links,states,self.bridge_hold)
        for r,link in links.items():
            link.pending = op
            self.notes[r] = "Checking RX…"
            link.commands.put_nowait(op)
        if len(links)>1:
            self.group_note = "Checking both amplifiers…"

    def _finish_key(self, role, link, stamp, data):
        op, status, note, ok = data
        link.pending = None
        op.outcomes[role] = (ok,status)
        self.notes[role] = note
        if len(op.links)>1 and len(op.outcomes)==len(op.links):
            if not all(result[0] for result in op.outcomes.values()):
                self.group_note = "Pair action unconfirmed. Check A and B before continuing."
            elif op.target=="AB":
                a,b = (op.outcomes[r][1] for r in AMPS)
                if paired_fields(a)!=paired_fields(b) or any(s[15]!="N / N" for s in (a,b)):
                    self.group_note = "Pair action unconfirmed. Check A and B before continuing."
                else:
                    self.group_note = "Both replies received. Check the reported settings."
            else:
                self.group_note = ""
        if status is None:
            self.disconnect(role,note)
        else:
            link.sample = Snapshot(stamp,status)

    def pump(self):
        """Drain current workers only. Dropped links cannot repopulate their old slots."""
        self.closing = {r:l for r,l in self.closing.items() if l.worker.is_alive()}
        chunks = []
        for role,link in list(self.links.items()):
            for _ in range(64):
                try:
                    kind,stamp,data = link.events.get_nowait()
                except queue.Empty:
                    break
                if kind=="open":
                    link.opened = True
                    if role=="CO1":
                        self.notes[role] = "Listening for serial data"
                elif kind=="status":
                    if not link.sample and not link.pending:
                        self.notes[role] = "SPE status verified"
                    link.sample = Snapshot(stamp,data)
                elif kind=="key":
                    self._finish_key(role,link,stamp,data)
                elif kind=="bytes":
                    self.received += len(data)
                    self.contacts.feed(data,stamp)
                    chunks.append((stamp,data))
                elif kind=="error":
                    self.disconnect(role,data)
                if role not in self.links:
                    break
            if role not in self.links:
                continue
            last = link.sample.stamp if link.sample else link.started
            if not link.worker.is_alive() and link.events.empty():
                self.disconnect(role,"Port closed")
            elif role in AMPS and time.monotonic()-last>3:
                self.disconnect(role,"No fresh SPE status. Check the USB port.")
        return chunks

