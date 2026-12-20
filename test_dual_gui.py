"""Tk acceptance checks with virtual instruments and no access to real ports."""
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import tkinter as tk
from tkinter import ttk

from app_shell import AppShell
from dual_amp import Device, Preferences, Station
from dual_demo import Bench
from dual_panel import DualDesk, SINGLE, PAIR
from test_dual import A,B,C


class DeskTests(TestCase):
    def setUp(self):
        try:
            self.root=tk.Tk()
        except tk.TclError:
            self.skipTest("Desktop required")
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.root.destroy)
        self.shell=AppShell(self.root,"Test")
        self.monitor=SimpleNamespace(feeds={},retired=[],endpoint=None)
        self.items=[A,B,C]
        self.bench=Bench()
        self.desk=DualDesk(self.shell,self.monitor,
              prefs=Preferences(Path(self.tmp.name)/"config.json"), scanner=lambda:self.items,
              station=Station(lambda d,settings:self.bench.ports["A" if d==A else "B"]))
        self.shell.build_navigation()
        self.root.geometry("960x680")
        self.root.update()

    def wait_for(self,condition):
        start=time.monotonic()
        while time.monotonic()-start<3:
            self.root.update()
            if condition():
                return
            time.sleep(.025)
        self.fail(str(self.desk.station.notes))

    def select(self,role,index):
        self.desk.boxes[role].current(index)
        self.desk.pick(role)

    def test_pair_swap_identity_and_move(self):
        d=self.desk
        self.select("A",1)
        self.select("B",2)
        d.swap()
        self.assertEqual(d.chosen["A"],B)
        d.swap()
        d.both_btn.invoke()
        self.wait_for(lambda:len(d.station.current())==2)
        self.assertEqual(d.prefs.ids,dict(A=A.usb_id,B=B.usb_id))
        self.assertTrue(d.cards["A"].keys["operate"].instate(["disabled"]))
        self.assertTrue(d.pair_keys["operate"].instate(["!disabled"]))
        self.assertTrue(d.single_guard(None))
        d.mode.set(SINGLE)
        d.change_mode()
        d.cards["B"].keys["power"].invoke()
        self.wait_for(lambda: d.cards["B"].values[5].cget("text")=="Mid")
        self.assertEqual(d.cards["A"].values[5].cget("text"),"Low")
        d.drop()
        self.wait_for(lambda:not d.station.busy("A") and not d.station.busy("B"))
        self.items[0]=Device("COM20",A.serial,A.description,A.vid,A.pid)
        d.scan()
        self.assertEqual(d.chosen["A"].port,"COM20")
        self.assertFalse(d.single_guard(None))

    def test_no_probe_if_single_or_duplicate_or_wrong_port(self):
        d=self.desk
        self.select("A",1)
        self.select("B",1)
        d.connect_both()
        self.assertFalse(d.station.links)
        self.select("B",2)
        self.monitor.feeds["amp"]=1
        d.connect_both()
        self.assertFalse(d.station.links)
        self.monitor.feeds.clear()
        self.items[0]=Device("COM4","wrong amp")
        d.connect_both()
        self.assertFalse(d.station.links)
        self.assertIn("identity", d.info.cget("text"))

    def test_tx_demo_never_opens_or_arms_real_devices(self):
        d=self.desk
        with patch.object(d.station,"connect") as physical:
            d.toggle_demo("TX sample")
            self.wait_for(lambda:"890 W" in d.total.cget("text"))
            self.assertTrue(all(b.instate(["disabled"]) for b in d.pair_keys.values()))
            self.assertTrue(d.serial.start.instate(["disabled"]))
            d.demo_case.set("B alarm")
            d.change_case()
            self.wait_for(lambda:"warning/alarm" in d.summary.cget("text"))
            self.assertTrue(d.pair_keys["operate"].instate(["disabled"]))
            d.toggle_demo()
            self.assertFalse(d.station.links)
            self.assertNotIn("890 W",d.total.cget("text"))
            physical.assert_not_called()

    def test_dialog_state_change_prevents_operation(self):
        d=self.desk
        self.select("A",1)
        self.select("B",2)
        d.connect_both()
        self.wait_for(lambda:len(d.station.current())==2)
        def disconnect(*args,**kwargs):
            d.station.disconnect("B")
            return True
        with patch("dual_panel.messagebox.askyesno",side_effect=disconnect):
            d.command("AB","operate")
        self.assertFalse(self.bench.ports["A"].keys)
        self.assertFalse(d.station.links["A"].pending)

    def test_capture_bound_and_cancel(self):
        self.select("CO1",3)
        with patch("dual_panel.messagebox.askokcancel",return_value=False):
            self.desk.serial.start.invoke()
        self.assertFalse(self.desk.station.links)
        widget=self.desk.serial
        widget.append([(time.monotonic(),b"A"*16384)])
        self.assertEqual(len(widget.rows),512)
        self.assertEqual(len(widget.text.get("1.0","end-1c").splitlines()),512)
        widget.clear()
        self.assertEqual(widget.text.get("1.0","end-1c"),"")


    def test_two_pages_after_pinning_and_resizing(self):
        d=self.desk
        self.shell.choose(d.co1)
        self.root.update()
        self.shell.toggle_pin()
        for size in ("960x680","1160x800","960x680"):
            self.root.geometry(size)
            for page,field in ((d.page,d.cards["A"].port),(d.co1,d.serial.port)):
                self.shell.choose(page)
                self.root.update()
                self.assertTrue(field.winfo_viewable(),f"Hidden {field} at {size}")
                self.assertGreater(field.winfo_width(),70)

    def test_2k_training_ports_are_isolated_and_swappable(self):
        d=self.desk
        self.select("A",1)
        self.select("B",2)
        with patch.object(d.physical,"connect") as physical, patch.object(d.prefs,"save") as saved:
            d.two_k_btn.invoke()
            self.assertEqual(d.bench.model,"20K")
            self.assertEqual([v.port for v in d.listing],["COM5","COM7"])
            self.assertEqual(d.chosen,{"A":None,"B":None})
            self.assertTrue(d.single_guard(None))
            self.assertTrue(d.serial.start.instate(["disabled"]))
            d.start(("CO1",))
            self.assertFalse(d.station.links)
            self.select("A",1)
            self.select("B",1)
            d.both_btn.invoke()
            self.assertFalse(d.station.links)
            self.select("B",2)
            d.both_btn.invoke()
            self.wait_for(lambda:len(d.station.current())==2)
            self.assertEqual(d.station.current()["A"][0],"2K-FA")
            self.assertTrue(all(w.instate(["disabled"]) for w in d.boxes.values()))
            self.assertIn("31°",d.cards["A"].extra.cget("text"))
            d.cards["A"].keys["display"].invoke()
            self.wait_for(lambda:"Display presses 1" in d.cards["A"].note.cget("text"))
            self.assertEqual(d.bench.ports["B"].display_count,0)
            d.drop_btn.invoke()
            self.wait_for(lambda:not d.station.closing)
            d.swap_btn.invoke()
            d.scan_btn.invoke()
            d.both_btn.invoke()
            self.wait_for(lambda:len(d.station.current())==2)
            self.assertEqual(d.chosen["A"].port,"COM7")
            self.assertIn("Display presses 1",d.cards["B"].note.cget("text"))
            d.demo_case.set("B alarm")
            d.change_case()
            self.wait_for(lambda:d.cards["B"].values[15].cget("text")=="N / S")
            self.assertEqual(d.cards["A"].values[15].cget("text"),"N / N")
            d.demo_btn.invoke()
            self.assertIs(d.station,d.physical)
            self.assertIsNone(d.bench)
            self.assertEqual(d.chosen,dict(A=A,B=B,CO1=None))
            self.assertFalse(d.station.links)
            self.assertFalse(d.cards["A"].extra.cget("text"))
            physical.assert_not_called()
            saved.assert_not_called()

    def test_2k_demo_does_not_scan_until_exit(self):
        d=self.desk
        with patch.object(d,"scanner",side_effect=AssertionError("Physical scan during demo")):
            d.two_k_btn.invoke()
            d.scan_btn.invoke()
            self.select("A",1)
            self.select("B",2)
            d.both_btn.invoke()
            self.wait_for(lambda:len(d.station.current())==2)
            for tag,expected in (("TX sample","3,670 W"),("B on another band","Mismatch"),
                                 ("B alarm","N / S"),("B warning","P / N"),("B TX only","RX/TX")):
                d.demo_case.set(tag)
                d.change_case()
                self.wait_for(lambda:expected in (d.summary.cget("text")+d.total.cget("text")))
                self.assertTrue(d.pair_keys["operate"].instate(["disabled"]))
            d.demo_case.set("Standby")
            d.change_case()
            self.wait_for(lambda:d.pair_keys["operate"].instate(["!disabled"]))
        d.demo_btn.invoke()

    def test_fast_ack_does_not_leave_disabled_buttons(self):
        d=self.desk
        self.select("A",1)
        self.select("B",2)
        d.both_btn.invoke()
        self.wait_for(lambda:len(d.station.current())==2)
        d.mode.set(SINGLE)
        d.change_mode()
        button=d.cards["A"].keys["display"]
        button.invoke()
        self.wait_for(lambda:not d.station.links["A"].pending)
        # Force the next key and its ACK to occur entirely between ticks.
        d.page.after_cancel(d.timer)
        time.sleep(.24)
        button.invoke()
        self.assertTrue(button.instate(["disabled"]))
        time.sleep(.12)
        d.tick()
        self.assertEqual(self.bench.ports["A"].keys,[12,12])
        self.assertTrue(button.instate(["!disabled"]))
        self.assertTrue(d.cards["A"].keys["operate"].instate(["!disabled"]))
        self.assertEqual(self.bench.ports["B"].keys,[])

    def test_demo_layout_keeps_selectors_accessible(self):
        d=self.desk
        self.shell.choose(d.page)
        for _ in range(3):
            self.root.update()
            self.assertTrue(d.two_k_btn.winfo_viewable())
            self.assertGreater(d.two_k_btn.winfo_width(),60)
            d.two_k_btn.invoke()
            self.root.update()
            for item in (d.boxes['A'], d.boxes['B'], d.demo_case, d.demo_flag, d.both_btn, d.demo_btn):
                self.assertTrue(item.winfo_viewable(),str(item))
                self.assertGreater(item.winfo_width(),60)
            d.demo_btn.invoke()
