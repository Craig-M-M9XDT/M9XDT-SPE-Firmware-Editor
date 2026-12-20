"""FCC application chrome with an overlay navigation bar.

The header is a presentation feature only. It never changes connection state,
firmware state, or amplifier commands.
"""
from dataclasses import dataclass
import time
import tkinter as tk
from tkinter import ttk


@dataclass
class HeaderState:
    timeout: float = 5.0
    visible: bool = True
    pinned: bool = False
    deadline: float = 0.0

    def reveal(self, now):
        self.visible = True
        self.deadline = now + self.timeout

    def hide(self):
        if not self.pinned:
            self.visible = False

    def advance(self, now, engaged=False):
        if self.pinned or engaged:
            self.reveal(now)
        elif self.visible and now >= self.deadline:
            self.hide()
        return self.visible


class PageDeck(ttk.Frame):
    """Switch persistent pages without closing or recreating their content."""
    def __init__(self, parent):
        super().__init__(parent, takefocus=True)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.pages = []
        self.labels = {}
        self.current = None
        self.on_change = None

    def add(self, page, *, text):
        self.pages.append(page)
        self.labels[page] = text
        page.grid(row=0, column=0, sticky="nsew")
        if self.current is None:
            self.select(page)
        else:
            page.grid_remove()

    def insert(self, index, page):
        self.pages.remove(page)
        self.pages.insert(index, page)

    def select(self, page=None):
        if page is None:
            return self.current
        if page not in self.labels:
            raise ValueError("Unknown page")
        if page is not self.current:
            if self.current is not None:
                self.current.grid_remove()
            self.current = page
            page.grid()
            if self.on_change:
                self.on_change(page)
        return page


NAV_LABELS = {"Firmware editor": "Firmware", "Live amplifier": "Live amplifier",
              "How to use": "Guide", "Recovered releases": "Releases",
              "About & Donate": "About"}


class AppShell(ttk.Frame):
    """Header overlays the content while unpinned, so controls stay put."""
    def __init__(self, root, version, *, clock=time.monotonic):
        super().__init__(root)
        self.root = root
        self.clock = clock
        self.header_state = HeaderState()
        self.header_state.reveal(self.clock())
        self.timer = None
        self.focus_mode = False
        self.keyboard_hold = False
        self.buttons = {}
        self.settings_button = None
        self.pack(fill="both", expand=True)

        footer = ttk.Frame(self, style="ShellFooter.TFrame", padding=(12, 3))
        footer.pack(side="bottom", fill="x")
        ttk.Label(footer, text=version, style="ShellFooter.TLabel").pack(side="left", padx=12)
        self.footer_hint = ttk.Label(footer, text="F10 Menu   •   F11 Full screen",
                                    style="ShellFooter.TLabel")
        self.footer_hint.pack(side="right")

        # The reveal strip always occupies the same small amount of space.
        self.edge = ttk.Label(self, text="⌄  MENU", style="Reveal.TLabel", anchor="center",
                              cursor="hand2", takefocus=True)
        self.edge.pack(side="top", fill="x")
        self.edge.bind("<Enter>", self._show_on_hover)
        self.edge.bind("<Button-1>", self._show_keyboard)
        self.edge.bind("<Return>", self._show_keyboard)
        self.edge.bind("<space>", self._show_keyboard)

        self.deck = PageDeck(self)
        self.deck.pack(fill="both", expand=True, padx=8, pady=(5, 7))
        self.deck.on_change = self._selected

        self.header = ttk.Frame(self, style="ShellHeader.TFrame", padding=(10, 7))
        brand = ttk.Frame(self.header, style="ShellHeader.TFrame")
        brand.pack(side="left", padx=(0, 13))
        ttk.Label(brand, text="M9XDT", style="ShellBrand.TLabel").pack(anchor="w")
        ttk.Label(brand, text="SPE  /  CONTROL", style="ShellSubbrand.TLabel").pack(anchor="w")
        self.nav = ttk.Frame(self.header, style="ShellHeader.TFrame")
        self.nav.pack(side="left")
        self.fullscreen_button = ttk.Button(self.header, text="Full screen", style="Chrome.TButton",
                                           command=self.toggle_fullscreen)
        self.fullscreen_button.pack(side="right", padx=(3, 0))
        self.pin_button = ttk.Button(self.header, text="Pin menu", style="Chrome.TButton",
                                     command=self.toggle_pin)
        self.pin_button.pack(side="right", padx=(3, 0))
        self.hide_button = ttk.Button(self.header, text="Hide", style="Chrome.TButton",
                                      command=self.hide)
        self.hide_button.pack(side="right", padx=(6, 0))
        self.header.bind("<Enter>", self._show_on_hover)
        self.root.bind("<F10>", self._show_keyboard, add="+")
        self.root.bind("<F11>", self._fullscreen_key, add="+")
        self.root.bind("<Escape>", self._escape, add="+")
        self.bind("<Destroy>", self._destroy, add="+")
        self._render()

    def build_navigation(self, settings_command=None):
        for button in self.buttons.values():
            button.destroy()
        self.buttons.clear()
        if self.settings_button is not None:
            self.settings_button.destroy()
            self.settings_button = None
        for index, page in enumerate(self.deck.pages):
            label = self.deck.labels[page]
            text = NAV_LABELS.get(label, label)
            button = ttk.Button(self.nav, text=text, style="Nav.TButton",
                                command=lambda p=page: self.choose(p))
            button.pack(side="left", padx=2)
            self.buttons[page] = button
            if index < 9:
                self.root.bind(f"<Control-Key-{index+1}>",
                               lambda event, p=page: self._choose_key(p), add="+")
        if settings_command is not None:
            def open_settings():
                if not self.header_state.pinned:
                    self.hide()
                settings_command()
            self.settings_button = ttk.Button(self.nav, text="Settings", style="Nav.TButton",
                                              command=open_settings)
            self.settings_button.pack(side="left", padx=2)
        self._selected(self.deck.current)

    def _selected(self, page):
        for item, button in self.buttons.items():
            button.configure(style="Selected.Nav.TButton" if item is page else "Nav.TButton")

    def choose(self, page):
        self.deck.select(page)
        self.keyboard_hold = False
        self.deck.focus_set()
        if not self.header_state.pinned:
            self.hide()
        else:
            self.reveal()

    def _choose_key(self, page):
        self.choose(page)
        return "break"

    def start(self):
        self.reveal()
        if self.timer is None:
            self.timer = self.after(100, self._poll)

    def _show_on_hover(self, _event=None):
        self.reveal()

    def _show_keyboard(self, _event=None):
        self.keyboard_hold = True
        self.reveal()
        button = self.buttons.get(self.deck.current)
        if button:
            button.focus_set()
        return "break"

    def reveal(self):
        self.header_state.reveal(self.clock())
        self._render()

    def hide(self):
        self.keyboard_hold = False
        self.deck.focus_set()
        self.header_state.hide()
        self._render()

    def toggle_pin(self):
        self.header_state.pinned = not self.header_state.pinned
        self.keyboard_hold = False
        self.deck.focus_set()
        self.reveal()
        self.pin_button.configure(text="Unpin menu" if self.header_state.pinned else "Pin menu")
        self.hide_button.state(["disabled"] if self.header_state.pinned else ["!disabled"])

    def toggle_fullscreen(self):
        target = not self.focus_mode
        self.root.attributes("-fullscreen", target)
        self.focus_mode = target
        self.fullscreen_button.configure(text="Exit full screen" if target else "Full screen")
        self.footer_hint.configure(text="F10 Menu   •   Esc / F11 Exit full screen" if target
                                   else "F10 Menu   •   F11 Full screen")
        self.keyboard_hold = False
        self.deck.focus_set()
        self.reveal()

    def _fullscreen_key(self, _event=None):
        self.toggle_fullscreen()
        return "break"

    def _escape(self, _event=None):
        if self.focus_mode:
            self.toggle_fullscreen()
            return "break"
        if self.header_state.visible and not self.header_state.pinned and self.keyboard_hold:
            self.hide()
            return "break"
        return None

    @staticmethod
    def _inside(widget, ancestor):
        while widget is not None:
            if widget is ancestor:
                return True
            widget = getattr(widget, "master", None)
        return False

    def _engaged(self):
        # Use Tk's own window hit testing, not global event hooks.
        x, y = self.winfo_pointerxy()
        try:
            under = self.winfo_containing(x, y)
        except (KeyError, tk.TclError):
            under = None
        pointer_in_menu = (self._inside(under, self.edge)
                           or (self.header_state.visible and self._inside(under, self.header)))
        try:
            focused = self.focus_get()
        except (KeyError, tk.TclError):
            focused = None
        keyboard_in_menu = self.keyboard_hold and self._inside(focused, self.header)
        if self.keyboard_hold and not keyboard_in_menu:
            self.keyboard_hold = False
        return pointer_in_menu or keyboard_in_menu

    def advance(self, now, engaged=False):
        self.header_state.advance(now, engaged)
        self._render()

    def _poll(self):
        self.advance(self.clock(), self._engaged())
        self.timer = self.after(100, self._poll)

    def _render(self):
        manager = self.header.winfo_manager()
        if self.header_state.pinned:
            if manager != "pack":
                self.header.place_forget()
                self.header.pack(side="top", fill="x", before=self.deck)
        elif self.header_state.visible:
            if manager != "place":
                self.header.pack_forget()
                self.header.place(x=0, y=0, relwidth=1, anchor="nw")
                self.header.lift()
        elif manager:
            self.header.pack_forget()
            self.header.place_forget()

    def _destroy(self, event):
        if event.widget is self and self.timer is not None:
            self.after_cancel(self.timer)
            self.timer = None
