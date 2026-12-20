"""Native Tk Legacy Editor tab backed by the guarded firmware core."""

from pathlib import Path
from copy import deepcopy
from band_order import DISPLAY_BAND_IDS
from platform_ui import ui_font
import json
from zipfile import BadZipFile

from firmware_core import (
    BANDS,
    FirmwareImage,
    analyze_bytes,
    library_entries,
    library_root,
    read_user_package,
    repair_early_overlap,
)


def add_legacy_tab(notebook, *, local_only=False, initial_path=None, on_image=None):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    tab = ttk.Frame(notebook, padding=12)
    notebook.add(tab, text="Firmware editor" if local_only else "Legacy editor")
    tab.columnconfigure(0, weight=1)
    tab.rowconfigure(7, weight=1)

    ttk.Label(tab, text="SPE FIRMWARE EDITOR    /    Experimental offline editing    •    Use at your own risk    •    No warranty",
              style="Banner.TLabel").grid(row=0, column=0, sticky="ew", pady=(0, 8))

    chooser = ttk.Frame(tab)
    chooser.grid(row=3, column=0, sticky="ew")
    chooser.columnconfigure(1, weight=1)
    entries = [] if local_only else library_entries()
    labels = [f"{entry['filename']}  [{entry['source_class']}]" for entry in entries]
    by_label = dict(zip(labels, entries))
    selected = tk.StringVar(value=labels[0] if labels else "")
    if not local_only:
        ttk.Label(chooser, text="Recovered package").grid(row=0, column=0, sticky="w", padx=(0, 8))
        combo = ttk.Combobox(chooser, textvariable=selected, values=labels, state="readonly")
        combo.grid(row=0, column=1, sticky="ew")

    current = {"path": None, "image": None, "report": None}
    status = tk.StringVar(value="Choose Open firmware to begin." if local_only else
                          "Select an indexed package or open another SPE package for analysis.")
    status_label = ttk.Label(tab, textvariable=status, wraplength=740)
    status_label.grid(row=4, column=0, sticky="w", pady=6)
    tab.bind("<Configure>", lambda event: status_label.configure(wraplength=max(300, event.width - 24)))

    fields = ttk.LabelFrame(tab, text="Band edges (inclusive kHz)", padding=8)
    fields.grid(row=5, column=0, sticky="ew")
    headings = ("Band", "CAT lower", "CAT upper", "Operating lower", "Operating upper")
    for column, heading in enumerate(headings):
        ttk.Label(fields, text=heading).grid(row=0, column=column, sticky="w", padx=4)
    variables = {}
    widgets = {}
    for display_row, band in enumerate(DISPLAY_BAND_IDS, 1):
        ttk.Label(fields, text=BANDS[band]).grid(row=display_row, column=0, sticky="w", padx=4, pady=1)
        row_vars = [tk.StringVar() for _ in range(4)]
        row_widgets = []
        for column, variable in enumerate(row_vars, 1):
            widget = ttk.Entry(fields, textvariable=variable, width=12, state="disabled")
            widget.grid(row=display_row, column=column, sticky="ew", padx=4, pady=1)
            row_widgets.append(widget)
        variables[band] = row_vars
        widgets[band] = row_widgets
    for column in range(1, 5):
        fields.columnconfigure(column, weight=1)

    actions = ttk.Frame(tab)
    actions.grid(row=6, column=0, sticky="ew", pady=(8, 5))
    actions.columnconfigure(4, weight=1)
    diagnostics = ttk.Frame(tab)
    diagnostics.grid(row=7, column=0, sticky="nsew", pady=(2, 0))
    diagnostics.rowconfigure(1, weight=1)
    diagnostics.columnconfigure(0, weight=1)
    output = tk.Text(
        diagnostics,
        bg="#0F0F1A",
        fg="#C8D8E8",
        insertbackground="white",
        font=ui_font(9, mono=True),
        wrap="word",
        height=4,
    )
    output.grid(row=1, column=0, sticky="nsew")
    scrollbar = ttk.Scrollbar(diagnostics, orient="vertical", command=output.yview)
    scrollbar.grid(row=1, column=1, sticky="ns")
    output.configure(yscrollcommand=scrollbar.set)

    probe = ttk.Frame(diagnostics)
    probe.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 4))
    probe.columnconfigure(2, weight=1)
    khz = tk.StringVar(value="27555")
    reading = tk.StringVar()
    ttk.Label(probe, text="Table lookup  /  kHz", style="Small.TLabel").grid(row=0, column=0, sticky="w")
    ttk.Entry(probe, textvariable=khz, width=8).grid(row=0, column=1, padx=9)
    ttk.Label(probe, textvariable=reading).grid(row=0, column=2, sticky="w")
    ttk.Label(probe, text="Last validated values", style="Small.TLabel").grid(row=0, column=3, sticky="e")

    def lookup(*_):
        image = current["image"]
        value = khz.get().strip()
        if not image:
            reading.set("Open a supported package to inspect its CAT and operating rows.")
            return
        if not (value.isascii() and value.isdigit() and 0 < len(value) <= 5 and int(value)):
            reading.set("Enter a frequency in whole kHz.")
            return
        ids, rows = image.lookup(int(value))
        cat = "CAT ID " + " / ".join(f"{v:02d}" for v in ids) if ids else "No CAT match"
        if len(rows) == 1:
            r = rows[0]
            detail = f"{BANDS[r.band]} operating    •    ATU slot {r.slot}    •    Filter ID {r.filter}"
        elif rows:
            detail = "Shared edge at slots " + " / ".join(str(r.slot) for r in rows)
        else:
            detail = "No operating row"
        reading.set(f"{cat}    •    {detail}")

    khz.trace_add("write", lookup)
    lookup()

    def show(report):
        output.configure(state="normal")
        output.delete("1.0", "end")
        output.insert("end", json.dumps(report, indent=2))
        output.configure(state="disabled")

    def set_editable(enabled):
        state = "normal" if enabled else "disabled"
        image = current["image"]
        for band, group in widgets.items():
            present = enabled and image.cat_for(band) and image.sub_for(band)
            for widget in group:
                widget.configure(state="normal" if present else "disabled")
        split_button.configure(state=state)
        preset_button.configure(state=state)
        apply_button.configure(state=state)
        save_button.configure(state=state)

    def refresh_fields():
        lookup()
        image = current["image"]
        if on_image:
            on_image(image)
        for band, row_vars in sorted(variables.items()):
            cats = image.cat_for(band) if image else []
            subs = image.sub_for(band) if image else []
            values = (
                cats[0].low if cats else "",
                cats[0].high if cats else "",
                subs[0].low if subs else "",
                subs[-1].high if subs else "",
            )
            for variable, value in zip(row_vars, values):
                variable.set(str(value))

    def choose_member(names):
        picker = tk.Toplevel(tab)
        picker.title("Choose an SPE package")
        picker.transient(tab.winfo_toplevel())
        picker.configure(bg="#0F0F1A")
        picker.geometry(f"{min(tab.winfo_screenwidth()-80,760)}x{min(tab.winfo_screenheight()-110,480)}")
        pane = ttk.Frame(picker, padding=14)
        pane.pack(fill="both", expand=True)
        pane.columnconfigure(0, weight=1)
        pane.rowconfigure(1, weight=1)
        ttk.Label(pane, text=f"{len(names)} packages    /    Select a file to inspect",
                  style="Guide.TLabel").grid(row=0, column=0, sticky="w", pady=(0,8))
        listing = tk.Listbox(pane, bg="#0F0F1A", fg="#C8D8E8", selectbackground="#146E86",
                             font=ui_font(10, mono=True), highlightthickness=0, relief="flat",
                             activestyle="none", exportselection=False)
        listing.grid(row=1, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(pane, orient="vertical", command=listing.yview)
        scroll.grid(row=1, column=1, sticky="ns")
        bar = ttk.Scrollbar(pane, orient="horizontal", command=listing.xview)
        bar.grid(row=2, column=0, sticky="ew")
        listing.configure(yscrollcommand=scroll.set, xscrollcommand=bar.set)
        for name in names:
            listing.insert("end", f"  {Path(name).suffix[1:].upper()}    {name}")
        result = []
        def accept(event=None):
            if listing.curselection():
                result.append(listing.curselection()[0])
                picker.destroy()
        footer = ttk.Frame(pane)
        footer.grid(row=3, column=0, sticky="ew", pady=(10,0))
        ttk.Label(footer, text="Extract RAR files separately.", style="Small.TLabel").pack(side="left")
        ttk.Button(footer, text="Open selected", command=accept,
                   style="Accent.TButton").pack(side="right")
        ttk.Button(footer, text="Cancel", command=picker.destroy).pack(side="right",padx=8)
        picker.bind("<Escape>", lambda e: picker.destroy())
        picker.bind("<Return>", accept)
        listing.bind("<Double-Button-1>", accept)
        picker.grab_set()
        listing.focus_set()
        tab.wait_window(picker)
        return result[0] if result else None

    def load_path(path):
        try:
            opened = read_user_package(path, choose_member)
            if opened is None:
                return
            data, name = opened
            report = analyze_bytes(data, name)
            if report.get("repair_available") and messagebox.askyesno(
                    "Shared 26.000 MHz edge",
                    "12 m and 10 m both include 26.000 MHz in this early experimental file. "
                    "Move the 10 m CAT and operating starts to 26.001 MHz in memory? "
                    "Your original stays unchanged. Choose No to inspect it read-only.", parent=tab):
                original_sha = report["sha256"]
                data = repair_early_overlap(data, name)
                report = analyze_bytes(data, name)
                report["repair"] = {"original_sha256": original_sha, "new_10m_start_khz": 26001}
        except (OSError, BadZipFile, ValueError, RuntimeError, NotImplementedError) as exc:
            current.update(path=None, report=None, image=None)
            set_editable(False)
            refresh_fields()
            summary.set("No package loaded")
            status.set("Open failed. Previous edits cleared.")
            show({"error": str(exc)})
            messagebox.showerror("Package analysis failed", str(exc))
            return
        split.set(False)
        current.update(path=Path(path), report=report, image=None)
        if report["editing_allowed"]:
            try:
                current["image"] = FirmwareImage.load_bytes(data, name)
            except (OSError, ValueError) as exc:
                report["editing_allowed"] = False
                report["status"] = "read-only-load-failure"
                report["diagnostic"] = str(exc)
        refresh_fields()
        set_editable(current["image"] is not None)
        profile = report.get("profile")
        if profile and current["image"]:
            mode = "AUTO" if profile["discovered"] else "KNOWN"
            summary.set(f"{mode}    /    {profile['label']}    •    CAT  0x{profile['cat_offset']:X}"
                        f"    •    Operating  0x{profile['sub_offset']:X}    •    {profile['active_rows']} rows")
            info = ("Shared PK2 / PK3 payload. Check your amplifier model."
                    if len(report.get("matching_extensions", [])) > 1 else
                    "Layout match only. Confirm your model and revision." if profile["discovered"] else
                    "No 60 m table in this release." if profile["cat_count"] == 10 else
                    "Checksums and original byte comparison passed.")
            if "repair" in report:
                info = "Repaired 26.000 MHz overlap in memory. Save to a new filename."
            status.set(f"{name}  •  {info}")
        elif local_only:
            summary.set("READ ONLY")
            status.set(f"{name}  •  {report['diagnostic']}")
        else:
            status.set(f"{report['status']}: {report['diagnostic']}  SHA-256 {report['sha256']}")
        show(report)

    def load_indexed():
        entry = by_label.get(selected.get())
        if entry:
            load_path(library_root() / entry["filename"])

    def open_other():
        path = filedialog.askopenfilename(
            filetypes=[("SPE firmware or ZIP", "*.pk1 *.pk2 *.pk3 *.pk4 *.pk5 *.zip"), ("All files", "*")]
        )
        if path:
            load_path(path)

    summary = tk.StringVar(value="PK1–PK5   /   Local file or ZIP collection")
    if local_only:
        ttk.Label(chooser, textvariable=summary, style="Small.TLabel").grid(row=0, column=1, sticky="w", padx=14)
        ttk.Button(chooser, text="Open firmware…", command=open_other, style="Accent.TButton").grid(row=0, column=0, sticky="w")
    else:
        ttk.Button(chooser, text="Load indexed", command=load_indexed).grid(row=0, column=2, padx=(8, 0))
        ttk.Button(chooser, text="Open other...", command=open_other).grid(row=0, column=3, padx=(8, 0))

    def edited_image():
        original = current["image"]
        if original is None:
            raise ValueError("Open a package with a recognised table layout.")
        candidate = deepcopy(original)
        for band, row_vars in sorted(variables.items()):
            if not candidate.cat_for(band) or not candidate.sub_for(band):
                continue
            try:
                cat_low, cat_high, low, high = (int(variable.get()) for variable in row_vars)
            except ValueError as exc:
                raise ValueError(f"{BANDS[band]} contains a non-numeric edge.") from exc
            cat = candidate.cat_for(band)[0]
            subs = candidate.sub_for(band)
            if (cat.low, cat.high, subs[0].low, subs[-1].high) != (cat_low, cat_high, low, high):
                candidate.set_band(band, cat_low, cat_high, low, high)
        candidate.validate()
        return candidate

    def preview(candidate):
        built = candidate.build()
        report = analyze_bytes(built, candidate.filename)
        if not report["editing_allowed"]:
            raise ValueError(report["diagnostic"])
        previous = current["report"]
        report["source_sha256"] = previous.get("source_sha256", previous["sha256"])
        if "repair" in previous:
            report["repair"] = previous["repair"]
        report["scope"] = "Preview of the last validated in-memory copy"
        current.update(image=candidate, report=report)
        refresh_fields()
        show(report)

    def apply_fields():
        try:
            candidate = edited_image()
            preview(candidate)
            status.set("Range, checksum and unchanged-byte checks passed. Save creates a separate file.")
        except ValueError as exc:
            messagebox.showerror("Edit rejected", str(exc))

    def apply_preset():
        try:
            candidate = edited_image()
            if split.get():
                candidate.split_hf()
            else:
                candidate.continuous_hf(27000)
            preview(candidate)
            status.set("Preset applied in memory. 10 m operating starts at 26.001 MHz, CAT ID 09 at 27.900 MHz. No LCD relabelling."
                       if split.get() else "Continuous HF applied in memory. 1.800–29.999 MHz with a 27.000 / 27.001 MHz crossover.")
        except ValueError as exc:
            messagebox.showerror("Preset rejected", str(exc))

    def save_new():
        try:
            candidate = edited_image()
            suffix = candidate.profile.extension
            path = filedialog.asksaveasfilename(
                defaultextension=suffix,
                initialfile=f"{Path(candidate.filename).stem}_M9XDT_EXPERIMENTAL{suffix}",
                filetypes=[(f"SPE {suffix.upper()} package", "*" + suffix)],
            )
            if not path:
                return
            digest = candidate.save_new(path)
            preview(candidate)
            status.set(f"Reopened {Path(path).name}  •  SHA-256 {digest}")
            messagebox.showinfo(
                "Saved",
                "A new experimental package was written and reopened through the checksum/profile checks. "
                "No amplifier transfer was attempted.",
            )
        except (OSError, ValueError) as exc:
            messagebox.showerror("Save blocked", str(exc))

    def export_report():
        report = current["report"]
        if not report:
            return
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            with Path(path).open("x", encoding="utf-8") as handle:
                json.dump(report, handle, indent=2)
        except OSError as exc:
            messagebox.showerror("Export failed", str(exc))

    split = tk.BooleanVar(value=False)
    if local_only:
        split_button = ttk.Checkbutton(chooser, text="11 m split preset", variable=split, state="disabled")
        split_button.grid(row=0, column=2, sticky="e")
    else:
        split_button = ttk.Checkbutton(actions, text="11 m split preset", variable=split, state="disabled")
        split_button.grid(row=0, column=3)
    def hint(*_):
        if current["image"]:
            status.set("Apply preset for 10 m operating from 26.001 MHz and CAT ID 09 from 27.900 MHz. LCD labels stay original."
                       if split.get() else "Apply preset for the standard 27.000 / 27.001 MHz crossover.")
    split.trace_add("write", hint)
    preset_button = ttk.Button(actions, text="Apply continuous HF preset", command=apply_preset, state="disabled")
    preset_button.grid(row=0, column=0, padx=(0, 8))
    apply_button = ttk.Button(actions, text="Validate entered edges", command=apply_fields, state="disabled")
    apply_button.grid(row=0, column=1, padx=(0, 8))
    save_button = ttk.Button(actions, text="Save as new package...", command=save_new, state="disabled",
                             style="Accent.TButton")
    save_button.grid(row=0, column=2, padx=(0, 8))
    ttk.Button(actions, text="Export diagnostics...", command=export_report).grid(row=0, column=5)
    if initial_path is not None:
        load_path(initial_path)
    elif labels:
        load_indexed()
    return tab
