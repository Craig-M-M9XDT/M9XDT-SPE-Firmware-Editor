"""Read-only frequency label preview; independent of firmware and CAT."""
from decimal import Decimal, InvalidOperation
from tkinter import BooleanVar, StringVar, ttk
from platform_ui import ui_font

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


def add_band_preview(parent):
    """Attach an independent read-only preview below the existing preset."""
    page = ttk.Frame(parent)
    split = BooleanVar(master=page, value=False)
    mhz = StringVar(master=page, value="27.000")
    label = StringVar(master=page)
    ttk.Checkbutton(page, text="Split 10m / 11m (preview only)", variable=split).pack(anchor="w")
    row = ttk.Frame(page)
    row.pack(fill="x", pady=(3, 2))
    ttk.Label(row, text="MHz").pack(side="left", padx=(0, 5))
    ttk.Entry(row, textvariable=mhz, width=10).pack(side="left")
    ttk.Label(row, textvariable=label, font=ui_font(10, semibold=True)).pack(side="left", padx=6)
    ttk.Label(page, text="Display only - not written to firmware.", wraplength=230).pack(anchor="w")
    def refresh(*_):
        label.set(preview_label(mhz.get(), split.get()))
    mhz.trace_add("write", refresh)
    split.trace_add("write", refresh)
    refresh()
    return page
