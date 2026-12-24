"""Synthetic end-to-end tests of original 1K-FA Alpha transport; no hardware."""
import unittest
from unittest.mock import patch
from legacy_protocol import LegacyPort, LegacyTrace, LEGACY_MODES, LEGACY_STATUS_REQUEST, LEGACY_STREAM_REQUEST, parse_legacy_status
from test_legacy_protocol import SerialFake, packet

class AlphaTests(unittest.TestCase):
    def setUp(self):
        self.fast = patch.multiple("legacy_protocol", REPLY_TIMEOUT=.012, POLL_SPACING=0, PASSIVE_TIMEOUT=.008, create=True)
        self.fast.start()
        self.addCleanup(self.fast.stop)

    def test_passive_already_streaming_no_tx(self):
        raw=SerialFake([])
        raw.buf.extend(packet(revision=0xa0))
        port=LegacyPort(raw)
        self.assertEqual(port.status()[0],"1K-FA")
        self.assertTrue(port.streaming)
        port.close()
        self.assertEqual(raw.out,[])

    def test_two_sync(self):
        raw=SerialFake([packet()[1:]])
        self.assertEqual(LegacyPort(raw,mode=LEGACY_MODES[1]).status()[0],"1K-FA")

    def test_no_rx_one_auto_probe(self):
        raw=SerialFake([b"",b"",b""])
        with self.assertRaisesRegex(ValueError,"No RX bytes"):
            LegacyPort(raw).status()
        self.assertEqual(raw.out,[LEGACY_STATUS_REQUEST])

    def test_c2_band_not_permitted_and_alt_antenna(self):
        s=parse_legacy_status(packet(revision=0xa1,flags=0x10,context=0,bandinput=0x42,antcat=0x09))
        self.assertEqual(s[6:8],("1","2"))
        self.assertNotEqual(s[-1],"N / N")

    def test_variant_conflict(self):
        raw=SerialFake([packet(),packet(revision=0xa0)])
        port=LegacyPort(raw,mode=LEGACY_MODES[1])
        port.status()
        with self.assertRaisesRegex(ValueError,"family changed"):
            port.status()

    def test_short_ack_no_status_distinguished(self):
        raw=SerialFake([bytes.fromhex("AA AA AA 01 06 06")]*3)
        with self.assertRaisesRegex(ValueError,"ACK received but no status"):
            LegacyPort(raw,mode=LEGACY_MODES[1]).status()
        self.assertEqual(raw.out,[LEGACY_STATUS_REQUEST])

    def test_invalid_checksum_distinguished(self):
        p=packet(); p=p[:-1]+bytes([p[-1]^1])
        raw=SerialFake([p]*3)
        with self.assertRaisesRegex(ValueError,"checksum failed"):
            LegacyPort(raw,mode=LEGACY_MODES[1]).status()
        self.assertEqual(raw.out,[LEGACY_STATUS_REQUEST])

    def test_cat_report_exported(self):
        p=bytearray(packet(revision=0xa0, flags=0x80, context=3))
        p[7:13]=bytes.fromhex("01 00 03 03 07 02")
        p[13:17]=bytes.fromhex("22 10 24 41")
        p[34]=sum(p[4:34])&255
        trace=LegacyTrace("COM1",LEGACY_MODES[1])
        LegacyPort(SerialFake([p]),mode=LEGACY_MODES[1],trace=trace).status()
        self.assertIn("FT990",trace.report())
        self.assertIn("22_10_24_A",trace.report())

    def test_excess_sync_and_fragmented_frame(self):
        raw=SerialFake([b"\x00\xaa"*8 + b"\xaa"*9 + packet()[3:]])
        port=LegacyPort(raw,mode=LEGACY_MODES[1])
        self.assertEqual(port.status()[0],"1K-FA")

    def test_passive_unrecognised_traffic_never_probes(self):
        raw=SerialFake([])
        raw.buf.extend(packet(revision=0xa5))
        with self.assertRaisesRegex(ValueError,"Invalid original"):
            LegacyPort(raw).status()
        self.assertEqual(raw.out,[])

    def test_explicit_stream_reads_chunked_status_and_closes_only_own_stream(self):
        class Chunked(SerialFake):
            @property
            def in_waiting(self):
                return len(self.buf)
        # First read includes ACK + multiple complete statuses. Latest wins.
        p1=packet(revision=0xa0,watts=10)
        p2=packet(revision=0xa1,watts=20)
        raw=Chunked([bytes.fromhex("AA AA AA 01 06 06")+p1+p2,b""])
        port=LegacyPort(raw,mode=LEGACY_MODES[2])
        self.assertEqual(port.status()[4],"2.0")
        raw.buf.extend(packet(revision=0xa1,watts=30))
        self.assertEqual(port.status()[4],"3.0")
        port.close()
        self.assertEqual(raw.out,[LEGACY_STREAM_REQUEST,LEGACY_STATUS_REQUEST])

    def test_modern_model_regression_ids(self):
        from amp_connection import parse_status
        from test_live_amp import EXAMPLE, frame
        for ident, model in ((b"13K","1.3K-FA"),(b"15K","1.5K-FA"),(b"20K","2K-FA"),
                            (b"15T","1.5K-Taurus"),(b"10T","1.0K-Taurus")):
            with self.subTest(model=model):
                self.assertEqual(parse_status(frame(EXAMPLE.replace(b"20K",ident)))[0],model)
