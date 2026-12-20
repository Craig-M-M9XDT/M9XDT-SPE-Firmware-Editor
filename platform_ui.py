"""Platform-specific presentation preferences, not connection or device logic."""
import sys
from pathlib import Path
import os


def ui_font(size, *, bold=False, mono=False, semibold=False, platform=None):
    platform = sys.platform if platform is None else platform
    if platform == "win32":
        family = "Consolas" if mono else ("Segoe UI Semibold" if semibold else "Segoe UI")
        return (family, size, "bold") if bold else (family, size)
    if platform == "darwin":
        family = "Menlo" if mono else "Helvetica Neue"
    else:
        family = "DejaVu Sans Mono" if mono else "DejaVu Sans"
    return (family, size, "bold") if (bold or semibold) else (family, size)


def serial_field(platform=None):
    platform = sys.platform if platform is None else platform
    if platform == "win32":
        return "Serial / COM port", "Choose your amplifier's COM port, then close Settings and press Connect."
    if platform == "darwin":
        return "Serial device", "Choose the amplifier's serial device (usually /dev/cu.*), then close Settings and press Connect."
    return "Serial device", "Choose the amplifier's serial device (usually /dev/ttyUSB* or /dev/ttyACM*), then close Settings and press Connect."


def appearance_path(*, platform=None, env=None, home=None):
    """Keep existing names and paths; use the native macOS location on fresh installs."""
    platform = sys.platform if platform is None else platform
    env = os.environ if env is None else env
    home = Path.home() if home is None else Path(home)
    relative = Path("M9XDT") / "SPE Firmware Editor" / "appearance.json"
    if env.get("APPDATA") or env.get("XDG_CONFIG_HOME"):
        return Path(env.get("APPDATA") or env.get("XDG_CONFIG_HOME")) / relative
    legacy = home / ".config" / relative
    if platform == "darwin":
        native = home / "Library" / "Application Support" / relative
        if native.exists() or not legacy.exists():
            return native
    return legacy
