"""Operator-driven SPE setup keypad and optional read-only LCD text mirror."""
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk

from amp_connection import control_allowed
from platform_ui import ui_font


class AmpMenu(tk.Toplevel):
    """One panel belongs to one connected session. Only clicks send keys."""
    def __init__(self, monitor):
        super().__init__(monitor.panel)
        self.withdraw()
        self.monitor = monitor
        self.session = monitor.feeds["amp"]
        self.cancelled = threading.Event()
        self.replies = None
        self.next_request = 0
        self.last_frame = None
        self.screen = None
        self.failed = False
        self.last_state = None
        self.title("AmpSuite  /  Amplifier menu")
        self.transient(monitor.panel.winfo_toplevel())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", self.close)
        self.resizable(False, False)
        pane = ttk.Frame(self, padding=18)
        pane.pack(fill="both", expand=True)
        top = ttk.Frame(pane)
        top.pack(fill="x", pady=(0, 10))
        self.heading = ttk.Label(top, style="Guide.TLabel")
        self.heading.pack(side="left")
        self.state_label = ttk.Label(top, style="Small.TLabel")
        self.state_label.pack(side="right")
        self.lcd = tk.Text(pane, width=41, height=8, wrap="none", padx=17, pady=12,
                           spacing1=2, spacing3=2, font=ui_font(16, mono=True, bold=True),
                           fg="#A7EAF3", bg="#081722", state="disabled", takefocus=False,
                           highlightthickness=1, highlightbackground="#345671",
                           borderwidth=0, cursor="arrow", exportselection=False)
        self.lcd.tag_configure("cursor", foreground="#071720", background="#54E2F2")
        self.lcd.pack(fill="x")
        self.feedback = ttk.Label(pane, style="Small.TLabel", width=1, anchor="w",
                                  text="Press SET to open setup. Use Prev and Next to select CAT or ANTENNA.")
        self.feedback.pack(fill="x", pady=(8, 6))
        buttons = ttk.Frame(pane)
        buttons.pack(fill="x")
        self.keys = {}
        for i, (action, title) in enumerate((("cat", "CAT info"), ("left", "◀  Prev"),
                                              ("set", "SET"), ("right", "Next  ▶"),
                                              ("display", "Display"), ("atu_bypass", "Bypass"))):
            buttons.columnconfigure(i, weight=1, uniform="key")
            key = ttk.Button(buttons, text=title, width=0, command=lambda a=action: self.press(a),
                             style="Accent.TButton" if action == "set" else "TButton")
            key.grid(row=0, column=i, padx=2, sticky="ew")
            self.keys[action] = key
        tuning = ttk.Frame(pane)
        tuning.pack(fill="x", pady=(10, 6))
        self.auto_tune = ttk.Button(tuning, text="TUNE", width=0, style="Accent.TButton",
                                    command=monitor.auto_tune)
        self.auto_tune.pack(side="right", padx=2)
        ttk.Label(tuning, text="TUNE sends the front-panel key. Exit SET first.\n"
                  "Bypass changes the b marker only in SET → ANTENNA.",
                  style="Small.TLabel", justify="left").pack(side="left")
        bottom = ttk.Frame(pane)
        bottom.pack(fill="x")
        self.physical = tk.BooleanVar(self, False)
        ttk.Checkbutton(bottom, text="I’m watching the amp’s own LCD", variable=self.physical,
                        command=self.reset_screen).pack(side="left")
        self.retry = ttk.Button(bottom, text="Read LCD", command=self.reset_screen, width=0)
        self.retry.pack(side="left", padx=8)
        ttk.Button(bottom, text="Close", style="Chrome.TButton", width=0,
                   command=self.close).pack(side="right")
        self.reset_screen()
        self.deiconify()
        self.lift()
        self.focus_set()

    def close(self, *_):
        self.cancelled.set()
        self.monitor.menu = None
        self.destroy()
        self.monitor.refresh_controls()

    def draw(self, screen=None, hint=""):
        self.screen = screen
        self.lcd.configure(state="normal", fg="#A7EAF3")
        self.lcd.delete("1.0", "end")
        if screen:
            self.lcd.insert("1.0", "\n".join(screen.lines))
            for row, start, end in screen.highlights:
                self.lcd.tag_add("cursor", f"{row+1}.{start}", f"{row+1}.{end}")
        else:
            self.lcd.insert("1.0", "\n\n\n" + hint.center(40))
        self.lcd.configure(state="disabled")

    def reset_screen(self, *, after_key=False):
        # A queued read from before a keystroke cannot paint over the new page.
        self.replies = self.last_frame = None
        self.next_request = time.monotonic()+.08 if after_key else 0
        self.failed = False
        if after_key and not self.physical.get():
            self.lcd.configure(fg="#738C99")
            self.lcd.tag_remove("cursor", "1.0", "end")
            self.screen = None
        else:
            self.draw(hint="Use the amplifier LCD" if self.physical.get() else "Reading amplifier LCD…")
        self.update_panel()

    def can_press(self):
        return (self.monitor.feeds.get("amp") is self.session and not self.cancelled.is_set()
                and not self.monitor.pending and control_allowed("set", self.monitor.latest)
                and (self.physical.get() or (self.last_frame is not None and
                                            time.monotonic() - self.last_frame <= 1.0)))

    def can_bypass(self):
        if not self.can_press():
            return False
        if self.physical.get():
            return True  # Operator confirms the physical page before dispatch.
        if not self.screen:
            return False
        title = self.screen.lines[0].strip(" ─").upper()
        return title.startswith(("SET ANTENNA", "SELECT ANTENNA", "ANTENNA "))

    def press(self, action):
        if action == "atu_bypass" and not self.can_bypass():
            return
        if self.can_press() and self.monitor.request_control(action, self):
            key = "TUNE" if action == "atu_bypass" else action.upper()
            self.feedback.configure(text=f"Sending {key}…")
            self.reset_screen(after_key=True)

    def completed(self, note):
        self.feedback.configure(text=note)
        self.reset_screen(after_key=True)

    def update_panel(self):
        status = self.monitor.latest
        now = time.monotonic()
        was_failed = self.failed
        if self.replies is not None:
            try:
                stamp, screen = self.replies.get_nowait()
            except queue.Empty:
                pass
            else:
                self.replies = None
                if screen is None or now-stamp > 1:
                    self.failed = True
                else:
                    self.last_frame = stamp
                    if screen != self.screen:
                        self.draw(screen)
        if self.last_frame is not None and now - self.last_frame > 1:
            self.failed = True
        if self.failed and not was_failed:
            self.last_frame = None
            self.draw(hint="LCD unavailable • use the amp display")
        if (not self.physical.get() and not self.failed and not self.monitor.pending
                and self.replies is None and now >= self.next_request and status):
            replies = queue.SimpleQueue()
            try:
                self.session["commands"].put_nowait(("lcd", replies, self.cancelled, status[0], False))
            except queue.Full:
                pass
            else:
                self.replies = replies
                self.next_request = now + .25
        heading = (f"Expert {status[0]}   /   {status[1]}   /   {status[2]}"
                   if status else "Amplifier disconnected")
        if not control_allowed("set", status):
            title = "Standby RX required" if not status or status[-1] == "N / N" else "Check warnings and alarms"
        elif self.physical.get():
            title = "Physical LCD"
        elif self.failed:
            title = "Check the physical LCD"
        else:
            title = "Live LCD" if self.last_frame is not None else "Reading LCD…"
        enabled = self.can_press()
        retry = not (self.physical.get() or self.monitor.pending or self.replies is not None)
        bypass = self.can_bypass()
        auto = bool(status and status[2] == "RX" and not self.monitor.pending and not self.monitor.tune_lit)
        state = (heading, title, enabled, retry, bypass, auto)
        if state == self.last_state:
            return
        self.last_state = state
        self.heading.configure(text=heading)
        self.state_label.configure(text=title)
        self.auto_tune.state(["!disabled"] if auto else ["disabled"])
        self.retry.state(["!disabled"] if retry else ["disabled"])
        for action, button in self.keys.items():
            available = bypass if action == "atu_bypass" else enabled
            button.state(["!disabled"] if available else ["disabled"])
