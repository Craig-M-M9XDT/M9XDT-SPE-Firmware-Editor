"""Standalone Windows front end for the offline ATU Memory Lab."""
import argparse
import json
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from atu_memory_lab import PROFILES, MemoryKey, MemoryLab, demo


class LabWindow:
    def __init__(self, root):
        self.root = root
        self.lab = MemoryLab()
        root.title("M9XDT ATU Memory Lab v4.5 - Pre-release")
        root.geometry("750x510")
        root.minsize(640, 470)
        panel = ttk.Frame(root, padding=20)
        panel.pack(fill="both", expand=True)
        panel.columnconfigure(1, weight=1)
        ttk.Label(panel, text="M9XDT | ATU Memory Lab", font=("Segoe UI", 19, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(panel, text="v4.5 pre-release - Offline simulation only", font=("Segoe UI", 11)).grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 6))
        ttk.Label(panel, text="No amplifier connection, firmware editing or physical tuning.").grid(row=2, column=0, columnspan=3, sticky="w", pady=(0, 14))
        self.fields = {
            "Model": tk.StringVar(value="2K-FA"),
            "Context": tk.StringVar(),
            "Antenna": tk.StringVar(),
            "Display band": tk.StringVar(value="10m"),
            "Synthetic slot": tk.StringVar(value="example"),
            "Annotation": tk.StringVar(),
        }
        self.boxes = {}
        for row, (label, variable) in enumerate(self.fields.items(), 3):
            ttk.Label(panel, text=label).grid(row=row, column=0, sticky="w", pady=5, padx=(0, 14))
            if label in ("Model", "Context", "Antenna", "Display band"):
                choices = list(PROFILES) if label == "Model" else (["10m", "11m"] if label == "Display band" else [])
                box = ttk.Combobox(panel, textvariable=variable, values=choices, state="readonly")
                self.boxes[label] = box
            else:
                box = ttk.Entry(panel, textvariable=variable)
            box.grid(row=row, column=1, columnspan=2, sticky="ew", pady=5)
        self.boxes["Model"].bind("<<ComboboxSelected>>", self.refresh_model)
        self.refresh_model()
        buttons = ttk.Frame(panel)
        buttons.grid(row=9, column=0, columnspan=3, sticky="ew", pady=(16, 4))
        for name, action in (("Remember", self.remember), ("Recall", self.recall), ("Forget", self.forget),
                             ("Export JSON", self.export_json), ("Import JSON", self.import_json),
                             ("Run demo", self.run_demo)):
            ttk.Button(buttons, text=name, command=action).pack(side="left", padx=(0, 5))
        self.status = tk.StringVar(value="Ready. Create separate synthetic records for each display band.")
        ttk.Label(panel, textvariable=self.status, wraplength=650).grid(row=10, column=0, columnspan=3, sticky="w", pady=8)
        ttk.Label(panel, text="Hardware behaviour is unverified. Settings in this lab never control RF.").grid(row=11, column=0, columnspan=3, sticky="w")

    def refresh_model(self, _event=None):
        p = PROFILES[self.fields["Model"].get()]
        self.boxes["Context"]["values"] = p.contexts
        self.fields["Context"].set(p.contexts[0])
        self.boxes["Antenna"]["values"] = tuple(range(1, p.antennas + 1))
        self.fields["Antenna"].set("1")

    def key(self):
        return MemoryKey(self.fields["Model"].get(), self.fields["Context"].get(),
                         int(self.fields["Antenna"].get()), self.fields["Display band"].get(),
                         self.fields["Synthetic slot"].get())

    def remember(self):
        try:
            key = self.key()
            self.lab.remember(key, self.fields["Annotation"].get())
            self.status.set(f"Saved synthetic {key.band} annotation in memory.")
        except (TypeError, ValueError) as exc:
            messagebox.showerror("Invalid record", str(exc), parent=self.root)

    def recall(self):
        try:
            key = self.key()
            value = self.lab.recall(key)
            self.fields["Annotation"].set(value or "")
            self.status.set(f"{key.band}: " + ("record recalled" if value is not None else "no record - no fallback"))
        except (TypeError, ValueError) as exc:
            messagebox.showerror("Invalid record", str(exc), parent=self.root)

    def forget(self):
        try:
            self.lab.forget(self.key())
            self.fields["Annotation"].set("")
            self.status.set("Selected synthetic record removed.")
        except (TypeError, ValueError) as exc:
            messagebox.showerror("Invalid record", str(exc), parent=self.root)

    def export_json(self):
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".json", filetypes=[("Lab JSON", "*.json")], initialfile="atu-memory-lab.json")
        if path:
            try:
                if Path(path).suffix.lower() != ".json":
                    raise ValueError("Use a .json file")
                Path(path).write_text(self.lab.to_json(), encoding="utf-8")
                self.status.set("Lab JSON exported.")
            except (OSError, ValueError) as exc:
                messagebox.showerror("Export failed", str(exc), parent=self.root)

    def import_json(self):
        path = filedialog.askopenfilename(parent=self.root, filetypes=[("Lab JSON", "*.json")])
        if path:
            try:
                if Path(path).suffix.lower() != ".json":
                    raise ValueError("Use a .json file")
                if Path(path).stat().st_size > 2_000_000:
                    raise ValueError("Lab file is too large")
                candidate = MemoryLab.from_json(Path(path).read_text(encoding="utf-8"))
                if messagebox.askyesno("Replace in-memory lab?", "Import replaces the current in-memory annotations. Continue?", parent=self.root):
                    self.lab = candidate
                    self.fields["Annotation"].set("")
                    self.status.set("Lab JSON imported.")
            except (OSError, ValueError, TypeError) as exc:
                messagebox.showerror("Import failed", str(exc), parent=self.root)

    def run_demo(self):
        report = demo()
        text = "\n".join(f"{model}: {'PASS' if row['10m_unchanged'] and row['11m_independent'] else 'FAIL'}"
                         for model, row in report.items())
        messagebox.showinfo("Offline demo results", text + "\n\nHardware verified: No", parent=self.root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", type=Path, help="Run a GUI launch smoke check and write a JSON report")
    args = parser.parse_args()
    root = tk.Tk()
    window = LabWindow(root)
    if args.self_test:
        root.update_idletasks()
        report = demo()
        passed = all(row["10m_unchanged"] and row["11m_independent"] for row in report.values())
        args.self_test.write_text(json.dumps({"gui_created": True, "demo_passed": passed, "models": report}), encoding="utf-8")
        root.destroy()
        return 0 if passed else 1
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
