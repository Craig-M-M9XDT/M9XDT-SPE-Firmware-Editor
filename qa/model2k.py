"""Simulation only. Independent virtual 20K endpoint implementing the documented host packets."""
from dataclasses import dataclass, field

POLL = b'\x55\x55\x55\x01\x90\x90'
GUIDE_RECORD = b",20K,S,R,x,1,00,1a,0r,L,0000, 0.00, 0.00, 0.0, 0.0, 33,  0,  0,N,N,"
KEYS = {1:"Input",2:"Band -",3:"Band +",4:"Antenna",5:"L -",6:"L +",7:"C -",8:"C +",
        10:"Off",11:"Power",12:"Display",13:"Operate/Standby",130:"Light on",131:"Light off"}

@dataclass
class Unit:
    id: str
    op: bool = False
    tx: bool = False
    watts: int = 0
    level: str = 'L'
    band: int = 4
    antenna: int = 1
    bank: str = "x"
    atu: str = 'a'
    input: int = 1
    warning: str = "N"
    alarm: str = "N"
    light: bool = True
    connected: bool = True
    packets: list = field(default_factory=list)
    keys: list = field(default_factory=list)
    bad: str = ""
    display: int = 0
    l: int = 0
    c: int = 0
    kind: str = "20K"
    guide: bool = False

    def report(self):
        second=self.id.endswith("B")
        if self.guide:
            return GUIDE_RECORD
        letter="O" if self.op else "S"
        state="T" if self.tx else "R"
        pwr = self.watts if self.tx else 0
        swr = (" 1.13, 1.17" if second else " 1.08, 1.12") if self.tx else " 0.00, 0.00"
        pa = ("48.1,60.1" if second else "48.0,61.2") if self.tx else " 0.0, 0.0"
        temps = (" 46, 43, 38" if second else " 44, 42, 37") if self.tx else (" 34, 33, 31" if second else " 32, 31, 30")
        payload = (f",{self.kind},{letter},{state},{self.bank},{self.input},{self.band:02d},"
                   f"{self.antenna}{self.atu},0r,{self.level},{pwr:04d},{swr},{pa},{temps},"
                   f"{self.warning},{self.alarm},").encode("ascii")
        if len(payload)!=67:
            raise ValueError("Wrong simulated status length")
        return payload

    def respond(self, data):
        self.packets.append(data)
        if not self.connected:
            return b""
        if data==POLL:
            payload=self.report()
            check=sum(payload)
            if self.bad=="checksum":
                self.bad=""
                check += 1
            return b"\xaa\xaa\xaa\x43"+payload+bytes([check&255,check>>8,13,10])
        if len(data)!=6 or data[:4]!=POLL[:4] or data[4]!=data[5] or data[4] not in KEYS:
            raise ValueError("Unexpected host bytes "+data.hex())
        code=data[4]
        self.keys.append(code)
        if code==1: self.input=3-self.input
        elif code in (2,3): self.band=(self.band+(1 if code==3 else -1))%11
        elif code==4: self.antenna=self.antenna%6+1
        elif code in (5,6): self.l+=1 if code==6 else -1
        elif code in (7,8): self.c+=1 if code==8 else -1
        elif code==10: self.connected=False
        elif code==11: self.level={"L":"M","M":"H","H":"L"}[self.level]
        elif code==12: self.display+=1
        elif code==13: self.op=not self.op
        elif code in (130,131): self.light=code==130
        if self.bad=="lost-ack":
            self.bad=""
            return b""
        if self.bad=="wrong-ack":
            self.bad=""
            return b"\xaa\xaa\xaa\x01\x04\x04"
        return b"\xaa\xaa\xaa\x01"+bytes([code,code])

