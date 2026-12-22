"""AmpSuite startup. Replay Craig's 15-second M9XDT animation without an external player."""
from io import BytesIO
import math
import time
import tkinter as tk
from pathlib import Path

from firmware_core import app_root
from platform_ui import ui_font

SECONDS = 15.0
FOOT = 54
DARK = "#08131f"
CYAN = "#41d8f5"


class Intro:
    def __init__(self, root, finished, *, asset=None):
        self.root, self.finished = root, finished
        self.asset = Path(asset) if asset else None
        self.window = self.timer = self.movie = self.photo = None
        self.result = None
        self.frames = 0

    def start(self):
        if self.window is not None or self.result is not None:
            return
        try:
            from PIL import Image
            if self.asset is not None:
                self.movie = Image.open(self.asset)
            else:
                # The four binary parts form one animated WebP. Playback is offline.
                assets = app_root() / "assets"
                movie = b"".join((assets / f"m9xdt.webp.{n:02}").read_bytes() for n in range(4))
                self.movie = Image.open(BytesIO(movie))
            if self.movie.size != (1024, 428) or self.movie.n_frames != 450:
                raise ValueError("Unexpected animation")
            sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            w = min(1024, sw - 36, (sh - FOOT - 52) * 1024 // 428)
            if w < 480:
                self.close("unavailable")
                return
            h = round(w * 428 / 1024)
            self.size = w, h
            win = self.window = tk.Toplevel(self.root, bg=DARK)
            win.withdraw()
            win.overrideredirect(True)
            win.title("M9XDT AmpSuite")
            win.geometry(f"{w}x{h+FOOT}+{(sw-w)//2}+{(sh-h-FOOT)//2}")
            win.protocol("WM_DELETE_WINDOW", self.skip)
            for key in ("<Escape>", "<Return>", "<space>", "<Button-1>"):
                win.bind(key, self.skip)
            self.photo = tk.PhotoImage(master=win, width=w, height=h)
            self.canvas = c = tk.Canvas(win, width=w, height=h+FOOT, bg=DARK, highlightthickness=0)
            c.pack()
            c.create_image(0, 0, anchor="nw", image=self.photo)
            c.create_rectangle(0, h, w, h+3, fill="#23394c", outline="")
            self.bar = c.create_rectangle(0, h, 0, h+3, fill=CYAN, outline="")
            self.meter = [c.create_line(18+4*i, h+28, 18+4*i, h+28, width=2, fill=CYAN)
                          for i in range(9)]
            c.create_text(66, h+28, text="M9XDT  AmpSuite", anchor="w",
                          fill="#e1f2fc", font=ui_font(12, semibold=True))
            if w >= 690:
                c.create_text(w//2, h+28, text="SPE EXPERT    /    AMPSUITE 4.8.3",
                              fill="#91abc1", font=ui_font(9, mono=True))
            c.create_text(w-18, h+28, text="Esc   /   Skip intro", anchor="e",
                          fill="#b2cce0", font=ui_font(10))
            self.started = time.monotonic()
            self._tick()
            if self.result is None:
                win.deiconify()
                win.lift()
                win.focus_force()
        except (OSError, ImportError, ValueError, AttributeError, RuntimeError, tk.TclError):
            self.close("unavailable")

    def _tick(self):
        self.timer = None
        if self.result is not None:
            return
        elapsed = time.monotonic() - self.started
        if elapsed >= SECONDS:
            self.close("complete")
            return
        try:
            w, h = self.size
            target = min(int(elapsed * 30), self.movie.n_frames - 1)
            self.movie.seek(target)
            frame = self.movie.convert("RGB")
            if frame.size != self.size:
                frame = frame.resize(self.size)
            # PPM uses the built-in Tk image loader on all three desktop platforms.
            raw = f"P6\n{w} {h}\n255\n".encode("ascii") + frame.tobytes()
            self.photo.configure(data=raw, format="PPM")
            self.canvas.coords(self.bar, 0, h, w*elapsed/SECONDS, h+3)
            for i, item in enumerate(self.meter):
                amp = 3 + (1 - abs(i-4)/5) * (7 + 4*math.sin(elapsed*10+i))
                self.canvas.coords(item, 18+4*i, h+28-amp, 18+4*i, h+28+amp)
            self.frames += 1
            remaining = self.started + (target+1)/30 - time.monotonic()
            self.timer = self.root.after(max(1, math.ceil(1000*remaining)), self._tick)
        except (OSError, ValueError, RuntimeError, EOFError, tk.TclError):
            self.close("unavailable")

    def skip(self, event=None):
        self.close("skipped")
        return "break"

    def close(self, reason):
        if self.result is not None:
            return
        self.result = reason
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None
        if self.movie is not None:
            self.movie.close()
            self.movie = None
        if self.window is not None:
            self.window.destroy()
            self.window = None
        self.photo = None
        self.finished(self)

