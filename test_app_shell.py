import unittest
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch
import time

from app_shell import HeaderState, AppShell
from live_amp import Monitor


class HeaderTests(unittest.TestCase):
    def test_five_second_timeout_and_hover(self):
        state = HeaderState()
        state.reveal(0)
        self.assertTrue(state.advance(4.99))
        self.assertFalse(state.advance(5))
        self.assertTrue(state.advance(9, engaged=True))
        self.assertTrue(state.advance(13.99))
        self.assertFalse(state.advance(14))

    def test_hover_and_pin(self):
        state = HeaderState()
        state.reveal(0)
        self.assertTrue(state.advance(10, engaged=True))
        self.assertTrue(state.advance(14.9))
        state.pinned=True
        self.assertTrue(state.advance(60))
        state.hide()
        self.assertTrue(state.visible)
        state.pinned=False
        self.assertFalse(state.advance(66))


class ShellGuiTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("No graphical display")
        self.root.withdraw()
        self.now=0.0
        self.shell=AppShell(self.root,"TEST",clock=lambda:self.now)
        self.monitor=Monitor(self.shell.deck)
        page=ttk.Frame(self.shell.deck)
        self.shell.deck.add(page,text="Firmware editor")
        self.shell.deck.insert(0,page)
        self.page=page
        self.shell.build_navigation(settings_command=self.monitor.open_settings)
        self.root.geometry("1080x780")
        self.root.deiconify()
        end=time.monotonic()+2
        while time.monotonic()<end:
            self.root.update()
            if self.shell.deck.winfo_width()>100:
                break

    def tearDown(self):
        if hasattr(self,"root"):
            self.root.destroy()

    def test_overlay_hides_and_reveals_without_moving_live_controls(self):
        s=self.shell
        self.root.update_idletasks()
        y=s.deck.winfo_rooty()
        self.assertEqual(s.header.winfo_manager(),"place")
        s.advance(5.1,False)
        self.assertEqual(s.header.winfo_manager(),"")
        self.root.update_idletasks()
        self.assertEqual(s.deck.winfo_rooty(),y)
        self.now=10
        s.edge.event_generate("<Enter>")
        self.root.update_idletasks()
        self.assertEqual(s.header.winfo_manager(),"place")
        self.assertEqual(s.deck.winfo_rooty(),y)
        self.assertIs(s.deck.current,self.monitor.panel)
        self.assertTrue(self.monitor.controls["operate"].instate(["disabled"]))

    def test_settings_button_is_in_hidden_menu_only(self):
        s=self.shell
        m=self.monitor
        self.assertIs(s.settings_button.master,s.nav)
        s.advance(5.1,False)
        self.root.update()
        self.assertFalse(s.settings_button.winfo_ismapped())
        self.now=10
        s.reveal()
        self.root.update()
        self.assertTrue(s.settings_button.winfo_ismapped())
        s.settings_button.invoke()
        self.root.update()
        self.assertEqual(s.header.winfo_manager(),"")
        self.assertNotEqual(m.settings.state(),"withdrawn")
        m.close_settings()

    def test_pin_switch_and_navigation_preserves_monitor(self):
        s=self.shell
        s.toggle_pin()
        self.assertEqual(s.header.winfo_manager(),"pack")
        s.advance(100,False)
        self.assertEqual(s.header.winfo_manager(),"pack")
        s.choose(self.page)
        self.assertIs(s.deck.current,self.page)
        s.choose(self.monitor.panel)
        self.assertIs(s.deck.current,self.monitor.panel)
        s.toggle_pin()
        self.assertEqual(s.header.winfo_manager(),"place")

    def test_full_screen_exit(self):
        with patch.object(self.root,"attributes") as attrs:
            self.shell.toggle_fullscreen()
            attrs.assert_called_with("-fullscreen",True)
            self.assertTrue(self.shell.focus_mode)
            self.shell._escape()
            attrs.assert_called_with("-fullscreen",False)
            self.assertFalse(self.shell.focus_mode)
