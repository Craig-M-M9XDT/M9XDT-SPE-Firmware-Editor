"""In-memory SPE test pair. Demo ports never fall through to real hardware."""
from amp_connection import HEADER, REQUEST
from dual_amp import Device


class Bench:
    cases = ("Standby", "TX sample", "B on another band", "B alarm", "B warning", "B TX only")

    def __init__(self, case="Standby", model="13K"):
        if model not in ("13K","20K") or case not in self.cases:
            raise ValueError("Unknown demo configuration")
        self.case, self.model = case, model
        tag = "2K" if model=="20K" else "13"
        self.devices = {role:Device(port, f"SIM{tag}01{role}", "Virtual USB")
                        for role,port in zip("AB",("COM5","COM7"))}
        self.ports = {role:SimPort(role,self) for role in "AB"}

    def inventory(self):
        return list(self.devices.values())

    def unit(self, device):
        for role,known in self.devices.items():
            if device==known or device==Device(role):
                return self.ports[role]
        raise ValueError("Choose one of the two simulated USB devices.")

    def open(self, device, settings):
        port = self.unit(device)
        port.closed = False
        port.reset_input_buffer()
        return port

    @staticmethod
    def no_listener(device, settings):
        raise ValueError("Serial monitoring is disabled during simulation.")


class SimPort:
    def __init__(self, role, bench):
        self.role, self.bench = role, bench
        self.slot = role
        self.mode, self.band, self.level, self.ant, self.path = "S",4,"L",1,1
        self.keys = []
        self.buffer = b""
        self.closed = False
        self.display_count = 0
        self.light = True

    def status(self):
        b = self.role=="B"
        case = self.bench.case
        # A/B scenarios follow the visible slot after a swap. Readings and
        # front-panel counters stay with the simulated USB identity.
        slot_b = self.slot=="B"
        tx = case=="TX sample" or (slot_b and case=="B TX only")
        alarm = "S" if slot_b and case=="B alarm" else "N"
        warn = "P" if slot_b and case=="B warning" else "N"
        band = self.band
        if slot_b and case=="B on another band":
            other = self.bench.ports["A" if b else "B"]
            band = 2 if other.band!=2 else 4
        if self.bench.model=="20K":
            bank = "x"
            output = (1820 if b else 1850) if tx else 0
            swr = (" 1.13, 1.17" if b else " 1.08, 1.12") if tx else " 0.00, 0.00"
            pa = ("48.1,60.1" if b else "48.0,61.2") if tx else " 0.0, 0.0"
            temps = (" 46, 43, 38" if b else " 44, 42, 37") if tx else (" 34, 33, 31" if b else " 32, 31, 30")
        else:
            bank = "A"
            output = (440 if b else 450) if tx else 0
            swr = (" 1.08, 1.15" if b else " 1.06, 1.12") if tx else " 0.00, 0.00"
            pa = ("48.0,12.6" if b else "48.2,12.8") if tx else " 0.0, 0.0"
            temp = (43 if b else 41) if tx else (33 if b else 32)
            temps = f"{temp:3},  0,  0"
        state = "O,T" if tx else self.mode+",R"
        level = "H" if tx and self.bench.model=="20K" else self.level
        data = (f",{self.bench.model},{state},{bank},{self.path},{band:02},{self.ant}a,0r,{level},"
                f"{output:04},{swr},{pa},{temps},{warn},{alarm},").encode("ascii")
        assert len(data)==67
        return HEADER + data + sum(data).to_bytes(2,"little") + b"\r\n"

    def reset_input_buffer(self):
        self.buffer = b""

    def close(self):
        self.closed = True

    def write(self, data):
        if self.closed:
            raise OSError("Simulated port closed")
        if data==REQUEST:
            self.buffer = self.status()
            return len(data)
        if len(data)!=6 or data[:4]!=b"\x55\x55\x55\x01" or data[4]!=data[5]:
            raise ValueError("Unexpected simulated key")
        code = data[4]
        self.keys.append(code)
        if code==0x0D:
            self.mode = "O" if self.mode=="S" else "S"
        elif code==0x0B:
            self.level = {"L":"M", "M":"H", "H":"L"}[self.level]
        elif code==0x01:
            self.path = 3-self.path
        elif code==0x04:
            self.ant = self.ant%(6 if self.bench.model=="20K" else 4)+1
        elif code in (0x02,0x03):
            self.band = (self.band + (1 if code==3 else -1))%11
        elif code==0x0C:
            self.display_count += 1
        elif code in (0x82,0x83):
            self.light = code==0x82
        self.buffer = b"\xaa\xaa\xaa\x01"+data[4:]
        return len(data)

    def read(self, count):
        data, self.buffer = self.buffer[:count],self.buffer[count:]
        return data
