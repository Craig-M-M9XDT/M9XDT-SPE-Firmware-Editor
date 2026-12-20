"""Original FCC-themed analogue readouts; presentation only.

Every reading comes from an existing status field. Scales are display ranges,
not transmitter limits, warning thresholds, or amplifier control settings.
"""
from dataclasses import dataclass
import math
import tkinter as tk
from platform_ui import ui_font
from meter_appearance import mix, high_contrast
from meter_surface import render_surface, BACKGROUND


PANEL = "#142131"
EDGE = "#304050"
DIAL = "#1A2A3A"
MUTED = "#8EA8C0"
TEXT = "#C8D8E8"
CYAN = "#00B4D8"
AMBER = "#FFB84D"


@dataclass(frozen=True)
class MeterReading:
    title: str
    ticks: tuple
    value: float | None
    readout: str
    note: str = ""


def number(value):
    """A missing or invalid reading must never turn into a zero."""
    try:
        value = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def scaled_fraction(value, low, high):
    if value is None:
        return None
    return max(0.0, min(1.0, (value - low) / (high - low)))


def make_reading(title, ticks, value, unit="", decimals=0, *, missing="No reading", minimum=0):
    value = number(value)
    if value is None or (minimum is not None and value < minimum):
        return MeterReading(title, ticks, None, "—", missing)
    suffix = f" {unit}" if unit else ""
    note = "Outside scale" if value < ticks[0] or value > ticks[-1] else ""
    return MeterReading(title, ticks, value, f"{value:.{decimals}f}{suffix}", note)


def meter_readings(status, temperature_scale="As reported"):
    """Convert telemetry fields to display values without changing the data."""
    model = status[0] if status else ""
    tx = bool(status and status[2] == "TX")
    power_kw = number(status[4]) if status else None
    power_kw = power_kw / 1000 if power_kw is not None else None
    power_ticks = (0, .5, 1, 1.5) if model in ("1.3K-FA", "1.5K-FA") else (0, .5, 1, 1.5, 2)
    unavailable = "Offline" if not status else "No reading"
    no_rf = unavailable if not status or tx else "RX • no RF reading"
    if temperature_scale == "°C":
        temp_ticks, temp_unit = (0, 25, 50, 75, 100), "°C"
    elif temperature_scale == "°F":
        temp_ticks, temp_unit = (0, 50, 100, 150, 200, 250), "°F"
    else:
        temp_ticks, temp_unit = (0, 50, 100, 150, 200), "°"
    temperature = status[14] if status else None
    voltage = number(status[12]) if status else None
    current = number(status[13]) if status else None
    # The documented protocol can report zero PA voltage/current during RX.
    # Suppress these placeholders to distinguish them from live measurements.
    if status and not tx:
        voltage = voltage if voltage else None
        current = current if current else None
    return (
        make_reading("RF OUTPUT", power_ticks, power_kw, "kW", 3, missing=unavailable),
        make_reading("ANTENNA SWR", (1, 2, 3, 4, 5), status[11] if tx else None,
                     "", 2, missing=no_rf, minimum=1),
        make_reading("ATU SWR", (1, 2, 3, 4, 5), status[10] if tx else None,
                     "", 2, missing=no_rf, minimum=1),
        make_reading("PA VOLTAGE", (0, 15, 30, 45, 60), voltage,
                     "V", 1, missing=no_rf),
        make_reading("PA CURRENT", (0, 25, 50, 75, 100), current,
                     "A", 1, missing=no_rf),
        make_reading("TEMPERATURE", temp_ticks, temperature, temp_unit,
                     0, missing=unavailable, minimum=None),
    )


# Disconnected preview only. This sequence is passed to meters, never the
# amplifier session, the control state or the firmware segment lookup.
DEMO_STATUS = ("1.3K-FA", "Operate", "TX", "04", "845", "M", "1", "2", "A", "Enabled",
               "1.28", "1.55", "48.1", "27.6", "42", "N / N")


class AnalogueMeter(tk.Canvas):
    """Lightweight vector meter that scales with its parent frame."""

    def __init__(self, parent, reading, index=0):
        super().__init__(parent, width=270, height=170, background=BACKGROUND,
                         highlightthickness=0, borderwidth=0)
        self.reading = reading
        self.index = index
        self.peak = None
        self.accent, self.drag_color, self.face = CYAN, AMBER, PANEL
        self.layout = "Analogue"
        self.wallpaper = None
        self.image_strength = 0
        self.photo = None
        self.photo_key = None
        self.bind("<Configure>", self.redraw)

    def set_reading(self, reading, peak=None):
        if reading != self.reading or peak != self.peak:
            self.reading, self.peak = reading, peak
            self.redraw()

    def set_appearance(self, settings, wallpaper):
        self.accent = settings.accents[self.index]
        self.drag_color = settings.trails[self.index]
        self.face = settings.face
        self.layout = settings.layout
        self.wallpaper = wallpaper
        self.image_strength = settings.image_strength
        self.photo_key = None
        self.configure(background=BACKGROUND)
        self.redraw()

    def _surface(self, w, h):
        """Cache the glass/bezel independently of the live needle."""
        has_art = self.wallpaper is not None and self.wallpaper.source is not None and self.image_strength
        geometry = ()
        if has_art:
            parent = self.master
            geometry = (self.wallpaper.generation, self.image_strength,
                        parent.winfo_width(), parent.winfo_height(), self.winfo_x(), self.winfo_y())
        key = (w, h, self.face, self.accent, geometry)
        if key != self.photo_key:
            from PIL import ImageTk
            artwork = None
            if has_art:
                artwork = self.wallpaper.tile(*geometry[2:], w, h, self.face, self.image_strength)
            surface = render_surface(w, h, self.face, self.accent, artwork)
            self.photo = ImageTk.PhotoImage(surface, master=self)
            self.photo_key = key
        tags = ("surface", "artwork") if has_art else ("surface",)
        self.create_image(0, 0, anchor="nw", image=self.photo, tags=tags)

    def _bars(self, w, h, low, high, fraction, peak_fraction, ink, muted):
        left,right = 24,w-24
        usable = max(1,right-left)
        n = 30 if self.index==0 else 20
        step = usable/n
        y0,y1 = max(33,h*.39), max(44,h*.59)
        for i in range(n):
            f = (i+1)/n
            color = mix(self.face,ink,.12)
            if fraction is not None and peak_fraction is not None and fraction < f <= peak_fraction:
                color = mix(self.face,self.drag_color,.6)
            if fraction is not None and f <= fraction:
                color = self.accent
            self.create_rectangle(left+i*step,y0,left+(i+1)*step-2,y1,fill=color,outline="",tags=("segment",))
        if fraction is not None:
            x=left+usable*fraction
            self.create_line(x,y0-3,x,y1+3,fill=ink,width=2,tags=("needle",))
        if peak_fraction is not None and fraction is not None and peak_fraction>fraction:
            x=left+usable*peak_fraction
            self.create_line(x,y0-3,x,y1+3,fill=self.drag_color,width=2,tags=("trail",))
        for value in self.reading.ticks:
            x=left+usable*(value-low)/(high-low)
            self.create_line(x,y1+2,x,y1+7,fill=muted)
            self.create_text(x,y1+9,text=f"{value:g}",fill=ink,font=ui_font(8),anchor="n")

    def redraw(self, event=None):
        self.delete("all")
        w = self.winfo_width() if self.winfo_width() > 10 else 270
        h = self.winfo_height() if self.winfo_height() > 10 else 170
        reading = self.reading
        ink = high_contrast(self.face)
        muted = mix(ink,self.face,.28)
        self._surface(w,h)
        self.create_text(17, 20, anchor="w", text=reading.title, fill=ink,
                         font=ui_font(10, bold=True))
        if reading.note:
            self.create_text(w-17, 20, anchor="e", text=reading.note,
                             fill=AMBER if reading.note == "Outside scale" else muted,
                             font=ui_font(8))
        low, high = reading.ticks[0], reading.ticks[-1]
        fraction = scaled_fraction(reading.value, low, high)
        peak_fraction = scaled_fraction(self.peak, low, high)
        if self.layout=="Segmented bars":
            self._bars(w,h,low,high,fraction,peak_fraction,ink,muted)
        else:
            cx, cy = w / 2, h - 40
            radius = max(12, min(w * .40, cy - 34))
            start_deg, end_deg = 156, 24

            def point(f, scale=1.0):
                angle = math.radians(start_deg - f * (start_deg - end_deg))
                return cx + math.cos(angle)*radius*scale, cy - math.sin(angle)*radius*scale

            bbox = (cx-radius, cy-radius, cx+radius, cy+radius)
            self.create_arc(*bbox, start=end_deg, extent=start_deg-end_deg, style="arc",
                            outline=mix(self.face,"#0A111A",.62), width=7)
            self.create_arc(*bbox, start=end_deg, extent=start_deg-end_deg, style="arc",
                            outline=mix(self.face,ink,.70), width=2)
            if fraction is not None and peak_fraction is not None and peak_fraction>fraction:
                # Decaying peak band visually behind the present needle.
                points = [cx,cy]
                for idx in range(17):
                    points.extend(point(fraction+(peak_fraction-fraction)*idx/16,.89))
                self.create_polygon(*points,fill=mix(self.face,self.drag_color,.45),outline="",tags=("trail",))
                self.create_line(*point(peak_fraction,.80),*point(peak_fraction,1.05),
                                 fill=self.drag_color,width=2,tags=("trail",))
            for index in range(len(reading.ticks)-1):
                lo_tick, hi_tick = reading.ticks[index:index+2]
                for minor in range(1, 5):
                    f = (lo_tick + (hi_tick-lo_tick)*minor/5-low)/(high-low)
                    self.create_line(*point(f, .90), *point(f, 1), fill=muted, width=1)
            for tick in reading.ticks:
                f = (tick-low)/(high-low)
                self.create_line(*point(f, .83), *point(f, 1), fill=ink, width=2)
                tx, ty = point(f, .70)
                self.create_text(tx, ty, text=f"{tick:g}", fill=ink, font=ui_font(8))
            if fraction is not None:
                nx, ny = point(fraction, .93)
                color = AMBER if reading.note == "Outside scale" else self.accent
                self.create_line(cx+2,cy+3,nx+2,ny+3,fill=mix(self.face,"#02060A",.64),width=6,capstyle="round")
                self.create_line(cx,cy,nx,ny,fill=mix(self.face,color,.50),width=4,capstyle="round")
                self.create_line(cx,cy,nx,ny,fill=color,width=2,capstyle="round",tags=("needle",))
                self.create_oval(cx-7,cy-7,cx+7,cy+7,fill="#182939",outline=muted,width=1,tags=("needle",))
                self.create_oval(cx-4,cy-4,cx+4,cy+4,fill=color,outline="",tags=("needle",))
            else:
                self.create_oval(cx-4,cy-4,cx+4,cy+4,fill=mix(self.face,ink,.2),outline=muted)
        self.create_text(w/2,h-21,text=reading.readout,fill=self.accent if fraction is not None else MUTED,
                         font=ui_font(13, mono=True, bold=True),tags=("readout",))
