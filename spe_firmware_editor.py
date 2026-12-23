"""M9XDT AmpSuite: independent amplifier monitoring, control and firmware tools."""

import argparse
import tkinter as tk
from platform_ui import ui_font
from tkinter import messagebox, ttk
import webbrowser

from live_amp import Monitor
from app_shell import AppShell
from rounded_controls import install_rounded_styles
from firmware_core import catalog_entries
from legacy_editor import add_legacy_tab
from startup import Intro


TITLE = "M9XDT AmpSuite v4.8.3 Legacy Preview"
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
    ("Navigation", "The menu hides after five seconds away from it. Hover at the top edge or press F10 to show it. F11 opens or exits full screen, and Pin menu keeps navigation visible."),
    ("Open a local package", "Keep your original. Open PK1–PK5 or select a package inside a ZIP. Esc skips the startup animation."),
    ("Check the identified release", "Known identifies a catalogued layout. Auto matches table structure only. Confirm the hardware and revision independently. Ambiguous or damaged tables stay read-only."),
    ("Apply the continuous HF preset", "Choose the standard preset or the split option, then apply. Split starts the 10 m operating rows at 26.001 MHz and CAT ID 09 at 27.900 MHz. The amp keeps its existing labels."),
    ("Save an experimental copy", "Save to a new filename. The editor verifies the bytes it wrote. That check cannot establish how an amplifier will behave."),
    ("Live amplifier", "Choose App settings → Connection, then Connect. Exit SET and press TUNE in RX. Confirm the switch to Standby if prompted. Verify the TUNE indicator before using PTT. To change bypass, open Amp menu → SET → ANTENNA, highlight the slot and use Bypass. Follow the amp’s prompts to save and exit."),
    ("Use SPE’s own update utility separately", "Consult SPE for firmware and update procedures for your exact amplifier. Check the permitted frequency range and equipment limits before transmitting."),
)


def app(*, smoke_test=False, skip_intro=False):
    root = tk.Tk()
    root.withdraw()
    root.title(TITLE)
    root.geometry(f"{min(1160, root.winfo_screenwidth()-60)}x{min(830, root.winfo_screenheight()-90)}")
    root.minsize(min(960, root.winfo_screenwidth()-60), min(680, root.winfo_screenheight()-90))
    root.configure(bg="#0F0F1A")
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=ui_font(10), background="#0F0F1A", foreground="#C8D8E8")
    style.configure("Small.TLabel", font=ui_font(9), foreground="#8EA8C0")
    style.configure("Title.TLabel", font=ui_font(22, semibold=True), foreground="#E3EDF6")
    style.configure("Banner.TLabel", foreground="#FFB84D", background="#192635",
                    font=ui_font(10, semibold=True), padding=(11, 7))
    style.configure("Guide.TLabel", font=ui_font(12, semibold=True), foreground="#DDEAF5")
    style.configure("TButton", background="#203040", padding=(9, 6), bordercolor="#304050",
                    lightcolor="#203040", darkcolor="#203040", relief="flat")
    style.map("TButton", background=[("pressed", "#304050"), ("active", "#3A4A5A")],
              foreground=[("disabled", "#62788D")])
    style.configure("Accent.TButton", background="#00B4D8", foreground="#0F0F1A",
                    font=ui_font(10, semibold=True))
    style.map("Accent.TButton", background=[("pressed", "#008CA9"), ("active", "#38C5DE")])
    style.configure("TNotebook", background="#0F0F1A", borderwidth=0, padding=0)
    style.configure("TNotebook.Tab", background="#192635", padding=(12, 7))
    style.map("TNotebook.Tab", background=[("selected", "#263B4E"), ("active", "#203040")],
              foreground=[("selected", "#00B4D8")])
    style.configure("TEntry", foreground="#E3EDF6", fieldbackground="#172737",
                    insertcolor="#E3EDF6", bordercolor="#304050", padding=3)
    style.map("TEntry", fieldbackground=[("disabled", "#16212E"), ("readonly", "#203040")],
              foreground=[("disabled", "#8093A6"), ("readonly", "#C8D8E8")],
              bordercolor=[("focus", "#00B4D8")])
    style.configure("TCombobox", foreground="#E3EDF6", fieldbackground="#172737",
                    background="#203040", arrowcolor="#8EA8C0", bordercolor="#304050", padding=3)
    style.map("TCombobox", fieldbackground=[("readonly", "#172737"), ("disabled", "#16212E")],
              foreground=[("readonly", "#E3EDF6"), ("disabled", "#8093A6")],
              bordercolor=[("focus", "#00B4D8")])
    root.option_add("*TCombobox*Listbox.background", "#203040")
    root.option_add("*TCombobox*Listbox.foreground", "#E3EDF6")
    root.option_add("*TCombobox*Listbox.selectBackground", "#00B4D8")
    root.option_add("*TCombobox*Listbox.selectForeground", "#0F0F1A")

    style.configure("Face.TFrame", background="#192635")
    style.configure("Meter.TLabel", background="#192635", foreground="#8EA8C0",
                    font=ui_font(9), padding=(3, 0))
    style.configure("Value.TLabel", background="#192635", foreground="#00B4D8",
                    font=ui_font(12, mono=True, bold=True))
    style.configure("Treeview", background="#172737", fieldbackground="#172737",
                    foreground="#C8D8E8", rowheight=28, bordercolor="#304050")
    style.configure("Treeview.Heading", background="#263B4E", foreground="#DDEAF5",
                    font=ui_font(10, semibold=True), relief="flat")
    style.map("Treeview.Heading", background=[("active", "#3A4A5A")])
    style.map("TCheckbutton", background=[("active", "#203040")])
    style.configure("ShellHeader.TFrame", background="#142131", borderwidth=0, relief="flat")
    style.configure("ShellBrand.TLabel", background="#142131", foreground="#00B4D8",
                    font=ui_font(16, semibold=True))
    style.configure("ShellSubbrand.TLabel", background="#142131", foreground="#8EA8C0",
                    font=ui_font(8))
    style.configure("Nav.TButton", background="#142131", foreground="#C8D8E8",
                    padding=(10, 8), borderwidth=0, relief="flat")
    style.map("Nav.TButton", background=[("active", "#263B4E")], foreground=[("active", "#E3EDF6")])
    style.configure("Selected.Nav.TButton", background="#203B4E", foreground="#00B4D8",
                    padding=(10, 8), font=ui_font(10, semibold=True), borderwidth=0, relief="flat")
    style.map("Selected.Nav.TButton", foreground=[("active", "#00B4D8")],
              background=[("active", "#263B4E")])
    style.configure("Chrome.TButton", background="#203040", foreground="#C8D8E8",
                    padding=(7, 5), font=ui_font(9), borderwidth=0)
    style.configure("ShellFooter.TFrame", background="#142131")
    style.configure("ShellFooter.TLabel", background="#142131", foreground="#8EA8C0",
                    font=ui_font(9))
    style.configure("ShellWarning.TLabel", background="#142131", foreground="#FFB84D",
                    font=ui_font(9, semibold=True))
    style.configure("Reveal.TLabel", background="#172737", foreground="#00B4D8",
                    font=ui_font(8, semibold=True), padding=(0, 1))

    install_rounded_styles(root, style)
    shell = AppShell(root, "AmpSuite v4.8.3 Legacy Preview")
    notebook = shell.deck
    monitor = Monitor(notebook)
    editor = add_legacy_tab(notebook, local_only=True, on_image=monitor.set_image)
    notebook.insert(0, editor)
    notebook.select(monitor.panel)

    howto = ttk.Frame(notebook, padding=22)
    notebook.add(howto, text="How to use")
    for heading, detail in GUIDE:
        ttk.Label(howto, text=heading, style="Guide.TLabel").pack(anchor="w", pady=(10, 3))
        ttk.Label(howto, text=detail, wraplength=735, justify="left").pack(anchor="w")
    ttk.Button(howto, text="PureSignal / predistortion research", command=lambda: webbrowser.open("https://github.com/Craig-M-M9XDT/M9XDT-SPE-Firmware-Editor/blob/v4.8.3/docs/PREDISTORTION.md")).pack(anchor="w", pady=(7, 0))
    ttk.Button(howto, text="SPE downloads and support", command=lambda: webbrowser.open(SPE_SUPPORT)).pack(anchor="w", pady=16)

    catalogue = ttk.Frame(notebook, padding=16)
    notebook.add(catalogue, text="Recovered releases")
    ttk.Label(catalogue, text="Reference catalogue", style="Title.TLabel").pack(anchor="w")
    ttk.Label(catalogue, text="Match your locally obtained file to the catalogue by SHA-256.").pack(anchor="w", pady=(2, 8))
    frame = ttk.Frame(catalogue)
    frame.pack(fill="both", expand=True)
    listing = tk.Text(frame, background="#0F0F1A", foreground="#C8D8E8",
                      font=ui_font(10, mono=True), wrap="none")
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
        support = "Check on open"
        listing.insert("end", f"{filename:<44} {support}\n{entry['sha256']}\n\n")
    listing.configure(state="disabled")

    about = ttk.Frame(notebook, padding=22)
    notebook.add(about, text="About & Donate")
    ttk.Label(about, text=TITLE, style="Title.TLabel").pack(anchor="w")
    for paragraph in (
        COPYRIGHT,
        EXPERIMENTAL,
        "Amplifier monitoring, control, diagnostics and firmware tools.",
        "Created by Craig Magee (M9XDT). Independent software for SPE Expert amplifiers. SPE / Expert has no affiliation with this project.",
        "SPE firmware, software and marks remain the property of their respective owners.",
    ):
        ttk.Label(about, text=paragraph, wraplength=720, justify="left").pack(anchor="w", pady=7)
    ttk.Button(about, text="Donate via PayPal", style="Accent.TButton",
               command=lambda: webbrowser.open(PAYPAL)).pack(anchor="w", pady=(10, 0))
    def play_intro():
        def done(intro):
            if intro.result == "unavailable":
                messagebox.showwarning(TITLE, "The intro could not be loaded.", parent=root)
        Intro(root, done).start()

    ttk.Button(about, text="Replay M9XDT intro", command=play_intro).pack(anchor="w", pady=(10, 0))
    shell.build_navigation(settings_command=monitor.open_settings)

    def begin(_intro=None):
        root.deiconify()
        shell.start()

    if smoke_test:
        assert root.title() == TITLE and "AmpSuite" in TITLE, "AmpSuite branding expected"
        assert notebook.current is monitor.panel, "Live amplifier must be the startup page"
        assert monitor.settings.state() == "withdrawn", "Settings must start hidden"
        intro = Intro(root, begin)
        intro.start()
        assert intro.frames >= 1, "Failed to render intro"
        intro.skip()
        assert intro.result == "skipped"
        root.after(350, root.destroy)
    elif skip_intro:
        begin()
    else:
        root.after_idle(lambda: Intro(root, begin).start())
    root.mainloop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gui-smoke-test", action="store_true")
    parser.add_argument("--no-intro", action="store_true", help="Open the front panel immediately")
    args = parser.parse_args()
    app(smoke_test=args.gui_smoke_test, skip_intro=args.no_intro)

