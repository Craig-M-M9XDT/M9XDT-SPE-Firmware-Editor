"""End-to-end, offline UI checks with a synthetic 2K-FA on a private transport."""
import time
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch

from amp_connection import REQUEST, LCD_REQUEST
from analogue_meters import DEMO_STATUS
from live_amp import Monitor
from test_amp_menu import screen_frame
from test_live_amp import frame, EXAMPLE


class SimulatedAmp:
    def __init__(self):
        self.data = EXAMPLE
        self.keys = []
        self.reply = b""
        self.screen = screen_frame("Standby")
        self.closed = False
        self.bad_ack = False
        self.no_light_ack = False
        self.accept_standby = True
        self.light_on_tune = False
        self.reads = 0

    def reset_input_buffer(self):
        self.reply = b""

    def write(self, packet):
        if packet == REQUEST:
            self.reply = frame(self.data)[:-2] + b",\r\n"
        elif packet == LCD_REQUEST:
            self.reads += 1
            self.reply = self.screen
        else:
            self.keys.append(packet)
            code = packet[4]
            self.reply = bytes((170, 170, 170, 1, code, code if not self.bad_ack else 0))
            if self.no_light_ack and code in (0x82, 0x83):
                self.reply = b""
            elif code == 9 and self.light_on_tune:
                self.screen = screen_frame("Standby", flags=0xb801)
            elif code == 13 and self.accept_standby:
                self.data = self.data.replace(b"O,R", b"S,R")
            elif code == 17:
                self.screen = screen_frame("SETUP")
            elif code in (15, 16):
                self.screen = screen_frame("ANTENNA" if code == 15 else "CAT")
        return len(packet)

    def read(self, count):
        # Keep the real frame parser, including fragmented reads and ACKs.
        size = min(count, 21)
        part, self.reply = self.reply[:size], self.reply[size:]
        if not part:
            time.sleep(.01)
        return part

    def close(self):
        self.closed = True


class PanelWorkflow(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Desktop unavailable")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.amp = SimulatedAmp()
        hook = patch("live_amp.open_endpoint", return_value=self.amp)
        hook.start()
        self.addCleanup(hook.stop)
        self.errors = []
        self.root.report_callback_exception = lambda tp, value, tb: self.errors.append(value)
        self.board = ttk.Notebook(self.root)
        self.board.pack(fill="both", expand=True)
        self.m = Monitor(self.board)
        self.m.port.set("SIMULATED")
        self.root.geometry("1040x750")
        self.root.deiconify()
        self.root.update()
        self.addCleanup(self.stop)

    def stop(self):
        if "amp" in self.m.feeds:
            self.m.disconnected("Offline")
        for worker in self.m.retired:
            worker.join(1)
        self.assertFalse(self.errors)

    def wait_for(self, predicate, timeout=3):
        until = time.perf_counter()+timeout
        while time.perf_counter() < until:
            self.root.update()
            if self.errors:
                raise self.errors[0]
            if predicate():
                return
            time.sleep(.008)
        self.fail(f"No expected state before timeout, status {self.m.status.cget('text')}")

    def connect_and_open(self):
        self.assertTrue(self.m.menu_button.instate(["disabled"]))
        self.m.connect.invoke()
        self.wait_for(lambda: self.m.latest)
        self.assertEqual(self.amp.reads, 0)
        self.m.menu_button.invoke()
        self.assertIsNotNone(self.m.menu)
        return self.m.menu

    def test_setup_and_navigation_in_real_worker(self):
        menu = self.connect_and_open()
        self.wait_for(menu.can_press)
        self.assertEqual(self.amp.keys, [])
        self.assertTrue(self.m.controls["operate"].instate(["disabled"]))
        for key, page in (("set", "SETUP"), ("right", "CAT"), ("left", "ANTENNA")):
            menu.keys[key].invoke()
            menu.keys[key].invoke()
            self.assertTrue(self.m.pending)
            self.wait_for(menu.can_press)
            self.assertIn(page, menu.lcd.get("1.0", "1.end"))
            self.assertEqual(tuple(map(str, menu.lcd.tag_ranges("cursor"))), ("4.1", "4.4"))
        menu.close()
        self.assertEqual([p.hex() for p in self.amp.keys],
                         ["555555011111", "555555011010", "555555010f0f"])
        self.assertFalse(self.m.controls["operate"].instate(["disabled"]))

    def test_lcd_light_buttons_with_amp_menu_open(self):
        m = self.m
        menu = self.connect_and_open()
        self.wait_for(menu.can_press)
        m.open_settings(m.front_panel_tab)
        for key, label in (("light_on", "ON"), ("light_off", "OFF")):
            button = m.controls[key]
            self.wait_for(button.winfo_ismapped)
            self.assertFalse(button.instate(["disabled"]))
            button.invoke()
            button.invoke()
            self.assertTrue(m.pending)
            self.assertIn(label, m.backlight_note.cget("text"))
            self.wait_for(lambda: not m.pending)
            self.assertIn(label + " acknowledged", m.backlight_note.cget("text"))
            self.assertTrue(m.backlight_note.winfo_ismapped())
            self.assertIs(m.menu, menu)
        self.assertEqual([key.hex() for key in self.amp.keys], ["555555018282", "555555018383"])
        self.assertTrue(m.controls["operate"].instate(["disabled"]))
        self.amp.data = self.amp.data.replace(b"S,R", b"O,T")
        self.wait_for(lambda: m.latest[2] == "TX")
        for key in ("light_on", "light_off"):
            self.assertTrue(m.controls[key].instate(["disabled"]))
            m.controls[key].invoke()
        self.assertIn("RX", m.backlight_note.cget("text"))
        self.assertEqual(len(self.amp.keys), 2)

    def test_lcd_missing_reply_keeps_live_status_and_no_repeat(self):
        m = self.m
        self.assertTrue(m.controls["light_on"].instate(["disabled"]))
        self.amp.data = self.amp.data.replace(b"S,R", b"O,R")
        self.amp.no_light_ack = True
        m.connect.invoke()
        self.wait_for(lambda: m.latest)
        m.controls["light_on"].invoke()
        self.wait_for(lambda: not m.pending)
        self.assertIsNotNone(m.latest)
        self.assertIn("ON unconfirmed", m.backlight_note.cget("text"))
        self.assertFalse(self.amp.closed)
        self.amp.no_light_ack = False
        m.controls["light_off"].invoke()
        self.wait_for(lambda: not m.pending)
        self.assertIn("OFF acknowledged", m.backlight_note.cget("text"))
        self.assertEqual([k.hex() for k in self.amp.keys], ["555555018282", "555555018383"])
        m.connect.invoke()
        self.assertNotIn("acknowledged", m.backlight_note.cget("text"))

    def test_lcd_menu_shortcut_does_not_press_setup_or_change_brightness(self):
        m = self.m
        m.connect.invoke()
        self.wait_for(lambda: m.latest)
        m.open_settings(m.front_panel_tab)
        m.backlight_menu.invoke()
        self.assertIsNotNone(m.menu)
        self.wait_for(m.menu.can_press)
        self.assertEqual(m.settings.state(), "withdrawn")
        self.assertIn("DISPLAY", m.menu.feedback.cget("text"))
        self.assertEqual(self.amp.keys, [])

    def test_direct_tune_on_usb_cancel_then_confirm_once(self):
        m = self.m
        m.connect.invoke()
        self.wait_for(lambda: m.latest)
        button = m.controls["tune"]
        self.assertFalse(button.instate(["disabled"]))
        self.assertIn("ready", m.tune_hint.cget("text"))
        with patch("live_amp.webbrowser.open") as browser, patch(
                "live_amp.messagebox.askyesno", side_effect=[False, True]) as confirm:
            button.invoke()
            self.assertFalse(m.pending)
            self.assertFalse(self.amp.keys)
            button.invoke()
            button.invoke()
            self.assertTrue(m.pending)
            self.wait_for(lambda: not m.pending)
            browser.assert_not_called()
            self.assertEqual(confirm.call_count, 2)
        self.assertIn("TUNE acknowledged", m.control_note.cget("text"))
        self.assertEqual(self.amp.keys, [bytes.fromhex("55 55 55 01 09 09")])
        self.wait_for(lambda: self.amp.reads > 0)

    def test_2k_operate_rx_1t_panel_key_and_led(self):
        # Model, operating state, band, antenna flag and power from the reported case.
        self.amp.data = EXAMPLE.replace(b"S,R", b"O,R").replace(b"00,1a,0r,L", b"09,1t,0r,H")
        self.amp.light_on_tune = True
        m = self.m
        m.connect.invoke()
        self.wait_for(lambda: m.latest)
        self.assertEqual(m.latest[3], "09")
        self.assertEqual(m.values[7].cget("text"), "1t")
        self.assertEqual(m.latest[9], "Tunable")
        key = m.controls["tune"]
        with patch("live_amp.messagebox.askyesno", side_effect=[False, True]) as confirm, patch(
                "live_amp.messagebox.showinfo") as info:
            key.invoke()
            self.assertIn("normal antenna", confirm.call_args.args[1])
            self.assertIn("Standby", confirm.call_args.args[1])
            self.assertFalse(self.amp.keys)
            key.invoke()
            self.wait_for(lambda: m.tune_lit)
            self.assertEqual(m.latest[1], "Standby")
            self.assertIn("TUNE light ON", m.tune_hint.cget("text"))
            key.invoke()
            info.assert_not_called()
        self.assertEqual([k.hex() for k in self.amp.keys], ["555555010d0d", "555555010909"])
        self.amp.screen = screen_frame("Standby")
        self.wait_for(lambda: not m.tune_lit)
        self.assertIn("went out", m.control_note.cget("text"))
        self.assertFalse(key.instate(["disabled"]))

    def test_2k_standby_1t_ack_does_not_imply_lamp(self):
        self.amp.data = EXAMPLE.replace(b"1a", b"1t")
        menu = self.connect_and_open()
        self.wait_for(menu.can_press)
        with patch("live_amp.messagebox.askyesno", return_value=True):
            menu.auto_tune.invoke()
            self.wait_for(lambda: "not seen" in menu.feedback.cget("text"), timeout=4)
        self.assertFalse(self.m.tune_lit)
        self.assertEqual(self.amp.keys, [bytes.fromhex("555555010909")])

    def test_2k_1t_no_press_while_already_lit_or_in_set(self):
        self.amp.data = EXAMPLE.replace(b"1a", b"1t")
        self.m.connect.invoke()
        self.wait_for(lambda: self.m.latest)
        for flags, note in ((0xb801, "already on"), (0xd801, "exit SET")):
            self.amp.screen = screen_frame("Standby", flags=flags)
            with patch("live_amp.messagebox.askyesno", return_value=True):
                self.m.controls["tune"].invoke()
                self.wait_for(lambda: not self.m.pending)
            self.assertFalse(self.amp.keys)
            self.assertIn(note, self.m.control_note.cget("text"))

    def test_auto_tune_from_dashboard_with_lcd_open(self):
        menu = self.connect_and_open()
        self.wait_for(menu.can_press)
        button = self.m.controls["tune"]
        self.assertFalse(button.instate(["disabled"]))
        self.assertEqual(button.cget("text"), "TUNE")
        with patch("live_amp.messagebox.askyesno", return_value=True):
            button.invoke()
            self.wait_for(lambda: not self.m.pending)
        self.assertEqual([key[4] for key in self.amp.keys], [9])
        self.assertIn("TUNE acknowledged", menu.feedback.cget("text"))
        self.assertFalse(menu.cancelled.is_set())

    def test_auto_tune_does_not_toggle_bypass_or_send_in_manual_setup(self):
        menu = self.connect_and_open()
        self.wait_for(menu.can_press)
        with patch("live_amp.messagebox.askyesno", return_value=True), patch(
                "live_amp.messagebox.showinfo") as info:
            for title in ("SETUP OPTIONS", "MANUAL TUNE", "SET ANTENNAS ON INPUT 1"):
                self.amp.screen = screen_frame(title)
                self.wait_for(lambda: menu.screen and title in menu.screen.lines[0])
                self.m.controls["tune"].invoke()
                self.assertIn("exit", info.call_args.args[1].lower())
                self.assertFalse(self.m.pending)
                self.assertFalse(self.amp.keys)
            self.amp.screen = screen_frame("Standby")
            self.wait_for(lambda: menu.screen and "Standby" in menu.screen.lines[0])
            menu.auto_tune.invoke()
            self.wait_for(lambda: not self.m.pending)
        self.assertEqual([key[4] for key in self.amp.keys], [9])

    def test_auto_tune_from_operate_requires_explicit_standby(self):
        self.amp.data = EXAMPLE.replace(b"S,R", b"O,R")
        self.m.connect.invoke()
        self.wait_for(lambda: self.m.latest)
        button = self.m.controls["tune"]
        self.assertFalse(button.instate(["disabled"]))
        with patch("live_amp.messagebox.askyesno", side_effect=[False, True]) as confirm:
            button.invoke()
            self.assertIn("standby", confirm.call_args.args[1].lower())
            self.assertFalse(self.amp.keys)
            button.invoke()
            self.wait_for(lambda: not self.m.pending)
        self.assertEqual([key[4] for key in self.amp.keys], [13, 9])
        self.assertEqual(self.m.latest[1], "Standby")

    def test_closed_viewer_does_not_turn_setup_into_auto_tune(self):
        self.amp.screen = screen_frame("SET ANTENNAS ON INPUT 1")
        menu = self.connect_and_open()
        self.wait_for(menu.can_bypass)
        menu.close()
        with patch("live_amp.messagebox.askyesno", return_value=True):
            self.m.controls["tune"].invoke()
            self.wait_for(lambda: not self.m.pending)
        self.assertIn("exit SET", self.m.control_note.cget("text"))
        self.assertFalse(self.amp.keys)

    def test_auto_tune_physical_lcd_requires_confirmation_and_blocks_tx(self):
        self.amp.screen = self.amp.screen[:-1]+b"\0"
        menu = self.connect_and_open()
        self.wait_for(lambda: menu.failed)
        with patch("live_amp.messagebox.showinfo") as info:
            menu.auto_tune.invoke()
            info.assert_called_once()
            self.assertFalse(self.amp.keys)
        menu.physical.set(True)
        menu.reset_screen()
        with patch("live_amp.messagebox.askyesno", side_effect=[False, True]):
            menu.auto_tune.invoke()
            self.assertFalse(self.amp.keys)
            menu.auto_tune.invoke()
            self.wait_for(lambda: not self.m.pending)
        self.assertEqual([key[4] for key in self.amp.keys], [9])
        self.amp.data = EXAMPLE.replace(b"S,R", b"S,T")
        self.wait_for(lambda: self.m.latest[2]=="TX")
        self.assertTrue(menu.auto_tune.instate(["disabled"]))
        self.assertTrue(self.m.controls["tune"].instate(["disabled"]))

    def test_operate_without_standby_readback_stops_before_tune(self):
        self.amp.data = EXAMPLE.replace(b"S,R", b"O,R")
        self.amp.accept_standby = False
        self.m.connect.invoke()
        self.wait_for(lambda: self.m.latest)
        with patch("live_amp.messagebox.askyesno", return_value=True):
            self.m.controls["tune"].invoke()
            self.wait_for(lambda: not self.m.pending)
        self.assertEqual([key[4] for key in self.amp.keys], [13])
        self.assertIn("Standby", self.m.control_note.cget("text"))

    def test_bypass_is_a_deliberate_menu_press(self):
        self.amp.data = EXAMPLE.replace(b"1a", b"1b")
        menu = self.connect_and_open()
        self.wait_for(menu.can_press)
        with patch("live_amp.messagebox.showinfo") as info:
            self.m.controls["tune"].invoke()
            self.assertIn("bypass", info.call_args.args[1].lower())
            self.assertFalse(self.amp.keys)
        self.assertTrue(menu.keys["atu_bypass"].instate(["disabled"]))
        self.amp.screen = screen_frame("SET ANTENNAS ON INPUT 1")
        self.wait_for(menu.can_bypass)
        with patch("live_amp.messagebox.askyesno", return_value=True) as confirm:
            menu.keys["atu_bypass"].invoke()
            self.wait_for(menu.can_press)
            self.assertIn("ANTENNA", confirm.call_args.args[1])
        self.assertEqual(self.amp.keys, [bytes.fromhex("55 55 55 01 09 09")])
        self.assertIn("marker", menu.feedback.cget("text"))
        menu.close()
        self.assertIn("bypassed", self.m.tune_hint.cget("text"))

    def test_tune_rechecks_selected_antenna_at_the_port(self):
        self.m.connect.invoke()
        self.wait_for(lambda: self.m.latest)
        with patch("live_amp.messagebox.askyesno", return_value=True):
            self.amp.data = EXAMPLE.replace(b"1a", b"2a")
            self.m.controls["tune"].invoke()
            self.wait_for(lambda: self.m.latest[7] == "2" and not self.m.pending)
        self.assertFalse(self.amp.keys)
        self.assertIn("changed", self.m.control_note.cget("text"))

    def test_wide_power_meter_and_atu_only_on_both_layouts(self):
        m = self.m
        self.amp.data = (EXAMPLE.replace(b"S,R", b"O,T").replace(b"00,1a,0r,L", b"09,1t,0r,H")
                         .replace(b"0000, 0.00, 0.00, 0.0, 0.0", b"1200, 1.12, 3.14,48.1,27.6"))
        m.connect.invoke()
        self.wait_for(lambda: m.latest and m.latest[2] == "TX")
        for layout in ("Analogue", "Segmented bars"):
            m.appearance.layout = layout
            with patch("live_amp.save_appearance"):
                m.apply_appearance()
            self.root.update()
            rf, atu, voltage, current, temp = m.meters
            self.assertEqual(len(m.samples.peaks(time.monotonic())), 5)
            self.assertEqual([v.reading.readout for v in (rf, atu, voltage, current)],
                             ["1200 W", "1.12", "48.1 V", "27.6 A"])
            self.assertEqual(temp.reading.value, 33)
            self.assertEqual(m.values[10].cget("text"), "1.12")
            self.assertEqual(m.values[12].cget("text"), "48.1")
            self.assertEqual(m.values[15].cget("text"), "N / N")
            labels = [w.cget("text") for w in m.values[10].master.winfo_children()]
            self.assertNotIn("ANT SWR", labels)
            self.assertNotIn("3.14", labels)
            self.assertEqual(rf.winfo_x(), voltage.winfo_x())
            self.assertEqual(rf.winfo_x()+rf.winfo_width(), current.winfo_x()+current.winfo_width())
            self.assertEqual(atu.winfo_x(), temp.winfo_x())
            self.assertEqual(atu.winfo_width(), temp.winfo_width())
            self.assertGreaterEqual(rf.winfo_width(), 2*atu.winfo_width()-2)
            self.assertAlmostEqual(rf.position, .5)
            if layout == "Analogue":
                self.assertGreater(rf._point(1)[0]-rf._point(0)[0], rf.winfo_width()*.75)
                self.assertAlmostEqual(rf._point(.5)[0], rf.winfo_width()/2)
            else:
                self.assertEqual(len(rf.segments), 60)
                self.assertEqual(rf.bar_states.count(1), 30)
            self.assertEqual(self.amp.keys, [])

    def test_every_2k_level_on_both_layouts_in_all_rf_modes(self):
        m = self.m
        raw = list(DEMO_STATUS)
        raw[0] = "2K-FA"
        for layout in ("Analogue", "Segmented bars"):
            m.appearance.layout = layout
            m.motion.set("Instant (no animation)")
            m.rf_mode.set("Instant")
            with patch("live_amp.save_appearance"):
                m.apply_appearance()
            meter = m.meters[0]
            for level, label, full in (("H", "MAX", 2400), ("L", "LOW", 600),
                                       ("M", "MID", 1200), ("H", "MAX", 2400)):
                raw[5] = level
                previous_surface = meter.photo
                for value in (full, full//2):
                    raw[4] = str(value)
                    m.display(tuple(raw), "")
                    self.assertEqual(m.values[5].cget("text"), label)
                    self.assertEqual(meter.reading.readout, f"{value} W")
                    self.assertEqual(meter.position, value/full)
                    self.assertEqual(meter.reading.ticks[-1], full)
                    self.assertFalse(meter.reading.note)
                    self.assertIsNot(previous_surface, meter.photo)
                self.assertEqual(m.samples.peaks(time.monotonic())[0], full)
                self.assertEqual(len(m.samples.power), 2)
                for mode, expected in (("AVG (samples)", full*3//4), ("PEP proxy (sample peak)", full)):
                    m.rf_mode.set(mode)
                    m.refresh_meters()
                    self.assertEqual(meter.reading.readout, f"{expected} W")
                    self.assertEqual(meter.position, expected/full)
                m.rf_mode.set("Instant")
            m.display(None, "Offline")

    def test_bad_lcd_requires_physical_display_or_valid_retry(self):
        self.amp.screen = self.amp.screen[:-1]+b"\0"
        menu = self.connect_and_open()
        self.wait_for(lambda: menu.failed)
        self.assertFalse(menu.can_press())
        menu.keys["set"].invoke()
        self.assertFalse(self.amp.keys)
        self.assertEqual(self.m.latest[0], "2K-FA")
        menu.physical.set(True)
        menu.reset_screen()
        self.assertTrue(menu.can_press())
        menu.keys["set"].invoke()
        self.wait_for(menu.can_press)
        self.assertEqual(len(self.amp.keys), 1)
        menu.physical.set(False)
        menu.reset_screen()
        self.wait_for(menu.can_press)
        self.assertIn("SETUP", menu.lcd.get("1.0", "1.end"))
        self.m.disconnected("Offline")
        self.assertIsNone(self.m.menu)
        self.assertFalse(menu.winfo_exists())

    def test_change_to_tx_after_render_blocks_key(self):
        menu = self.connect_and_open()
        self.wait_for(menu.can_press)
        self.amp.data = EXAMPLE.replace(b"S,R", b"O,T")
        menu.keys["set"].invoke()
        self.wait_for(lambda: self.m.latest[2] == "TX" and not self.m.pending)
        self.assertFalse(self.amp.keys)
        self.assertFalse(menu.can_press())

    def test_wrong_ack_closes_session_without_resend(self):
        menu = self.connect_and_open()
        self.wait_for(menu.can_press)
        self.amp.bad_ack = True
        menu.keys["set"].invoke()
        self.wait_for(lambda: self.m.menu is None)
        self.assertEqual(len(self.amp.keys), 1)
        self.assertIn("uncertain", self.m.status.cget("text"))
        self.assertTrue(self.amp.closed)

    def test_animation_returns_slowly_and_numbers_change_at_once(self):
        m = self.m
        for layout in ("Analogue", "Segmented bars"):
            m.appearance.layout = layout
            with patch("live_amp.save_appearance"):
                m.apply_appearance()
            m.display(DEMO_STATUS, "")
            reading = list(DEMO_STATUS)
            reading[4] = "1300"
            meter = m.meters[0]
            static = meter.find_withtag("surface")
            marker = meter.find_withtag("needle")
            original = meter.position
            m.display(tuple(reading), "")
            self.assertEqual(m.values[4].cget("text"), "1300")
            self.assertEqual(meter.itemcget("readout", "text"), "1.300 kW")
            start, _, target, _ = meter.motion
            meter.advance(start+.08)
            self.assertGreater(meter.position, original)
            self.assertLess(meter.position, target)
            meter.advance(start+.25)
            self.assertEqual(meter.position, target)
            self.assertEqual(meter.find_withtag("surface"), static)
            self.assertEqual(meter.find_withtag("needle"), marker)
            self.assertEqual(len(m.samples.power), 2)
            m.display(DEMO_STATUS, "")
            self.assertIsNotNone(m.animation)
            reading[2], reading[4] = "RX", "0"
            reading[10:14] = ("0.00", "0.00", "0.0", "0.0")
            before = [g.position for g in m.meters[:-1]]
            m.display(tuple(reading), "")
            self.assertEqual(m.values[2].cget("text"), "RX")
            self.assertEqual(meter.itemcget("readout", "text"), "0.000 kW")
            self.assertEqual(m.meters[1].itemcget("readout", "text"), "—")
            self.assertEqual(m.meters[-1].reading.value, 42)
            self.assertIsNone(m.meters[-1].motion)
            self.assertIsNotNone(m.animation)
            self.assertFalse(m.samples.power)
            start, _, _, duration = meter.motion
            self.assertEqual(duration, 1.2)
            for g, original in zip(m.meters[:-1], before):
                self.assertEqual(g.position, original)
                self.assertTrue(g.advance(start + .6))
                self.assertAlmostEqual(g.position, original/2, places=5)
            m.display(tuple(reading), "")
            self.assertEqual(meter.motion[0], start)
            for g in m.meters[:-1]:
                self.assertFalse(g.advance(start + 1.25))
            self.assertEqual(meter.position, 0)
            for g in m.meters[1:-1]:
                self.assertIsNone(g.position)
                self.assertFalse(g.find_withtag("needle"))
            m.display(None, "Offline")
            self.assertFalse(meter.find_withtag("needle"))
            self.assertIsNone(meter.position)

    def test_2k_release_modes_rekey_alarm_and_disconnect(self):
        m = self.m
        tx = list(DEMO_STATUS)
        tx[0], tx[4], tx[5] = "2K-FA", "900", "M"
        rx = tx.copy()
        rx[2], rx[4] = "RX", "0"
        rx[10:14] = ("0.00", "0.00", "0.0", "0.0")
        rf = m.meters[0]
        for mode in ("Instant", "AVG (samples)", "PEP proxy (sample peak)"):
            m.rf_mode.set(mode)
            m.motion.set("Balanced (30 FPS)")
            m.return_time.set("Slow (2 s)")
            with patch("live_amp.save_appearance"):
                m.change_display()
            m.display(tuple(tx), "")
            m.display(tuple(rx), "")
            self.assertEqual(rf.motion[3], 2)
            self.assertEqual(rf.reading.readout, "0 W")
            rf.advance(rf.motion[0]+.5)
            self.assertTrue(0 < rf.position < .75)
            m.display(tuple(tx), "")
            self.assertIsNone(rf.motion)
            self.assertEqual(rf.position, .75)
            self.assertEqual(rf.reading.readout, "900 W")
            m.display(tuple(rx), "")
            m.display(tuple(rx[:-1]+["N / S"]), "")
            self.assertIsNone(m.animation)
            self.assertEqual(rf.position, 0)
            self.assertFalse(m.meters[1].find_withtag("needle"))
            m.display(tuple(tx), "")
            m.display(tuple(rx), "")
            m.display(None, "Offline")
            self.assertIsNone(m.animation)
            self.assertIsNone(rf.position)
        for motion, timing in (("Instant (no animation)", "Slow (2 s)"), ("Smooth (60 FPS)", "Instant")):
            m.motion.set(motion)
            m.return_time.set(timing)
            with patch("live_amp.save_appearance"):
                m.change_display()
            m.display(tuple(tx), "")
            m.display(tuple(rx), "")
            self.assertEqual(rf.position, 0)
            self.assertIsNone(m.animation)

    def test_instant_mode_and_preview(self):
        m = self.m
        m.motion.set("Instant (no animation)")
        with patch("live_amp.save_appearance") as saved:
            m.change_display()
            self.assertEqual(saved.call_args.args[0].motion, m.motion.get())
        m.demo_button.invoke()
        self.assertIsNone(m.latest)
        self.assertTrue(m.menu_button.instate(["disabled"]))
        first = m.meters[0].position
        self.wait_for(lambda: m.meters[0].position != first)
        self.assertIsNone(m.animation)
        self.assertFalse(m.samples.power)
        self.assertFalse(self.amp.keys)
