"""Public smoke tests for the shipped intro and its Tk fallback."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import tkinter as tk
from unittest import TestCase
from PIL import Image

from startup import Intro


class ReleaseTests(TestCase):
    def test_intro_timing_and_archive(self):
        base = Path(__file__).resolve().parent / "assets"
        movie = b"".join((base / f"m9xdt.webp.{i:02}").read_bytes() for i in range(4))
        self.assertEqual(sha256(movie).hexdigest(), "73785a924677112dd754fd6f6b4647644d0ebab8f71e2c9a18cde5549d08e278")
        with Image.open(BytesIO(movie)) as frames:
            self.assertEqual(frames.size, (1024, 428))
            self.assertEqual(frames.n_frames, 450)
            frames.seek(449)
            frames.load()
            self.assertAlmostEqual(frames.info["timestamp"] + frames.info["duration"], 15000,
                                   delta=50)

    def test_unavailable_artwork_runs_completion_once(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("Graphical display required")
        self.addCleanup(root.destroy)
        root.withdraw()
        results = []
        intro = Intro(root, lambda view: results.append(view.result), asset="absent-intro-file.webp")
        intro.start()
        intro.skip()
        self.assertEqual(results, ["unavailable"])

