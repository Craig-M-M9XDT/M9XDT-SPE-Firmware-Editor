import tkinter as tk
from tkinter import ttk
from types import SimpleNamespace
import unittest

from live_amp import Monitor
from legacy_editor import add_legacy_tab
from amp_connection import Endpoint, parse_status
from test_live_amp import EXAMPLE, frame


class GuiTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("No graphical display")
        self.root.withdraw()
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack()
        self.monitor = Monitor(self.notebook)
        self.root.update_idletasks()

    def tearDown(self):
        if hasattr(self, "root"):
            self.root.destroy()

    def test_transport_panel_and_control_state(self):
        m = self.monitor
        m.transport.set("SPE LAN-UNIT")
        m.transport_changed()
        self.assertEqual(m.address.winfo_manager(), "pack")
        self.assertEqual(m.port.winfo_manager(), "")
        m.endpoint = Endpoint("LAN", "192.168.1.10")
        m.feeds["amp"] = {"stop": __import__("threading").Event()}
        m.display(parse_status(frame(EXAMPLE)), "")
        self.assertFalse(m.controls["operate"].instate(["disabled"]))
        m.display(parse_status(frame(EXAMPLE.replace(b"S,R", b"O,T"))), "")
        self.assertTrue(m.controls["operate"].instate(["disabled"]))
        m.feeds.clear()
        m.display(None, "Offline")
        self.assertTrue(m.controls["display"].instate(["disabled"]))

    def test_filter_selection_and_reload(self):
        m = self.monitor
        image = SimpleNamespace(profile=SimpleNamespace(family="Expert 2K-FA", label="Test"),
            sub=[SimpleNamespace(band=b, low=f, high=f+20, slot=b, filter=b)
                for b,f in ((1,3500),(2,7000),(10,5350))])
        m.set_image(image)
        self.assertEqual(tuple(m.grid.item(i, "values")[0] for i in m.grid.get_children()),
                         ("80 m", "60 m", "40 m"))
        m.band_filter.set("60 m")
        m.filter_rows()
        self.assertEqual(len(m.grid.get_children()), 1)
        m.freq.set("5355")
        self.assertIn("ATU slot 10", m.summary.cget("text"))
        m.set_image(None)
        self.assertEqual(len(m.grid.get_children()), 0)
        m.set_image(image)
        self.assertEqual(len(m.grid.get_children()), 1)

    def test_legacy_visible_row_order(self):
        tab = add_legacy_tab(self.notebook, local_only=True)
        fields = next(child for child in tab.winfo_children() if isinstance(child, ttk.LabelFrame))
        names = {int(child.grid_info()["row"]): child.cget("text")
                 for child in fields.winfo_children()
                 if isinstance(child, ttk.Label) and int(child.grid_info()["column"]) == 0}
        self.assertEqual([names[i] for i in (1,2,3,4)], ["160 m", "80 m", "60 m", "40 m"])
