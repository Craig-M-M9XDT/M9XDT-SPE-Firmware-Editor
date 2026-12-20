"""Original FCC-themed analogue readouts; presentation only.

Every reading comes from an existing status field. Scales are display ranges,
not transmitter limits, warning thresholds, or amplifier control settings.
"""
from dataclasses import dataclass
import math
import tkinter as tk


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

    def __init__(self, parent, reading):
        super().__init__(parent, width=270, height=170, background=PANEL,
                         highlightthickness=1, highlightbackground=EDGE, borderwidth=0)
        self.reading = reading
        self.bind("<Configure>", self.redraw)

    def set_reading(self, reading):
        if reading != self.reading:
            self.reading = reading
            self.redraw()

    def redraw(self, event=None):
        self.delete("all")
        w = self.winfo_width() if self.winfo_width() > 10 else 270
        h = self.winfo_height() if self.winfo_height() > 10 else 170
        reading = self.reading
        cx, cy = w / 2, h - 36
        radius = max(14, min(w * .40, cy - 27))
        start_deg, end_deg = 156, 24

        def point(fraction, scale=1.0):
            angle = math.radians(start_deg - fraction * (start_deg - end_deg))
            return cx + math.cos(angle)*radius*scale, cy - math.sin(angle)*radius*scale

        self.create_rectangle(0, 0, w, 3, fill=EDGE, outline="")
        self.create_text(11, 14, anchor="w", text=reading.title, fill=TEXT,
                         font=("Segoe UI", 10, "bold"))
        if reading.note:
            self.create_text(w-10, 14, anchor="e", text=reading.note,
                             fill=AMBER if reading.note == "Outside scale" else MUTED,
                             font=("Segoe UI", 8))
        bbox = (cx-radius, cy-radius, cx+radius, cy+radius)
        self.create_arc(*bbox, start=end_deg, extent=start_deg-end_deg, style="arc",
                        outline=EDGE, width=5)
        self.create_arc(*bbox, start=end_deg, extent=start_deg-end_deg, style="arc",
                        outline=MUTED, width=1)

        low, high = reading.ticks[0], reading.ticks[-1]
        for index in range(len(reading.ticks)-1):
            lo_tick, hi_tick = reading.ticks[index:index+2]
            for minor in range(1, 5):
                f = (lo_tick + (hi_tick-lo_tick)*minor/5-low)/(high-low)
                self.create_line(*point(f, .90), *point(f, 1), fill=MUTED, width=1)
        for tick in reading.ticks:
            f = (tick-low)/(high-low)
            self.create_line(*point(f, .83), *point(f, 1), fill=TEXT, width=2)
            tx, ty = point(f, .70)
            self.create_text(tx, ty, text=f"{tick:g}", fill=TEXT, font=("Segoe UI", 8))
        fraction = scaled_fraction(reading.value, low, high)
        if fraction is not None:
            nx, ny = point(fraction, .93)
            color = AMBER if reading.note == "Outside scale" else CYAN
            self.create_line(cx, cy, nx, ny, fill=color, width=2, capstyle="round", tags=("needle",))
            self.create_oval(cx-5, cy-5, cx+5, cy+5, fill=color, outline=TEXT, width=1, tags=("needle",))
        else:
            self.create_oval(cx-4, cy-4, cx+4, cy+4, fill=EDGE, outline=MUTED)
        self.create_rectangle(9, h-30, w-9, h-7, fill="#0F0F1A", outline=EDGE)
        self.create_text(cx, h-18, text=reading.readout, fill=CYAN if fraction is not None else MUTED,
                         font=("Consolas", 13, "bold"), tags=("readout",))
