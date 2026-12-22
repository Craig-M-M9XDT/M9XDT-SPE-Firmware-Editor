"""Original rounded FCC styling for named ttk buttons.

Keep native ttk button semantics: keyboard focus, disabled states and commands.
"""
from PIL import Image, ImageDraw, ImageTk


def install_rounded_styles(root, style):
    # Nine-slice elements keep the corners rounded regardless of button size.
    # Each palette is fill, outline, and text; a focus state remains visible.
    themes = {
        "TButton": ("#203040", "#3A5369", "#E3EDF6"),
        "Accent.TButton": ("#00B4D8", "#27C3DF", "#0F1722"),
        "Operate.TButton": ("#1F513B", "#398B68", "#D8F5E4"),
        "Shutdown.TButton": ("#422C35", "#78505D", "#F4D7DB"),
        "Nav.TButton": ("#142131", "#142131", "#C8D8E8"),
        "Selected.Nav.TButton": ("#203B4E", "#32738C", "#60D8F1"),
        "Chrome.TButton": ("#203040", "#334A60", "#C8D8E8"),
    }
    images = []

    def surface(fill, outline, backing):
        im = Image.new("RGBA", (48*3, 34*3), backing)
        draw = ImageDraw.Draw(im)
        draw.rounded_rectangle((1, 1, 48*3-2, 34*3-2), radius=30, fill=fill,
                               outline=outline, width=3)
        photo = ImageTk.PhotoImage(im.resize((48, 34), Image.Resampling.LANCZOS), master=root)
        images.append(photo)
        return photo

    for index, (name, (fill, outline, foreground)) in enumerate(themes.items()):
        # No default clam focus/outline elements: notably prevents the stray
        # rectangle across the unused portion of the navigation header.
        element = f"FCC{index}.rounded"
        backing = "#142131" if "Nav" in name else "#0F0F1A"
        normal = surface(fill, outline, backing)
        disabled = surface("#192635", "#293746", backing)
        pressed = surface("#293D50", "#60C5DB", backing)
        active = surface(fill, "#60C5DB", backing)
        focused = surface(fill, "#C8F0FF", backing)
        style.element_create(element, "image", normal, ("disabled", disabled),
                             ("pressed", pressed), ("focus", focused),
                             ("active", active), border=(11, 11, 11, 11), padding=(5, 3), sticky="nsew")
        style.layout(name, [(element, {"sticky": "nsew", "children": [
            ("Button.padding", {"sticky": "nsew", "children": [
                ("Button.label", {"sticky": "nsew"})]})]})])
        style.configure(name, foreground=foreground,
                        padding=(7, 4) if "Nav" not in name else (8, 5), anchor="center", width=0)
        style.map(name, foreground=[("disabled", "#698094"), ("pressed", "#E3EDF6")])
    # Tcl images are named references; keep Python owners alive for the window.
    root._fcc_button_images = images
