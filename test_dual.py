"""Dual USB regression tests. All device responses are simulated."""
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from amp_connection import parse_status
from test_live_amp import EXAMPLE, frame
from dual_amp import (Device, devices, match_usb, validate_choices, pair_summary,
                      allowed, Preferences, Station, Snapshot, stale, serial_settings,
                      Contacts, open_listener)


def standby(**changes):
    row = list(parse_status(frame(EXAMPLE)))
    for key, i in dict(mode=1, state=2, band=3, watts=4, level=5, ant=7, fault=15).items():
        if key in changes:
            row[i] = changes[key]
    return tuple(row)


A = Device("COM4", "A000", "FTDI", 0x0403, 0x6001)
B = Device("COM8", "B000", "FTDI", 0x0403, 0x6001)
C = Device("COM11")


class DetectionTests(unittest.TestCase):
    def test_identity_survives_moving_to_new_com_number(self):
        other = Device("COM21", "A000", "FTDI", 0x0403, 0x6001)
        self.assertEqual(match_usb(A.usb_id, [B, other]), other)
        self.assertIsNone(match_usb(C.usb_id, [C]))
        self.assertIsNone(match_usb(A.usb_id, [A, other]))

    def test_duplicates_include_serial_id_and_monitor(self):
        for x in (Device("com4"), Device("COM7", "a000", "USB", 0x0403, 0x6001)):
            for name in ("B", "CO1"):
                with self.assertRaises(ValueError):
                    validate_choices({"A": A, name: x})
        validate_choices(dict(A=A, B=B, CO1=C))

    def test_com_enumeration_no_probe(self):
        raw = [SimpleNamespace(device="COM3", description="VCP", vid=None, pid=None, serial_number=None),
               SimpleNamespace(device="COM4", description="FTDI", vid=0x0403, pid=0x6001, serial_number="A000")]
        self.assertEqual(devices(raw), [A, Device("COM3", "", "VCP")])

    def test_preferences_ignore_corruption_and_do_not_guess_by_port(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t)/"ports.json"
            p.write_text("[1]")
            config = Preferences(p)
            self.assertEqual(config.ids, {})
            config.save({"A": A, "B": B, "CO1": C}, ("19200", "7", "E", "2"))
            saved = Preferences(p)
            self.assertEqual(saved.ids, {"A": A.usb_id, "B": B.usb_id})
            self.assertEqual(saved.settings, ("19200", "7", "E", "2"))
            self.assertNotIn("COM4", p.read_text())


class GuardTests(unittest.TestCase):
    def test_no_stale_or_mismatched_group_controls(self):
        self.assertTrue(stale(Snapshot(4, standby()), 8))
        self.assertFalse(stale(Snapshot(4, standby()), 4.01))
        self.assertTrue(allowed("AB", "operate", dict(A=standby(),B=standby()), True))
        for bad in [None, standby(state="TX"), standby(band="05"), standby(ant="2"),
                    standby(ant="0"), standby(fault="A / N"), standby(mode="Operate")]:
            self.assertFalse(allowed("AB", "operate", dict(A=standby(), B=bad), True))

    def test_independent_access_and_pair_limit(self):
        self.assertTrue(allowed("A","operate",{"A":standby()},False))
        self.assertFalse(allowed("A","operate",{"A":standby(),"B":standby()},True))
        self.assertTrue(allowed("A","standby",{"A":standby(mode="Operate")},True))
        self.assertFalse(allowed("B","power",{"A":standby(state="TX"),"B":standby()},True))
        self.assertTrue(allowed("B","antenna",{"A":standby(ant="3"),"B":standby()},True))
        self.assertFalse(allowed("AB","power_off",{"A":standby(),"B":standby()},True))
        self.assertFalse(allowed("AB","operate",{"A":standby(),"B":standby()},False))

    def test_only_simultaneous_tx_samples_give_totals(self):
        a = standby(mode="Operate",state="TX",watts="450")
        b = standby(mode="Operate",state="TX",watts="440")
        self.assertEqual(pair_summary(a,b)[1:], (890,10))
        for other in (None,standby(),standby(state="TX",watts="err")):
            self.assertEqual(pair_summary(a,other)[1:],(None,None))


from dual_demo import Bench


class PairIOTests(unittest.TestCase):
    def setUp(self):
        self.bench = Bench()
        self.station = Station(self.bench.open)
        self.a,self.b = self.bench.ports.values()
        for role in "AB":
            self.station.connect(role,Device(role))
        self.until(lambda: len(self.station.current())==2)

    def tearDown(self):
        self.station.shutdown()
        for link in self.station.closing.values():
            link.worker.join(1)
            self.assertFalse(link.worker.is_alive())

    def until(self, condition):
        deadline = time.monotonic()+3
        while time.monotonic()<deadline:
            self.station.pump()
            if condition():
                return
            time.sleep(.01)
        self.fail(str(self.station.notes))

    def issue(self, target, action):
        self.station.issue(target,action)
        self.until(lambda: all(link.pending is None for link in self.station.links.values()))

    def test_independent_simultaneous_actions(self):
        self.station.paired = False
        self.station.issue("A","antenna")
        self.issue("B","power")
        self.assertEqual(self.a.keys,[4])
        self.assertEqual(self.b.keys,[11])
        self.assertEqual(self.station.current()["A"][7],"2")
        self.assertEqual(self.station.current()["B"][5],"M")

    def test_both_operate_and_standby_no_inversion(self):
        self.issue("AB","operate")
        self.issue("A","standby")
        self.issue("AB","standby")
        self.assertEqual(self.a.keys,[13,13])
        self.assertEqual(self.b.keys,[13,13])
        self.assertTrue(all(s[1]=="Standby" for s in self.station.current().values()))

    def test_paired_individual_key_only_to_b(self):
        self.issue("B","input")
        self.assertEqual([self.a.keys,self.b.keys],[[],[1]])
        self.assertFalse(self.station.enabled("AB","operate"))

    def test_tx_between_click_and_fresh_check_blocks_both(self):
        self.bench.case = "TX sample"
        self.issue("AB","operate")
        self.assertEqual([self.a.keys,self.b.keys],[[],[]])
        self.assertIn("unconfirmed",self.station.group_note)

    def test_changed_antenna_between_click_and_fresh_check(self):
        self.b.ant=2
        self.issue("AB","power")
        self.assertEqual([self.a.keys,self.b.keys],[[],[]])

    def test_contact_hold_keeps_standby_available(self):
        self.station.watch_contacts=True
        self.assertFalse(self.station.enabled("AB","operate"))
        self.station.watch_contacts=False
        self.issue("AB","operate")
        self.station.watch_contacts=True
        self.assertTrue(self.station.enabled("AB","standby"))
        self.issue("AB","standby")
        self.assertFalse(self.station.enabled("B","power"))

    def test_one_side_cannot_complete_after_a_lost_preflight(self):
        self.b.close()
        self.issue("AB","operate")
        self.assertEqual([self.a.keys,self.b.keys],[[],[]])
        self.assertNotIn("B",self.station.current())

    def test_identity_conflict_including_bridge(self):
        with self.assertRaises(ValueError):
            self.station.connect("CO1",Device("b"))
        with self.assertRaises(ValueError):
            self.station.connect("A",Device("COM17"))

    def test_dead_b_does_not_drop_a_or_replay(self):
        self.b.close()
        self.until(lambda: "B" not in self.station.links)
        self.assertEqual(list(self.station.current()),["A"])
        self.station.paired=False
        self.issue("A","power")
        self.assertEqual([self.a.keys,self.b.keys],[[11],[]])

    def test_lost_ack_no_repeat(self):
        write=self.b.write
        def drop(data):
            n=write(data)
            if data[4]==13:
                self.b.buffer=bytes.fromhex("aa aa aa 01 04 04")
            return n
        self.b.write=drop
        self.issue("AB","operate")
        self.assertEqual(self.b.keys,[13])
        self.assertNotIn("B",self.station.current())
        self.assertIn("uncertain",self.station.notes["B"])
        self.assertIn("interrupted",self.station.group_note)

    def test_disconnect_before_barrier_cancels_both(self):
        import threading
        gate = threading.Event()
        arrived = threading.Event()
        write=self.b.write
        def delay(data):
            arrived.set()
            gate.wait(1)
            return write(data)
        self.b.write=delay
        self.station.issue("AB","operate")
        self.assertTrue(arrived.wait(1))
        self.station.disconnect("B")
        gate.set()
        self.until(lambda: not self.station.links["A"].pending)
        self.assertEqual([self.a.keys,self.b.keys],[[],[]])


class ListenerTests(unittest.TestCase):
    def test_contact_profile_rejects_bad_and_stale(self):
        c=Contacts()
        c.feed(b"CO1,1,0",2)
        self.assertIsNone(c.state(2))
        c.feed(b",0,0,1\r\n",2.1)
        self.assertEqual(c.state(3),(1,0,0,0,1))
        self.assertIsNone(c.state(4.3))
        for bad in (b"CO1,1,1,1,1,2\n",b"X"*128+b"CO1,1,1,1,1,1\n",b"\0\n"):
            c.feed(b"CO1,1,0,0,0,0\n"+bad,5)
            self.assertIsNone(c.state(5))
        with self.assertRaises(ValueError):
            serial_settings(("9600","9","N","2"))

    def test_serial_initialisation_and_no_writes(self):
        from unittest.mock import Mock
        module=Mock()
        with patch.dict("sys.modules",{"serial":module}):
            port=open_listener(C,("19200","7","E","2"))
        self.assertEqual(port.port,"COM11")
        self.assertFalse(port.dtr or port.rts)
        self.assertEqual(module.Serial.call_args.kwargs["parity"],"E")
        port.open.assert_called_once()
        port.write.assert_not_called()

