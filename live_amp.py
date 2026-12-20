"""Read-only SPE monitor and independent, local firmware segment lookup."""
import queue
import socket
import threading
import time
import tkinter as tk
from tkinter import ttk

from firmware_core import BANDS

REQUEST = bytes.fromhex("55 55 55 01 90 90")
HEADER = bytes.fromhex("AA AA AA 43")
MODELS = {"13K": "1.3K-FA", "15K": "1.5K-FA", "20K": "2K-FA"}
ATU = {"a": "Enabled", "b": "Bypass", "t": "Tunable"}
EMPTY = "—"


def parse_status(packet):
    # SPE Application Programmer's Guide, pp. 8-9
    if len(packet) != 75 or not packet.startswith(HEADER) or packet[-2:] != b"\r\n":
        raise ValueError("Invalid status frame")
    payload = packet[4:71]
    if sum(payload) != int.from_bytes(packet[71:73], "little"):
        raise ValueError("Status checksum failed")
    parts = payload.decode("ascii").split(",")
    if len(parts) != 21 or parts[0] or parts[-1]:
        raise ValueError("Invalid status fields")
    f = [v.strip() for v in parts[1:-1]]
    if (f[0] not in MODELS or f[1] not in ("S", "O") or f[2] not in ("R", "T")
            or len(f[6]) != 2 or not f[5].isdigit() or not f[6][0].isdigit()
            or not f[17] or not f[18]):
        raise ValueError("Unrecognised amplifier status")
    return (MODELS[f[0]], "Operate" if f[1] == "O" else "Standby",
            f[2]+"X", f[5], f[9].lstrip("0") or "0", f[8], f[4],
            f[6][0], f[3] if f[3] != "x" else EMPTY, ATU.get(f[6][1], EMPTY),
            f[10], f[11], f[12], f[13], f[14], f[17]+" / "+f[18])


def read_status(port):
    port.reset_input_buffer()
    port.write(REQUEST)
    data = bytearray()
    deadline = time.monotonic() + .42
    while time.monotonic() < deadline:
        data.extend(port.read(75))
        start = data.find(HEADER)
        if start >= 0 and len(data) >= start+75:
            return parse_status(data[start:start+75])
    raise ValueError("No complete status frame")


def rig_frequency():
    with socket.create_connection(("127.0.0.1", 4532), timeout=.4) as conn:
        conn.sendall(b"f\n")
        with conn.makefile("rb") as stream:
            line = stream.readline(32)
        if not line.endswith(b"\n") or not line.strip().isdigit() or int(line) <= 0:
            raise ValueError("No frequency from rigctld")
        return int(line) // 1000


def poll(stop, events, device):
    port = None
    try:
        if device:
            import serial
            port = serial.Serial(baudrate=115200, timeout=.08, write_timeout=.3)
            port.dtr = port.rts = False
            port.port = device
            port.open()
        while not stop.is_set():
            try:
                value = read_status(port) if device else rig_frequency()
                events.put((time.monotonic(), value, ""))
            except (ValueError, OSError) as exc:
                events.put((time.monotonic(), None, str(exc)))
                if device and isinstance(exc, OSError):
                    return
            stop.wait(.5)
    except (ImportError, OSError, ValueError) as exc:
        events.put((time.monotonic(), None, str(exc)))
    finally:
        if port:
            port.close()


def segment_rows(image):
    if image is None:
        return []
    unknown = all(row.filter == 0 for row in image.sub)
    return [(BANDS[r.band] if 0 <= r.band < len(BANDS) else str(r.band),
             r.low, r.high, r.slot, "0 (unconfirmed)" if unknown else r.filter)
            for r in image.sub]


def matches(rows, khz):
    return [i for i, row in enumerate(rows) if row[1] <= khz <= row[2]]


class Monitor:
    def __init__(self, notebook):
        panel = self.panel = ttk.Frame(notebook, padding=12)
        notebook.add(panel, text="Live amplifier")
        self.feeds = {}
        self.rows = []
        self.model = self.family = ""
        self.last_match = None
        bar = ttk.Frame(panel)
        bar.pack(fill="x", pady=(0, 10))
        self.port = ttk.Combobox(bar, width=10, postcommand=self.scan)
        self.port.pack(side="left")
        self.scan()
        self.connect = ttk.Button(bar, text="Connect", style="Accent.TButton",
                                  command=self.toggle_port)
        self.connect.pack(side="left", padx=8)
        self.status = ttk.Label(bar, text="Offline   /   USB or RS-232   •   115200 8N1")
        self.status.pack(side="left", fill="x", expand=True)
        face = ttk.Frame(panel, style="Face.TFrame", padding=6)
        face.pack(fill="x")
        self.values = []
        for i, title in enumerate(("EXPERT", "MODE", "RX / TX", "BAND ID", "OUT W", "LEVEL",
                                   "INPUT", "TX ANT", "BANK", "ATU", "ATU SWR", "ANT SWR",
                                   "PA V", "PA A", "TEMP °", "WARN / ALARM")):
            col, row = i % 8, i // 8
            face.columnconfigure(col, weight=1, uniform="readout")
            ttk.Label(face, text=title, anchor="center", style="Meter.TLabel").grid(
                row=row*2, column=col, sticky="ew", pady=(5, 0))
            value = ttk.Label(face, text=EMPTY, width=1, anchor="center", style="Value.TLabel")
            value.grid(row=row*2+1, column=col, sticky="ew", pady=(0, 5))
            self.values.append(value)
        self.package = ttk.Label(panel, style="Guide.TLabel")
        self.package.pack(anchor="w", pady=(12, 5))
        tools = ttk.Frame(panel)
        tools.pack(fill="x")
        ttk.Label(tools, text="Frequency (kHz)").pack(side="left")
        self.freq = tk.StringVar()
        self.entry = ttk.Entry(tools, textvariable=self.freq, width=9)
        self.entry.pack(side="left", padx=6)
        self.follow = tk.BooleanVar()
        ttk.Checkbutton(tools, text="Follow local rigctld", variable=self.follow,
                        command=self.toggle_radio).pack(side="left")
        self.radio = ttk.Label(tools, text="Manual lookup")
        self.radio.pack(side="left", padx=10, fill="x", expand=True)
        self.summary = ttk.Label(panel, style="Banner.TLabel")
        self.summary.pack(fill="x", pady=7)
        frame = ttk.Frame(panel)
        frame.pack(fill="both", expand=True)
        cols = ("Band", "Start kHz", "End kHz", "ATU slot", "Filter ID")
        self.grid = ttk.Treeview(frame, columns=cols, show="headings", selectmode="none", height=7)
        for col in cols:
            self.grid.heading(col, text=col)
            self.grid.column(col, width=140 if col == cols[-1] else 100, anchor="center")
        self.grid.tag_configure("odd", background="#203040")
        self.grid.tag_configure("match", background="#00B4D8", foreground="#0F0F1A")
        scroll = ttk.Scrollbar(frame, command=self.grid.yview)
        self.grid.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.grid.pack(fill="both", expand=True)
        ttk.Label(panel, text="Slot and filter IDs come from the open editor table. Actual relay positions and stored tuning values are not reported.",
                  wraplength=700).pack(anchor="w", pady=(7, 0))
        self.freq.trace_add("write", self.lookup)
        self.set_image(None)
        panel.bind("<Destroy>", self.shutdown)
        panel.after(100, self.tick)

    def scan(self):
        try:
            from serial.tools.list_ports import comports
            ports = [p.device for p in comports()]
        except (ImportError, OSError):
            ports = []
        self.port.configure(values=ports)
        if ports and not self.port.get():
            self.port.set(ports[0])

    def set_image(self, image):
        self.rows = segment_rows(image)
        self.family = image.profile.family if image else ""
        self.package.configure(text=(f"{image.profile.label}   /   {len(self.rows)} segments"
                                     if image else "Open a verified package in Firmware editor to see segments"))
        self.grid.delete(*self.grid.get_children())
        self.last_match = None
        for i, row in enumerate(self.rows):
            self.grid.insert("", "end", iid=str(i), values=row, tags=self.stripe(i))
        self.lookup()

    @staticmethod
    def stripe(i):
        return ("odd",) if i % 2 else ()

    def lookup(self, *_):
        raw = self.freq.get().strip()
        hits = matches(self.rows, int(raw)) if raw.isascii() and raw.isdigit() and len(raw)<=7 else []
        prefix = "Radio" if self.follow.get() else "Manual"
        if self.model and self.family and self.model not in self.family:
            hits = []
            msg = "Model mismatch or unconfirmed package family • lookup suspended"
        elif not self.rows:
            msg = "Segment table unavailable"
        elif not raw:
            msg = "Waiting for radio frequency" if self.follow.get() else "Enter a frequency or follow your radio"
        elif not hits:
            msg = "No matching segment • check whole kHz"
        elif len(hits)>1:
            msg = f"{len(hits)} overlapping segments • selection ambiguous"
        else:
            band, low, high, slot, filt = self.rows[hits[0]]
            msg = f"{prefix}   /   {band}    {low}–{high} kHz      ATU slot {slot}      Filter ID {filt}"
        self.summary.configure(text=msg)
        if hits != self.last_match:
            for i in self.last_match or []:
                self.grid.item(str(i), tags=self.stripe(i))
            for i in hits:
                self.grid.item(str(i), tags=("match",))
            if hits:
                self.grid.see(str(hits[0]))
            self.last_match = hits

    def toggle(self, key, device=None):
        if key in self.feeds:
            self.feeds.pop(key)[0].set()
            return False
        stop, events = threading.Event(), queue.SimpleQueue()
        self.feeds[key] = [stop, events, time.monotonic()]
        threading.Thread(target=poll, args=(stop, events, device), daemon=True).start()
        return True

    def toggle_port(self):
        device = self.port.get().strip()
        if not device:
            self.status.configure(text="Select a serial port first")
            return
        active = self.toggle("amp", device)
        self.connect.configure(text="Disconnect" if active else "Connect")
        self.port.configure(state="disabled" if active else "normal")
        self.display(None, "Connecting…" if active else "Offline")

    def toggle_radio(self):
        active = self.toggle("radio")
        self.entry.configure(state="readonly" if active else "normal")
        self.freq.set("")
        self.radio.configure(text="Connecting…" if active else "Manual lookup")

    def display(self, data, error):
        self.status.configure(text=error or "Live   /   SPE status only")
        self.model = data[0] if data else ""
        for i, label in enumerate(self.values):
            val = data[i] if data else EMPTY
            color = "#00B4D8"
            if i == 2 and data:
                color = "#FF4D4D" if val == "TX" else "#4DD87A"
            if i == 15 and data and val != "N / N":
                color = "#FFB84D"
            label.configure(text=val, foreground=color)
        self.lookup()

    def tick(self):
        for key, feed in self.feeds.items():
            _, events, stamp = feed
            result = None
            while not events.empty():
                result = events.get()
            if result:
                stamp, data, error = result
                feed[2] = stamp if data is not None else None
            if stamp and time.monotonic()-stamp > 2:
                data, error = None, "Stale signal"
                feed[2] = None
            elif not result:
                continue
            if key == "amp":
                self.display(data, error)
            else:
                self.radio.configure(text=error or "Radio VFO   /   localhost 4532")
                self.freq.set("" if data is None else str(data))
        self.panel.after(100, self.tick)

    def shutdown(self, event):
        if event.widget == self.panel:
            for stop, _, _ in self.feeds.values():
                stop.set()
