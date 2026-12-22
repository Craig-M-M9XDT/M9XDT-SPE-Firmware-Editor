"""SPE remote keys and LCD. Tests never open the user's serial port."""
import threading
import time
import unittest
from unittest.mock import Mock

import amp_connection as link
from test_amp_connection import fake_port
from test_live_amp import EXAMPLE, frame


def screen_frame(title="SETUP", row=3, column=1, flags=0xf801):
    cells = bytearray(320)
    for index, word in ((0, title), (121, "CAT"), (281, "[SET]")):
        cells[index:index+len(word)] = bytes(ord(c)-32 for c in word)
    attrs = bytearray(40)
    attrs[column:column+3] = bytes([1 << row])*3
    body = flags.to_bytes(2, "little") + cells + attrs
    return bytes.fromhex("AA AA AA 6A 01 95 FE") + body + sum(body).to_bytes(2, "little")


class MenuProtocol(unittest.TestCase):
    def test_auto_tune_rechecks_actual_screen_before_using_context_sensitive_key(self):
        for title in ("SET ANTENNAS ON INPUT 2", "MANUAL TUNE", "SETUP", "UNKNOWN"):
            port = fake_port(screen_frame(title), frame(EXAMPLE))
            _, note = link.perform_control(port, "tune", threading.Event(), time.monotonic()+1,
                                           check_home=True)
            self.assertIn("no key sent", note)
            self.assertEqual([c.args[0] for c in port.write.call_args_list], [link.LCD_REQUEST, link.REQUEST])

    def test_remote_keys(self):
        for key, code in (("cat", 14), ("left", 15), ("right", 16), ("set", 17)):
            with self.subTest(key=key):
                status = frame(EXAMPLE)[:-2]+b",\r\n"
                ack = bytes([170, 170, 170, 1, code, code])
                port = fake_port(status, ack[:4], ack[4:], status)
                result, note = link.perform_control(port, key, threading.Event(), time.monotonic()+2)
                self.assertEqual([item.args[0] for item in port.write.call_args_list],
                                 [link.REQUEST, bytes([85,85,85,1,code,code]), link.REQUEST])
                self.assertEqual(result[0], "2K-FA")
                self.assertIn("Acknowledged", note)
                self.assertNotIn("saved", note.lower())

    def test_menu_keys_need_clean_standby_rx_and_fresh_status(self):
        for key in ("left", "right", "set", "cat"):
            for model in (b"13K", b"15K", b"20K"):
                self.assertTrue(link.control_allowed(key, link.parse_status(
                    frame(EXAMPLE.replace(b"20K", model)))))
            for data in (EXAMPLE.replace(b"S,R", b"O,R"), EXAMPLE.replace(b"S,R", b"S,T"),
                         EXAMPLE.replace(b"N,N", b"N,A"), EXAMPLE.replace(b"N,N", b"A,N")):
                port = fake_port(frame(data))
                link.perform_control(port, key, threading.Event(), time.monotonic()+1)
                port.write.assert_called_once_with(link.REQUEST)
            port = fake_port(frame(EXAMPLE))
            link.perform_control(port, key, threading.Event(), time.monotonic()-1)
            port.write.assert_called_once_with(link.REQUEST)

    def test_incorrect_set_ack_does_not_repeat(self):
        port = fake_port(frame(EXAMPLE), bytes.fromhex("AA AA AA 01 10 10"))
        with self.assertRaises(ValueError):
            link.perform_control(port, "set", threading.Event(), time.monotonic()+2)
        self.assertEqual(port.write.call_count, 2)

    def test_menu_cancel_or_model_change_stops_dispatch(self):
        cancelled = threading.Event()
        cancelled.set()
        for kwargs in ({"cancelled": cancelled}, {"model": "1.3K-FA"}):
            port = fake_port(frame(EXAMPLE))
            link.perform_control(port, "set", threading.Event(), time.monotonic()+1, **kwargs)
            port.write.assert_called_once_with(link.REQUEST)

    def test_standard_read_does_not_wait_for_byte_76(self):
        for suffix in (b"\r\n", b",\r\n"):
            data = bytearray(frame(EXAMPLE)[:-2]+suffix)
            def read(count):
                self.assertLessEqual(count, len(data))
                result = data[:count]
                del data[:count]
                return result
            port = Mock()
            port.write.side_effect = len
            port.read.side_effect = read
            self.assertEqual(link.read_status(port)[0], "2K-FA")
            self.assertFalse(data)

    def test_screen_cells_cursor_and_fragments(self):
        packet = screen_frame()
        for pos in range(1, len(packet)):
            port = fake_port(b"junk"+packet[:pos], packet[pos:])
            screen = link.read_lcd(port)
            port.write.assert_called_once_with(bytes.fromhex("55 55 55 01 80 80"))
            self.assertEqual(len(screen.lines), 8)
            self.assertTrue(all(len(line) == 40 for line in screen.lines))
            self.assertEqual(screen.lines[0].strip(), "SETUP")
            self.assertEqual(screen.lines[3].strip(), "CAT")
            self.assertEqual(screen.lines[7].strip(), "[SET]")
            self.assertEqual(screen.highlights, ((3, 1, 4),))

    def test_corrupt_or_short_display_is_never_accepted(self):
        packet = screen_frame()
        for malformed in (packet[:-1], packet+b"\0", b"X"+packet[1:],
                          packet[:8]+b"\x00"+packet[9:], packet[:-1]+b"\x01",
                          packet[:333]+b"\x80"+packet[334:]):
            with self.assertRaises(ValueError):
                link.parse_lcd(malformed)
