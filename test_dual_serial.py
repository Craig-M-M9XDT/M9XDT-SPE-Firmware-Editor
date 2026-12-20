"""Run the actual serial transport against three independent local pseudo-terminals."""
import os
import select
import threading
import time
import unittest

from dual_amp import Station, Device
from dual_demo import Bench

try:
    import serial
except ImportError:
    serial = None


@unittest.skipUnless(hasattr(os,"openpty") and serial, "Requires POSIX ptys and pySerial")
class ThreeSerialLinks(unittest.TestCase):
    def setUp(self):
        self.stop = threading.Event()
        self.fds = {}
        self.threads = []
        self.bench = Bench()
        self.station = Station()
        for r in ("A","B","CO1"):
            m,s = self.fds[r] = os.openpty()
            if r!="CO1":
                thread = threading.Thread(target=self.emulate, args=(m,self.bench.ports[r]), daemon=True)
                thread.start()
                self.threads.append(thread)
            self.station.connect(r, Device(os.ttyname(s)))
        self.wait_for(lambda:len(self.station.current())==2 and self.station.links["CO1"].opened)

    def emulate(self, master, amp):
        buf = b""
        while not self.stop.is_set():
            if not select.select([master],[],[],.04)[0]:
                continue
            buf += os.read(master,64)
            while len(buf)>=6:
                amp.write(buf[:6])
                buf = buf[6:]
                data = amp.read(100)
                os.write(master,data[:3])
                time.sleep(.003)
                os.write(master,data[3:])

    def wait_for(self,condition):
        end=time.monotonic()+4
        while time.monotonic()<end:
            self.station.pump()
            if condition():
                return
            time.sleep(.015)
        self.fail(str(self.station.notes))

    def test_two_real_serial_sessions_and_passive_listen(self):
        third = self.fds["CO1"][0]
        os.write(third,b"CO1,1,0,0,0,0\r\n")
        self.station.issue("AB","power")
        self.wait_for(lambda:self.station.received and len(self.station.current())==2 and
                      all(s[5]=="M" for s in self.station.current().values()))
        self.assertEqual(self.station.contacts.state(time.monotonic()),(1,0,0,0,0))
        self.assertEqual([port.keys for port in self.bench.ports.values()],[[11],[11]])
        self.station.watch_contacts=True
        self.assertTrue(self.station.enabled("AB","operate"))
        os.write(third,b"CO1,1,0,1,0,0\r\n")
        self.wait_for(lambda:self.station.contact_note()=="Bridge alarm reported")
        self.assertFalse(self.station.enabled("AB","operate"))
        self.assertFalse(self.station.enabled("B","antenna"))
        self.station.paired=False
        self.station.issue("B","antenna")
        self.wait_for(lambda:self.station.current().get("B") and self.station.current()["B"][7]=="2")
        self.assertEqual(self.station.current()["A"][7],"1")
        self.assertEqual([port.keys for port in self.bench.ports.values()],[[11],[11,4]])
        self.assertEqual(select.select([third],[],[],.05)[0],[],"Listener transmitted bytes")
        self.station.disconnect("A")
        self.wait_for(lambda:not self.station.busy("A"))
        self.assertEqual(list(self.station.current()),["B"])
        self.station.disconnect("CO1")
        self.assertIsNone(self.station.contacts.state(time.monotonic()))
        self.station.connect("A",Device(os.ttyname(self.fds["A"][1])))
        self.wait_for(lambda:len(self.station.current())==2)
        self.assertEqual(self.bench.ports["A"].keys,[11])

    def tearDown(self):
        self.station.shutdown()
        self.stop.set()
        for link in self.station.closing.values():
            link.worker.join(1)
        for thread in self.threads:
            thread.join(1)
        for pair in self.fds.values():
            for fd in pair:
                os.close(fd)

