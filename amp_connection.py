"""Documented SPE status and ordinary front-panel controls.

The connection is explicitly selected by the operator. No device discovery,
automatic reconnection, transmit keying or firmware upload is implemented here.
"""
from dataclasses import dataclass
import ipaddress
import select
import socket
import time

REQUEST = bytes.fromhex("55 55 55 01 90 90")
HEADER = bytes.fromhex("AA AA AA 43")
MODELS = {"13K": "1.3K-FA", "15K": "1.5K-FA", "20K": "2K-FA"}
ATU = {"a": "Enabled", "b": "Bypass", "t": "Tunable"}
EMPTY = "—"
LAN_PORT = 7388
LOCAL_NETWORKS = tuple(ipaddress.ip_network(value) for value in
                       ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
                        "100.64.0.0/10", "127.0.0.0/8"))

# Individual documented front-panel actions. No arbitrary key entry.
COMMANDS = {"standby": 0x0D, "operate": 0x0D, "input": 0x01,
            "antenna": 0x04, "power": 0x0B, "display": 0x0C,
            "light_on": 0x82, "light_off": 0x83,
            "band_down": 0x02, "band_up": 0x03,
            "inductance_down": 0x05, "inductance_up": 0x06,
            "capacitance_down": 0x07, "capacitance_up": 0x08,
            "power_off": 0x0A}


@dataclass(frozen=True)
class Endpoint:
    transport: str
    address: str

    @property
    def label(self):
        return (f"LAN {self.address}:{LAN_PORT}" if self.transport == "LAN"
                else f"USB / serial {self.address}")


def lan_address(value):
    try:
        address = ipaddress.IPv4Address(value.strip())
    except ValueError as exc:
        raise ValueError("Enter the LAN-UNIT's IPv4 address") from exc
    if not any(address in network for network in LOCAL_NETWORKS):
        raise ValueError("Use a trusted local network or VPN address")
    return str(address)


class LanPort:
    def __init__(self, address):
        self.socket = socket.create_connection((lan_address(address), LAN_PORT), timeout=1.2)
        self.socket.settimeout(.08)

    def write(self, data):
        self.socket.sendall(data)
        return len(data)

    def read(self, count):
        try:
            data = self.socket.recv(count)
        except socket.timeout:
            return b""
        if not data:
            raise ConnectionError("LAN-UNIT disconnected")
        return data

    def reset_input_buffer(self):
        # Clear only already-buffered bytes, with a finite limit.
        for _ in range(32):
            if not select.select([self.socket], [], [], 0)[0]:
                return
            if not self.socket.recv(4096):
                raise ConnectionError("LAN-UNIT disconnected")
        raise OSError("Unexpected continuous LAN data")

    def close(self):
        self.socket.close()


def open_endpoint(endpoint):
    if endpoint.transport == "LAN":
        return LanPort(endpoint.address)
    if endpoint.transport != "USB":
        raise ValueError("Unknown connection type")
    import serial
    port = serial.Serial(baudrate=115200, timeout=.08, write_timeout=.3)
    port.dtr = port.rts = False
    port.port = endpoint.address
    port.open()
    return port


def parse_status(packet):
    # SPE Application Programmer's Guide, pp. 8-9.
    if len(packet) not in (75, 76) or not packet.startswith(HEADER) or packet[-2:] != b"\r\n":
        raise ValueError("Invalid status frame")
    if len(packet) == 76:
        # 1.3K-FA and 2K-FA can append a comma after the two checksum bytes.
        if packet[73:74] != b"," or packet[5:8] not in (b"13K", b"20K"):
            raise ValueError("Invalid legacy status frame")
        packet = packet[:73] + packet[74:]
    payload = packet[4:71]
    if sum(payload) != int.from_bytes(packet[71:73], "little"):
        raise ValueError("Status checksum failed")
    parts = payload.decode("ascii").split(",")
    if len(parts) != 21 or parts[0] or parts[-1]:
        raise ValueError("Invalid status fields")
    f = [v.strip() for v in parts[1:-1]]
    if (f[0] not in MODELS or f[1] not in ("S", "O") or f[2] not in ("R", "T")
            or len(f[6]) != 2 or not f[5].isdigit() or not f[6][0].isdigit()
            or f[4] not in ("1", "2") or f[8] not in ("L", "M", "H")
            or len(f[17]) != 1 or len(f[18]) != 1):
        raise ValueError("Unrecognised amplifier status")
    return (MODELS[f[0]], "Operate" if f[1] == "O" else "Standby",
            f[2]+"X", f[5], f[9].lstrip("0") or "0", f[8], f[4],
            f[6][0], f[3] if f[3] != "x" else EMPTY, ATU.get(f[6][1], EMPTY),
            f[10], f[11], f[12], f[13], f[14], f[17]+" / "+f[18])


def read_frame(port, header, length, timeout=.75):
    data = bytearray()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        data.extend(port.read(length))
        start = data.find(header)
        if start >= 0 and len(data) >= start+length:
            return bytes(data[start:start+length])
        if len(data) > length*4:
            data = data[-length:]
    raise ValueError("No complete reply")


def write_frame(port, frame):
    if port.write(frame) != len(frame):
        raise OSError("Incomplete write")


def read_status(port):
    port.reset_input_buffer()
    write_frame(port, REQUEST)
    data = bytearray()
    deadline = time.monotonic() + .75
    while time.monotonic() < deadline:
        data.extend(port.read(76))
        start = data.find(HEADER)
        if start >= 0:
            candidate = data[start:]
            if len(candidate) >= 75:
                try:
                    return parse_status(bytes(candidate[:75]))
                except ValueError:
                    if len(candidate) >= 76:
                        return parse_status(bytes(candidate[:76]))
        if len(data) > 304:
            data = data[-76:]
    raise ValueError("No valid complete status reply")


def control_allowed(action, status):
    if action not in COMMANDS or not status or status[2] != "RX":
        return False
    if action == "standby":
        return status[1] == "Operate"
    if action == "operate":
        return status[1] == "Standby" and status[-1] == "N / N"
    if action in ("inductance_down", "inductance_up", "capacitance_down", "capacitance_up"):
        return status[1] == "Standby" and status[-1] == "N / N" and status[9] == "Enabled"
    if action in ("input", "antenna", "power", "band_down", "band_up", "power_off"):
        return status[1] == "Standby" and status[-1] == "N / N"
    return True


def perform_control(port, action, stop, expires):
    """Verify fresh RX state, send one key and read back status. Never retry it."""
    status = read_status(port)
    if stop.is_set() or time.monotonic() > expires:
        return status, "Request expired"
    if not control_allowed(action, status):
        return status, "Control unavailable in current amplifier state"
    code = COMMANDS[action]
    body = bytes((code, code))
    write_frame(port, b"\x55\x55\x55\x01" + body)
    # Check the ACK before claiming the command was received.
    ack = b"\xAA\xAA\xAA\x01" + body
    reply = read_frame(port, b"\xAA\xAA\xAA\x01", 6, timeout=.75)
    if reply != ack:
        raise ValueError("Unexpected acknowledgment")
    if action == "power_off":
        return None, "Power-off acknowledged • reconnect manually when powered on"
    result = read_status(port)
    if action in ("standby", "operate") and result[1].lower() != action:
        return result, "Acknowledged; requested mode not confirmed"
    return result, "Acknowledged • status refreshed"
