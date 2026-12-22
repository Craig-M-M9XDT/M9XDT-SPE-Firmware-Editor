import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image

from meter_appearance import Appearance, Wallpaper, save_appearance, load_appearance, mix
from meter_samples import MeterSamples
from analogue_meters import DEMO_STATUS, meter_readings
from platform_ui import appearance_path, serial_field, ui_font


class AppearanceTests(unittest.TestCase):
    def test_preferences_roundtrip_and_validation(self):
        with TemporaryDirectory() as directory:
            target=Path(directory)/"appearance.json"
            settings=Appearance()
            settings.accents[2]="#12AB34"
            settings.layout="Segmented bars"
            settings.motion="Balanced (30 FPS)"
            settings.return_time="Slow (2 s)"
            settings.show_trail=False
            save_appearance(settings,target)
            actual=load_appearance(target)
            self.assertEqual(actual.accents[2],"#12AB34")
            self.assertEqual(actual.layout,"Segmented bars")
            self.assertEqual(actual.motion,"Balanced (30 FPS)")
            self.assertEqual(actual.return_time, "Slow (2 s)")
            self.assertEqual(Appearance.from_dict({}).return_time, "Gentle (1.2 s)")
            self.assertEqual(Appearance.from_dict({"return_time": -4}).return_time, "Gentle (1.2 s)")
            self.assertEqual(Appearance.from_dict({"motion": ["invalid"]}).motion, "Smooth (60 FPS)")
            self.assertFalse(actual.show_trail)
            invalid=Appearance.from_dict({"face":"oops","accents":[1,"#112233"],"image_strength":99})
            self.assertEqual(invalid.face,"#142131")
            self.assertEqual(invalid.accents[:2],["#00B4D8","#112233"])
            self.assertEqual(invalid.image_strength,60)

    def test_native_paths_and_fonts_keep_legacy_preferences(self):
        with TemporaryDirectory() as directory:
            home = Path(directory)
            legacy = home/".config"/"M9XDT"/"SPE Firmware Editor"/"appearance.json"
            mac = home/"Library"/"Application Support"/"M9XDT"/"SPE Firmware Editor"/"appearance.json"
            self.assertEqual(appearance_path(platform="darwin",env={},home=home),mac)
            legacy.parent.mkdir(parents=True)
            legacy.write_text("{}")
            self.assertEqual(appearance_path(platform="darwin",env={},home=home),legacy)
            self.assertEqual(appearance_path(platform="linux",env={},home=home),legacy)
            self.assertEqual(appearance_path(platform="win32",env={"APPDATA":str(home)},home=home),
                             home/"M9XDT"/"SPE Firmware Editor"/"appearance.json")
        self.assertEqual(ui_font(10,platform="win32"),("Segoe UI",10))
        self.assertEqual(ui_font(10,mono=True,platform="darwin"),("Menlo",10))
        self.assertIn("/dev/cu",serial_field(platform="darwin")[1])
        self.assertIn("/dev/tty",serial_field(platform="linux")[1])
        self.assertIn("COM",serial_field(platform="win32")[0])

    def test_wallpaper_tile(self):
        with TemporaryDirectory() as directory:
            p=Path(directory)/"test.png"
            Image.new("RGB",(64,32),"#FF0000").save(p)
            paper=Wallpaper()
            paper.load(p)
            tile=paper.tile(100,50,25,5,30,20,"#000000",50)
            self.assertEqual(tile.size,(30,20))
            self.assertEqual(tile.getpixel((0,0)),(127,0,0))
            paper.load("")
            self.assertIsNone(paper.tile(100,50,0,0,30,20,"#000000",50))


class SampleTests(unittest.TestCase):
    def test_rolling_average_peak_and_drag(self):
        hist=MeterSamples()
        for stamp, watts in ((0,100),(1,500),(2,300)):
            raw=list(DEMO_STATUS)
            raw[4]=str(watts)
            hist.add(raw,meter_readings(raw),stamp)
        self.assertEqual(hist.values(2),(300,500))
        self.assertEqual(hist.peaks(2)[0],.5)
        self.assertEqual(hist.values(3.1),(400,500))
        self.assertEqual(hist.peaks(3.1)[0],.3)
        self.assertEqual(hist.values(6),(None,None))

    def test_rx_and_disconnect_clear_transmit_samples(self):
        hist=MeterSamples()
        hist.add(DEMO_STATUS,meter_readings(DEMO_STATUS),0)
        rx=list(DEMO_STATUS);rx[2]="RX";rx[4]="0"
        hist.add(rx,meter_readings(rx),1)
        self.assertEqual(hist.values(1),(None,None))
        self.assertIsNone(hist.peaks(1)[0])
        hist.add(None,meter_readings(None),2)
        self.assertTrue(all(p is None for p in hist.peaks(2)))
