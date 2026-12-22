import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from live_amp import matches, segment_rows, rig_frequency
from amp_connection import REQUEST, HEADER, read_status, parse_status

EXAMPLE = b",20K,S,R,x,1,00,1a,0r,L,0000, 0.00, 0.00, 0.0, 0.0, 33,  0,  0,N,N,"


def frame(data):
    return HEADER + data + sum(data).to_bytes(2, "little") + b"\r\n"


class MonitorTests(unittest.TestCase):
    def test_guide_example(self):
        result = parse_status(frame(EXAMPLE))
        self.assertEqual(result[:10], ("2K-FA", "Standby", "RX", "00", "0", "L",
                                         "1", "1", "—", "Enabled"))
        self.assertEqual(result[-2:], ("33", "N / N"))

    def test_tx(self):
        data = EXAMPLE.replace(b"20K,S,R,x", b"13K,O,T,B").replace(b"1a", b"3b").replace(b"0000", b"0512")
        result = parse_status(frame(data))
        self.assertEqual(result[2:5], ("TX", "00", "512"))
        self.assertEqual(result[7:10], ("3", "B", "Bypass"))

    def test_corruption(self):
        pkt = frame(EXAMPLE)
        for bad in (pkt[:-1], pkt.replace(b"20K", b"13K"), frame(EXAMPLE.replace(b"20K", b"99K"))):
            with self.assertRaises(ValueError):
                parse_status(bad)

    def test_fragments(self):
        port = Mock()
        port.write.side_effect = len
        pkt = frame(EXAMPLE)
        port.read.side_effect = [b"noise"+pkt[:1], pkt[1:20], pkt[20:]]
        self.assertEqual(read_status(port)[0], "2K-FA")
        port.write.assert_called_once_with(REQUEST)

    def test_legacy_13k_status(self):
        payload = EXAMPLE.replace(b"20K", b"13K")
        standard = frame(payload)
        legacy = standard[:-2] + b"," + standard[-2:]
        self.assertEqual(len(legacy), 76)
        self.assertEqual(parse_status(legacy), parse_status(standard))
        port = Mock()
        port.write.side_effect = len
        port.read.side_effect = [legacy[:75], legacy[75:]]
        self.assertEqual(read_status(port)[0], "1.3K-FA")
        port.write.assert_called_once_with(REQUEST)
        for bad in (legacy[:71] + bytes([legacy[71] ^ 1]) + legacy[72:],
                    legacy[:73] + b";" + legacy[74:],
                    frame(EXAMPLE.replace(b"20K", b"15K"))[:-2] + b",\r\n"):
            with self.assertRaises(ValueError):
                parse_status(bad)

    def test_2k_status_with_post_checksum_comma(self):
        # Synthetic status with a CR byte inside the checksum. Only the
        # fixed-position separator after both checksum bytes is optional.
        data = EXAMPLE.replace(b" 33,  0,  0,", b" 30, 22, 21,")
        standard = frame(data)
        extended = standard[:-2] + b",\r\n"
        self.assertEqual(len(extended), 76)
        self.assertEqual(extended[72], 0x0D)
        expected = parse_status(standard)
        self.assertEqual(expected[0], "2K-FA")
        self.assertEqual(parse_status(extended), expected)
        for split in range(1, len(extended)):
            with self.subTest(split=split):
                port = Mock()
                port.write.side_effect = len
                port.read.side_effect = [extended[:split], extended[split:]]
                self.assertEqual(read_status(port), expected)
                port.write.assert_called_once_with(REQUEST)
        for bad in (extended[:71] + bytes([extended[71] ^ 1]) + extended[72:],
                    extended[:72] + bytes([extended[72] ^ 1]) + extended[73:],
                    extended[:73] + b";" + extended[74:],
                    extended[:-1], extended[:-1] + b"X", extended + b"\n"):
            with self.assertRaises(ValueError):
                parse_status(bad)

    def test_boundaries(self):
        row = SimpleNamespace(band=4, low=14000, high=14049, slot=92, filter=0)
        rows = segment_rows(SimpleNamespace(sub=[row]))
        self.assertEqual(rows[0][-1], "0 (unconfirmed)")
        self.assertEqual(matches(rows, 14000), [0])
        self.assertEqual(matches(rows, 14049), [0])
        self.assertEqual(matches(rows, 14050), [])
        self.assertEqual(matches(rows*2, 14020), [0, 1])
        self.assertEqual(segment_rows(None), [])

    @patch("live_amp.socket.create_connection")
    def test_radio(self, create):
        conn = create.return_value.__enter__.return_value
        stream = conn.makefile.return_value.__enter__.return_value
        stream.readline.side_effect = [b"14200999\n", b"RPRT -1\n"]
        self.assertEqual(rig_frequency(), 14200)
        conn.sendall.assert_called_once_with(b"f\n")
        with self.assertRaises(ValueError):
            rig_frequency()
