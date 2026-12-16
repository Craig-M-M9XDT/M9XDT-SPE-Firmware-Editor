"""Standalone M9XDT firmware editor for user-supplied packages."""

import argparse
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser

from firmware_core import catalog_entries
from legacy_editor import add_legacy_tab
from band_display_preview import add_band_preview


TITLE = "M9XDT | SPE Firmware Editor v4.5 (Pre-release)"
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
    ("Use SPE’s own update utility separately", "Consult SPE for firmware and update procedures for your exact amplifier. Check the permitted frequency range and equipment limits before transmitting."),
)


def app(*, smoke_test=False):
    root = tk.Tk()
    root.title(TITLE)
    root.geometry("1040x780")
    root.minsize(800, 710)
    root.configure(bg="#142235")
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=("Segoe UI", 10), background="#142235", foreground="#edf3fb")
    style.configure("Title.TLabel", font=("Segoe UI Semibold", 24))
    style.configure("Banner.TLabel", foreground="#f9d781", background="#1e2f45",
                    font=("Segoe UI Semibold", 10), padding=(14, 9))
    style.configure("Guide.TLabel", font=("Segoe UI Semibold", 13))
    style.configure("TButton", background="#233c55", padding=(9, 6), bordercolor="#3a526c")
    style.map("TButton", background=[("active", "#335573")], foreground=[("disabled", "#b8c1cd")])
    style.configure("Accent.TButton", background="#6edcca", foreground="#10212b")
    style.map("Accent.TButton", background=[("active", "#9ae9dd")])
    style.configure("TNotebook.Tab", background="#213650", padding=(15, 7))
    style.map("TNotebook.Tab", background=[("selected", "#345572")])
    style.configure("TEntry", foreground="#142235", fieldbackground="#eef4fa")

    ttk.Label(root, text="STRICTLY EXPERIMENTAL  •  Use at your own risk", style="Banner.TLabel").pack(fill="x")
    notebook = ttk.Notebook(root)
    notebook.pack(fill="both", expand=True, padx=12, pady=12)
    add_legacy_tab(notebook, local_only=True)
    add_band_preview(notebook)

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
    listing = tk.Text(frame, background="#0a1524", foreground="#e0e9f5",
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
        root.after(350, root.destroy)
    elif not messagebox.askokcancel("Strictly experimental use", EXPERIMENTAL, parent=root):
        root.destroy()
        return
    root.mainloop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gui-smoke-test", action="store_true")
    app(smoke_test=parser.parse_args().gui_smoke_test)
