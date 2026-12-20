"""Standalone M9XDT firmware editor for user-supplied packages."""

import argparse
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser

from live_amp import Monitor
from firmware_core import catalog_entries
from legacy_editor import add_legacy_tab


TITLE = "M9XDT | SPE Firmware Editor v4.6.2 Pre-release"
COPYRIGHT = "Copyright © 2026 Craig Magee (M9XDT). All rights reserved."
PAYPAL = "https://paypal.me/CraigM9XDT"
SPE_SUPPORT = "https://www.spetlc.com/en/download-3kfa-uk.html"
EXPERIMENTAL = (
    "Strictly for experimental use. Use at your own risk. "
    "The editor is provided without warranty. To the extent permitted by law, "
    "the creator accepts no liability for loss or damage arising from its use. "
    "Nothing in this notice excludes liability that cannot lawfully be excluded."
)
GUIDE = (
    ("Open a local package", "Keep a separate copy of your original. Open a PK file or a ZIP containing one SPE package."),
    ("Check the identified release", "Confirm the amplifier model, hardware series and firmware revision. Read-only files are available for inspection in Diagnostics."),
    ("Apply the continuous HF preset", "Apply the preset or enter band edges in inclusive kHz. Validate to check the ranges, checksums and firmware profile."),
    ("Save an experimental copy", "Save to a new filename. The editor verifies the bytes it wrote. That check cannot establish how an amplifier will behave."),
    ("Live amplifier front panel", "Connect over USB or the SPE LAN-UNIT, then choose Front panel for analogue meters. Disconnected preview values are simulated. ATU / filter segments retains the detailed table."),
    ("Use SPE’s own update utility separately", "Consult SPE for firmware and update procedures for your exact amplifier. Check the permitted frequency range and equipment limits before transmitting."),
)


def app(*, smoke_test=False):
    root = tk.Tk()
    root.title(TITLE)
    root.geometry(f"{min(1160, root.winfo_screenwidth()-60)}x{min(830, root.winfo_screenheight()-90)}")
    root.minsize(min(960, root.winfo_screenwidth()-60), min(680, root.winfo_screenheight()-90))
    root.configure(bg="#0F0F1A")
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=("Segoe UI", 10), background="#0F0F1A", foreground="#C8D8E8")
    style.configure("Title.TLabel", font=("Segoe UI Semibold", 24))
    style.configure("Banner.TLabel", foreground="#FFB84D", background="#1A2A3A",
                    font=("Segoe UI Semibold", 10), padding=(14, 9))
    style.configure("Guide.TLabel", font=("Segoe UI Semibold", 13))
    style.configure("TButton", background="#203040", padding=(9, 6), bordercolor="#304050")
    style.map("TButton", background=[("active", "#3A4A5A")], foreground=[("disabled", "#8EA8C0")])
    style.configure("Accent.TButton", background="#00B4D8", foreground="#0F0F1A")
    style.map("Accent.TButton", background=[("active", "#4DD87A")])
    style.configure("TNotebook.Tab", background="#1A2A3A", padding=(9, 7))
    style.map("TNotebook.Tab", background=[("selected", "#304050")])
    style.configure("TEntry", foreground="#0F0F1A", fieldbackground="#eef4fa")

    style.configure("Meter.TLabel", padding=(3, 1))
    style.configure("Face.TFrame", background="#1A2A3A")
    style.configure("Meter.TLabel", background="#1A2A3A", foreground="#8EA8C0", font=("Segoe UI", 9))
    style.configure("Value.TLabel", background="#1A2A3A", foreground="#00B4D8", font=("Consolas", 13, "bold"))
    style.configure("Treeview", background="#1A2A3A", fieldbackground="#1A2A3A",
                    foreground="#C8D8E8", rowheight=26, bordercolor="#304050")
    style.configure("Treeview.Heading", background="#304050", foreground="#C8D8E8")
    style.map("Treeview.Heading", background=[("active", "#3A4A5A")])
    style.map("TCheckbutton", background=[("active", "#203040")])
    style.configure("TCombobox", foreground="#0F0F1A", fieldbackground="#C8D8E8")
    style.map("TCombobox", fieldbackground=[("readonly", "#C8D8E8")], foreground=[("readonly", "#0F0F1A")])
    style.map("TEntry", fieldbackground=[("readonly", "#C8D8E8")])
    style.map("TNotebook.Tab", foreground=[("selected", "#00B4D8")])
    ttk.Label(root, text="STRICTLY EXPERIMENTAL  •  Use at your own risk", style="Banner.TLabel").pack(fill="x")
    notebook = ttk.Notebook(root)
    notebook.pack(fill="both", expand=True, padx=12, pady=12)
    monitor = Monitor(notebook)
    editor = add_legacy_tab(notebook, local_only=True, on_image=monitor.set_image)
    notebook.insert(0, editor)
    notebook.select(editor)

    howto = ttk.Frame(notebook, padding=22)
    notebook.add(howto, text="How to use")
    for heading, detail in GUIDE:
        ttk.Label(howto, text=heading, style="Guide.TLabel").pack(anchor="w", pady=(10, 3))
        ttk.Label(howto, text=detail, wraplength=735, justify="left").pack(anchor="w")
    ttk.Button(howto, text="SPE downloads and support", command=lambda: webbrowser.open(SPE_SUPPORT)).pack(anchor="w", pady=16)

    catalogue = ttk.Frame(notebook, padding=16)
    notebook.add(catalogue, text="Recovered releases")
    ttk.Label(catalogue, text="Reference catalogue", style="Title.TLabel").pack(anchor="w")
    ttk.Label(catalogue, text="Match your locally obtained file to the catalogue by SHA-256.").pack(anchor="w", pady=(2, 8))
    frame = ttk.Frame(catalogue)
    frame.pack(fill="both", expand=True)
    listing = tk.Text(frame, background="#0F0F1A", foreground="#C8D8E8",
                      font=("Consolas", 10), wrap="none")
    vertical = ttk.Scrollbar(frame, orient="vertical", command=listing.yview)
    horizontal = ttk.Scrollbar(frame, orient="horizontal", command=listing.xview)
    listing.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    frame.columnconfigure(0, weight=1)
    frame.rowconfigure(0, weight=1)
    listing.grid(row=0, column=0, sticky="nsew")
    vertical.grid(row=0, column=1, sticky="ns")
    horizontal.grid(row=1, column=0, sticky="ew")
    for entry in catalog_entries():
        filename = entry["filename"]
        support = "Read-only" if filename == "17_05_11_A.pk1" else "Editable offline"
        listing.insert("end", f"{filename:<44} {support}\n{entry['sha256']}\n\n")
    listing.configure(state="disabled")

    about = ttk.Frame(notebook, padding=22)
    notebook.add(about, text="About & Donate")
    ttk.Label(about, text=TITLE, style="Title.TLabel").pack(anchor="w")
    for paragraph in (
        COPYRIGHT,
        "Created by Craig Magee (M9XDT). An independent tool for local SPE firmware analysis and editing.",
        EXPERIMENTAL,
        "SPE firmware, software and marks remain the property of their respective owners.",
    ):
        ttk.Label(about, text=paragraph, wraplength=720, justify="left").pack(anchor="w", pady=7)
    ttk.Button(about, text="Donate via PayPal", style="Accent.TButton",
               command=lambda: webbrowser.open(PAYPAL)).pack(anchor="w", pady=(10, 0))
    if smoke_test:
        notebook.select(monitor.panel)
        root.after(350, root.destroy)
    elif not messagebox.askokcancel("Strictly experimental use", EXPERIMENTAL, parent=root):
        root.destroy()
        return
    root.mainloop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gui-smoke-test", action="store_true")
    app(smoke_test=parser.parse_args().gui_smoke_test)
