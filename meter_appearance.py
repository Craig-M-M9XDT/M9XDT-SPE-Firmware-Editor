"""Local meter appearance preferences and optional image artwork."""
from dataclasses import dataclass, asdict, field
from pathlib import Path
import json
from platform_ui import appearance_path
import re
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk

# Keep the six stored colour slots compatible with existing installations.
# The retired antenna meter occupied slot 1. Leave it intact on save.
METER_NAMES = ("RF output", "ATU SWR", "PA voltage", "PA current", "Temperature")
COLOUR_SLOTS = (0, 2, 3, 4, 5)
FRAME_RATES = {"Smooth (60 FPS)": 60, "Balanced (30 FPS)": 30, "Instant (no animation)": 0}
RETURN_TIMES = {"Quick (0.6 s)": .6, "Gentle (1.2 s)": 1.2, "Slow (2 s)": 2.0, "Instant": 0.0}
RF_MODES = ("Instant", "AVG (samples)", "PEP proxy (sample peak)")
TEMP_SCALES = ("As reported", "°C", "°F")


def valid_color(value, fallback):
    return value.upper() if isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value) else fallback


@dataclass
class Appearance:
    accents: list = field(default_factory=lambda: ["#00B4D8"] * 6)
    trails: list = field(default_factory=lambda: ["#FFB84D"] * 6)
    face: str = "#142131"
    background: str = ""
    image_strength: int = 30
    show_trail: bool = True
    layout: str = "Analogue"
    motion: str = "Smooth (60 FPS)"
    return_time: str = "Gentle (1.2 s)"
    rf_mode: str = "Instant"
    temp_scale: str = "As reported"

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            return cls()
        out = cls()
        for key, default in (("accents", "#00B4D8"), ("trails", "#FFB84D")):
            values = data.get(key, [])
            if isinstance(values, list):
                setattr(out, key, [valid_color(values[i], default) if i < len(values) else default
                                   for i in range(6)])
        out.face = valid_color(data.get("face"), out.face)
        if isinstance(data.get("background"), str):
            out.background = data["background"]
        if type(data.get("image_strength")) is int:
            out.image_strength = max(0, min(60, data["image_strength"]))
        if type(data.get("show_trail")) is bool:
            out.show_trail = data["show_trail"]
        if data.get("layout") in ("Analogue", "Segmented bars"):
            out.layout = data["layout"]
        for key, choices in (("motion", tuple(FRAME_RATES)), ("return_time", tuple(RETURN_TIMES)),
                             ("rf_mode", RF_MODES),
                             ("temp_scale", TEMP_SCALES)):
            if data.get(key) in choices:
                setattr(out, key, data[key])
        return out


def preference_path():
    return appearance_path()


def load_appearance(path=None):
    try:
        return Appearance.from_dict(json.loads(Path(path or preference_path()).read_text(encoding="utf-8")))
    except (ValueError, OSError):
        return Appearance()


def save_appearance(settings, path=None):
    path = Path(path or preference_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")
    temp.replace(path)


def mix(color, other, fraction):
    parts = [round(int(color[i:i+2],16)*(1-fraction)+int(other[i:i+2],16)*fraction) for i in (1,3,5)]
    return "#"+"".join(f"{p:02X}" for p in parts)


def high_contrast(face):
    # Choose readable neutral scale text for the selected face.
    rgb = [int(face[i:i+2],16)/255 for i in (1,3,5)]
    luminance = sum(c*k for c,k in zip(rgb,(.2126,.7152,.0722)))
    return "#0F1722" if luminance > .55 else "#DDEAF5"


class Wallpaper:
    """One locally selected image, cropped across all visible meters."""
    def __init__(self):
        self.source = None
        self.generation = 0
        self.scaled = None
        self.key = None

    def load(self, filename):
        if not filename:
            self.source = None
        else:
            from PIL import Image, ImageOps
            p = Path(filename)
            if p.stat().st_size > 32*1024*1024:
                raise ValueError("Choose an image under 32 MB")
            with Image.open(p) as original:
                if original.width*original.height > 30_000_000:
                    raise ValueError("Choose an image under 30 megapixels")
                image = ImageOps.exif_transpose(original).convert("RGB")
                image.thumbnail((2400, 1800))
                self.source = image.copy()
        self.generation += 1
        self.scaled = None
        self.key = None

    def tile(self, gw, gh, x, y, w, h, face, strength):
        if self.source is None or not strength:
            return None
        from PIL import Image, ImageOps
        W, H = max(w,gw), max(h,gh)
        key = (W,H,face,strength,self.generation)
        if self.key != key:
            scaled = ImageOps.fit(self.source,(W,H),method=Image.Resampling.LANCZOS)
            self.scaled = Image.blend(Image.new("RGB",(W,H),face),scaled,strength/100)
            self.key = key
        x = max(0,min(W-w,x))
        y = max(0,min(H-h,y))
        return self.scaled.crop((x,y,x+w,y+h))


class AppearanceDialog(tk.Toplevel):
    def __init__(self, parent, settings, wallpaper, changed):
        super().__init__(parent)
        self.title("Meter appearance")
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self.settings, self.wallpaper, self.changed = settings, wallpaper, changed
        panel = ttk.Frame(self, padding=16)
        panel.pack(fill="both", expand=True)
        panel.columnconfigure(1, weight=1)
        ttk.Label(panel, text="Meter appearance", style="Guide.TLabel").grid(row=0,column=0,columnspan=3,sticky="w",pady=(0,10))
        self.selection = ttk.Combobox(panel, values=("All meters", *METER_NAMES), state="readonly", width=18)
        self.selection.set("All meters")
        self.selection.grid(row=1,column=1,columnspan=2,sticky="ew")
        ttk.Label(panel,text="Change colours for").grid(row=1,column=0,sticky="w",padx=(0,10))
        for row, (label, kind) in enumerate((("Needle / meter colour", "accents"), ("Peak drag colour", "trails"),
                                             ("Meter face colour", "face")), 2):
            ttk.Label(panel,text=label).grid(row=row,column=0,sticky="w",pady=4)
            ttk.Button(panel,text="Choose colour…",command=lambda k=kind: self.choose_color(k)).grid(row=row,column=1,columnspan=2,sticky="ew")
        ttk.Label(panel,text="Background image").grid(row=5,column=0,sticky="w",pady=4)
        ttk.Button(panel,text="Choose image…",command=self.choose_image).grid(row=5,column=1,sticky="ew")
        ttk.Button(panel,text="Clear",command=self.clear_image).grid(row=5,column=2,sticky="ew",padx=(5,0))
        self.image_label = ttk.Label(panel,text=Path(settings.background).name if settings.background else "No image",wraplength=260)
        self.image_label.grid(row=6,column=1,columnspan=2,sticky="w")
        self.strength = tk.IntVar(value=settings.image_strength)
        ttk.Label(panel,text="Image strength").grid(row=7,column=0,sticky="w",pady=4)
        ttk.Scale(panel,from_=0,to=60,variable=self.strength,command=self.set_strength).grid(row=7,column=1,columnspan=2,sticky="ew")
        self.trail = tk.BooleanVar(value=settings.show_trail)
        ttk.Checkbutton(panel,text="Show two-second peak drag shadow",variable=self.trail,command=self.toggle_trail).grid(row=8,column=0,columnspan=3,sticky="w",pady=(8,4))
        ttk.Button(panel,text="Reset defaults",command=self.reset).grid(row=9,column=0,sticky="w",pady=(8,0))
        ttk.Button(panel,text="Done",style="Accent.TButton",command=self.destroy).grid(row=9,column=2,sticky="e",pady=(8,0))

    def choose_color(self, kind):
        choice = self.selection.current()
        indexes = COLOUR_SLOTS if choice == 0 else (COLOUR_SLOTS[choice-1],)
        old = self.settings.face if kind=="face" else getattr(self.settings,kind)[next(iter(indexes))]
        _, picked = colorchooser.askcolor(color=old,parent=self)
        if picked:
            if kind=="face":
                self.settings.face = valid_color(picked,old)
            else:
                for i in indexes:
                    getattr(self.settings,kind)[i] = valid_color(picked,old)
            self.changed()

    def choose_image(self):
        path = filedialog.askopenfilename(parent=self,filetypes=[("Images","*.png *.jpg *.jpeg *.webp *.bmp *.gif"),("All files","*.*")])
        if not path:
            return
        try:
            self.wallpaper.load(path)
        except (OSError, ValueError, ImportError) as exc:
            messagebox.showerror("Background image",str(exc),parent=self)
            return
        self.settings.background = path
        self.image_label.configure(text=Path(path).name)
        self.changed()

    def clear_image(self):
        self.wallpaper.load("")
        self.settings.background = ""
        self.image_label.configure(text="No image")
        self.changed()

    def set_strength(self, value):
        self.settings.image_strength = int(float(value))
        self.changed()

    def toggle_trail(self):
        self.settings.show_trail = self.trail.get()
        self.changed()

    def reset(self):
        defaults = Appearance()
        self.settings.__dict__.update(defaults.__dict__)
        self.wallpaper.load("")
        self.image_label.configure(text="No image")
        self.strength.set(defaults.image_strength)
        self.trail.set(defaults.show_trail)
        self.changed()
