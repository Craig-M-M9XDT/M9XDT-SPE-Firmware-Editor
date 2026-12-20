import time
import threading
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from amp_connection import (REQUEST, Endpoint, LanPort, lan_address, open_endpoint,
                            perform_control, control_allowed, parse_status)
from test_live_amp import EXAMPLE, frame
from band_order import DISPLAY_BAND_IDS
from live_amp import segment_rows, matches


def fake_port(*replies):
    port = Mock()
    port.write.side_effect = len
    port.read.side_effect = replies
    return port


class ConnectionTests(unittest.TestCase):
    def test_local_addresses(self):
        for value in ("192.168.1.22", "10.1.1.9", "100.101.102.103", "127.0.0.1"):
            self.assertEqual(lan_address(value), value)
        for value in ("8.8.8.8", "example.org", "192.168.1.2:7388", "0.0.0.0"):
            with self.assertRaises(ValueError):
                lan_address(value)

    @patch("amp_connection.socket.create_connection")
    @patch("amp_connection.select.select", return_value=([], [], []))
    def test_lan_transport(self, select, connect):
        sock = connect.return_value
        port = open_endpoint(Endpoint("LAN", "192.168.1.22"))
        connect.assert_called_once_with(("192.168.1.22", 7388), timeout=1.2)
        port.reset_input_buffer()
        self.assertEqual(port.write(REQUEST), len(REQUEST))
        sock.sendall.assert_called_once_with(REQUEST)
        sock.recv.return_value = b""
        with self.assertRaises(ConnectionError):
            port.read(75)
        port.close()
        sock.close.assert_called_once()

    def test_usb_serial_settings(self):
        import sys
        module = Mock()
        with patch.dict(sys.modules, {"serial": module}):
            port = open_endpoint(Endpoint("USB", "COM5"))
        module.Serial.assert_called_once_with(baudrate=115200, timeout=.08, write_timeout=.3)
        self.assertEqual(port.port, "COM5")
        self.assertFalse(port.dtr)
        self.assertFalse(port.rts)
        port.open.assert_called_once()

    def test_commands_available_only_in_correct_state(self):
        standby = parse_status(frame(EXAMPLE))
        tx = parse_status(frame(EXAMPLE.replace(b"S,R", b"O,T")))
        alarm = parse_status(frame(EXAMPLE.replace(b"N,N,", b"N,S,")))
        self.assertTrue(control_allowed("operate", standby))
        self.assertTrue(control_allowed("antenna", standby))
        self.assertFalse(control_allowed("operate", alarm))
        self.assertFalse(control_allowed("standby", standby))
        for action in ("operate", "standby", "input", "antenna", "power", "display", "light_on"):
            self.assertFalse(control_allowed(action, tx))
            self.assertFalse(control_allowed(action, None))
        self.assertFalse(control_allowed("unknown", standby))

    def test_extra_keys_require_standby_and_atU_context(self):
        from amp_connection import COMMANDS
        standby = parse_status(frame(EXAMPLE))
        operate = parse_status(frame(EXAMPLE.replace(b"S,R", b"O,R")))
        tx = parse_status(frame(EXAMPLE.replace(b"S,R", b"O,T")))
        alarm = parse_status(frame(EXAMPLE.replace(b"N,N,", b"N,S,")))
        bypass = parse_status(frame(EXAMPLE.replace(b"1a", b"1b")))
        manual = ("inductance_down", "inductance_up", "capacitance_down", "capacitance_up")
        for action in ("band_down", "band_up", "power_off", *manual):
            self.assertTrue(control_allowed(action, standby))
            for status in (operate, tx, alarm, None):
                self.assertFalse(control_allowed(action, status))
        for action in manual:
            self.assertFalse(control_allowed(action, bypass))
        for action in ("power_on", "tune", "aux1", "aux2"):
            self.assertNotIn(action, COMMANDS)

    def test_power_off_ack_does_not_retry_or_poll_shutdown(self):
        before = frame(EXAMPLE)
        ack = bytes.fromhex("AA AA AA 01 0A 0A")
        port = fake_port(before, ack)
        status, note = perform_control(port, "power_off", threading.Event(), time.monotonic()+2)
        self.assertIsNone(status)
        self.assertIn("Power-off acknowledged", note)
        self.assertEqual(port.write.call_count, 2)

    def test_standby_ack_and_state_verification(self):
        before = frame(EXAMPLE.replace(b"S,R", b"O,R"))
        after = frame(EXAMPLE)
        ack = bytes.fromhex("AA AA AA 01 0D 0D")
        port = fake_port(before, ack[:3], ack[3:], after)
        result, note = perform_control(port, "standby", threading.Event(), time.monotonic()+2)
        self.assertEqual(result[1], "Standby")
        self.assertIn("Acknowledged", note)
        self.assertEqual(port.write.call_count, 3)

    def test_refuses_when_tx_or_cancelled_or_expired(self):
        for data, cancelled, expires in (
            (frame(EXAMPLE.replace(b"S,R", b"O,T")), False, time.monotonic()+2),
            (frame(EXAMPLE), True, time.monotonic()+2),
            (frame(EXAMPLE), False, time.monotonic()-1),
        ):
            port = fake_port(data)
            stop = threading.Event()
            if cancelled:
                stop.set()
            perform_control(port, "operate", stop, expires)
            port.write.assert_called_once_with(REQUEST)

    def test_ack_mismatch_never_retries(self):
        port = fake_port(frame(EXAMPLE), bytes.fromhex("AA AA AA 01 04 04"))
        with self.assertRaises(ValueError):
            perform_control(port, "operate", threading.Event(), time.monotonic()+2)
        self.assertEqual(port.write.call_count, 2)

    def test_display_order_preserves_slot_identity(self):
        self.assertEqual(DISPLAY_BAND_IDS[:4], (0, 1, 10, 2))
        rows = [SimpleNamespace(band=b, low=low, high=low+4, slot=i, filter=b)
                for i, (b, low) in enumerate(((2, 7000), (10, 5350), (0, 1800), (1, 3500)))]
        result = segment_rows(SimpleNamespace(sub=rows))
        self.assertEqual([r[0] for r in result], ["160 m", "80 m", "60 m", "40 m"])
        self.assertEqual(result[matches(result, 5350)[0]][3], 1)
