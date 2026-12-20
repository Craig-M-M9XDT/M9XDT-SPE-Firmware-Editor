"""Preview 2 acceptance run. The serial hardware and user confirmations are simulated."""
import os, sys, threading, select, time, subprocess, json, traceback, tempfile
import tkinter as tk
from pathlib import Path
from types import SimpleNamespace as NS
from model2k import Unit, POLL, KEYS
here=Path(__file__).resolve().parent
rootdir=here.parent
# The parent run uses two processes and a disposable profile. Only the
# evidence folder is retained. This script uses an X11 test desktop.
if not hasattr(os,"openpty") or not os.environ.get("DISPLAY"):
    raise SystemExit("Requires a Linux X11 test desktop with Python 3.12 and pySerial")
if not __debug__:
    raise SystemExit("Run Python with assertions enabled")
if len(sys.argv)==1:
    with tempfile.TemporaryDirectory() as scratch:
        output=Path(tempfile.mkdtemp(prefix="AmpSuite-2K-evidence-",dir=Path.cwd()))
        print("Evidence folder",output,flush=True)
        for phase in ("pair","restart"):
            subprocess.run([sys.executable,"-B",str(Path(__file__).resolve()),phase,scratch,str(output)],check=True)
    raise SystemExit(0)
if len(sys.argv)!=4:
    raise SystemExit("Run python3 qa/virtual_usb.py")
out=Path(sys.argv[3])
sys.path.insert(0,str(rootdir))
import serial
import serial.tools.list_ports as portlist
import spe_firmware_editor as ui
import dual_panel, dual_amp, amp_connection
from unittest.mock import patch
stage=sys.argv[1]
restart = stage=="restart"
if stage not in ("pair","restart"):
    raise ValueError("Choose pair or restart")
os.environ["XDG_CONFIG_HOME"]=sys.argv[2]
os.environ.pop("APPDATA",None)
outcome=[]
err=[]
def check(condition,title):
    if not condition: raise AssertionError(title)
    outcome.append(title)
    print('PASS',len(outcome),title,flush=True)

check(all(Path(m.__file__).resolve().parent==rootdir for m in (ui,dual_panel,dual_amp,amp_connection)),
      "Loaded this source distribution")
A=Unit("SIM2K01A")
B=Unit("SIM2K01B")
units={"A":A,"B":B}
names={"A":"COM5","B":"COM7","CO1":"COM9"} if not restart else {"A":"COM12","B":"COM5","CO1":"COM9"}
ids={"A":A.id,"B":B.id,"CO1":"BRIDGE09"}
visible=["CO1","B","A"] if restart else ["A"]
def inventory():
    return [NS(device=names[r],serial_number=ids[r],description="FTDI" if r!="CO1" else "Bridge",
               vid=0x0403 if r!="CO1" else 0x10C4,pid=0x6001 if r!="CO1" else 0xea60)
            for r in visible]

fds={r:os.openpty() for r in names}
stop=threading.Event()
threads=[]
opens=[]
rx_co1=[]
invalid=[]
def work(r):
    master=fds[r][0]
    buf=b""
    try:
        while not stop.is_set():
            if not select.select([master],[],[],.03)[0]: continue
            incoming=os.read(master,128)
            if r=="CO1":
                rx_co1.extend(incoming)
                continue
            buf+=incoming
            while len(buf)>=6:
                pkt,buf=buf[:6],buf[6:]
                reply=units[r].respond(pkt)
                if reply:
                    # Real stream I/O, deliberately fragmented responses.
                    os.write(master,reply[:2]);time.sleep(.002)
                    os.write(master,reply[2:5]);time.sleep(.002)
                    os.write(master,reply[5:])
    except BaseException:
        invalid.append(traceback.format_exc())
for r in fds:
    thread=threading.Thread(target=work,args=(r,),daemon=True)
    thread.start();threads.append(thread)
class VCP(serial.Serial):
    def open(self):
        requested=self.port
        role=next((r for r in visible if names[r]==requested),None)
        if not role: raise OSError("Unknown simulated port")
        assert not self.dtr and not self.rts
        if role in ("A","B"):
            assert (self.baudrate,self.bytesize,self.parity,self.stopbits)==(115200,8,'N',1)
        opens.append([role,requested,self.baudrate,self.bytesize,self.parity,self.stopbits])
        self.port=os.ttyname(fds[role][1])
        super().open()
def select_box(box,index):
    box.current(index)
    box.event_generate("<<ComboboxSelected>>")
    window.update()
def choose(r,port):
    choices=list(desk.boxes[r]["values"])
    select_box(desk.boxes[r],next(i for i,x in enumerate(choices) if x.startswith(port+" ")))
def mode(value):
    select_box(desk.mode,list(desk.mode['values']).index(value))
def spin(s=.10):
    until=time.monotonic()+s
    while time.monotonic()<until:
        window.update()
        time.sleep(.008)
    window.update()
def wait(f,timeout=5):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        window.update()
        if invalid: raise RuntimeError(str(invalid))
        if f():return
        time.sleep(.009)
    raise AssertionError(f"Timeout line {sys._getframe(1).f_lineno} {(desk.station.notes,desk.station.current(),desk.info.cget('text'),desk.station.group_note)}")
def statuses():
    return desk.station.current()
def snap(name, *, root=False,top=None):
    spin(.14)
    target="root" if root else str(window.winfo_id())
    cmd=["import","-window",target]
    if root or top:
        x,y=window.winfo_rootx(),window.winfo_rooty()
        cmd+=["-crop",f"{window.winfo_width()}x{top or window.winfo_height()}+{x}+{y}"]
    subprocess.run(cmd+[str(out/(name+".png"))],check=True,timeout=8)
def group_enabled(action):
    return desk.pair_keys[action].instate(["!disabled"])
def idle():
    return all(not l.pending for l in desk.station.links.values())
def key(target,action,code,expected=None):
    btn=desk.pair_keys[action] if target=="AB" else desk.cards[target].keys.get(action)
    try:
        wait(lambda:idle() and (btn is None or btn.instate(["!disabled"])),2)
    except AssertionError:
        print("BLOCKED",target,action,idle(),desk.station.enabled(target,action),btn.state(),desk.last_render,flush=True)
        raise
    old={r:len(u.keys) for r,u in units.items()}
    if btn: btn.invoke()
    else: desk.command(target,action)
    wait(idle)
    flags=target if expected is None else expected
    got={r:u.keys[old[r]:] for r,u in units.items()}
    want={r:[code] if r in flags else [] for r in units}
    assert got==want,(target,action,got,want,desk.station.notes)
    assert not any("uncertain" in d for d in desk.station.notes.values())
def baseline():
    return tuple(len(u.keys) for u in units.values())
def drop():
    desk.drop_btn.invoke()
    wait(lambda:all(not desk.station.busy(r) for r in ("A","B")))
def connect():
    desk.both_btn.invoke()
    wait(lambda:len(statuses())==2)
def listen():
    desk.shell.choose(desk.co1)
    spin()
    choose("CO1","COM9")
    select_box(desk.serial.profile,1)
    desk.serial.start.invoke()
    wait(lambda:"CO1" in desk.station.links and desk.station.links["CO1"].opened)
def send_contacts(line):
    n=desk.station.received
    os.write(fds["CO1"][0],line)
    wait(lambda:desk.station.received>n)
def stop_listen():
    desk.serial.start.invoke()
    wait(lambda:not desk.station.busy("CO1"))
    select_box(desk.serial.profile,0)
    desk.shell.choose(desk.page)
    spin()
def primary():
    check(not opens and not A.packets and not B.packets,"Startup opens no serial ports")
    desk.scan_btn.invoke()
    check(len(desk.listing)==1 and desk.listing[0].port=="COM5","First scan lists only the connected USB A candidate")
    choose("A","COM5")
    visible.append("B")
    desk.scan_btn.invoke()
    check(desk.chosen['A'].serial==A.id and len(desk.listing)==2 and not opens,
          "Second scan preserves A and adds B without any probe")
    choose("B","COM5")
    desk.both_btn.invoke()
    check(not opens and 'share' in desk.info.cget('text'),"Duplicate COM assignment rejected before opening either port")
    choose("B","COM7")
    desk.swap_btn.invoke()
    check(desk.chosen["A"].serial==B.id and desk.chosen["B"].serial==A.id,"Swap A/B reverses the offline assignments")
    desk.swap_btn.invoke()
    choose("B","COM7")
    snap("01-USB-Selection",top=235)
    bx=desk.boxes["B"]
    bx.tk.call("ttk::combobox::Post",str(bx))
    try: snap("02-B-Dropdown",root=True,top=292)
    finally: bx.tk.call("ttk::combobox::Unpost",str(bx))
    A.guide=True
    desk.cards["A"].connect.invoke()
    wait(lambda:"A" in statuses())
    check(statuses()["A"][:10]==("2K-FA","Standby","RX","00","0","L","1","1","—","Enabled") and not B.packets,
           "SPE guide 20K standby example accepted on A with x bank and B unopened")
    A.guide=False
    desk.cards["B"].connect.invoke()
    wait(lambda:len(statuses())==2 and statuses()["A"][3]=="04" and group_enabled("operate"))
    check(all(desk.cards[r].model.cget("text")=="Expert 2K-FA" for r in "AB") and
          all(desk.cards[r].values[8].cget("text")=="—" for r in "AB"),"Two 2K-FA displays identify correctly with the bank field blank")
    check([statuses()[r][14] for r in "AB"]==["32","34"],"Different temperature readings retained on the correct displays")
    check(all(desk.boxes[r].instate(["disabled"]) for r in "AB") and desk.swap_btn.instate(["disabled"]),
          "Assignment and swap controls lock during a live session")
    check(desk.prefs.ids=={'A':'1027:24577:sim2k01a','B':'1027:24577:sim2k01b'},"Both distinct USB IDs saved after valid status replies")
    snap("03-Standby")
    key("A","display",12)
    check((A.display,B.display)==(1,0),"Display A reaches only COM5")
    key("B","display",12)
    check((A.display,B.display)==(1,1),"Display B reaches only COM7")
    drop()
    connect()
    check(len(statuses())==2 and len(opens)==4,"Disconnect both and Connect both reopen both selected ports")
    mode("Independent")
    check(not any(group_enabled(k) for k in desk.pair_keys),"Independent mode disables all common keys")
    for r in "AB":
        for k,n in (("input",1),("input",1),("band_up",3),("band_down",2),
                    ("light_off",131),("light_on",130),("operate",13),("standby",13)):
            key(r,k,n)
        check(units[r].input==1 and units[r].band==4 and units[r].light and not units[r].op,
              f"Input, band, backlight and Operate/Standby keys route only to {r}")
        for k,n in (("inductance_down",5),("inductance_up",6),("capacitance_down",7),("capacitance_up",8)):
            key(r,k,n)
        check(units[r].l==units[r].c==0,f"Four manual ATU key codes isolated on {r}")
    for r in "AB":
        for count in range(4):
            key(r,"display",12)
        wait(lambda:desk.cards[r].keys["display"].instate(["!disabled"]))
    check(A.display==B.display==5,"Repeated fast Display replies leave both control panels usable")
    s=baseline()
    desk.cards["A"].keys["power"].invoke()
    desk.cards["B"].keys["antenna"].invoke()
    wait(idle)
    check(A.keys[s[0]:]==[11] and B.keys[s[1]:]==[4] and statuses()["B"][7]=="2" and statuses()["A"][5]=="M",
          "Simultaneous A level and B antenna actions have no cross-routing")
    snap("04-Independent")
    for _ in range(2): key("A","power",11)
    for i in (3,4,5,6,1):
        key("B","antenna",4)
        assert statuses()["B"][7]==str(i)
    check(statuses()["A"][7]=="1" and A.level=="L","All six 2K-FA antenna selections and wraparound verified on B")
    mode("CO1-2 paired")
    check(all(desk.cards[r].keys["operate"].instate(['disabled']) for r in "AB") and group_enabled("operate"),
          "Paired mode blocks single Operate and allows matching standby pair")
    for k,n in (("input",1),("input",1),("antenna",4),("display",12)):
        key("AB",k,n)
    check(A.antenna==B.antenna==2 and A.display==B.display==6 and A.input==B.input==1,
          "Paired input, antenna and display keys each arrive once per amplifier")
    for i in ("M","H","L","M","H"):
        key("AB","power",11)
        assert A.level==B.level==i
    check(True,"Paired level checks across simulated Low, Mid, High and wraparound")
    key("AB","operate",13)
    check(A.op and B.op,"Both acknowledge Operate and report Operate RX")
    s=baseline()
    A.watts,B.watts=1850,1820
    A.tx=B.tx=True
    wait(lambda:"3,670 W" in desk.total.cget("text"))
    check("30 W" in desk.total.cget("text") and (statuses()["A"][4],statuses()["B"][4])==("1850","1820"),
          "TX sample 1850 W + 1820 W gives 3670 W sum and 30 W difference")
    check(statuses()["A"][10:15]==("1.08","1.12","48.0","61.2","44") and
          statuses()["B"][10:15]==("1.13","1.17","48.1","60.1","46"),
          "Both ATU and antenna SWRs, PA volts, PA current and upper temperatures match")
    check(not any(group_enabled(k) for k in desk.pair_keys) and all(btn.instate(["disabled"]) for card in desk.cards.values() for btn in card.keys.values()),
          "TX locks both front panels and grouped controls")
    check(statuses()["A"][16:]==("42","37","—") and statuses()["B"][16:]==("43","38","—")
          and "42°" in desk.cards["A"].extra.cget("text") and "38°" in desk.cards["B"].extra.cget("text"),
          "Lower heatsink and internal combiner temperatures displayed on the correct amplifier")
    snap("05-Simulated-TX")
    B.tx=False
    wait(lambda:statuses()["B"][2]=="RX" and "3,670 W" not in desk.total.cget("text"))
    check(not group_enabled("standby") and "RX/TX" in desk.summary.cget("text") and baseline()==s,
          "Mixed TX/RX suppresses totals and blocks group switching")
    A.tx=False
    wait(lambda:group_enabled("standby"))
    key("A","standby",13)
    key("AB","standby",13,"B")
    check(not A.op and not B.op,"Standby both leaves an already-idle A untouched")
    s=baseline()
    for attr,bad,rest,label in (("band",2,4,"band"),("input",2,1,"input"),("antenna",5,2,"antenna"),
                                ("level","L","H","power level"),("atu","b","a","ATU"),
                                ("warning","P","N","power warning"),("alarm","S","N","SWR alarm"),
                                ("kind","15K","20K","model")):
        setattr(B,attr,bad)
        wait(lambda:not group_enabled("operate") and len(statuses())==2)
        desk.pair_keys["operate"].invoke()
        if attr=="band":snap("06-Mismatch")
        check(not group_enabled("power") and baseline()==s,f"A/B {label} discrepancy or fault inhibits grouped changes")
        setattr(B,attr,rest)
        wait(lambda:group_enabled("operate"))
    visible.append("CO1")
    desk.scan_btn.invoke()
    choose("CO1","COM5")
    desk.serial.start.invoke()
    check("CO1" not in desk.station.links and len(opens)==4,"COM5 cannot also be opened for the serial monitor")
    listen()
    check(not group_enabled("operate"),"Optional contact profile blocks paired Operate before a valid heartbeat")
    send_contacts(b"CO1,1,0,0,0,0\r\n")
    wait(lambda:group_enabled("operate"))
    check(desk.serial.contacts[0].cget("text")=="On","Independent third port receives a healthy simulated bridge report")
    send_contacts(b"CO1,1,1,0,1,0\r\n")
    check(not group_enabled("operate") and desk.serial.contacts[3].cget("text")=="ALARM","Simulated bridge imbalance alarm blocks paired Operate")
    send_contacts(b"CO1,1,0,0,0,0\n")
    wait(lambda:group_enabled("operate"))
    wait(lambda:not group_enabled("operate") and desk.serial.contacts[0].cget("text")=="Unknown")
    check(not rx_co1,"Contact timeout clears indicators, holds the pair and sends zero data to the bridge")
    stop_listen()
    check(group_enabled("operate"),"Returning to raw capture restores USB-only paired use")
    B.bad="checksum"
    wait(lambda:not desk.station.busy("B"))
    check("checksum" in desk.station.notes["B"] and "A" in statuses() and not group_enabled("operate"),
          "Damaged 2K-FA frame rejected on B with A still active")
    desk.cards["B"].connect.invoke()
    wait(lambda:len(statuses())==2)
    B.connected=False
    wait(lambda:not desk.station.busy("B"))
    check("A" in statuses() and "B" not in statuses() and desk.cards["B"].values[7].cget("text")=="—",
          "Loss of B clears its telemetry and leaves A connected")
    B.connected=True
    desk.cards["B"].connect.invoke()
    wait(lambda:group_enabled("operate"))
    B.bad="wrong-ack"
    s=baseline()
    desk.pair_keys["display"].invoke()
    wait(lambda:not desk.station.busy("B") and idle())
    check(baseline()==(s[0]+1,s[1]+1) and "Pair interrupted" in desk.station.group_note and "uncertain" in desk.station.notes["B"] and
          "A" in statuses() and not group_enabled("operate"), "Wrong B acknowledgement flags an unconfirmed pair without retrying either side")
    desk.cards["B"].connect.invoke()
    wait(lambda:group_enabled("operate"))
    mode("Independent")
    B.bad="lost-ack"
    s=baseline()
    desk.cards["B"].keys["display"].invoke()
    wait(lambda:not desk.station.busy("B"),6)
    check(baseline()==(s[0],s[1]+1) and "uncertain" in desk.station.notes["B"],
          "Lost B acknowledgement marked uncertain with no repeated key")
    desk.cards["B"].connect.invoke()
    wait(lambda:len(statuses())==2)
    spin(.6)
    check(baseline()==(s[0],s[1]+1),"Reconnecting B does not replay an unconfirmed key")
    key("A","power_off",10)
    wait(lambda:not desk.station.busy("A"))
    check(not A.connected and "B" in statuses(),"Simulated independent power-off closes only A")
    drop()
    check(not invalid and not rx_co1 and all(p==POLL or (len(p)==6 and p[4] in KEYS and p[4]==p[5]) for u in units.values() for p in u.packets),
          "All observed amplifier packets valid and serial bridge receives no data writes")

def after_restart():
    check(not opens and not A.packets and not B.packets,"New process restores assignments without automatic connections")
    check(desk.chosen["A"].port=="COM12" and desk.chosen["B"].port=="COM5",
          "A follows its USB ID from COM5 to COM12 while B takes COM5 instead of COM7")
    snap("07-Restored-Assignments",top=235)
    connect()
    key("A","display",12)
    check(A.display==1 and not B.display,"Display A reaches the same unit at its new COM12 address")
    key("B","display",12)
    check(B.display==1 and A.display==1,"Display B reaches the correct unit after reuse of COM5")
    drop()
    ids['A']=B.id
    desk.scan_btn.invoke()
    desk.both_btn.invoke()
    check(len(opens)==2 and not desk.station.links,"Ambiguous serial identity does not connect")
    ids["A"]=A.id
    desk.scan_btn.invoke()
    choose("A","COM12");choose("B","COM5")
    ids["A"]="REPLACED"
    desk.both_btn.invoke()
    check(len(opens)==2 and not desk.station.links,"Identity change after selection blocks the connection")
    ids["A"]=A.id
    desk.scan_btn.invoke()
    desk.swap_btn.invoke()
    connect()
    key("A","display",12,"B")
    check(B.display==2 and A.display==1,"Swap A/B reverses actual routing after reconnect")
    drop()
    desk.swap_btn.invoke()
    connect()
    drop()
    ids["A"]=ids["B"]=""
    desk.scan_btn.invoke()
    check(not desk.chosen.get("A") and not desk.chosen.get("B"),"Missing USB IDs do not cause fallback by COM number")
    choose("A","COM12");choose("B","COM5")
    connect()
    wait(lambda: not set(desk.prefs.ids).intersection("AB"))
    drop()
    check(not set(desk.prefs.ids).intersection("AB") and "CO1" in desk.prefs.ids,"Manual selections with no serial number are not persisted")
    check(not invalid and not rx_co1,"Session closes with no invalid frames and no bridge writes")

class Desk(ui.DualDesk):
    def __init__(self,*args,**kwargs):
        global desk
        super().__init__(*args,**kwargs)
        desk=self

origloop=tk.Tk.mainloop
def loop(win):
    global window
    window=win
    def fail(cls,exc,tb):
        invalid.append("".join(traceback.format_exception(cls,exc,tb)))
    win.report_callback_exception=fail
    def drive():
        try:
            win.event_generate("<Motion>",x=430,y=420,warp=True)
            desk.shell.hide()
            spin(.17)
            (after_restart if restart else primary)()
        except BaseException:
            err.append(traceback.format_exc())
        finally:
            desk.station.shutdown()
            win.destroy()
    win.after(240,drive)
    origloop(win)
try:
    with patch.object(ui,"DualDesk",Desk),patch.object(tk.Tk,"mainloop",loop),patch.object(
            serial,"Serial",VCP),patch.object(portlist,"comports",inventory),patch(
            "tkinter.messagebox.askyesno",return_value=True),patch("tkinter.messagebox.askokcancel",return_value=True):
        ui.app(skip_intro=True,page="dual")
finally:
    stop.set()
    for th in threads: th.join(1)
    for m,s in fds.values():os.close(m);os.close(s)
    report=dict(stage=stage,checks=outcome,ports=opens,bridge_bytes_out=len(rx_co1),
                frames={r:dict(polls=u.packets.count(POLL),keys=[KEYS[k] for k in u.keys]) for r,u in units.items()},
                errors=err+invalid)
    (out/(stage+".json")).write_text(json.dumps(report,indent=2),encoding="utf-8")
if err or invalid: raise RuntimeError("\n".join(err+invalid))
print(f"{stage} passed {len(outcome)} checks")

