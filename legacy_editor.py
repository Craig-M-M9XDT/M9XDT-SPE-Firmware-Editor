"""Native Tk Legacy Editor tab backed by the guarded firmware core."""

from pathlib import Path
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
)


def add_legacy_tab(notebook, *, local_only=False, initial_path=None, on_image=None):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    tab = ttk.Frame(notebook, padding=12)
    notebook.add(tab, text="Firmware editor" if local_only else "Legacy editor")
    tab.columnconfigure(0, weight=1)
    tab.rowconfigure(6, weight=1)

    ttk.Label(tab, text="EXPERIMENTAL FIRMWARE EDITING • Use at your own risk • No warranty",
              style="Banner.TLabel").grid(row=0, column=0, sticky="ew", pady=(0, 5))

    ttk.Label(tab, text="SPE Firmware Editor" if local_only else "M9XDT / Verified Legacy Firmware Editor", style="Title.TLabel").grid(
        row=1, column=0, sticky="w"
    )
    ttk.Label(
        tab,
        text=(
            "Open a firmware file from your PC." if local_only else
            "Recovered firmware library | Exact layout/fingerprint gate | Unknown packages remain read-only | "
            "No amplifier communication or automatic upload"
        ),
        wraplength=1020,
    ).grid(row=2, column=0, sticky="w", pady=(0, 8))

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
    widgets = []
    for display_row, band in enumerate(DISPLAY_BAND_IDS, 1):
        ttk.Label(fields, text=BANDS[band]).grid(row=display_row, column=0, sticky="w", padx=4, pady=1)
        row_vars = [tk.StringVar() for _ in range(4)]
        row_widgets = []
        for column, variable in enumerate(row_vars, 1):
            widget = ttk.Entry(fields, textvariable=variable, width=12, state="disabled")
            widget.grid(row=display_row, column=column, sticky="ew", padx=4, pady=1)
            row_widgets.append(widget)
        variables[band] = row_vars
        widgets.extend(row_widgets)
    for column in range(1, 5):
        fields.columnconfigure(column, weight=1)

    lower = ttk.Panedwindow(tab, orient="horizontal")
    lower.grid(row=6, column=0, sticky="nsew", pady=(8, 0))
    actions = ttk.Frame(lower, padding=(0, 0, 8, 0))
    diagnostics = ttk.Frame(lower)
    lower.add(actions, weight=1)
    lower.add(diagnostics, weight=4)
    diagnostics.rowconfigure(0, weight=1)
    diagnostics.columnconfigure(0, weight=1)
    output = tk.Text(
        diagnostics,
        bg="#0F0F1A",
        fg="#C8D8E8",
        insertbackground="white",
        font=ui_font(9, mono=True),
        wrap="word",
        height=14,
    )
    output.grid(row=0, column=0, sticky="nsew")
    scrollbar = ttk.Scrollbar(diagnostics, orient="vertical", command=output.yview)
    scrollbar.grid(row=0, column=1, sticky="ns")
    output.configure(yscrollcommand=scrollbar.set)

    def show(report):
        output.configure(state="normal")
        output.delete("1.0", "end")
        output.insert("end", json.dumps(report, indent=2))
        output.configure(state="disabled")

    def set_editable(enabled):
        state = "normal" if enabled else "disabled"
        for widget in widgets:
            widget.configure(state=state)
        preset_button.configure(state=state)
        apply_button.configure(state=state)
        save_button.configure(state=state)

    def refresh_fields():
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

    def load_path(path):
        try:
            data, name = read_user_package(path)
            report = analyze_bytes(data, name)
        except (OSError, BadZipFile, ValueError, RuntimeError, NotImplementedError) as exc:
            messagebox.showerror("Package analysis failed", str(exc))
            return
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
        if local_only:
            status.set(f"{name}  •  Editable offline  •  {profile['label']}" if profile and current["image"] else
                       f"{name}  •  Read-only. {report['diagnostic']}")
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

    if local_only:
        ttk.Button(chooser, text="Open firmware…", command=open_other, style="Accent.TButton").grid(row=0, column=0, sticky="w")
    else:
        ttk.Button(chooser, text="Load indexed", command=load_indexed).grid(row=0, column=2, padx=(8, 0))
        ttk.Button(chooser, text="Open other...", command=open_other).grid(row=0, column=3, padx=(8, 0))

    def edited_image():
        original = current["image"]
        if original is None:
            raise ValueError("No verified editing profile is loaded.")
        candidate = FirmwareImage.load_bytes(original.source, original.filename)
        for band, row_vars in sorted(variables.items()):
            if not candidate.cat_for(band) or not candidate.sub_for(band):
                continue
            try:
                cat_low, cat_high, low, high = (int(variable.get()) for variable in row_vars)
            except ValueError as exc:
                raise ValueError(f"{BANDS[band]} contains a non-numeric edge.") from exc
            candidate.set_band(band, cat_low, cat_high, low, high)
        candidate.validate()
        return candidate

    def apply_fields():
        try:
            candidate = edited_image()
            candidate.build()
            current["image"] = candidate
            refresh_fields()
            status.set("Edits pass range, overlap, checksum and verified-profile checks. Save creates a new file.")
        except ValueError as exc:
            messagebox.showerror("Edit rejected", str(exc))

    def apply_preset():
        try:
            candidate = edited_image()
            candidate.continuous_hf(27000)
            candidate.build()
            current["image"] = candidate
            refresh_fields()
            status.set("Continuous HF preset applied in memory: 1.800-29.999 MHz, with the 12/10 m crossover at 27.000/27.001 MHz.")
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
            status.set(f"Saved new verified package: {path} | SHA-256 {digest}")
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

    apply_button = ttk.Button(actions, text="Validate entered edges", command=apply_fields, state="disabled")
    apply_button.pack(fill="x", pady=(0, 5))
    preset_button = ttk.Button(actions, text="Apply continuous HF preset", command=apply_preset, state="disabled")
    preset_button.pack(fill="x", pady=5)
    save_button = ttk.Button(actions, text="Save as new package...", command=save_new, state="disabled")
    save_button.pack(fill="x", pady=5)
    ttk.Button(actions, text="Export diagnostics...", command=export_report).pack(fill="x", pady=5)
    ttk.Label(
        actions,
        text=(
            "Read-only status is intentional when a layout is not proven. Saving never overwrites the opened package. "
            "Physical amplifier acceptance and RF behavior are not validated by these offline checks."
        ),
        wraplength=230,
    ).pack(anchor="w", pady=(10, 0))

    if initial_path is not None:
        load_path(initial_path)
    elif labels:
        load_indexed()
    return tab
