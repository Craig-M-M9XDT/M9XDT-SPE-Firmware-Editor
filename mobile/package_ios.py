"""Validate and package an unsigned iPhoneOS .app as an IPA.

Run only on a macOS build runner. The tests exercise the staging and archive
logic with synthetic bundles; device-binary validation uses Apple tools.
"""
from pathlib import Path
import os
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

BUNDLE_ID = "uk.m9xdt.ampsuite"
VERSION = "4.8.3"
BUILD = "483"
LOCAL_NETWORK = "Connect to your SPE amplifier only when you select Connect."

def read_info(app: Path):
    info = plistlib.loads((app / "Info.plist").read_bytes())
    name = info.get("CFBundleExecutable")
    if not isinstance(name, str) or not name or Path(name).name != name or name in {".", ".."}:
        raise RuntimeError(f"Invalid CFBundleExecutable: {name!r}")
    binary = app / name
    if not binary.is_file() or not binary.stat().st_mode & stat.S_IXUSR:
        raise RuntimeError(f"App executable missing or not executable: {binary}")
    return info, binary

def validate_device_binary(binary: Path):
    arches = subprocess.check_output(["xcrun", "lipo", "-archs", str(binary)], text=True).split()
    if "arm64" not in arches:
        raise RuntimeError(f"Expected arm64 iPhoneOS executable; got {arches!r}")
    result = subprocess.check_output(["xcrun", "vtool", "-show-build", str(binary)], text=True)
    platforms = re.findall(r"^\s*platform\s+(\S+)", result, re.M)
    print("Mach-O architectures:", " ".join(arches), "platform:", platforms)
    if not platforms or any(p.upper() not in {"IOS", "2"} for p in platforms):
        raise RuntimeError(f"Device iOS Mach-O required, got platforms {platforms!r}")

def normalize_unsigned_info(app: Path):
    info, binary = read_info(app)
    if info.get("CFBundlePackageType", "APPL") != "APPL":
        raise RuntimeError("Not an application bundle")
    # The source can have hard-coded template values despite Xcode settings.
    # These are normalized only on the copied, unsigned app for later signing.
    info.update(
        CFBundleIdentifier=BUNDLE_ID,
        CFBundleShortVersionString=VERSION,
        CFBundleVersion=BUILD,
        CFBundleSupportedPlatforms=["iPhoneOS"],
        NSLocalNetworkUsageDescription=LOCAL_NETWORK,
    )
    (app / "Info.plist").write_bytes(plistlib.dumps(info, fmt=plistlib.FMT_BINARY))
    return binary.name

def verify_ipa(ipa: Path, executable: str):
    prefix = "Payload/AmpSuite.app/"
    with zipfile.ZipFile(ipa) as z:
        bad = z.testzip()
        if bad:
            raise RuntimeError(f"IPA CRC check failed: {bad}")
        info = plistlib.loads(z.read(prefix + "Info.plist"))
        expected = dict(CFBundleIdentifier=BUNDLE_ID, CFBundleShortVersionString=VERSION,
                        CFBundleVersion=BUILD, CFBundleSupportedPlatforms=["iPhoneOS"],
                        NSLocalNetworkUsageDescription=LOCAL_NETWORK,
                        CFBundleExecutable=executable)
        for key, value in expected.items():
            if info.get(key) != value:
                raise RuntimeError(f"IPA {key} mismatch: {info.get(key)!r}")
        mode = z.getinfo(prefix + executable).external_attr >> 16
        if not (mode & stat.S_IXUSR):
            raise RuntimeError("IPA executable lost its permission")
        if any(not (n == "Payload/" or n.startswith(prefix)) for n in z.namelist()):
            raise RuntimeError("Unexpected IPA archive entry")
    print("Verified IPA structure, bundle metadata, CRC and executable permission:", ipa)

def package(source: Path, output: Path):
    source, output = source.resolve(), output.resolve()
    if not source.is_dir() or source.suffix != ".app":
        raise RuntimeError(f"Resolved Xcode app is missing: {source}")
    info, binary = read_info(source)
    print("Source app:", source, "bundle:", info.get("CFBundleIdentifier"))
    # Do not manufacture device-platform metadata without proving binary target.
    validate_device_binary(binary)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise FileExistsError(f"IPA already exists: {output}")
    with tempfile.TemporaryDirectory(prefix="ampsuite-ipa-") as temporary:
        root = Path(temporary)
        payload = root / "Payload"
        payload.mkdir()
        staged = payload / "AmpSuite.app"
        # ditto preserves executable modes, resource files and symlinks.
        subprocess.run(["ditto", str(source), str(staged)], check=True)
        executable = normalize_unsigned_info(staged)
        subprocess.run(["zip", "-qry", str(output), "Payload"], cwd=root, check=True)
        verify_ipa(output, executable)

if __name__ == "__main__":
    package(Path(sys.argv[1]), Path(sys.argv[2]))
