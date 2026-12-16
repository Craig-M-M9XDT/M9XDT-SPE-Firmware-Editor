import unittest
from band_display_preview import preview_label


class BandPreviewTests(unittest.TestCase):
    def test_split_boundary(self):
        for freq, expected in (("26.000", "11m"), ("27.000", "11m"),
                               ("27.899999", "11m"), ("27.900", "10m"),
                               ("28.000", "10m"), ("29.999999", "10m")):
            with self.subTest(freq=freq):
                self.assertEqual(preview_label(freq, True), expected)

    def test_default_unsplit(self):
        for freq in ("26.000", "27.899", "27.900", "29.999"):
            self.assertEqual(preview_label(freq), "10m")

    def test_outside_range(self):
        for freq in ("25.999999", "30.000", "50.000"):
            for enabled in (True, False):
                self.assertEqual(preview_label(freq, enabled), "Outside preview range")

    def test_invalid_frequency(self):
        for freq in ("", "abc", "NaN", "Infinity", "-1", None):
            self.assertEqual(preview_label(freq, True), "Invalid frequency")


if __name__ == "__main__":
    unittest.main()
