"""SPE monitor, documented front-panel controls and local segment lookup."""
import queue
import socket
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import csv
import webbrowser

from firmware_core import BANDS
from band_order import DISPLAY_BAND_IDS, segment_key
from analogue_meters import AnalogueMeter, meter_readings, DEMO_STATUS, make_reading
from platform_ui import serial_field
from meter_samples import MeterSamples
from meter_appearance import (AppearanceDialog, Wallpaper, load_appearance,
                              save_appearance)
from amp_connection import (EMPTY, Endpoint, lan_address,
                            open_endpoint, read_status, perform_control, control_allowed)

def rig_frequency():
    with socket.create_connection(("127.0.0.1", 4532), timeout=.4) as conn:
        conn.sendall(b"f\n")
        with conn.makefile("rb") as stream:
            line = stream.readline(32)
        if not line.endswith(b"\n") or not line.strip().isdigit() or int(line) <= 0:
            raise ValueError("No frequency from rigctld")
        return int(line) // 1000


def poll(stop, events, endpoint, controls):
    port = None
    try:
        if endpoint:
            port = open_endpoint(endpoint)
        while not stop.is_set():
            if endpoint:
                command = None
                try:
                    command = controls.get_nowait()
                except queue.Empty:
                    pass
                if command:
                    action, expires = command
                    try:
                        value, note = perform_control(port, action, stop, expires)
                    except (ValueError, OSError) as exc:
                        # The key may have reached the amplifier. Never resend.
                        events.put((time.monotonic(), None,
                                    "Command outcome uncertain: " + str(exc), True))
                        return
                    events.put((time.monotonic(), value, note, True))
                    if value is None:
                        return
                else:
                    value = read_status(port)
                    events.put((time.monotonic(), value, "", False))
            else:
                try:
                    value = rig_frequency()
                    events.put((time.monotonic(), value, "", False))
                except (ValueError, OSError) as exc:
                    events.put((time.monotonic(), None, str(exc), False))
            stop.wait(.4)
    except (ImportError, OSError, ValueError) as exc:
        events.put((time.monotonic(), None, str(exc), False))
    finally:
        if port:
            port.close()


def segment_rows(image):
    if image is None:
        return []
    unknown = all(row.filter == 0 for row in image.sub)
    return [(BANDS[r.band] if 0 <= r.band < len(BANDS) else str(r.band),
             r.low, r.high, r.slot, "0 (unconfirmed)" if unknown else r.filter)
            for r in sorted(image.sub, key=segment_key)]


def matches(rows, khz):
    return [i for i, row in enumerate(rows) if row[1] <= khz <= row[2]]


class Monitor:
    def __init__(self, notebook, *, scan_on_start=True):
        panel = self.panel = ttk.Frame(notebook, padding=12)
        notebook.add(panel, text="Live amplifier")
        self.feeds = {}
        self.connection_guard = None
        self.rows = []
        self.model = self.family = ""
        self.last_match = None
        self.retired = []
        self.endpoint = None
        self.latest = None
        self.pending = False
        self.controls = {}
        self.samples = MeterSamples()
        self.appearance = load_appearance()
        self.wallpaper = Wallpaper()
        self.appearance_dialog = None
        if self.appearance.background:
            try:
                self.wallpaper.load(self.appearance.background)
            except (ImportError, OSError, ValueError):
                self.appearance.background = ""
        # Connection details live in the settings window. Only the session
        # state and explicit connect/disconnect action remain on the dashboard.
        bar = ttk.Frame(panel)
        bar.pack(fill="x", pady=(0, 7))
        self.status = ttk.Label(bar, text="Offline", style="Small.TLabel")
        self.status.pack(side="left", fill="x", expand=True)
        self.connect = ttk.Button(bar, text="Connect", style="Chrome.TButton", width=0,
                                  command=self.toggle_port)
        self.connect.pack(side="right")
        face = ttk.Frame(panel, style="Face.TFrame", padding=6)
        face.pack(fill="x")
        self.values = []
        for i, title in enumerate(("EXPERT", "MODE", "RX / TX", "BAND ID", "OUT W", "LEVEL",
                                   "INPUT", "TX ANT", "BANK", "ATU", "ATU SWR", "ANT SWR",
                                   "PA V", "PA A", "TEMP", "WARN / ALARM")):
            col, row = i % 8, i // 8
            face.columnconfigure(col, weight=1, uniform="readout")
            ttk.Label(face, text=title, anchor="center", style="Meter.TLabel").grid(
                row=row*2, column=col, sticky="ew", pady=(5, 0))
            value = ttk.Label(face, text=EMPTY, width=1, anchor="center", style="Value.TLabel")
            value.grid(row=row*2+1, column=col, sticky="ew", pady=(0, 5))
            self.values.append(value)
        commands = self.command_panel = ttk.Frame(panel)
        commands.pack(fill="x", pady=(7, 3))
        keys = (
            ("input", "Input", "TButton"), ("antenna", "Antenna", "TButton"),
            ("band_down", "Band −", "TButton"), ("band_up", "Band +", "TButton"),
            ("inductance_down", "L −", "TButton"), ("inductance_up", "L +", "TButton"),
            ("capacitance_down", "C −", "TButton"), ("capacitance_up", "C +", "TButton"),
            ("standby", "Standby", "TButton"), ("operate", "Operate", "Operate.TButton"),
            ("power", "Power level", "TButton"), ("display", "Display", "TButton"),
            ("power_off", "Power off", "Shutdown.TButton"),
        )
        for index, (action, label, style) in enumerate(keys):
            self.add_control(commands, action, label, style, index // 8, index % 8)
        self.vendor_buttons = []
        for col, name in enumerate(("Tune (SPE)", "AUX 1 (SPE)", "AUX 2 (SPE)"), 5):
            button = ttk.Button(commands, text=name, width=0, command=self.open_web)
            button.grid(row=1, column=col, sticky="ew", padx=2, pady=2)
            button.state(["disabled"])
            self.vendor_buttons.append(button)
        self.control_note = ttk.Label(panel, text="Connect for controls • Tune and AUX open the SPE LAN web panel.",
                                      style="Small.TLabel")
        self.control_note.pack(fill="x", pady=(0, 3))

        # Build the settings once; hiding the window doesn't discard preferences,
        # the loaded segment table, or a running local radio frequency feed.
        self.settings = tk.Toplevel(panel)
        self.settings.withdraw()
        self.settings.title("Live amplifier settings")
        self.settings.transient(panel.winfo_toplevel())
        self.settings.protocol("WM_DELETE_WINDOW", self.close_settings)
        self.settings.bind("<Escape>", lambda _: self.close_settings())
        self.settings.geometry("860x540")
        self.settings.minsize(720, 500)
        settings_body = ttk.Frame(self.settings, padding=12)
        settings_body.pack(fill="both", expand=True)
        settings_footer = ttk.Frame(settings_body)
        settings_footer.pack(side="bottom", fill="x", pady=(8, 0))
        ttk.Button(settings_footer, text="Done", style="Accent.TButton",
                   command=self.close_settings).pack(side="right")
        self.settings_tabs = ttk.Notebook(settings_body)
        self.settings_tabs.pack(fill="both", expand=True)
        self.connection_tab = ttk.Frame(self.settings_tabs, padding=18)
        options = ttk.Frame(self.settings_tabs, padding=14)
        self.segments = ttk.Frame(self.settings_tabs, padding=8)
        self.settings_tabs.add(self.connection_tab, text="Connection")
        self.settings_tabs.add(options, text="Front panel")
        self.settings_tabs.add(self.segments, text="ATU / filter segments")
        fields = self.connection_tab
        fields.columnconfigure(1, weight=1)
        ttk.Label(fields, text="Connection type").grid(row=0, column=0, sticky="w", padx=(0, 18), pady=8)
        self.transport = ttk.Combobox(fields, values=("USB / serial", "SPE LAN-UNIT"),
                                      state="readonly", width=22)
        self.transport.set("USB / serial")
        self.transport.grid(row=0, column=1, sticky="w", pady=8)
        self.transport.bind("<<ComboboxSelected>>", self.transport_changed)
        serial_label, serial_hint = serial_field()
        self.endpoint_label = ttk.Label(fields, text=serial_label)
        self.endpoint_label.grid(row=1, column=0, sticky="w", padx=(0, 18), pady=8)
        self.port = ttk.Combobox(fields, width=22, postcommand=self.scan)
        self.port.grid(row=1, column=1, sticky="w", pady=8)
        self.address = ttk.Entry(fields, width=24)
        self.address.grid(row=1, column=1, sticky="w", pady=8)
        self.address.grid_remove()
        if scan_on_start:
            self.scan()
        self.browser = ttk.Button(fields, text="Open SPE LAN web panel", command=self.open_web)
        self.browser.grid(row=2, column=1, sticky="w", pady=8)
        self.browser.state(["disabled"])
        self.browser.grid_remove()
        self.connection_hint = ttk.Label(fields, text=serial_hint,
                                         wraplength=560, style="Small.TLabel")
        self.connection_hint.grid(row=3, column=0, columnspan=2, sticky="w", pady=12)
        self.connection_error = ttk.Label(fields, text="", foreground="#FFB84D", wraplength=560)
        self.connection_error.grid(row=4, column=0, columnspan=2, sticky="w", pady=5)
        options.columnconfigure(1, weight=1)
        self.meter_demo = tk.BooleanVar(value=False)
        self.temp_scale = ttk.Combobox(options, state="readonly", width=15,
                                      values=("As reported", "°C", "°F"))
        self.temp_scale.set("As reported")
        self.temp_scale.bind("<<ComboboxSelected>>", self.refresh_meters)
        self.rf_mode = ttk.Combobox(options, values=("Instant", "AVG (samples)", "PEP proxy (sample peak)"),
                                    state="readonly", width=26)
        self.rf_mode.set("Instant")
        self.rf_mode.bind("<<ComboboxSelected>>", self.refresh_meters)
        self.meter_layout = ttk.Combobox(options, values=("Analogue", "Segmented bars"),
                                         state="readonly", width=18)
        self.meter_layout.set(self.appearance.layout)
        self.meter_layout.bind("<<ComboboxSelected>>", self.change_meter_layout)
        for row, (label, widget) in enumerate((("Meter layout", self.meter_layout),
                                             ("RF display mode", self.rf_mode),
                                             ("Temperature scale", self.temp_scale))):
            ttk.Label(options, text=label).grid(row=row, column=0, sticky="w", padx=(0, 16), pady=6)
            widget.grid(row=row, column=1, sticky="w", pady=6)
        self.demo_button = ttk.Checkbutton(options, text="Preview meters (offline only)",
                                           variable=self.meter_demo, command=self.refresh_meters)
        self.demo_button.grid(row=3, column=0, columnspan=2, sticky="w", pady=8)
        ttk.Button(options, text="Colours, background and needle drag…",
                   command=self.open_appearance).grid(row=4, column=0, columnspan=2, sticky="w", pady=6)
        lights = ttk.Frame(options)
        lights.grid(row=5, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Label(lights, text="Amplifier backlight").grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.add_control(lights, "light_on", "Light on", "TButton", 0, 1)
        self.add_control(lights, "light_off", "Light off", "TButton", 0, 2)
        ttk.Label(options, text="AVG and sample peak use the last three seconds of TX telemetry. "
                  "PEP proxy is not measured RF PEP.", style="Small.TLabel",
                  wraplength=560).grid(row=6, column=0, columnspan=2, sticky="w", pady=8)
        ttk.Label(options, text="Tune and AUX controls open SPE's own LAN panel. "
                  "Disconnect first; for USB use SPE's terminal utility.", style="Small.TLabel",
                  wraplength=560).grid(row=7, column=0, columnspan=2, sticky="w", pady=4)

        # Live page: only measurements and operator controls.
        self.front_panel = ttk.Frame(panel)
        self.front_panel.pack(fill="both", expand=True, pady=(4, 0))
        meter_tools = ttk.Frame(self.front_panel)
        meter_tools.pack(fill="x", pady=(0, 4))
        self.meter_status = ttk.Label(meter_tools, text="AMPLIFIER OFFLINE", style="Guide.TLabel")
        self.meter_status.pack(side="left")
        self.stats_label = ttk.Label(meter_tools, text="AVG —   •   Sample peak —")
        self.stats_label.pack(side="right")
        meter_grid = self.meter_grid = ttk.Frame(self.front_panel)
        meter_grid.pack(fill="both", expand=True)
        self.meters = []
        for index, reading in enumerate(meter_readings(None)):
            r, c = divmod(index, 3)
            meter_grid.rowconfigure(r, weight=1, uniform="meter_row")
            meter_grid.columnconfigure(c, weight=1, uniform="meter_col")
            meter = AnalogueMeter(meter_grid, reading, index=index)
            meter.set_appearance(self.appearance, self.wallpaper)
            meter.grid(row=r, column=c, sticky="nsew", padx=3, pady=3)
            self.meters.append(meter)
        # Resizing one card can change the shared wallpaper crop on other cards.
        self.meter_grid.bind("<Configure>", self.redraw_wallpaper)

        self.package = ttk.Label(self.segments, style="Guide.TLabel")
        self.package.pack(anchor="w", pady=(12, 5))
        tools = ttk.Frame(self.segments)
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
        self.band_filter = ttk.Combobox(tools, state="readonly", width=10,
                                      values=("All bands", *(BANDS[i] for i in DISPLAY_BAND_IDS), "Additional"))
        self.band_filter.set("All bands")
        ttk.Button(tools, text="Export CSV", command=self.export_segments).pack(side="right", padx=(6, 0))
        self.band_filter.pack(side="right")
        self.band_filter.bind("<<ComboboxSelected>>", self.filter_rows)
        self.summary = ttk.Label(self.segments, style="Banner.TLabel")
        self.summary.pack(fill="x", pady=7)
        frame = ttk.Frame(self.segments)
        frame.pack(fill="both", expand=True)
        cols = ("Band", "Start kHz", "End kHz", "ATU slot", "Filter ID")
        self.grid = ttk.Treeview(frame, columns=cols, show="headings", selectmode="none", height=7)
        for col in cols:
            self.grid.heading(col, text=col)
            self.grid.column(col, width=140 if col == cols[-1] else 95, anchor="center")
        self.grid.tag_configure("odd", background="#203040")
        self.grid.tag_configure("match", background="#00B4D8", foreground="#0F0F1A")
        scroll = ttk.Scrollbar(frame, command=self.grid.yview)
        self.grid.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.grid.pack(fill="both", expand=True)
        ttk.Label(self.segments, text="Slot and filter IDs come from the open editor table. Actual relay positions and stored tuning values are not reported.",
                  wraplength=700).pack(anchor="w", pady=(7, 0))
        self.freq.trace_add("write", self.lookup)
        self.set_image(None)
        self.refresh_meters()
        panel.bind("<Destroy>", self.shutdown)
        self.timer = panel.after(100, self.tick)

    def add_control(self, parent, action, label, style, row, col):
        button = ttk.Button(parent, text=label, style=style, width=0,
                            command=lambda a=action: self.request_control(a))
        parent.columnconfigure(col, weight=1, uniform="amp_key" if parent is self.command_panel else "")
        button.grid(row=row, column=col, sticky="ew", padx=2, pady=2)
        button.state(["disabled"])
        self.controls[action] = button

    def open_settings(self, tab=None):
        if tab is not None:
            self.settings_tabs.select(tab)
        self.settings.deiconify()
        self.settings.lift()
        self.settings.focus_set()

    def close_settings(self):
        if self.appearance_dialog is not None and self.appearance_dialog.winfo_exists():
            self.appearance_dialog.destroy()
        self.settings.withdraw()

    def scan(self):
        try:
            from serial.tools.list_ports import comports
            ports = [p.device for p in comports()]
        except (ImportError, OSError):
            ports = []
        self.port.configure(values=ports)

    def set_image(self, image):
        for i in range(len(self.rows)):
            self.grid.delete(str(i))
        self.rows = segment_rows(image)
        self.family = image.profile.family if image else ""
        self.package.configure(text=(f"{image.profile.label}   /   {len(self.rows)} segments"
                                     if image else "Open a supported package in Firmware editor to see segments"))
        self.last_match = None
        for i, row in enumerate(self.rows):
            self.grid.insert("", "end", iid=str(i), values=row, tags=self.stripe(i))
        self.filter_rows()

    def filter_rows(self, *_):
        # Keep original row IDs so lookup remains correct when filtered.
        selected = self.band_filter.get()
        for i, row in enumerate(self.rows):
            if selected == "All bands" or selected == row[0]:
                self.grid.move(str(i), "", "end")
            else:
                self.grid.detach(str(i))
        self.lookup()
        if self.last_match and str(self.last_match[0]) in self.grid.get_children():
            self.grid.see(str(self.last_match[0]))

    def export_segments(self):
        if not self.rows:
            messagebox.showinfo("Export segments", "Open a package first.", parent=self.settings)
            return
        filename = filedialog.asksaveasfilename(parent=self.settings, defaultextension=".csv",
                   filetypes=[("CSV spreadsheet", "*.csv")], initialfile="SPE_segments.csv")
        if not filename:
            return
        try:
            with open(filename, "w", newline="", encoding="utf-8-sig") as output:
                writer = csv.writer(output)
                writer.writerow(("Band", "Start kHz", "End kHz", "ATU slot", "Filter ID"))
                writer.writerows(self.rows)
        except OSError as exc:
            messagebox.showerror("Export failed", str(exc), parent=self.settings)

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
            self.last_match = hits
            if hits and str(hits[0]) in self.grid.get_children():
                self.grid.see(str(hits[0]))

    def transport_changed(self, *_):
        lan = self.transport.get() == "SPE LAN-UNIT"
        self.connection_error.configure(text="")
        if lan:
            self.port.grid_remove()
            self.address.grid()
            self.endpoint_label.configure(text="LAN-UNIT IPv4 address")
            self.connection_hint.configure(text="Enter the LAN-UNIT address from its System Info. "
                "Use a trusted local network or VPN. Close Settings and press Connect.")
            self.browser.grid()
        else:
            self.address.grid_remove()
            self.port.grid()
            serial_label, serial_hint = serial_field()
            self.endpoint_label.configure(text=serial_label)
            self.connection_hint.configure(text=serial_hint)
            self.browser.grid_remove()
        self.refresh_vendor_buttons()

    def refresh_vendor_buttons(self):
        available = (self.transport.get() == "SPE LAN-UNIT"
                     and "amp" not in self.feeds and not self.retired)
        self.browser.state(["!disabled"] if available else ["disabled"])
        for button in self.vendor_buttons:
            button.state(["!disabled"] if available else ["disabled"])

    def open_web(self):
        if self.connection_guard and self.connection_guard(None):
            messagebox.showinfo("Live amplifier", self.connection_guard(None), parent=self.panel)
            return
        if "amp" in self.feeds or self.retired:
            messagebox.showinfo("LAN web panel", "Disconnect the monitor before using the SPE web panel.", parent=self.panel)
            return
        try:
            address = lan_address(self.address.get())
        except ValueError as exc:
            messagebox.showerror("LAN address", str(exc), parent=self.panel)
            return
        webbrowser.open(f"http://{address}/")

    def start_feed(self, key, endpoint=None):
        stop, events, commands = threading.Event(), queue.SimpleQueue(), queue.Queue(maxsize=1)
        worker = threading.Thread(target=poll, args=(stop, events, endpoint, commands), daemon=True)
        self.feeds[key] = {"stop": stop, "events": events, "commands": commands,
                           "stamp": time.monotonic(), "thread": worker}
        worker.start()

    def stop_feed(self, key):
        feed = self.feeds.pop(key, None)
        if feed:
            feed["stop"].set()
            if key == "amp":
                self.retired.append(feed["thread"])

    def disconnected(self, message):
        self.stop_feed("amp")
        self.endpoint = None
        self.pending = False
        self.transport.configure(state="readonly")
        self.port.configure(state="normal")
        self.address.configure(state="normal")
        self.connect.configure(text="Connect")
        self.refresh_vendor_buttons()
        self.display(None, message)
        self.control_note.configure(text="Controls disabled • reconnect to obtain fresh status.")

    def toggle_port(self):
        if "amp" in self.feeds:
            self.disconnected("Offline")
            return
        if self.retired:
            self.status.configure(text="Waiting for the previous connection to close…")
            return
        try:
            if self.transport.get() == "SPE LAN-UNIT":
                endpoint = Endpoint("LAN", lan_address(self.address.get()))
            else:
                device = self.port.get().strip()
                if not device:
                    raise ValueError("Select a USB / serial port first")
                endpoint = Endpoint("USB", device)
        except ValueError as exc:
            self.status.configure(text="Connection setup required")
            self.connection_error.configure(text=str(exc))
            self.open_settings(self.connection_tab)
            return
        if self.connection_guard:
            reason = self.connection_guard(endpoint)
            if reason:
                self.status.configure(text=reason)
                return
        self.connection_error.configure(text="")
        self.meter_demo.set(False)
        self.endpoint = endpoint
        self.start_feed("amp", endpoint)
        self.connect.configure(text="Disconnect")
        self.transport.configure(state="disabled")
        self.port.configure(state="disabled")
        self.address.configure(state="disabled")
        self.browser.state(["disabled"])
        self.refresh_vendor_buttons()
        self.display(None, "Connecting…")
        self.control_note.configure(text="Connecting… controls disabled")

    def toggle_radio(self):
        if self.follow.get():
            self.start_feed("radio")
        else:
            self.stop_feed("radio")
        self.entry.configure(state="readonly" if self.follow.get() else "normal")
        self.freq.set("")
        self.radio.configure(text="Connecting…" if self.follow.get() else "Manual lookup")

    def refresh_controls(self):
        for action, button in self.controls.items():
            enabled = ("amp" in self.feeds and not self.pending
                       and control_allowed(action, self.latest))
            button.state(["!disabled"] if enabled else ["disabled"])

    def request_control(self, action):
        if self.pending or not control_allowed(action, self.latest) or "amp" not in self.feeds:
            return
        session = self.feeds["amp"]
        if action == "operate" and not messagebox.askyesno("Enter operate mode",
                "Confirm the connected amplifier, antenna and radio are ready. This enables amplification when the radio transmits.",
                parent=self.panel):
            return
        if action in ("inductance_down", "inductance_up", "capacitance_down", "capacitance_up"):
            if not messagebox.askyesno("Manual ATU key",
                "Confirm the amplifier is in the appropriate manual ATU adjustment context. "
                "This sends one front-panel key, not an automatic tune.", parent=self.panel):
                return
        if action == "power_off" and not messagebox.askyesno("Power off amplifier",
                "Switch off the amplifier? The connection may close, and remote power-on is not supported.",
                parent=self.panel):
            return
        # The dialog runs Tk events. Recheck the session and recent state.
        if self.pending or self.feeds.get("amp") is not session or not control_allowed(action, self.latest):
            return
        try:
            self.feeds["amp"]["commands"].put_nowait((action, time.monotonic()+2.0))
        except queue.Full:
            return
        self.pending = True
        self.control_note.configure(text="Waiting for acknowledgment…")
        self.refresh_controls()

    def redraw_wallpaper(self, *_):
        if self.wallpaper.source is not None:
            for meter in self.meters:
                meter.redraw()

    def change_meter_layout(self, *_):
        self.appearance.layout = self.meter_layout.get()
        self.apply_appearance()

    def open_appearance(self):
        if self.appearance_dialog is not None and self.appearance_dialog.winfo_exists():
            self.appearance_dialog.lift()
            return
        self.appearance_dialog = AppearanceDialog(self.settings, self.appearance, self.wallpaper, self.apply_appearance)

    def apply_appearance(self):
        self.meter_layout.set(self.appearance.layout)
        for meter in self.meters:
            meter.set_appearance(self.appearance, self.wallpaper)
        self.refresh_meters()
        try:
            save_appearance(self.appearance)
        except OSError:
            self.control_note.configure(text="Appearance applied • preferences could not be saved")

    def refresh_meters(self, *_):
        connected = "amp" in self.feeds or self.endpoint is not None
        if connected or self.latest:
            self.meter_demo.set(False)
            self.demo_button.state(["disabled"])
        else:
            self.demo_button.state(["!disabled"])
        demo = self.meter_demo.get() and not connected and self.latest is None
        source = DEMO_STATUS if demo else self.latest
        if demo:
            caption, color = "DEMO • Simulated readings (offline)", "#FFB84D"
        elif source:
            caption = f"{source[0]}  /  {source[1]}  /  {source[2]}"
            color = "#FF4D4D" if source[2] == "TX" else "#4DD87A"
        else:
            caption, color = ("WAITING FOR STATUS" if connected else "AMPLIFIER OFFLINE"), "#8EA8C0"
        self.meter_status.configure(text=caption, foreground=color)
        now = time.monotonic()
        readings = list(meter_readings(source, self.temp_scale.get()))
        if demo:
            avg, peak = 675.0, 1080.0
            peaks = [1.08, 1.8, 1.48, 51, 35, 48]
        else:
            avg, peak = self.samples.values(now)
            peaks = self.samples.peaks(now)
        self.stats_label.configure(text=(f"AVG {avg:,.0f} W  •  Sample peak {peak:,.0f} W"
                                         if avg is not None and peak is not None else "AVG —   •   Sample peak —"))
        mode = self.rf_mode.get()
        if source and source[2]=="TX" and mode!="Instant":
            selected = avg if mode.startswith("AVG") else peak
            title = "RF OUTPUT • AVG" if mode.startswith("AVG") else "RF OUTPUT • PEP PROXY"
            readings[0] = make_reading(title, readings[0].ticks,
                                       selected/1000 if selected is not None else None, "kW", 3,
                                       missing="No samples")
        for i, (meter, reading) in enumerate(zip(self.meters, readings)):
            drag = peaks[i] if self.appearance.show_trail else None
            meter.set_reading(reading, drag if reading.value is not None else None)

    def display(self, data, error, observed_at=None):
        stamp = time.monotonic() if observed_at is None else observed_at
        self.samples.add(data, meter_readings(data, self.temp_scale.get()), stamp)
        self.latest = data
        self.status.configure(text=error or ("Connected" if self.endpoint else "Offline"))
        self.refresh_controls()
        self.model = data[0] if data else ""
        self.refresh_meters()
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
        self.retired = [worker for worker in self.retired if worker.is_alive()]
        self.refresh_vendor_buttons()
        for key, feed in list(self.feeds.items()):
            result = None
            while not feed["events"].empty():
                if key == "amp" and result is not None and result[1] is not None:
                    self.samples.add(result[1],meter_readings(result[1],self.temp_scale.get()),result[0])
                result = feed["events"].get()
                if result[3] and key == "amp":
                    self.pending = False
                    self.control_note.configure(text=result[2])
            if result:
                stamp, data, error, command_result = result
                feed["stamp"] = stamp if data is not None else None
                if key == "amp" and data is None:
                    self.disconnected(error)
                    continue
                if command_result:
                    error = ""
                elif key == "amp" and self.control_note.cget("text").startswith(("Connect for controls", "Controls disabled", "Connecting")):
                    self.control_note.configure(text="Controls ready • selection and manual ATU keys require standby RX.")
            elif feed["stamp"] and time.monotonic()-feed["stamp"] > 3:
                if key == "amp":
                    self.disconnected("Status lost • reconnect manually")
                    continue
                data, error = None, "Stale radio signal"
                feed["stamp"] = None
            elif key == "amp" and not feed["thread"].is_alive():
                self.disconnected("Connection closed")
                continue
            else:
                continue
            if key == "amp":
                self.display(data, error, stamp)
            else:
                self.radio.configure(text=error or "Radio VFO / localhost 4532")
                self.freq.set("" if data is None else str(data))
        if self.latest is not None:
            self.refresh_meters()
        self.timer = self.panel.after(100, self.tick)

    def shutdown(self, event):
        if event.widget == self.panel:
            if hasattr(self, "timer"):
                self.panel.after_cancel(self.timer)
            for feed in self.feeds.values():
                feed["stop"].set()
