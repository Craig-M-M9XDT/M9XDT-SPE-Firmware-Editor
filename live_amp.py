"""SPE monitor, documented front-panel controls and local segment lookup."""
import queue
import math
import socket
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import csv
import webbrowser

from firmware_core import BANDS
from band_order import DISPLAY_BAND_IDS, segment_key
from analogue_meters import AnalogueMeter, meter_readings, DEMO_STATUS, rf_reading
from platform_ui import serial_field
from meter_samples import MeterSamples
from amp_menu import AmpMenu
from legacy_protocol import LegacyPort, LegacyTrace, LEGACY_MODES, STARTUP_TIMEOUT
from meter_appearance import (AppearanceDialog, Wallpaper, load_appearance, FRAME_RATES, RETURN_TIMES, RF_MODES, TEMP_SCALES,
                              save_appearance)
from amp_connection import (BACKLIGHT_KEYS, EMPTY, Endpoint, LEGACY_MODEL, lan_address, normal_display, panel_tune_case,
                            read_lcd, tune_context, tune_block_reason, open_endpoint, read_status,
                            perform_control, control_allowed)

POLL_INTERVAL = .2
# These controls do not edit or navigate the current setup page.
MENU_INDEPENDENT = {"standby", *BACKLIGHT_KEYS}

def rig_frequency():
    with socket.create_connection(("127.0.0.1", 4532), timeout=.4) as conn:
        conn.sendall(b"f\n")
        with conn.makefile("rb") as stream:
            line = stream.readline(32)
        if not line.endswith(b"\n") or not line.strip().isdigit() or int(line) <= 0:
            raise ValueError("No frequency from rigctld")
        return int(line) // 1000


class TuneLight:
    """Watch the 2K-FA's TUNE lamp briefly after an acknowledged key."""
    def __init__(self, updates):
        self.updates = updates
        self.until = 0
        self.lit = False

    def start(self):
        self.until = time.monotonic() + 2
        self.lit = False

    def observe(self, port, status):
        if not self.until:
            return
        now = time.monotonic()
        if status[0] != "2K-FA" or status[-1] != "N / N":
            note = f"Check amp • warning / alarm {status[-1]}"
        elif now >= self.until:
            note = ("Check the amp • LED monitoring ended" if self.lit
                    else "TUNE light not seen • check the amp and SET → TUN ANT")
        else:
            try:
                lit = read_lcd(port).tune_lit
            except ValueError:
                note = "TUNE light unavailable • check the physical panel"
            else:
                if lit:
                    if not self.lit:
                        self.until = now + 30
                        self.lit = True
                        self.updates.put((True, "TUNE light ON"))
                    return
                if not self.lit:
                    return
                note = "TUNE light went out • check the result on the amp"
        self.until = 0
        self.lit = False
        self.updates.put((False, note))


def poll(stop, events, endpoint, controls, lights):
    port = None
    try:
        if endpoint:
            port = open_endpoint(endpoint)
            if isinstance(port, LegacyPort):
                port.stop = stop
        due = time.monotonic()
        lcd_seen = False
        lamp = TuneLight(lights)
        while not stop.is_set():
            if endpoint:
                # Keep one serial owner. A click wakes the worker between polls.
                try:
                    command = controls.get(timeout=max(0, due-time.monotonic()))
                except queue.Empty:
                    command = None
                if stop.is_set():
                    return
                if command:
                    action, argument, cancelled, expected, physical = command
                    if action == "lcd":
                        if not cancelled.is_set():
                            try:
                                screen = read_lcd(port)
                                lcd_seen = True
                            except ValueError:
                                screen = None  # Status-only devices still work.
                            argument.put((time.monotonic(), screen))
                        continue
                    try:
                        value, note = perform_control(port, action, stop, argument,
                                                      cancelled=cancelled, model=expected[0],
                                                      expected_tune=tune_context(expected),
                                                      standby_first=action == "tune" and expected[1] == "Operate",
                                                      check_home=action == "tune" and not physical and
                                                                 (lcd_seen or panel_tune_case(expected)),
                                                      panel_key=action == "tune" and panel_tune_case(expected),
                                                      on_tune_ack=lamp.start)
                    except (ValueError, OSError) as exc:
                        # The key may have reached the amplifier. Never resend.
                        if endpoint.trace is not None:
                            endpoint.trace.record("COMMAND ERROR", str(exc))
                        events.put((time.monotonic(), None,
                                    "Command outcome uncertain: " + str(exc), True))
                        return
                    events.put((time.monotonic(), value, note, True))
                    if value is None:
                        return
                    due = time.monotonic() + POLL_INTERVAL
                else:
                    started = time.monotonic()
                    value = read_status(port)
                    events.put((time.monotonic(), value, "", False))
                    due = max(started + POLL_INTERVAL, time.monotonic() + .02)
                if not stop.is_set():
                    lamp.observe(port, value)
            else:
                try:
                    value = rig_frequency()
                    events.put((time.monotonic(), value, "", False))
                except (ValueError, OSError) as exc:
                    events.put((time.monotonic(), None, str(exc), False))
                stop.wait(.4)
    except (ImportError, OSError, ValueError) as exc:
        if endpoint and endpoint.trace is not None:
            endpoint.trace.record("ERROR", str(exc))
        events.put((time.monotonic(), None, str(exc), False))
    finally:
        if port:
            try:
                port.close()
            except (OSError, ValueError) as exc:
                if endpoint and endpoint.trace is not None:
                    endpoint.trace.record("CLOSE ERROR", str(exc))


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
    def __init__(self, notebook):
        panel = self.panel = ttk.Frame(notebook, padding=12)
        notebook.add(panel, text="Live amplifier")
        self.feeds = {}
        self.rows = []
        self.model = self.family = ""
        self.last_match = None
        self.retired = []
        self.endpoint = None
        self.legacy_trace = None
        self.latest = None
        self.pending = None
        self.backlight_result = ""
        self.tune_lit = False
        self.menu = None
        self.controls = {}
        self.samples = MeterSamples()
        self.animation = None
        self.motion_context = None
        self.demo_start = self.demo_due = None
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
        ttk.Button(bar, text="App settings", style="Chrome.TButton", width=0,
                   command=self.open_settings).pack(side="right", padx=6)
        self.menu_button = ttk.Button(bar, text="Amp menu", style="Accent.TButton", width=0,
                                      command=self.open_menu, state="disabled")
        self.menu_button.pack(side="right")
        self.tune_hint = ttk.Label(bar, text="", style="Small.TLabel")
        self.tune_hint.pack(side="right", padx=12)
        face = ttk.Frame(panel, style="Face.TFrame", padding=6)
        face.pack(fill="x")
        # Keep indices aligned with the wire data, including the unused field 11.
        self.values = {}
        self.readout_titles = {}
        for i, title in enumerate(("EXPERT", "MODE", "RX / TX", "BAND ID", "OUT W", "LEVEL",
                                   "INPUT", "TX ANT", "BANK", "ATU", "ATU SWR", None,
                                   "PA V", "PA A", "TEMP", "WARN / ALARM")):
            if title is None:
                continue
            col, row = i % 8, i // 8
            span = 2 if i == 10 else 1
            face.columnconfigure(col, weight=1, uniform="readout")
            self.readout_titles[i] = ttk.Label(face, text=title, anchor="center", style="Meter.TLabel")
            self.readout_titles[i].grid(row=row*2, column=col, columnspan=span, sticky="ew", pady=(5, 0))
            value = ttk.Label(face, text=EMPTY, width=1, anchor="center", style="Value.TLabel")
            value.grid(row=row*2+1, column=col, columnspan=span, sticky="ew", pady=(0, 5))
            self.values[i] = value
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
            ("tune", "TUNE", "Accent.TButton"),
        )
        for index, (action, label, style) in enumerate(keys):
            self.add_control(commands, action, label, style, index // 8, index % 8)
        self.vendor_buttons = []
        for col, name in enumerate(("AUX 1 (SPE)", "AUX 2 (SPE)"), 6):
            button = ttk.Button(commands, text=name, width=0, command=self.open_web)
            button.grid(row=1, column=col, sticky="ew", padx=2, pady=2)
            button.state(["disabled"])
            self.vendor_buttons.append(button)
        self.control_note = ttk.Label(panel, text="Connect for controls • TUNE uses the amp connection. AUX opens the SPE LAN web panel.",
                                      style="Small.TLabel")
        self.control_note.pack(fill="x", pady=(0, 3))

        # Build the settings once; hiding the window doesn't discard preferences,
        # the loaded segment table, or a running local radio frequency feed.
        self.settings = tk.Toplevel(panel)
        self.settings.withdraw()
        self.settings.title("Live amplifier settings")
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
        options = self.front_panel_tab = ttk.Frame(self.settings_tabs, padding=14)
        self.segments = ttk.Frame(self.settings_tabs, padding=8)
        self.settings_tabs.add(self.connection_tab, text="Connection")
        self.settings_tabs.add(options, text="Front panel")
        self.settings_tabs.add(self.segments, text="ATU / filter segments")
        fields = self.connection_tab
        fields.columnconfigure(1, weight=1)
        ttk.Label(fields, text="Connection type").grid(row=0, column=0, sticky="w", padx=(0, 18), pady=8)
        self.transport = ttk.Combobox(fields, values=("USB / serial", "Original 1K-FA RS-232", "SPE LAN-UNIT"),
                                      state="readonly", width=28)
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
        self.legacy_mode_label = ttk.Label(fields, text="Original 1K-FA receive mode")
        self.legacy_mode_label.grid(row=5, column=0, sticky="w", pady=5, padx=(0, 18))
        self.legacy_mode = ttk.Combobox(fields, values=LEGACY_MODES, state="readonly", width=30)
        self.legacy_mode.set(LEGACY_MODES[0])
        self.legacy_mode.grid(row=5, column=1, sticky="w")
        self.legacy_mode_label.grid_remove()
        self.legacy_mode.grid_remove()
        self.export_serial_log = ttk.Button(fields, text="Export RS-232 diagnostic report…",
                                            command=self.export_legacy_report, state="disabled")
        self.export_serial_log.grid(row=6, column=0, columnspan=2, sticky="w", pady=8)
        options.columnconfigure(1, weight=1)
        self.meter_demo = tk.BooleanVar(value=False)
        self.temp_scale = ttk.Combobox(options, state="readonly", width=15,
                                      values=TEMP_SCALES)
        self.temp_scale.set(self.appearance.temp_scale)
        self.temp_scale.bind("<<ComboboxSelected>>", self.change_display)
        self.rf_mode = ttk.Combobox(options, values=RF_MODES,
                                    state="readonly", width=26)
        self.rf_mode.set(self.appearance.rf_mode)
        self.rf_mode.bind("<<ComboboxSelected>>", self.change_display)
        self.motion = ttk.Combobox(options, values=tuple(FRAME_RATES), state="readonly", width=26)
        self.motion.set(self.appearance.motion)
        self.motion.bind("<<ComboboxSelected>>", self.change_display)
        self.return_time = ttk.Combobox(options, values=tuple(RETURN_TIMES), state="readonly", width=26)
        self.return_time.set(self.appearance.return_time)
        if not FRAME_RATES[self.appearance.motion]:
            self.return_time.configure(state="disabled")
        self.return_time.bind("<<ComboboxSelected>>", self.change_display)
        self.meter_layout = ttk.Combobox(options, values=("Analogue", "Segmented bars"),
                                         state="readonly", width=18)
        self.meter_layout.set(self.appearance.layout)
        self.meter_layout.bind("<<ComboboxSelected>>", self.change_meter_layout)
        for row, (label, widget) in enumerate((("Meter layout", self.meter_layout),
                                             ("Meter motion", self.motion),
                                             ("Return after TX", self.return_time),
                                             ("RF display mode", self.rf_mode),
                                             ("Temperature scale", self.temp_scale))):
            ttk.Label(options, text=label).grid(row=row, column=0, sticky="w", padx=(0, 16), pady=4)
            widget.grid(row=row, column=1, sticky="w", pady=4)
        self.demo_button = ttk.Checkbutton(options, text="Preview meters (offline only)",
                                           variable=self.meter_demo, command=self.refresh_meters)
        self.demo_button.grid(row=5, column=0, columnspan=2, sticky="w", pady=5)
        ttk.Button(options, text="Colours, background and needle drag…",
                   command=self.open_appearance).grid(row=6, column=0, columnspan=2, sticky="w", pady=4)
        lights = ttk.Frame(options)
        lights.grid(row=7, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Label(lights, text="Amplifier LCD").grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.add_control(lights, "light_on", "Light on", "TButton", 0, 1)
        self.add_control(lights, "light_off", "Light off", "TButton", 0, 2)
        self.backlight_menu = ttk.Button(lights, text="Amp menu…", width=0,
                                         command=self.open_backlight_menu, state="disabled")
        self.backlight_menu.grid(row=0, column=3, padx=(10, 2), pady=2)
        self.backlight_note = ttk.Label(options, text="Connect in RX to control the amplifier LCD.",
                                        style="Small.TLabel", wraplength=640)
        self.backlight_note.grid(row=8, column=0, columnspan=2, sticky="w", pady=(2, 6))
        ttk.Label(options, text="AVG and sample peak use the last three seconds of TX telemetry. "
                  "PEP proxy is not measured RF PEP.", style="Small.TLabel",
                  wraplength=640).grid(row=9, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Label(options, text="Return after TX affects only the needles and bars. Instant motion disables the return effect.",
                  style="Small.TLabel", wraplength=640).grid(row=10, column=0, columnspan=2, sticky="w", pady=4)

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
        # RF spans the first two columns. ATU sits above temperature.
        positions = ((0, 0, 2), (0, 2, 1), (1, 0, 1), (1, 1, 1), (1, 2, 1))
        for index, reading in enumerate(meter_readings(None)):
            r, c, span = positions[index]
            meter_grid.rowconfigure(r, weight=1, uniform="meter_row")
            meter_grid.columnconfigure(c, weight=1, uniform="meter_col")
            meter = AnalogueMeter(meter_grid, reading, index=index)
            meter.set_appearance(self.appearance, self.wallpaper)
            meter.grid(row=r, column=c, columnspan=span, sticky="nsew", padx=3, pady=3)
            self.meters.append(meter)
        # Resizing one card can change the shared wallpaper crop on other cards.
        self.meter_grid.bind("<Configure>", self.redraw_wallpaper)
        # Tk 8.6 on Windows can retain pixels underneath the newly exposed
        # gaps between controls after a resize. Repaint the frames once idle.
        self.repaint = None
        self.chrome = (panel, bar, face, commands, self.front_panel, meter_tools, meter_grid)
        if panel.tk.call("tk", "windowingsystem") == "win32":
            panel.bind("<Configure>", self.resize_dashboard)
            # A spanning meter may get its final size after the panel's first
            # idle repaint. Refresh the exposed gaps again after that layout.
            for meter in self.meters:
                meter.bind("<Configure>", self.resize_dashboard, add="+")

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

    def open_menu(self):
        if self.menu is not None:
            self.menu.lift()
        elif (self.latest and self.latest[0] not in (LEGACY_MODEL, "1.0K-Taurus")
              and "amp" in self.feeds and not self.pending):
            self.menu = AmpMenu(self)
            self.refresh_controls()

    def open_backlight_menu(self):
        # Only open the viewer. Never walk a series of SET keys blindly.
        if not self.latest or self.latest[2] != "RX" or self.pending or "amp" not in self.feeds:
            return
        self.close_settings()
        self.open_menu()
        if self.menu and self.latest[0] == "2K-FA":
            self.menu.feedback.configure(text="In Standby RX, use SET → DISPLAY to check the LCD backlight and contrast.")

    def open_settings(self, tab=None):
        if tab is not None:
            self.settings_tabs.select(tab)
        # Bind to a mapped owner, not the withdrawn intro window.
        owner = self.panel.winfo_toplevel()
        owner.update_idletasks()
        self.settings.transient(owner)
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
        legacy = self.transport.get() == "Original 1K-FA RS-232"
        if legacy:
            self.legacy_mode_label.grid()
            self.legacy_mode.grid()
        else:
            self.legacy_mode_label.grid_remove()
            self.legacy_mode.grid_remove()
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
            if self.transport.get() == "Original 1K-FA RS-232":
                self.connection_hint.configure(text="Original 1K-FA only: 9600 baud, 8N1. Use a data-only RS-232 cable with DTR (pin 4) disconnected. Turn the amplifier on manually. Auto tries polling, then continuous monitoring. Stream mode is read-only. Export a diagnostic report even if the connection fails.")
            else:
                self.connection_hint.configure(text=serial_hint)
            self.browser.grid_remove()
        self.refresh_vendor_buttons()

    def export_legacy_report(self):
        if self.legacy_trace is None:
            return
        path = filedialog.asksaveasfilename(parent=self.settings,
                    title="Save RS-232 diagnostic report",
                    initialfile="AmpSuite-v5.0-Alpha-RS232.txt",
                    defaultextension=".txt", filetypes=[("Text report", "*.txt")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as report:
                report.write(self.legacy_trace.report())
        except OSError as exc:
            messagebox.showerror("Diagnostic report", str(exc), parent=self.settings)
        else:
            messagebox.showinfo("Diagnostic report", "Report saved locally. Review it before sharing.", parent=self.settings)

    def refresh_vendor_buttons(self):
        available = (self.transport.get() == "SPE LAN-UNIT"
                     and "amp" not in self.feeds and not self.retired)
        self.browser.state(["!disabled"] if available else ["disabled"])
        for button in self.vendor_buttons:
            button.state(["!disabled"] if available else ["disabled"])

    def open_web(self):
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
        # At most one pending key and one LCD read.
        stop, events, commands = threading.Event(), queue.SimpleQueue(), queue.Queue(maxsize=2)
        lights = queue.SimpleQueue()
        worker = threading.Thread(target=poll, args=(stop, events, endpoint, commands, lights), daemon=True)
        self.feeds[key] = {"stop": stop, "events": events, "commands": commands,
                           "lights": lights, "stamp": time.monotonic(), "thread": worker}
        worker.start()

    def stop_feed(self, key):
        feed = self.feeds.pop(key, None)
        if feed:
            feed["stop"].set()
            if key == "amp":
                self.retired.append(feed["thread"])

    def disconnected(self, message):
        self.tune_lit = False
        self.stop_feed("amp")
        if self.menu is not None:
            self.menu.close()
        self.endpoint = None
        self.pending = None
        self.backlight_result = ""
        self.transport.configure(state="readonly")
        self.legacy_mode.configure(state="readonly")
        self.port.configure(state="normal")
        self.address.configure(state="normal")
        self.connect.configure(text="Connect")
        self.refresh_vendor_buttons()
        self.display(None, message)
        if message.startswith("Command outcome uncertain"):
            self.backlight_note.configure(text=message + " • reconnect to check status", foreground="#FFB84D")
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
                legacy = self.transport.get() == "Original 1K-FA RS-232"
                if legacy and not messagebox.askyesno("Original 1K-FA • experimental",
                        "Confirm the connected amplifier is an original 1K-FA, manually powered on and in Standby RX. "
                        "Use a data-only RS-232 cable with its DTR (pin 4) disconnected. DTR can control power. "
                        "Some serial adapters assert it when opened. Close Expert Console first.\n\n"
                        "Connect for monitoring and limited basic controls?", parent=self.panel, default="no"):
                    return
                if legacy:
                    mode = self.legacy_mode.get()
                    self.legacy_trace = LegacyTrace(device, mode)
                    self.export_serial_log.configure(state="normal")
                    endpoint = Endpoint("LEGACY", device, mode, self.legacy_trace)
                else:
                    endpoint = Endpoint("USB", device)
        except ValueError as exc:
            self.status.configure(text="Connection setup required")
            self.connection_error.configure(text=str(exc))
            self.open_settings(self.connection_tab)
            return
        self.connection_error.configure(text="")
        self.meter_demo.set(False)
        self.endpoint = endpoint
        self.start_feed("amp", endpoint)
        self.connect.configure(text="Disconnect")
        self.transport.configure(state="disabled")
        self.legacy_mode.configure(state="disabled")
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

    def legacy_streaming(self):
        return bool(self.endpoint and self.endpoint.trace is not None and self.endpoint.trace.streaming)

    def refresh_controls(self):
        ready = "amp" in self.feeds and not self.pending and self.latest is not None and not self.legacy_streaming()
        if not self.latest:
            hint = ""
        elif self.tune_lit:
            hint = "●  TUNE light ON"
        elif self.pending:
            hint = "Waiting for amp"
        else:
            reason = self.auto_tune_reason()
            if reason:
                hint = "TUNE • " + reason
            elif panel_tune_case(self.latest):
                hint = f"TUNE • confirm ANT {self.latest[7]}t on the panel"
            elif self.latest[1] == "Operate":
                hint = "TUNE • confirm Standby first"
            else:
                hint = "TUNE ready"
        self.tune_hint.configure(text=hint, foreground="#4DD87A" if hint == "TUNE ready" else "#FFB84D")
        restricted = bool(self.latest and self.latest[0] in (LEGACY_MODEL, "1.0K-Taurus"))
        self.menu_button.state(["!disabled"] if ready and not restricted else ["disabled"])
        self.backlight_menu.state(["!disabled"] if ready and not restricted and self.latest[2] == "RX" else ["disabled"])
        if not self.latest or "amp" not in self.feeds:
            light = "Connect in RX to control the amplifier LCD."
        elif restricted:
            light = "LCD and TUNE controls require model-specific hardware validation."
        elif self.latest[2] != "RX":
            light = "Return to RX to control the amplifier LCD."
        elif self.pending in BACKLIGHT_KEYS:
            light = "Requesting LCD " + ("ON…" if self.pending == "light_on" else "OFF…")
        elif self.pending:
            light = "Waiting for the amplifier…"
        else:
            light = self.backlight_result or "Ready to control the amplifier LCD."
            if self.latest[0] == "2K-FA":
                light += "  Brightness and contrast • Amp menu → SET → DISPLAY"
        self.backlight_note.configure(text=light, foreground="#FFB84D" if "unconfirmed" in light else "#A7EAF3")
        for action, button in self.controls.items():
            if action == "tune":
                # This opens a checked workflow. Only the worker can send the key.
                enabled = ready and not restricted and self.latest[2] == "RX" and not self.tune_lit
            else:
                enabled = (ready and (self.menu is None or action in MENU_INDEPENDENT)
                           and control_allowed(action, self.latest))
            button.state(["!disabled"] if enabled else ["disabled"])

    def auto_tune_reason(self):
        reason = tune_block_reason(self.latest, offer_standby=True, panel_key=True)
        if not reason and self.menu is not None and not self.menu.physical.get():
            if self.menu.failed:
                return "Check the physical LCD"
            if self.menu.last_frame is None or time.monotonic()-self.menu.last_frame > 1:
                return "Waiting for the amp LCD"
            if self.menu.screen and self.menu.screen.tune_lit:
                return "TUNE light already on"
            if not normal_display(self.menu.screen):
                return "Exit SET on the amp first"
        return reason

    def auto_tune(self):
        session = self.feeds.get("amp")
        expected, menu = self.latest, self.menu
        if not session or self.pending or self.tune_lit or not expected or expected[2] != "RX":
            return
        parent = menu or self.panel
        reason = self.auto_tune_reason()
        if reason:
            if expected[9] == "Bypass":
                help_text = ("The internal ATU is bypassed. To use it, choose Amp menu → SET → ANTENNA, "
                             "highlight this band and antenna, then use Bypass. Save and exit SET.\n\n"
                             "Leave bypass on if using an external tuner.")
            elif expected[9] == "Tunable" and not panel_tune_case(expected):
                help_text = "The amp excludes its internal ATU for a tunable antenna. Check the antenna assignment."
            elif menu is not None and not tune_block_reason(expected, offer_standby=True, panel_key=True):
                help_text = ("Exit setup or Manual Tune on the amplifier and return to its normal display. "
                             "If the mirror is unavailable, check the amp’s own LCD and select the physical LCD option.")
            else:
                help_text = "Verify the selected TX antenna, internal ATU and any warnings on the amplifier."
            messagebox.showinfo("Front-panel TUNE", f"{reason}\n\n{help_text}\n\nNo key sent.", parent=parent)
            return
        physical = bool(menu and menu.physical.get())
        transition = ("Switch to Standby, verify it, then send one TUNE key? The amp will stay in Standby."
                      if expected[1] == "Operate" else "Send one TUNE key in Standby?")
        antenna_check = (f"The amp reports ANT {expected[7]}t. Only continue if this is a normal antenna "
                         "and the physical TUNE key works here. For a motorised antenna, cancel and "
                         "check SET → TUN ANT.\n\n" if panel_tune_case(expected) else "")
        question = (f"{expected[0]}  •  Input {expected[6]}  •  Band ID {expected[3]}  •  ANT {expected[7]}\n\n"
                    f"{antenna_check}"
                    "Check the amp is on its normal display, outside SET and Manual Tune. "
                    "Confirm the correct antenna and no other tuner in use.\n\n"
                    f"{transition}\n\nYou control PTT. Check the amp’s TUNE indicator first.")
        if not messagebox.askyesno("Front-panel TUNE", question, parent=parent, default="no"):
            return
        if self.feeds.get("amp") is not session or self.menu is not menu:
            return
        if (self.pending or self.tune_lit or self.auto_tune_reason() or self.latest[1] != expected[1]
                or tune_context(self.latest) != tune_context(expected)
                or (menu and menu.physical.get() != physical)):
            target = menu.feedback if menu else self.control_note
            target.configure(text="Amplifier state changed • no key sent")
            return
        return self.queue_control("tune", session, expected, menu, physical)

    def request_control(self, action, menu=None):
        if action == "tune":
            return self.auto_tune()
        if self.legacy_streaming() or self.pending or not control_allowed(action, self.latest) or "amp" not in self.feeds:
            return
        if self.menu is not menu and action not in MENU_INDEPENDENT:
            return
        session = self.feeds["amp"]
        expected = self.latest
        if action == "atu_bypass":
            if menu is None or not menu.can_bypass():
                return
            page = menu.screen
            question = ("Confirm the amp is on SET → ANTENNA and the correct slot is highlighted.\n\n"
                        "TUNE toggles the b marker for that slot. Keep the internal ATU bypassed "
                        "if you use an external tuner.\n\nSend one TUNE key?")
            if not messagebox.askyesno("TUNE • antenna bypass", question, parent=menu, default="no"):
                return
            if (self.feeds.get("amp") is not session or self.menu is not menu or not self.latest
                    or tune_context(self.latest) != tune_context(expected)
                    or (menu and (not menu.can_bypass() or menu.screen != page))):
                if self.feeds.get("amp") is session:
                    target = menu.feedback if menu is not None and self.menu is menu else self.control_note
                    target.configure(text="Tuning selection changed • no key sent")
                return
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
        return self.queue_control(action, session, expected, menu)

    def queue_control(self, action, session, expected, menu, physical=False):
        try:
            session["commands"].put_nowait((action, time.monotonic()+2.0,
                                             menu.cancelled if menu else None, expected, physical))
        except queue.Full:
            return
        self.pending = action
        if menu is not None and action == "tune":
            menu.feedback.configure(text="Waiting for TUNE acknowledgement…")
        self.control_note.configure(text="Waiting for acknowledgment…")
        self.refresh_controls()
        return True

    def resize_dashboard(self, *_):
        if self.repaint is None:
            self.repaint = self.panel.after_idle(self.repaint_dashboard)

    def repaint_dashboard(self):
        self.repaint = None
        for frame in self.chrome:
            frame.event_generate("<Expose>")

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
        self.change_display()

    def change_display(self, *_):
        self.appearance.motion = self.motion.get()
        self.appearance.return_time = self.return_time.get()
        self.return_time.configure(state="readonly" if FRAME_RATES[self.appearance.motion] else "disabled")
        self.appearance.rf_mode = self.rf_mode.get()
        self.appearance.temp_scale = self.temp_scale.get()
        self.refresh_meters()
        try:
            save_appearance(self.appearance)
        except OSError:
            self.control_note.configure(text="Appearance applied • preferences could not be saved")

    def animate(self):
        self.animation = None
        now = time.perf_counter()
        moving = False
        for meter in self.meters:
            if meter.advance(now):
                moving = True
        fps = FRAME_RATES[self.appearance.motion]
        if moving and fps:
            # Schedule by absolute time so render time and Windows timer
            # rounding don't get added to every frame.
            self.next_frame = max(self.next_frame + 1/fps, now)
            self.schedule_frame()

    def schedule_frame(self):
        delay = max(1, int((self.next_frame-time.perf_counter()) * 1000))
        self.animation = self.panel.after(delay, self.animate)

    def refresh_meters(self, *_):
        now = time.monotonic()
        connected = "amp" in self.feeds or self.endpoint is not None
        if connected or self.latest:
            self.meter_demo.set(False)
            self.demo_button.state(["disabled"])
        else:
            self.demo_button.state(["!disabled"])
        demo = self.meter_demo.get() and not connected and self.latest is None
        source = self.latest
        if demo:
            if self.demo_start is None:
                self.demo_start = now
            # Offline preview stays out of the live sample history and controls.
            wave = math.sin((now-self.demo_start)*2.4)
            source = list(DEMO_STATUS)
            source[4] = str(round(730 + 340*wave))
            source[10] = 1.28+.18*wave
            source[12:15] = (48.1+2*wave, 24+10*wave, 42+5*wave)
            self.demo_due = now + POLL_INTERVAL
        else:
            self.demo_start = self.demo_due = None
        if demo:
            caption, color = "DEMO • Simulated readings (offline)", "#FFB84D"
        elif source:
            caption = f"{source[0]}  /  {source[1]}  /  {source[2]}"
            color = "#FF4D4D" if source[2] == "TX" else "#4DD87A"
        else:
            caption, color = ("WAITING FOR STATUS" if connected else "AMPLIFIER OFFLINE"), "#8EA8C0"
        self.meter_status.configure(text=caption, foreground=color)
        readings = list(meter_readings(source, self.temp_scale.get()))
        if demo:
            avg, peak = 675.0, 1080.0
            peaks = [1.08, 1.48, 51, 35, 48]
        else:
            avg, peak = self.samples.values(now)
            peaks = self.samples.peaks(now)
        self.stats_label.configure(text=(f"AVG {avg:,.0f} W  •  Sample peak {peak:,.0f} W"
                                         if avg is not None and peak is not None else "AVG —   •   Sample peak —"))
        mode = self.rf_mode.get()
        if source and source[2]=="TX" and mode!="Instant":
            selected = avg if mode.startswith("AVG") else peak
            title = "RF OUTPUT • AVG" if mode.startswith("AVG") else "RF OUTPUT • PEP PROXY"
            readings[0] = rf_reading(source, selected, title, "No samples")
        fps = FRAME_RATES[self.appearance.motion]
        duration = RETURN_TIMES[self.appearance.return_time]
        previous = self.motion_context
        context = (demo, tuple(source[:3]), source[-1], self.temp_scale.get(), mode, duration) if source else None
        smooth = bool(fps and source and source[-1] == "N / N" and context == previous)
        # Only a genuine TX → RX transition starts the return. Repeated RX
        # frames keep it running. A new TX, alarm or disconnect cancels it.
        dropping = (fps and source and previous and not demo and not previous[0]
                    and source[0] == previous[1][0] and source[-1] == previous[2] == "N / N"
                    and previous[1][2] == "TX" and source[2] == "RX")
        self.motion_context = context
        clock = time.perf_counter()
        for i, (meter, reading) in enumerate(zip(self.meters, readings)):
            drag = peaks[i] if self.appearance.show_trail else None
            meter.set_reading(reading, drag if reading.value is not None else None,
                              animate=smooth, now=clock,
                              return_seconds=duration if dropping and i < len(readings)-1 else 0)
        if not any(meter.motion for meter in self.meters):
            if self.animation is not None:
                self.panel.after_cancel(self.animation)
                self.animation = None
        elif self.animation is None:
            self.next_frame = clock + 1/fps
            self.schedule_frame()

    def display(self, data, error, observed_at=None):
        stamp = time.monotonic() if observed_at is None else observed_at
        self.samples.add(data, meter_readings(data, self.temp_scale.get()), stamp)
        self.latest = data
        connected_label = "Connected • legacy stream (monitor only)" if self.legacy_streaming() else "Connected"
        if self.endpoint and self.endpoint.trace is not None and self.endpoint.trace.protocol_family:
            connected_label += " • " + self.endpoint.trace.protocol_family
        self.status.configure(text=error or (connected_label if self.endpoint else "Offline"))
        self.refresh_controls()
        self.model = data[0] if data else ""
        self.refresh_meters()
        legacy = bool(data and data[0] == LEGACY_MODEL)
        self.readout_titles[4].configure(text="DRIVE W" if legacy and data[1]=="Standby" else "OUT W")
        self.readout_titles[10].configure(text="SWR (STBY)" if legacy else "ATU SWR")
        self.readout_titles[14].configure(text="TEMP °C" if legacy else "TEMP")
        for i, label in self.values.items():
            val = data[i] if data else EMPTY
            if i == 5 and legacy:
                val = {"H": "FULL", "L": "HALF"}.get(val,val)
            if i == 5 and data and data[0] == "2K-FA":
                val = {"H": "MAX", "M": "MID", "L": "LOW"}.get(val, val)
            if i == 7 and panel_tune_case(data):
                val += "t"
            color = "#00B4D8"
            if i == 2 and data:
                color = "#FF4D4D" if val == "TX" else "#4DD87A"
            if i == 15 and data and val != "N / N":
                color = "#FFB84D"
            label.configure(text=val, foreground=color)
        self.lookup()

    def tick(self):
        if self.retired:
            self.retired = [worker for worker in self.retired if worker.is_alive()]
            self.refresh_vendor_buttons()
        for key, feed in list(self.feeds.items()):
            result = None
            while not feed["events"].empty():
                if key == "amp" and result is not None and result[1] is not None:
                    self.samples.add(result[1],meter_readings(result[1],self.temp_scale.get()),result[0])
                result = feed["events"].get()
                if result[3] and key == "amp":
                    action, self.pending = self.pending, None
                    self.control_note.configure(text=result[2])
                    if action in BACKLIGHT_KEYS:
                        self.backlight_result = result[2]
                    elif self.menu is not None and result[1] is not None:
                        self.menu.completed(result[2])
            if key == "amp":
                while not feed["lights"].empty():
                    self.tune_lit, note = feed["lights"].get_nowait()
                    self.control_note.configure(text=note)
                    if self.menu is not None:
                        self.menu.feedback.configure(text=note)
                    self.refresh_controls()
            if result:
                stamp, data, error, command_result = result
                feed["stamp"] = stamp if data is not None else None
                if key == "amp" and data is None:
                    if self.endpoint and self.endpoint.transport == "LEGACY":
                        self.connection_error.configure(text=error + " • Export the RS-232 diagnostic report.")
                    self.disconnected(error)
                    continue
                if command_result:
                    error = ""
                elif key == "amp" and self.control_note.cget("text").startswith(("Connect for controls", "Controls disabled", "Connecting")):
                    self.control_note.configure(text="Legacy stream: monitoring only • export an RS-232 diagnostic report."
                                                if self.legacy_streaming() else
                                                "Amp menu opens SET and navigation keys • use standby RX with no warnings or alarms.")
            elif feed["stamp"] and time.monotonic()-feed["stamp"] > (
                    STARTUP_TIMEOUT if key == "amp" and self.endpoint and self.endpoint.transport == "LEGACY"
                    and self.latest is None else 1.5 if key == "amp" and self.endpoint
                    and self.endpoint.transport == "LEGACY" else 3):
                if key == "amp":
                    if self.endpoint and self.endpoint.trace is not None:
                        self.endpoint.trace.record("ERROR", "Status lost • reconnect manually")
                        self.connection_error.configure(text="Status lost • Export the RS-232 diagnostic report.")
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
        if self.menu is not None:
            self.menu.update_panel()
        if self.demo_due is not None and time.monotonic() >= self.demo_due:
            self.refresh_meters()
        self.timer = self.panel.after(25 if self.feeds or self.demo_due is not None else 100, self.tick)

    def shutdown(self, event):
        if event.widget == self.panel:
            if self.repaint is not None:
                self.panel.after_cancel(self.repaint)
            if self.animation is not None:
                self.panel.after_cancel(self.animation)
            if hasattr(self, "timer"):
                self.panel.after_cancel(self.timer)
            for feed in self.feeds.values():
                feed["stop"].set()

