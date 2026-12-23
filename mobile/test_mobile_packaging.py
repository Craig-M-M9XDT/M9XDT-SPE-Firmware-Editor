"""Offline regressions for the isolated mobile build tooling."""
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import patch_p4a_venv as fix
import package_ios as ios

class BuildRepairTests(unittest.TestCase):
    def test_exact_p4a_patch_and_repeated_application(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d) / "build.py"
            module.write_text("def build(ctx, arch):\n" + fix.OLD)
            self.assertTrue(fix.patch(module))
            result = module.read_text()
            self.assertIn("venv_env.pop(\"PYTHONPATH\", None)", result)
            self.assertIn("'--clear', 'venv'", result)
            self.assertIn("pip==25.3", result)
            self.assertFalse(fix.patch(module))
            self.assertEqual(result, module.read_text())

    def test_unexpected_upstream_source_not_modified(self):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d) / "build.py"
            module.write_text("unrecognized = True\n")
            with self.assertRaises(RuntimeError):
                fix.patch(module)
            self.assertEqual(module.read_text(), "unrecognized = True\n")

    def test_binary_platform_guard(self):
        with patch.object(ios.subprocess, "check_output", side_effect=["arm64\n", "  platform IOS\n"]):
            ios.validate_device_binary(Path("AmpSuite"))
        with patch.object(ios.subprocess, "check_output", side_effect=["arm64\n", "  platform IOSSIMULATOR\n"]):
            with self.assertRaises(RuntimeError):
                ios.validate_device_binary(Path("AmpSuite"))

    @unittest.skipUnless(shutil.which("zip"), "zip executable required")
    def test_unsigned_device_packaging_metadata_archive_and_mode(self):
        # Simulate a validated source device binary; real zip and plist I/O
        # are exercised and copy is substituted only for macOS-specific ditto.
        real_run = subprocess.run
        def run(args, **kwargs):
            if args[0] == "ditto":
                shutil.copytree(args[1], args[2], symlinks=True)
                return None
            return real_run(args, **kwargs)
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = root / "Generated.app"
            source.mkdir()
            binary = source / "Generated"
            binary.write_bytes(b"synthetic-device-executable")
            binary.chmod(0o755)
            (source / "Info.plist").write_bytes(plistlib.dumps({
                "CFBundleIdentifier": "org.kivy.generated",
                "CFBundleExecutable": "Generated",
                "CFBundlePackageType": "APPL"}))
            output = root / "output" / "AmpSuite.ipa"
            with patch.object(ios, "validate_device_binary") as validate, patch.object(ios.subprocess, "run", side_effect=run):
                ios.package(source, output)
                validate.assert_called_once_with(binary)
            self.assertTrue(output.is_file())
            self.assertEqual(plistlib.loads((source / "Info.plist").read_bytes())["CFBundleIdentifier"], "org.kivy.generated")
            with zipfile.ZipFile(output) as z:
                self.assertEqual(z.read("Payload/AmpSuite.app/Generated"), binary.read_bytes())
                self.assertEqual(plistlib.loads(z.read("Payload/AmpSuite.app/Info.plist"))["CFBundleIdentifier"], ios.BUNDLE_ID)

if __name__ == "__main__":
    unittest.main()
