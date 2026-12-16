"""Read-only frequency label preview; independent of firmware and CAT."""
from decimal import Decimal, InvalidOperation
from tkinter import BooleanVar, StringVar, ttk

LOW = Decimal("26.000")
SPLIT = Decimal("27.900")
HIGH = Decimal("30.000")


def preview_label(mhz, split=False):
    """Classify a typed frequency for the illustrative display only."""
    try:
        value = Decimal(str(mhz).strip())
    except (InvalidOperation, ValueError):
        return "Invalid frequency"
    if not value.is_finite() or value < 0:
        return "Invalid frequency"
    if not LOW <= value < HIGH:
        return "Outside preview range"
    return "11m" if split and value < SPLIT else "10m"


def add_band_preview(notebook):
    page = ttk.Frame(notebook, padding=22)
    notebook.add(page, text="Band display preview")
    ttk.Label(page, text="10m / 11m display preview", style="Title.TLabel").pack(anchor="w")
    ttk.Label(page, text="Offline illustration only. Does not change firmware, amplifier displays, transmit permissions, filters or ATU memory.",
              wraplength=700, justify="left").pack(anchor="w", pady=(8, 20))
    split = BooleanVar(master=page, value=False)
    mhz = StringVar(master=page, value="27.000")
    label = StringVar(master=page)
    ttk.Checkbutton(page, text="Split 10m / 11m display", variable=split).pack(anchor="w", pady=6)
    row = ttk.Frame(page)
    row.pack(anchor="w", pady=8)
    ttk.Label(row, text="Preview frequency (MHz)").pack(side="left", padx=(0, 12))
    ttk.Entry(row, textvariable=mhz, width=18).pack(side="left")
    ttk.Label(page, textvariable=label, font=("Segoe UI Semibold", 32)).pack(anchor="w", pady=(12, 20))
    ttk.Label(page, text="Split enabled: 26.000 to below 27.900 MHz = 11m; 27.900 to below 30.000 MHz = 10m.",
              wraplength=700, justify="left").pack(anchor="w")
    def refresh(*_):
        label.set(preview_label(mhz.get(), split.get()))
    mhz.trace_add("write", refresh)
    split.trace_add("write", refresh)
    refresh()
    return page
