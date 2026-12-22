import threading
import time
import unittest
from queue import Empty

from mobile_core import DEMO, Session, meters

RX = ("2K-FA", "Standby", "RX", "04", "0", "L", "1", "2",
      "A", "Enabled", "1.28", "3.00", "0", "0", "42", "N / N")

class Port:
    def __init__(self):
        self.closed = False
    def close(self):
        self.closed = True

class MobileTests(unittest.TestCase):
    def test_scales_and_atu_source(self):
        r = meters(DEMO)
        self.assertEqual((r[0][3], r[1][1]), (1200, 1.28))
        self.assertEqual(meters(RX)[0][3], 600)
        self.assertIsNone(meters(RX)[1][1])
        self.assertIsNone(meters(RX)[2][1])
        self.assertIsNone(meters(RX)[3][1])
        self.assertEqual(meters(RX)[4][1], 42)
        self.assertTrue(all(row[1] is None for row in meters(None)))

    def test_controls_require_rx_and_explicit_selection(self):
        s = Session("192.168.1.10")
        self.assertFalse(s.send("operate", None))
        self.assertFalse(s.send("operate", DEMO))
        self.assertFalse(s.send("arbitrary", RX))
        self.assertTrue(s.send("operate", RX))
        self.assertFalse(s.send("input", RX))
        s.close()
        self.assertFalse(s.send("light_on", RX))

    def test_rejects_public_address(self):
        with self.assertRaises(ValueError):
            Session("203.0.113.50")

    def test_session_worker_single_owner_and_close(self):
        p = Port()
        calls = []
        def control(port, action, stop, expires, **kwargs):
            calls.append((action, kwargs, threading.get_ident()))
            return RX, "Test acknowledged"
        s = Session("192.168.1.10", opener=lambda endpoint: p,
                    reader=lambda port: RX, controller=control)
        s.start()
        try:
            self.assertEqual(s.events.get(timeout=2), ("status", RX))
            self.assertTrue(s.send("tune", RX))
            end = time.monotonic()+2
            while time.monotonic()<end:
                try:
                    kind, value=s.events.get(timeout=.2)
                except Empty:
                    continue
                if kind=="done":
                    break
            else:
                self.fail("Control did not finish")
            self.assertEqual(len(calls),1)
            self.assertEqual(calls[0][0],"tune")
            self.assertTrue(calls[0][1]["check_home"])
            self.assertEqual(calls[0][1]["expected_tune"], ("2K-FA","04","1","2","A","Enabled"))
            self.assertNotEqual(calls[0][2],threading.get_ident())
        finally:
            s.close()
            s.thread.join(2)
        self.assertTrue(p.closed)
        self.assertFalse(s.thread.is_alive())

    def test_connection_failure_stops_session(self):
        def fail(_):
            raise OSError("simulated")
        s=Session("192.168.1.10",opener=fail)
        s.start(); s.thread.join(2)
        self.assertTrue(s.stop.is_set())
        self.assertEqual(s.events.get_nowait(), ("error","simulated"))
        self.assertEqual(s.events.get_nowait(), ("closed",None))

if __name__ == "__main__":
    unittest.main()
