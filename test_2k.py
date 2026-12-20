"""Offline 2K-FA status and routing checks. No device access."""
from itertools import product
import unittest
from amp_connection import REQUEST,parse_status,control_allowed
from dual_amp import allowed,pair_summary
from dual_demo import Bench
from test_live_amp import EXAMPLE,frame


def record(band=4, ant=1, path=1, level="L", atu="a", bank="x", rx=0,
           warn="N", alarm="N", tx=False, watts=0):
    # Synthesise fixed-width records independently from the built-in simulator.
    mode="O,T" if tx else "S,R"
    raw=(f",20K,{mode},{bank},{path},{band:02},{ant}{atu},{rx}r,{level},{watts:04},"
         f" 1.12, 1.17,48.1,61.2, 44, 42, 37,{warn},{alarm},")
    if not tx:
        raw=raw.replace(" 1.12, 1.17,48.1,61.2"," 0.00, 0.00, 0.0, 0.0")
    return frame(raw.encode("ascii"))


def sweep():
    passed=dict(settings=0,mismatches=0,faults=0,tx_pairs=0,invalid_settings=0,corrupt_frames=0)
    for band,ant,path,level,atu in product(range(11),range(1,7),(1,2),"LMH","abt"):
        s=parse_status(record(band,ant,path,level,atu),extended=True)
        expected=("2K-FA","Standby","RX",f"{band:02}","0",level,str(path),str(ant),"—",
                  {"a":"Enabled","b":"Bypass","t":"Tunable"}[atu])
        assert s[:10]==expected
        assert allowed("AB","operate",dict(A=s,B=s),True)
        assert allowed("AB","power",dict(A=s,B=s),True)
        assert control_allowed("inductance_up",s)==(atu=="a")
        passed["settings"]+=1
        for index,alt in ((3,f"{(band+1)%11:02}"),(5,{"L":"M","M":"H","H":"L"}[level]),
                          (6,str(3-path)),(7,str(ant%6+1)),(9,"Bypass" if atu=="a" else "Enabled")):
            other=s[:index]+(alt,)+s[index+1:]
            assert not allowed("AB","operate",dict(A=s,B=other),True)
            assert not allowed("AB","power",dict(A=s,B=other),True)
            passed["mismatches"]+=1
    normal=parse_status(record(),extended=True)
    for warning,alarm in product("NMASBPOYWKRTC","NSADHC"):
        if (warning,alarm)==("N","N"):continue
        fault=parse_status(record(warn=warning,alarm=alarm),extended=True)
        assert fault[15]==warning+" / "+alarm
        for a,b in ((normal,fault),(fault,normal),(fault,fault)):
            assert not allowed("AB","operate",dict(A=a,B=b),True)
            assert not allowed("AB","power",dict(A=a,B=b),True)
            passed["faults"]+=1
    for left,right in product((0,1,9,10,100,999,1000,1820,1850,1999,2000),repeat=2):
        a,b=(parse_status(record(tx=True,watts=w),extended=True) for w in (left,right))
        assert pair_summary(a,b)[1:]==(left+right,abs(left-right))
        assert pair_summary(a,normal)[1:]==(None,None)
        assert not allowed("AB","operate",dict(A=a,B=b),True)
        assert not control_allowed("antenna",b)
        passed["tx_pairs"]+=1
    for bad in ({"band":11},{"band":99},{"ant":0},{"ant":7},{"ant":9},{"bank":"A"},{"bank":"B"},{"atu":"z"}):
        s=parse_status(record(**bad),extended=True)
        assert not allowed("AB","operate",dict(A=s,B=s),True)
        assert pair_summary(s,s)[0]!="Reported settings match"
        passed["invalid_settings"]+=1
    raw=record()
    for i in range(len(raw)):
        changed=raw[:i]+bytes([raw[i]^1])+raw[i+1:]
        try:
            parse_status(changed,extended=True)
        except ValueError:
            passed["corrupt_frames"]+=1
        else: raise AssertionError(f"Corrupt byte {i} accepted")
    return passed


class TwoKTests(unittest.TestCase):
    def test_record_matrix(self):
        self.assertEqual(sweep(),dict(settings=1188,mismatches=5940,faults=231,tx_pairs=121,
                                      invalid_settings=8,corrupt_frames=75))

    def test_legacy_and_extended_results(self):
        old=parse_status(frame(EXAMPLE))
        self.assertEqual(len(old),16)
        self.assertEqual(parse_status(frame(EXAMPLE),extended=True)[:16],old)
        self.assertEqual(parse_status(record(rx=6),extended=True)[14:],("44","N / N","42","37","6"))
        b=Bench()
        self.assertEqual(len(parse_status(b.ports["A"].status(),extended=True)),16)

    def test_demo_wraps_six_antennas_and_switches_sources(self):
        bench=Bench(model="20K")
        a,b=bench.ports.values()
        for k in (2,3,4,5,6,1):
            b.write(bytes.fromhex("55 55 55 01 04 04"))
            b.write(REQUEST)
            self.assertEqual(parse_status(b.read(75))[7],str(k))
            self.assertEqual(a.ant,1)
        for p in [a,b]:
            self.assertEqual(parse_status(p.status())[0],"2K-FA")
        bench.case="TX sample"
        self.assertEqual(pair_summary(parse_status(a.status()),parse_status(b.status()))[1:],(3670,30))
        bench.case="B TX only"
        self.assertEqual(pair_summary(parse_status(a.status()),parse_status(b.status()))[1:],(None,None))
        bench.case="Standby"
        self.assertEqual(parse_status(a.status())[1:3],("Standby","RX"))

    def test_simulator_cannot_open_unknown_or_physical_devices(self):
        from dual_amp import Device
        bench=Bench(model="20K")
        for port in (Device("COM5"),Device("COM7","REAL"),Device("COM9"),Device("CO1")):
            with self.assertRaises(ValueError):
                bench.open(port,None)
            with self.assertRaises(ValueError):
                bench.no_listener(port,None)
