"""Synthetic tests derived from the SPE published 1K-FA protocol specifications."""
import threading
import time
import unittest
from unittest.mock import Mock, patch
from amp_connection import Endpoint, open_endpoint, parse_status, control_allowed, read_status, perform_control
from legacy_protocol import (LegacyPort, LegacyTrace, parse_legacy_status, LEGACY_STATUS_REQUEST,
                             LEGACY_STREAM_REQUEST, LEGACY_MODES)
from test_live_amp import EXAMPLE, frame
from analogue_meters import meter_readings

def packet(revision=0x80, flags=0x16, context=1, bandinput=0x40, antcat=0x00, swr_gain=167, temp=42, watts=10595):
    b = bytearray(35)
    b[:7] = bytes((0xaa,0xaa,0xaa,30,revision,flags,context))
    b[18]=bandinput
    b[22]=antcat
    for pos, n in ((23,swr_gain),(26,watts),(28,123),(30,425),(32,360)):
        b[pos:pos+2]=n.to_bytes(2,'little')
    b[25]=temp
    b[34]=sum(b[4:34])&255
    return bytes(b)

class SerialFake:
    def __init__(self, responses):
        self.responses=list(responses)
        self.out=[]
        self.buf=bytearray()
    def reset_input_buffer(self):
        self.buf.clear()
    def write(self,data):
        self.out.append(data)
        self.buf.extend(self.responses.pop(0))
        return len(data)
    def read(self,n):
        chunk=self.buf[:n]
        del self.buf[:n]
        return bytes(chunk)
    def close(self): pass

class LegacyTests(unittest.TestCase):
    def test_v1_operate_values(self):
        s=parse_legacy_status(packet())
        self.assertEqual(s[:8],('1K-FA','Operate','TX','04','1059.5','H','1','1'))
        self.assertEqual(s[10],'—') # gain is not SWR
        self.assertEqual(s[12:15],('42.5','36.0','42'))
        self.assertEqual(s[15],'N / N')
    def test_v2_standby_values_and_fahrenheit(self):
        s=parse_legacy_status(packet(revision=0xa1,flags=4,context=0,swr_gain=123,temp=104,watts=185))
        self.assertEqual(s[1:6],('Standby','TX','04','18.5','L'))
        self.assertEqual(s[10],'1.23')
        self.assertEqual(s[14],'40')
        gauges=meter_readings(s)
        self.assertEqual(gauges[0].title,'RF DRIVE')
        self.assertEqual(gauges[0].ticks[-1],200)
        self.assertEqual(gauges[1].title,'SWR (STANDBY)')
    def test_rev1_protection_rev2_temperature_distinction(self):
        self.assertNotEqual(parse_legacy_status(packet(flags=0x80,context=0))[15],'N / N')
        self.assertEqual(parse_legacy_status(packet(revision=0xa0,flags=0x80,context=0))[15],'N / N')
    def test_bad_frames(self):
        for p in (packet()[:-1],packet(revision=0x81),packet(bandinput=0xff),packet(antcat=0x0f),packet()[:-1]+b'\x00'):
            with self.assertRaises(ValueError): parse_legacy_status(p)
    def test_legacy_endpoint_defaults(self):
        import sys
        module=Mock()
        with patch.dict(sys.modules,{'serial':module}):
            port=open_endpoint(Endpoint('LEGACY','COM7'))
        self.assertIsInstance(port,LegacyPort)
        module.Serial.assert_called_once_with(baudrate=9600, bytesize=8, parity="N", stopbits=1,
                                            xonxoff=False, rtscts=False, dsrdtr=False, timeout=.08, write_timeout=.3)
        self.assertFalse(module.Serial.return_value.dtr)
        self.assertFalse(module.Serial.return_value.rts)
    def test_poll_then_one_command(self):
        raw=SerialFake([packet(flags=0x10,context=0),packet(flags=0x12,context=1)])
        port=LegacyPort(raw)
        status,note=perform_control(port,'operate',threading.Event(),time.monotonic()+3,model='1K-FA')
        self.assertEqual(status[1],'Operate')
        self.assertEqual(raw.out,[LEGACY_STATUS_REQUEST,bytes.fromhex('55 55 55 02 10 1c 2c')])
    def test_tx_alarm_menu_tune_block_and_expired(self):
        for flags,context in ((4,0),(8,0),(0,7),(1,0)):
            raw=SerialFake([packet(flags=flags,context=context)])
            status,note=perform_control(LegacyPort(raw),'operate',threading.Event(),time.monotonic()+3,model='1K-FA')
            self.assertEqual(raw.out,[LEGACY_STATUS_REQUEST])
        raw=SerialFake([packet(flags=0,context=0)])
        perform_control(LegacyPort(raw),'operate',threading.Event(),time.monotonic()-1,model='1K-FA')
        self.assertEqual(raw.out,[LEGACY_STATUS_REQUEST])
    def test_ack_and_noise_before_status(self):
        valid = packet(flags=0x10, context=0)
        ack = bytes.fromhex("aa aa aa 01 06 06")
        corrupt = valid[:-1] + bytes([valid[-1] ^ 1])
        raw = SerialFake([b"\x00\x99" + ack + corrupt + valid])
        self.assertEqual(LegacyPort(raw).status()[1:3], ("Standby", "RX"))
        self.assertEqual(raw.out, [LEGACY_STATUS_REQUEST])

    def test_single_read_only_status_after_no_response(self):
        raw = SerialFake([b"", packet()])
        with patch("legacy_protocol.REPLY_TIMEOUT", .02), patch("legacy_protocol.PASSIVE_TIMEOUT", .01):
            with self.assertRaisesRegex(ValueError, "No RX bytes"):
                LegacyPort(raw).status()
        self.assertEqual(raw.out, [LEGACY_STATUS_REQUEST])

    def test_explicit_stream_and_monitor_only(self):
        status_frame = packet(flags=0x10, context=0)
        ack = bytes.fromhex("aa aa aa 01 06 06")
        class StreamFake(SerialFake):
            active = False
            def write(self, data):
                self.out.append(data)
                if data == LEGACY_STREAM_REQUEST:
                    self.active = True
                    self.buf.extend(ack + status_frame)
                elif self.active and data == LEGACY_STATUS_REQUEST:
                    self.active = False
                return len(data)
            def read(self, n):
                if self.active and not self.buf:
                    self.buf.extend(status_frame)
                return super().read(n)
        raw = StreamFake([])
        trace = LegacyTrace("COM1", LEGACY_MODES[2])
        with patch("legacy_protocol.REPLY_TIMEOUT", .02), patch("legacy_protocol.POLL_SPACING", 0):
            port = LegacyPort(raw, mode=LEGACY_MODES[2], trace=trace)
            self.assertEqual(port.status()[0:3], ("1K-FA", "Standby", "RX"))
            self.assertTrue(trace.streaming)
            self.assertEqual(port.status()[0], "1K-FA")
            status, note = port.control("operate", threading.Event(), time.monotonic()+2)
            self.assertIn("monitoring only", note)
            self.assertEqual(status[1], "Standby")
            port.close()
        self.assertEqual(raw.out, [LEGACY_STREAM_REQUEST, LEGACY_STATUS_REQUEST])
        self.assertFalse(raw.active)
        report = trace.report()
        for part in ("COM1", "9600 8N1", "TX: 55 55 55 01 80 80", "RX: AA AA AA 01 06 06",
                     "Validated status 0x80", "Serial port closed"):
            self.assertIn(part, report)

    def test_poll_only_failure_is_bounded_and_does_not_enable_stream(self):
        raw = SerialFake([b"", b""])
        with patch("legacy_protocol.REPLY_TIMEOUT", .02), patch("legacy_protocol.POLL_SPACING", 0):
            port = LegacyPort(raw, mode=LEGACY_MODES[1])
            with self.assertRaisesRegex(ValueError, "No complete"):
                port.status()
            port.close()
        self.assertEqual(raw.out, [LEGACY_STATUS_REQUEST])

    def test_explicit_stream_sends_rcu_on_without_poll(self):
        raw = SerialFake([packet(), b""])
        port = LegacyPort(raw, mode=LEGACY_MODES[2])
        with patch("legacy_protocol.POLL_SPACING", 0):
            self.assertEqual(port.status()[0], "1K-FA")
            port.close()
        self.assertEqual(raw.out, [LEGACY_STREAM_REQUEST, LEGACY_STATUS_REQUEST])

    def test_lost_poll_does_not_change_mode_after_connection(self):
        raw = SerialFake([packet(), b"", b""])
        with patch("legacy_protocol.REPLY_TIMEOUT", .02), patch("legacy_protocol.POLL_SPACING", 0):
            port = LegacyPort(raw)
            self.assertEqual(port.status()[0], "1K-FA")
            with self.assertRaisesRegex(ValueError, "No complete"):
                port.status()
        self.assertEqual(raw.out, [LEGACY_STATUS_REQUEST] * 2)

    def test_unknown_checksum_valid_status_ignored_before_valid(self):
        raw = SerialFake([packet(revision=0x82) + packet()])
        self.assertEqual(LegacyPort(raw).status()[0], "1K-FA")

    def test_rejected_key_not_retried_or_fallback(self):
        raw = SerialFake([packet(flags=0x10, context=0), bytes.fromhex("AA AA AA 01 15 15")])
        with self.assertRaisesRegex(ValueError, "NAK"):
            LegacyPort(raw).control("operate", threading.Event(), time.monotonic()+2)
        self.assertEqual(raw.out, [LEGACY_STATUS_REQUEST, bytes.fromhex("55 55 55 02 10 1c 2c")])

    def test_cancelled_session_sends_no_new_probe(self):
        raw = SerialFake([])
        port = LegacyPort(raw)
        port.stop = threading.Event()
        port.stop.set()
        with self.assertRaisesRegex(ValueError, "cancelled"):
            port.status()
        self.assertEqual(raw.out, [])

    def test_trace_keeps_startup_evidence_when_rolling(self):
        trace = LegacyTrace("COM1", LEGACY_MODES[0])
        for i in range(1000):
            trace.record("TX", str(i))
        text = trace.report()
        self.assertIn("SESSION: COM/port=COM1", text)
        self.assertIn("Older records omitted: 61", text)
        self.assertIn("TX: 999", text)
        self.assertNotIn("TX: 45\n", text)

    def test_worker_status_success_and_port_open_failure_are_reported(self):
        import queue
        from live_amp import poll
        trace = LegacyTrace("COM1", LEGACY_MODES[1])
        endpoint = Endpoint("LEGACY", "COM1", LEGACY_MODES[1], trace)
        raw = SerialFake([packet(flags=0x10, context=0)])
        stop, events = threading.Event(), queue.SimpleQueue()
        with patch("live_amp.open_endpoint", return_value=LegacyPort(raw, mode=LEGACY_MODES[1], trace=trace)):
            thread = threading.Thread(target=poll, args=(stop, events, endpoint, queue.Queue(), queue.SimpleQueue()))
            thread.start()
            try:
                stamp, status, note, command = events.get(timeout=2)
                self.assertEqual(status[:3], ("1K-FA", "Standby", "RX"))
                self.assertFalse(command)
            finally:
                stop.set()
                thread.join(2)
            self.assertFalse(thread.is_alive())
        self.assertIn("Validated status 0x80", trace.report())
        self.assertIn("Serial port closed", trace.report())
        trace2 = LegacyTrace("COM1", LEGACY_MODES[1])
        endpoint2 = Endpoint("LEGACY", "COM1", LEGACY_MODES[1], trace2)
        with patch("live_amp.open_endpoint", side_effect=OSError("Port access denied")):
            poll(threading.Event(), events, endpoint2, queue.Queue(), queue.SimpleQueue())
        stamp, status, note, command = events.get(timeout=1)
        self.assertIsNone(status)
        self.assertIn("Port access denied", note)
        self.assertIn("ERROR: Port access denied", trace2.report())

    def test_taurus_status(self):
        for key,model in ((b'15T','1.5K-Taurus'),(b'10T','1.0K-Taurus'),(b'10K','1.0K-Taurus')):
            s=parse_status(frame(EXAMPLE.replace(b'20K',key)))
            self.assertEqual(s[0],model)
            if key!=b'15T': self.assertFalse(control_allowed('operate',s))
if __name__=='__main__': unittest.main()
