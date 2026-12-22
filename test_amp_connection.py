import time
import threading
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from amp_connection import (REQUEST, Endpoint, LanPort, lan_address, open_endpoint,
                            perform_control, control_allowed, parse_status, tune_context)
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
        for action in ("power_on", "aux1", "aux2"):
            self.assertNotIn(action, COMMANDS)

    def test_lcd_ack_is_distinct_from_status_and_wrong_reply_cannot_confirm(self):
        before = frame(EXAMPLE)
        after = frame(EXAMPLE.replace(b"S,R", b"O,T"))
        for action, packet, reply, label in (
                ("light_on", "555555018282", "aaaaaa018383", "ON unconfirmed"),
                ("light_off", "555555018383", "aaaaaa018300", "OFF unconfirmed")):
            port = fake_port(before, bytes.fromhex(reply), after)
            status, note = perform_control(port, action, threading.Event(), time.monotonic()+2)
            self.assertIn(label, note)
            self.assertEqual(status[2], "TX")
            self.assertEqual([c.args[0] for c in port.write.call_args_list],
                             [REQUEST, bytes.fromhex(packet), REQUEST])
            port = fake_port(after)
            perform_control(port, action, threading.Event(), time.monotonic()+2)
            port.write.assert_called_once_with(REQUEST)

    def test_lcd_no_recovery_on_bad_status_or_incomplete_write(self):
        before = frame(EXAMPLE)
        damaged = before[:15] + bytes([before[15] ^ 1]) + before[16:]
        port = fake_port(before, bytes.fromhex("aaaaaa018383"), damaged)
        with self.assertRaisesRegex(ValueError, "checksum"):
            perform_control(port, "light_on", threading.Event(), time.monotonic()+2)
        self.assertEqual(port.write.call_count, 3)
        port = fake_port(before)
        port.write.side_effect = [len(REQUEST), 3]
        with self.assertRaisesRegex(OSError, "Incomplete write"):
            perform_control(port, "light_on", threading.Event(), time.monotonic()+2)
        self.assertEqual(port.write.call_count, 2)

    def test_tune_single_key_on_valid_2k_legacy_reply(self):
        pkt = frame(EXAMPLE)[:-2] + b",\r\n"
        port = fake_port(pkt, bytes.fromhex("AAAAAA010909"), pkt)
        result, note = perform_control(port, "tune", threading.Event(), time.monotonic()+1)
        self.assertEqual([c.args[0] for c in port.write.call_args_list],
                         [REQUEST, bytes.fromhex("555555010909"), REQUEST])
        self.assertIn("TUNE acknowledged", note)
        self.assertEqual(result[1:3], ("Standby", "RX"))

    def test_tune_interlocks_and_no_retransmission(self):
        for before, after in ((b"S,R", b"O,R"), (b"S,R", b"S,T"), (b"1a", b"1b"),
                              (b"1a", b"0a"), (b"1a", b"7a"), (b"1a", b"1t"),
                              (b"1a", b"1x"), (b"N,N", b"N,A"), (b"N,N", b"W,N")):
            with self.subTest(after=after):
                port = fake_port(frame(EXAMPLE.replace(before, after)))
                perform_control(port, "tune", threading.Event(), time.monotonic()+1)
                port.write.assert_called_once_with(REQUEST)
        port = fake_port(frame(EXAMPLE), bytes.fromhex("AAAAAA010808"))
        with self.assertRaises(ValueError):
            perform_control(port, "tune", threading.Event(), time.monotonic()+1)
        self.assertEqual(port.write.call_count, 2)

    def test_power_off_ack_does_not_retry_or_poll_shutdown(self):
        before = frame(EXAMPLE)
        ack = bytes.fromhex("AA AA AA 01 0A 0A")
        port = fake_port(before, ack)
        status, note = perform_control(port, "power_off", threading.Event(), time.monotonic()+2)
        self.assertIsNone(status)
        self.assertIn("Power-off acknowledged", note)
        self.assertEqual(port.write.call_count, 2)

    def test_auto_tune_rechecks_path_and_interlocks_after_standby(self):
        first = frame(EXAMPLE.replace(b"S,R", b"O,R"))
        ack = bytes.fromhex("AA AA AA 01 0D 0D")
        for before, after in ((b"1a", b"2a"), (b"1a", b"1b"), (b"S,R", b"S,T"),
                              (b"N,N", b"N,S"), (b"N,N", b"S,N"), (b"1,00", b"2,05")):
            with self.subTest(change=after):
                port = fake_port(first, ack, frame(EXAMPLE.replace(before, after)))
                _, note = perform_control(port, "tune", threading.Event(), time.monotonic()+2,
                                          expected_tune=tune_context(parse_status(first)), standby_first=True)
                self.assertIn("TUNE not sent", note)
                self.assertEqual([c.args[0] for c in port.write.call_args_list],
                                 [REQUEST, bytes.fromhex("555555010D0D"), REQUEST])

    def test_2k_1t_front_key_only_with_confirmation_and_safe_state(self):
        start = EXAMPLE.replace(b"1a", b"1t")
        for payload in (start.replace(b"20K", b"13K"), start.replace(b"20K", b"15K"),
                        start.replace(b"1t", b"1b"), start.replace(b"1t", b"0t"),
                        start.replace(b"N,N", b"K,N"), start.replace(b"N,N", b"N,S"),
                        start.replace(b"S,R", b"S,T"), start.replace(b"S,R", b"O,R")):
            pkt = frame(payload)
            port = fake_port(pkt)
            perform_control(port, "tune", threading.Event(), time.monotonic()+2, panel_key=True,
                            expected_tune=tune_context(parse_status(pkt)))
            port.write.assert_called_once_with(REQUEST)
        for expected, confirmed in ((None, True), (tune_context(parse_status(frame(start))), False)):
            port = fake_port(frame(start))
            perform_control(port, "tune", threading.Event(), time.monotonic()+2, panel_key=confirmed,
                            expected_tune=expected)
            port.write.assert_called_once_with(REQUEST)

    def test_2k_operate_t_to_standby_a_same_antenna_only(self):
        first = frame(EXAMPLE.replace(b"S,R", b"O,R").replace(b"1a", b"1t"))
        for slot in (b"1a", b"1b", b"2a", b"2t"):
            after = frame(EXAMPLE.replace(b"1a", slot))
            port = fake_port(first, bytes.fromhex("AAAAAA010D0D"), after,
                             bytes.fromhex("AAAAAA010909"), after)
            perform_control(port, "tune", threading.Event(), time.monotonic()+2, panel_key=True,
                            expected_tune=tune_context(parse_status(first)), standby_first=True)
            self.assertEqual([c.args[0][4] for c in port.write.call_args_list if c.args[0] != REQUEST],
                             [13, 9] if slot == b"1a" else [13])

    def test_delayed_standby_reads_status_without_repeating_mode_key(self):
        first = frame(EXAMPLE.replace(b"S,R", b"O,R"))
        standby = frame(EXAMPLE)
        port = fake_port(first, bytes.fromhex("AAAAAA010D0D"), first, standby,
                         bytes.fromhex("AAAAAA010909"), standby)
        _, note = perform_control(port, "tune", threading.Event(), time.monotonic()+2,
                                  expected_tune=tune_context(parse_status(first)), standby_first=True)
        self.assertIn("TUNE acknowledged", note)
        self.assertEqual([c.args[0][4] for c in port.write.call_args_list if c.args[0] != REQUEST],
                         [13, 9])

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
