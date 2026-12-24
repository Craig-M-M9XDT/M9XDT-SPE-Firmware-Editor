"""Read-only original 1K-FA wire framing and CAT configuration decoders.
Based on the published SPE protocol revisions and R4 offline tests.
No serial transport or command sending.
"""
from dataclasses import dataclass, field

CAT={'C1':('SPE','ICOM','KENWOOD','YAESU','RS-232','NONE'),
     'C2':('SPE','ICOM','KENWOOD','YAESU','TEN-TEC','FLEX-RADIO','RS-232','NONE')}
YAESU={'C1':('FT100','FT757 GX2','FT817','FT840','FT847','FT890','FT897','FT900','FT920','FT990','FT1000','FT1000 MP1','FT1000 MP2','FT1000 MP3','BAND_DATA'),
       'C2':('FT100','FT757 GX2','FT817/847','FT840/890','FT897','FT900','FT920','FT990','FT1000','FT1000 MP1','FT1000 MP2','FT1000 MP3','FT2000','FT9000D','BAND_DATA')}
ICOM=('CI-V','VOLTAGE_BAND')
TENTEC=('OMNI VII','ORION I/II','JUPITER','ARGONAUT V')
BAUD=(1200,2400,4800,9600)
PAGES={'C1':{9:'CAT',10:'YAESU',11:'ICOM',12:'BAUD'},'C2':{8:'CAT',9:'YAESU',10:'ICOM',11:'TEN-TEC',12:'BAUD'}}

def item(seq,n):
    return seq[n] if 0<=n<len(seq) else None

def family(p):
    if len(p)!=30: return None
    return 'C1' if p[0]==0x80 else 'C2' if p[0] in (0xa0,0xa1) else None

def cat_menu(p):
    f=family(p)
    if not f or p[2] not in PAGES[f]: return None
    kind=PAGES[f][p[2]]; raw=p[4]
    tables={'CAT':CAT[f],'YAESU':YAESU[f],'ICOM':ICOM,'TEN-TEC':TENTEC,'BAUD':BAUD}
    inp=p[14]&1 if f=='C2' else p[14]&15
    return dict(kind=kind,raw=raw,value=item(tables[kind],raw),input=item((1,2),inp))

def cat_report(p):
    f=family(p)
    if not f or p[2]!=3: return None
    def entry(i):
        code,sub,b=p[i:i+3]
        vendor=item(CAT[f],code)
        table={'ICOM':ICOM,'YAESU':YAESU[f],'TEN-TEC':TENTEC}.get(vendor,())
        # Preserve the reported baud; applicability depends on CAT subtype.
        return dict(vendor=vendor,raw_code=code,raw_subtype=sub,subtype=item(table,sub),
                    raw_baud=b,baud=item(BAUD,b))
    digits=p[9:12]
    version='_'.join(f'{x:02X}' for x in digits)+'_'+chr(p[12]) if all(x>>4<10 and x&15<10 for x in digits) and 65<=p[12]<=90 else None
    return dict(input1=entry(3),input2=entry(6),release=version)

@dataclass
class Parser:
    buffer: bytearray=field(default_factory=bytearray)
    rx: int=0
    bad_checksum: int=0
    bad_length: int=0
    noise: int=0
    incomplete: int=0
    def feed(self,data):
        self.rx+=len(data); self.buffer.extend(data); packets=[]
        while self.buffer:
            # tolerate two sync bytes as both reference receivers do
            i=self.buffer.find(b'\xaa\xaa')
            if i<0:
                keep=1 if self.buffer[-1]==0xaa else 0
                self.noise+=len(self.buffer)-keep
                del self.buffer[:len(self.buffer)-keep]
                break
            if i: self.noise+=i;del self.buffer[:i]
            n_sync=2
            while n_sync<len(self.buffer) and self.buffer[n_sync]==0xaa:n_sync+=1
            if n_sync==len(self.buffer):
                del self.buffer[:max(0,n_sync-3)]  # bound consecutive sync
                break
            length=self.buffer[n_sync]
            if length not in (1,30):
                self.bad_length+=1; del self.buffer[:n_sync+1];continue
            end=n_sync+1+length
            if len(self.buffer)<=end:break
            payload=bytes(self.buffer[n_sync+1:end])
            if sum(payload)&255 != self.buffer[end]:
                self.bad_checksum+=1
                # Drop this preamble as a unit; search remainder for next candidate.
                del self.buffer[:n_sync];continue
            packets.append(payload);del self.buffer[:end+1]
        return packets
    def expire_fragment(self):
        if self.buffer:self.incomplete+=1;self.buffer.clear()

