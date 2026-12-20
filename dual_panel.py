"""Two independent USB displays and an optional receive-only CO1-2 bridge."""
from collections import deque
from pathlib import Path
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from amp_connection import EMPTY
from dual_amp import (AMPS, ROLES, DEFAULTS, FORMATS, Device, Station, Preferences,
                      devices, match_usb, validate_choices, pair_summary, paired_fields)
from dual_demo import Bench
from platform_ui import ui_font

BASE, FACE, WELL = "#0F0F1A", "#152536", "#0D1927"
INK, SUB, LINE = "#ECF6FF", "#9EB5CB", "#2B445B"
CYAN, MINT, AMBER, RED = "#52D8F2", "#5DE2B5", "#FFC361", "#FF858B"
ACCENT = {"A":CYAN, "B":MINT}
BUTTONS = (("standby","Standby"), ("operate","Operate"), ("power","Level"),
           ("antenna","Ant"), ("input","Input"), ("display","Display"),
           ("band_down","Band −"), ("band_up","Band +"), ("light_on","Light +"),
           ("light_off","Light −"), ("power_off","Off…"))
ACTIONS = dict(BUTTONS)
DEMO = "1.3K demo"
PAIR = "CO1-2 paired"
SINGLE = "Independent"
PROFILE = "AmpSuite contacts v1"


def label(parent, text="", size=13, fg=SUB, *, bold=False, mono=False, **kw):
    return tk.Label(parent, text=text, bg=parent.cget("bg"), fg=fg,
                    font=ui_font(-size, bold=bold, mono=mono), bd=0, padx=0, pady=0, **kw)


def button(parent, text, command, style="Chrome.TButton"):
    return ttk.Button(parent, text=text, style=style, width=0, command=command)


def enable(item, condition):
    item.state(["!disabled"] if condition else ["disabled"])


def set_text(item, text, color=None):
    if item.cget("text")!=text:
        item.configure(text=text)
    if color and item.cget("fg")!=color:
        item.configure(fg=color)


def format_value(value, suffix=""):
    return EMPTY if value is None else f"{value:,}{suffix}"


def section(parent, title, size=20):
    label(parent, title, size, INK, bold=True).pack(side="left")


def select_box(parent, values, width=12):
    box = ttk.Combobox(parent, values=values, width=width, state="readonly",
                       font=ui_font(-13))
    if values:
        box.current(0)
    return box


class RFBar(tk.Canvas):
    """Segmented RF display. The scale is visual, never a protection threshold."""
    def __init__(self, parent, accent):
        super().__init__(parent, bg=WELL, height=78, bd=0, highlightthickness=0, width=1)
        self.accent = accent
        self.data = None
        self.bind("<Configure>", self.redraw)

    def show(self, status):
        values = (status[0],status[2],status[4]) if status else None
        if values != self.data:
            self.data = values
            self.redraw()

    def redraw(self, *_):
        self.delete("all")
        w = self.winfo_width()
        if w < 100:
            return
        model, state, raw = self.data or ("",None,"")
        limit = {"1.3K-FA":1300,"1.5K-FA":1500,"2K-FA":2000}.get(model)
        watts = int(raw) if raw.isdigit() and state=="TX" else None
        value = format_value(watts, " W") if state!="RX" else "RX"
        self.create_text(13,20,text="RF OUT",fill=SUB,anchor="w",font=ui_font(-12,bold=True))
        self.create_text(w-13,21,text=value,fill=self.accent if self.data else SUB,anchor="e",
                         font=ui_font(-27,mono=True,bold=True))
        count = 54
        for i in range(count):
            x = 13+(w-26)*i/count
            end = 13+(w-26)*(i+1)/count
            on = watts is not None and limit and i < watts*count/limit
            self.create_rectangle(x,42,end-2,55,fill=self.accent if on else LINE,width=0)
        if limit:
            for frac,anchor in ((0,"w"),(.5,"center"),(1,"e")):
                self.create_text(13+(w-26)*frac,67,text=f"{int(frac*limit):,}",anchor=anchor,
                                 font=ui_font(-11,mono=True),fill=SUB)
        else:
            self.create_text(13,67,text="Waiting for SPE status",fill=SUB,anchor="w",font=ui_font(-11))


class AmpCard:
    FIELDS = ((3,"Band ID"),(7,"TX antenna"),(6,"Input"),(5,"Level"),
              (11,"Antenna SWR"),(10,"ATU SWR"),(9,"ATU"),(8,"Bank"),
              (12,"PA voltage"),(13,"PA current"),(14,"Heatsink"),(15,"Warn / alarm"))

    def __init__(self, parent, desk, role):
        self.desk,self.role = desk,role
        self.color = color = ACCENT[role]
        self.frame = panel = tk.Frame(parent,bg=FACE,highlightthickness=1,highlightbackground=LINE)
        tk.Frame(panel,bg=color,height=3).pack(fill="x")
        top = tk.Frame(panel,bg=FACE)
        top.pack(fill="x",padx=12,pady=(9,6))
        label(top,"AMP "+role,19,color,bold=True).pack(side="left")
        self.model = label(top,"No amplifier",15,INK,bold=True)
        self.model.pack(side="left",padx=12)
        self.mode = label(top,"OFFLINE",13,SUB,bold=True)
        self.mode.pack(side="right")
        strip = tk.Frame(panel,bg=FACE)
        strip.pack(fill="x",padx=11)
        self.connect = button(strip,"Connect "+role,lambda:desk.toggle(role))
        self.connect.pack(side="right",padx=(7,0))
        self.port = desk.make_port(strip,role)
        self.port.pack(side="left",expand=True,fill="x")
        self.rf = RFBar(panel,color)
        self.rf.pack(fill="x",padx=12,pady=(9,5))
        matrix = tk.Frame(panel,bg=FACE)
        matrix.pack(fill="both",expand=True,padx=11,pady=2)
        self.values = {}
        for i,(field,name) in enumerate(self.FIELDS):
            col,row = i%4,i//4
            matrix.columnconfigure(col,weight=1,uniform="cols")
            matrix.rowconfigure(row,weight=1,uniform="rows")
            tile = tk.Frame(matrix,bg="#192E41" if row%2==0 else "#172B3E",padx=6,pady=3)
            tile.grid(row=row,column=col,sticky="nsew",padx=1,pady=1)
            interior = tk.Frame(tile,bg=tile.cget("bg"))
            interior.pack(expand=True,fill="x")
            heading=label(interior,name,12,SUB,anchor="w",width=1)
            heading.pack(fill="x")
            if field==14:
                self.sink_heading=heading
            val = label(interior,EMPTY,17,INK,mono=True,bold=True,width=1,anchor="w")
            val.pack(fill="x")
            self.values[field]=val
        self.extra=label(panel,"",12,INK,anchor="w",width=1)
        self.divider=tk.Frame(panel,bg=LINE,height=1)
        self.divider.pack(fill="x",padx=12,pady=4)
        keys = tk.Frame(panel,bg=FACE)
        keys.pack(fill="x",padx=9,pady=(1,0))
        self.keys = {}
        for i,(key,title) in enumerate(BUTTONS):
            row,col = divmod(i,6)
            keys.columnconfigure(col,weight=1,uniform="keys")
            style = {"operate":"Operate.TButton","power_off":"Shutdown.TButton"}.get(key,"Chrome.TButton")
            self.keys[key] = btn = button(keys,title,lambda k=key:desk.command(role,k), style)
            btn.configure(style=desk.key_style(style))
            btn.grid(column=col,row=row,sticky="ew",padx=2,pady=2)
        self.more = button(keys,"ATU…",self.manual_atu,desk.key_style("Chrome.TButton"))
        self.more.grid(column=5,row=1,sticky="ew",padx=2,pady=2)
        self.note = label(panel,"Offline",12,SUB,anchor="w",width=1)
        self.note.pack(fill="x",padx=12,pady=(5,10))

    def manual_atu(self):
        menu = tk.Menu(self.frame,tearoff=False,bg=FACE,fg=INK,activebackground=LINE,activeforeground=INK)
        for key,title in (("inductance_down","L −"), ("inductance_up","L +"),
                          ("capacitance_down","C −"),("capacitance_up","C +")):
            menu.add_command(label=title,command=lambda k=key:self.desk.command(self.role,k))
        try:
            menu.tk_popup(self.more.winfo_rootx(),self.more.winfo_rooty()+self.more.winfo_height())
        finally:
            menu.grab_release()
            menu.destroy()

    def paint(self, station, states, demo):
        r = self.role
        status = states.get(r)
        busy = station.busy(r)
        closing = r in station.closing
        self.port.configure(state="disabled" if busy else "readonly")
        self.connect.configure(text="Closing…" if closing else ("Disconnect" if busy else "Connect "+r))
        enable(self.connect,not closing)
        self.rf.show(status)
        set_text(self.model, ("Expert "+status[0]) if status else ("Checking…" if busy else "No amplifier"))
        state = status[2]+"   /   "+status[1].upper() if status else ("WAIT" if busy else "OFFLINE")
        fault = status and status[15]!="N / N"
        set_text(self.mode,state,RED if fault else (AMBER if status and status[2]=="TX" else
                                                  self.color if status else SUB))
        for field,item in self.values.items():
            val = status[field] if status else EMPTY
            if status and field in (10,11,12,13) and status[2]=="RX" and val in ("0.00","0.0"):
                val = EMPTY
            if field in (12,13) and val!=EMPTY:
                val += " V" if field==12 else " A"
            if field==14 and val!=EMPTY:
                val += "°"
            if field==5:
                val = {"H":"High","M":"Mid","L":"Low"}.get(val,val)
            set_text(item,val,RED if fault and field==15 else (INK if val!=EMPTY else SUB))
        if status and len(status)>=19 and status[0]=="2K-FA":
            set_text(self.sink_heading,"Upper sink")
            set_text(self.extra, f"Lower sink  {status[16]}°      Internal combiner  {status[17]}°      RX antenna  {status[18]}")
            if not self.extra.winfo_manager():
                self.extra.pack(before=self.divider,fill="x",padx=14,pady=(5,2))
        else:
            self.extra.pack_forget()
            set_text(self.extra,"")
            set_text(self.sink_heading,"Heatsink")
        for k,btn in self.keys.items():
            ok = station.enabled(r,k,states) and not (demo and k=="power_off")
            enable(btn,ok)
        enable(self.more,not demo and station.enabled(r,"inductance_up",states))
        note = station.notes[r]
        if r in station.links:
            link=station.links[r]
            if link.pending:
                note="Checking fresh status…"
            elif not status and link.sample:
                note="Stale readings. Controls unavailable."
        if demo and status and r in station.links and not station.links[r].pending:
            link=station.links[r]
            unit=self.desk.bench.unit(link.device)
            state="On" if unit.light else "Off"
            note=f"{link.device.serial}   ·   Display presses {unit.display_count}   ·   Backlight {state}"
        set_text(self.note,note,AMBER if (not status and note!="Offline") or "unconfirmed" in note else SUB)


class SerialPage:
    def __init__(self, desk, page):
        self.desk = desk
        self.rows = deque(maxlen=512)
        top = tk.Frame(page,bg=BASE)
        top.pack(fill="x",pady=(4,10))
        section(top,"CO1-2   /   RS-232 monitor")
        button(top,"Dual USB",lambda:desk.shell.choose(desk.page)).pack(side="right")
        label(top,"RECEIVE ONLY",12,AMBER,bold=True).pack(side="right",padx=16)
        warning = tk.Frame(page,bg="#312835",padx=14,pady=10)
        warning.pack(fill="x")
        label(warning,"Use an isolated external serial interface. Never wire a PC serial port to the CO1-2 REMOTE socket.",
              14,AMBER,bold=True,anchor="w").pack(fill="x")
        label(warning,"SPE documents relay contacts and open-collector alarms. This monitor sends no data and cannot power or reset the combiner.",
              12,INK,anchor="w").pack(fill="x",pady=(4,0))
        cfg = tk.Frame(page,bg=FACE,padx=13,pady=12)
        cfg.pack(fill="x",pady=(10,0))
        cfg.columnconfigure(0,weight=1)
        self.port = desk.make_port(cfg,"CO1")
        self.fields = [select_box(cfg,values,width) for values,width in zip(FORMATS,(8,3,3,3))]
        for field,value in zip(self.fields,desk.prefs.settings):
            field.set(value)
        self.profile = select_box(cfg,("Raw capture",PROFILE),19)
        for col,(name,field) in enumerate(zip(("Interface","Baud","Bits","Parity","Stop","Decoder"),
                                              (self.port,*self.fields,self.profile))):
            label(cfg,name,12).grid(row=0,column=col,sticky="w",padx=(0,7),pady=(0,5))
            field.grid(row=1,column=col,sticky="ew",padx=(0,7))
        self.scan = button(cfg,"Scan",desk.scan)
        self.scan.grid(row=1,column=6,padx=3)
        self.start = button(cfg,"Listen",lambda:desk.toggle("CO1"),"Accent.TButton")
        self.start.grid(row=1,column=7,padx=(4,0))
        self.note = label(cfg,"Offline",13,anchor="w",width=1)
        self.note.grid(row=2,column=0,columnspan=8,sticky="ew",pady=(10,0))
        self.profile.bind("<<ComboboxSelected>>",self.profile_changed)
        tray = tk.Frame(page,bg=WELL,padx=10,pady=10)
        tray.pack(fill="x",pady=(1,8))
        self.contacts = []
        for i,title in enumerate(("Power","General alarm","Sync alarm","Imbalance","Temperature alarm")):
            tray.columnconfigure(i,weight=1,uniform="status")
            label(tray,title,12,SUB).grid(row=0,column=i)
            contact = label(tray,"Unknown",15,SUB,bold=True)
            contact.grid(row=1,column=i,pady=(4,2))
            self.contacts.append(contact)
        self.hint = label(page,"",12,SUB,anchor="w")
        self.hint.pack(fill="x")
        bar=tk.Frame(page,bg=BASE)
        bar.pack(fill="x",pady=(12,6))
        section(bar,"Serial capture",16)
        self.count = label(bar,"0 bytes",13,CYAN,mono=True)
        self.count.pack(side="left",padx=12)
        self.save = button(bar,"Save log…",self.export)
        self.save.pack(side="right")
        button(bar,"Clear",self.clear).pack(side="right",padx=6)
        area=tk.Frame(page,bg=WELL,padx=9,pady=7)
        area.pack(fill="both",expand=True)
        self.text = tk.Text(area,bg=WELL,fg=INK,insertbackground=INK,wrap="none",font=ui_font(-13,mono=True),
                            relief="flat",height=3,width=1,state="disabled",highlightthickness=0)
        scroll=ttk.Scrollbar(area,orient="vertical",command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right",fill="y")
        self.text.pack(fill="both",expand=True)
        label(page,"Local time   /   Hex bytes   /   ASCII      •      Latest 512 lines retained in memory. Nothing is saved automatically.",
              12,anchor="w").pack(fill="x",pady=(7,1))

    def profile_changed(self,_=None):
        if not self.desk.bench and not self.desk.station.busy("CO1"):
            self.desk.station.watch_contacts = self.profile.get()==PROFILE
        self.desk.paint()

    def settings(self):
        return tuple(field.get() for field in self.fields)

    def clear(self):
        self.rows.clear()
        self.text.configure(state="normal")
        self.text.delete("1.0","end")
        self.text.configure(state="disabled")
        self.desk.station.received = 0
        enable(self.save,False)
        set_text(self.count,"0 bytes")

    def append(self,chunks):
        if not chunks:
            return
        new = []
        for stamp,data in chunks:
            t = time.time()-(time.monotonic()-stamp)
            clock = time.strftime("%H:%M:%S",time.localtime(t)) + f".{int(t*1000)%1000:03}"
            for i in range(0,len(data),16):
                block = data[i:i+16]
                plain = "".join(chr(c) if 32<=c<127 else "." for c in block)
                new.append(f"{clock}    {block.hex(' ').upper():47s}    {plain}\n")
        self.rows.extend(new)
        self.text.configure(state="normal")
        self.text.insert("end","".join(new[-512:]))
        excess = int(self.text.index("end-1c").split(".")[0])-513
        if excess>0:
            self.text.delete("1.0",f"{excess+1}.0")
        self.text.see("end")
        self.text.configure(state="disabled")

    def export(self):
        data = "".join(self.rows)
        path=filedialog.asksaveasfilename(parent=self.text,defaultextension=".txt",
             initialfile="CO1-serial-capture.txt",filetypes=[("Text","*.txt")])
        if path:
            try:
                Path(path).write_text(data,encoding="utf-8")
            except OSError as exc:
                messagebox.showerror("Capture",str(exc),parent=self.text)

    def paint(self):
        station=self.desk.station
        busy,closing=station.busy("CO1"),"CO1" in station.closing
        demo=self.desk.bench is not None
        self.start.configure(text="Closing…" if closing else ("Stop" if busy else "Listen"))
        enable(self.start,not demo and not closing)
        enable(self.scan,not demo)
        enable(self.save,bool(self.rows))
        for widget in (self.port,*self.fields,self.profile):
            widget.configure(state="disabled" if busy or demo else "readonly")
        active=self.profile.get()==PROFILE
        status=station.contacts.state(time.monotonic()) if active and busy else None
        for i,item in enumerate(self.contacts):
            value = status[i] if status else None
            word = "Unknown" if value is None else (("Off","On") if i==0 else ("Clear","ALARM"))[value]
            set_text(item,word,SUB if value is None else (RED if i and value else MINT))
        note=station.notes["CO1"] if not demo else "Exit the offline demo on Dual USB to listen."
        if demo and note=="SPE status verified":
            note="Simulated SPE status"
        set_text(self.note,note,AMBER if note!="Offline" and not busy else SUB)
        set_text(self.hint,("Custom bridge only. Alarm, power loss or a 2 s timeout blocks paired changes. Standby and display keys remain available."
                            if active else "Raw capture leaves contact states unknown. Select the custom decoder only for a compatible AmpSuite bridge."))
        set_text(self.count,f"{station.received:,} bytes")



class DualDesk:
    def __init__(self,shell,monitor,prefs=None,scanner=devices,station=None,initial_demo=None):
        self.shell,self.monitor=shell,monitor
        self.prefs,self.scanner=prefs or Preferences(),scanner
        self.station=station or Station()
        self.physical=self.station
        self.bench=None
        self.boxes,self.chosen={},{}
        self.listing=[]
        self.timer=None
        self.saved={}
        self.last_render=None
        self.style=ttk.Style(shell)
        self.page=self.add_page("Dual USB")
        self.co1=self.add_page("CO1-2")
        self.build_pair()
        self.serial=SerialPage(self,self.co1.body)
        self.page.bind("<Destroy>",self.shutdown,add="+")
        if initial_demo:
            self.toggle_demo("Standby" if initial_demo=="20K" else "TX sample",initial_demo)
        else:
            self.scan()
        self.timer=self.page.after(80,self.tick)

    def add_page(self, name):
        container = ttk.Frame(self.shell.deck)
        self.shell.deck.add(container,text=name)
        # Allow a small desktop or large system font to scroll the full controls.
        view=tk.Canvas(container,bg=BASE,bd=0,highlightthickness=0,width=480,height=200)
        bar=ttk.Scrollbar(container,orient="vertical",command=view.yview)
        view.configure(yscrollcommand=bar.set)
        view.pack(side="left",fill="both",expand=True)
        body=tk.Frame(view,bg=BASE,padx=9,pady=6)
        item=view.create_window(0,0,anchor="nw",window=body)
        def fit(_=None):
            h=max(view.winfo_height(),body.winfo_reqheight())
            view.itemconfigure(item,width=view.winfo_width(),height=h)
            view.configure(scrollregion=(0,0,view.winfo_width(),h))
            if view.winfo_height()<body.winfo_reqheight():
                if not bar.winfo_manager():
                    bar.pack(side="right",fill="y")
            else:
                bar.pack_forget()
                view.yview_moveto(0)
        view.bind("<Configure>",fit)
        body.bind("<Configure>",fit)
        container.body=body
        return container

    def key_style(self, name):
        style="Pair."+name
        self.style.configure(style,font=ui_font(-11,bold=True),padding=(0,3),width=0)
        return style

    def make_port(self,parent,role):
        self.boxes[role]=box=select_box(parent,(),10)
        box.bind("<<ComboboxSelected>>",lambda _:self.pick(role))
        return box

    def build_pair(self):
        body=self.page.body
        top=tk.Frame(body,bg=BASE)
        top.pack(fill="x",pady=(0,7))
        section(top,"Dual USB")
        self.mode=select_box(top,(PAIR,SINGLE),15)
        self.mode.pack(side="left",padx=12)
        self.mode.bind("<<ComboboxSelected>>",self.change_mode)
        self.demo_btn=button(top,DEMO,self.toggle_demo)
        self.demo_btn.pack(side="right")
        self.two_k_btn=button(top,"2K-FA demo",lambda:self.toggle_demo(model="20K"))
        self.two_k_btn.pack(side="right",padx=(0,6))
        self.scan_btn=button(top,"Scan ports",self.scan)
        self.swap_btn=button(top,"Swap A/B",self.swap)
        self.both_btn=button(top,"Connect both",self.connect_both,"Accent.TButton")
        self.drop_btn=button(top,"Disconnect both",self.drop)
        self.real_bar()
        line=tk.Frame(body,bg=BASE)
        line.pack(fill="x",pady=(0,9))
        self.demo_case=select_box(line,Bench.cases,20)
        self.demo_case.bind("<<ComboboxSelected>>",self.change_case)
        self.demo_flag=label(line,"",13,AMBER,bold=True)
        self.info=label(line,"",13,SUB,width=1,anchor="w")
        self.info.pack(side="left",fill="x",expand=True)
        pair=tk.Frame(body,bg=BASE)
        pair.pack(fill="both",expand=True)
        self.cards={}
        for i,role in enumerate(AMPS):
            pair.columnconfigure(i,weight=1,uniform="pair")
            pair.rowconfigure(0,weight=1)
            self.cards[role]=card=AmpCard(pair,self,role)
            card.frame.grid(row=0,column=i,sticky="nsew",padx=(0,6) if i==0 else (6,0))
        bottom=tk.Frame(body,bg=FACE,highlightthickness=1,highlightbackground=LINE,padx=12,pady=9)
        bottom.pack(fill="x",pady=(10,0))
        head=tk.Frame(bottom,bg=FACE)
        head.pack(fill="x")
        self.summary=label(head,"Waiting for both amplifiers",14,INK,bold=True,anchor="w",width=1)
        self.summary.pack(side="left",fill="x",expand=True)
        self.total=label(head,"",15,CYAN,mono=True,bold=True)
        self.total.pack(side="right")
        self.caption=label(bottom,"",12,SUB,anchor="w",width=1)
        self.caption.pack(fill="x",pady=(3,7))
        group=tk.Frame(bottom,bg=FACE)
        group.pack(fill="x")
        self.pair_keys={}
        for col,action in enumerate(("standby","operate","power","antenna","input","display")):
            group.columnconfigure(col,weight=1,uniform="buttons")
            style="Operate.TButton" if action=="operate" else "Chrome.TButton"
            self.pair_keys[action]=btn=button(group,ACTIONS[action]+" both",
                    lambda a=action:self.command("AB",a),self.key_style(style))
            btn.grid(row=0,column=col,sticky="ew",padx=2)
        foot=tk.Frame(body,bg=BASE)
        foot.pack(fill="x",pady=(7,0))
        button(foot,"CO1-2 RS-232  →",lambda:self.shell.choose(self.co1)).pack(side="right")
        self.guard=label(foot,"",12,SUB,anchor="w",width=1)
        self.guard.pack(side="left",fill="x",expand=True)

    def real_bar(self):
        for item in (self.drop_btn,self.both_btn,self.swap_btn,self.scan_btn):
            item.pack(side="right",padx=(0,6))

    def say(self,text,error=False):
        set_text(self.info,text,AMBER if error else SUB)

    def change_mode(self,event=None):
        if any(link.pending for link in self.station.links.values()):
            self.mode.set(PAIR if self.station.paired else SINGLE)
            return
        self.station.paired=self.mode.get()==PAIR
        self.station.group_note=""
        self.paint()

    def change_case(self,event=None):
        if self.bench:
            self.bench.case=self.demo_case.get()
            if self.bench.case=="Standby":
                for unit in self.bench.ports.values():
                    unit.mode="S"
            self.station.group_note=""
            self.demo_hint()

    def demo_hint(self):
        if not self.station.links:
            self.say("Choose COM5 under A and COM7 under B, then Connect both.")
        elif self.bench.case in ("TX sample","B TX only"):
            self.say("Simulated TX. Select Standby to resume control.")
        elif self.bench.case!="Standby":
            self.say("Check Amp B. Select Standby to clear this sample.")
        else:
            self.say("Press Display on each amp and check its counter below the keys.")

    def single_busy(self):
        return "amp" in self.monitor.feeds or bool(self.monitor.retired)

    def single_guard(self, endpoint):
        if self.bench or any(self.station.busy(r) for r in AMPS):
            return "Close dual USB sessions or exit the offline demo first."
        if endpoint and endpoint.transport=="USB":
            co=self.station.links.get("CO1") or self.station.closing.get("CO1")
            if co and endpoint.address.casefold()==co.device.port.casefold():
                return "That port is in use by the CO1-2 monitor."
        return ""

    def inventory(self):
        return self.bench.inventory() if self.bench else self.scanner()

    def scan(self):
        try:
            inventory=self.inventory()
            warning=""
        except (ImportError,OSError,ValueError) as exc:
            inventory=[]
            warning=f"Serial port list unavailable. {exc}"
        self.listing=inventory
        for role,box in self.boxes.items():
            if self.bench and role=="CO1":
                box.configure(values=[])
                box.set("Disabled during simulation")
                continue
            prompt="Select port…" if role=="CO1" else f"Select USB for Amp {role}…"
            box.configure(values=[prompt]+[d.label for d in inventory])
            if self.station.busy(role):
                continue
            previous=self.chosen.get(role)
            if previous and previous in inventory:
                found=previous
            else:
                saved=previous.usb_id if previous else (None if self.bench else self.prefs.ids.get(role))
                found=match_usb(saved,inventory)
            self.chosen[role]=found
            box.set(found.label if found else prompt)
        if self.bench:
            self.demo_hint()
            self.paint()
            return
        tip=f"{len(inventory)} ports found. Select a different USB port under each amp, then Connect both. Use Scan ports after plugging in a cable."
        self.say(warning or (tip if inventory else "No serial ports detected. Connect the USB cables and scan again."),bool(warning))
        self.paint()

    def pick(self,role):
        index=self.boxes[role].current()
        self.chosen[role]=self.listing[index-1] if 0<index<=len(self.listing) else None
        if self.chosen[role] is None:
            self.save({role:None})
        try:
            validate_choices(self.chosen)
            if self.bench:
                self.say(("Use the Connect button next to the free port." if any(self.station.busy(r) for r in AMPS)
                          else "Press Connect both to start.") if all(self.chosen.get(r) for r in AMPS)
                         else "Choose a different virtual port for the other amp.")
            else:
                self.say("Check the USB identities, then connect. Only the selected amplifier ports will be queried.")
        except ValueError as exc:
            self.say(str(exc),True)
            if role=="CO1":
                self.station.notes[role]=str(exc)
        self.paint()

    def swap(self):
        if any(self.station.busy(r) for r in AMPS):
            return
        self.chosen["A"],self.chosen["B"]=self.chosen.get("B"),self.chosen.get("A")
        for r in AMPS:
            device=self.chosen[r]
            self.boxes[r].set(device.label if device else f"Select USB for Amp {r}…")
        self.saved.clear()
        self.say("A and B swapped. Connect to verify the new assignments.")

    def save(self,selection):
        if self.bench:
            return
        try:
            self.prefs.save(selection,self.serial.settings())
        except (OSError,ValueError) as exc:
            self.say("Could not save USB assignments. "+str(exc),True)

    def verify(self, roles):
        if self.bench and ("CO1" in roles or self.station is self.physical):
            raise ValueError("Exit the offline demo first.")
        if any(r in AMPS for r in roles) and self.single_busy():
            raise ValueError("Disconnect the single amplifier in Live amplifier first.")
        validate_choices(self.chosen)
        inventory=self.inventory()
        for role in roles:
            device=self.chosen.get(role)
            if not device:
                raise ValueError(f"Select a port for {role} first.")
            if device not in inventory or (device.usb_id and not match_usb(device.usb_id,inventory)):
                raise ValueError(f"{role} identity missing, changed or duplicated. Scan and check the assignments.")
            if role=="CO1" and self.single_busy():
                ep=self.monitor.endpoint
                if not ep or (ep.transport=="USB" and ep.address.casefold()==device.port.casefold()):
                    raise ValueError("Check the serial port used by Live amplifier.")
            if self.station.busy(role):
                raise ValueError(f"Wait for {role} to close.")

    def start(self,roles):
        try:
            self.verify(roles)
            if "CO1" in roles:
                if not messagebox.askokcancel("Listen to an external interface",
                    "Confirm this COM port belongs to an electrically compatible, isolated external interface.\n\n"
                    "Do not connect a PC serial cable to the CO1-2 REMOTE socket. "
                    "Opening a serial port can briefly change control lines, even in receive-only mode.",
                    parent=self.co1):
                    return
                self.verify(roles)
                self.serial.clear()
                self.station.watch_contacts = self.serial.profile.get()==PROFILE
            for r in roles:
                if self.bench:
                    self.bench.unit(self.chosen[r]).slot=r
                self.station.connect(r,self.chosen[r],self.serial.settings())
                self.saved.pop(r,None)
            if "CO1" not in roles:
                if self.bench:
                    self.demo_hint()
                else:
                    self.say("Checking SPE status at 115200 8N1. USB assignments with unique IDs are remembered after verification.")
                self.station.group_note=""
        except (ValueError,ImportError,OSError) as exc:
            if "CO1" in roles:
                self.station.notes["CO1"]=str(exc)
            else:
                self.say(str(exc),True)
        self.paint()

    def connect_both(self):
        self.start(AMPS)

    def toggle(self,role):
        if role in self.station.links:
            self.station.disconnect(role)
        else:
            self.start((role,))
        self.paint()

    def drop(self):
        for role in AMPS:
            self.station.disconnect(role)
        self.say("Choose the USB ports under Amp A and Amp B, or use Swap A/B. Press Connect both to reconnect.")
        self.paint()

    def toggle_demo(self,case=None,model="13K"):
        if self.bench:
            self.station.shutdown()
            self.station=self.physical
            self.bench=None
            self.chosen=self.real_choices
            self.demo_flag.pack_forget()
            self.demo_case.pack_forget()
            self.demo_btn.configure(text=DEMO)
            self.two_k_btn.pack(side="right",before=self.drop_btn,padx=(0,6))
            self.mode.set(PAIR if self.station.paired else SINGLE)
            self.scan()
            return
        if self.single_busy() or any(self.station.busy(r) for r in ROLES):
            self.say("Disconnect all physical sessions before starting the demo.",True)
            return
        self.bench=Bench(case or "Standby",model)
        self.station=Station(self.bench.open,self.bench.no_listener)
        self.real_choices=self.chosen
        self.chosen={}
        self.mode.set(PAIR)
        self.two_k_btn.pack_forget()
        self.demo_btn.configure(text="Exit demo")
        self.demo_flag.configure(text="SIMULATION   /   2 × "+("2K-FA" if model=="20K" else "1.3K-FA"))
        self.demo_flag.pack(side="left",before=self.info,padx=(0,12))
        self.demo_case.set(self.bench.case)
        self.demo_case.pack(side="right",before=self.info,padx=(8,0))
        # Preserve the original quick start. The 2K-FA trainer begins with empty selectors.
        if model=="13K":
            self.chosen.update(self.bench.devices)
        self.scan()
        if model=="13K":
            self.connect_both()

    def command(self,target,key):
        station=self.station
        if not station.enabled(target,key):
            return
        links={r:station.links[r] for r in station.participants(target,key)}
        identities="  ·  ".join(f"Amp {r} on {link.device.port}" for r,link in links.items())
        before={r:paired_fields(link.sample.status) for r,link in links.items()}
        paired=station.paired
        message=""
        if key=="operate":
            message=("Confirm the radio is in receive and the amplifiers are ready. "
                     "Operate enables amplification when the radio transmits.")
            if paired:
                message+=("\n\nVerify the same firmware and menu settings, Combiner mode, antenna routing, PORT cable, CAT, ALC and CO1-2 alarms at the equipment. "
                          "The app cannot verify these. Two USB writes can finish separately.")
        elif key=="power_off":
            message="Switch this amplifier off? Remote power-on is unavailable."
        elif key.startswith(("inductance_","capacitance_")):
            message="Confirm the manual ATU adjustment screen is open. Send a single manual key?"
        if message and not self.bench:
            if not messagebox.askyesno(ACTIONS.get(key,"Manual ATU"),identities+"\n\n"+message,
                                       parent=self.page,default="no"):
                return
        # Tk modal dialogs allow the event loop to process status changes.
        current=station.current()
        if (self.station is not station or station.paired!=paired or
                any(station.links.get(r) is not link or r not in current or
                    paired_fields(current[r])!=before[r] for r,link in links.items())):
            self.say("Session or settings changed. No key sent.",True)
            return
        try:
            station.issue(target,key)
        except ValueError as exc:
            self.say(str(exc),True)
        self.paint()

    def paint(self):
        # An event handler can paint "pending" between timer ticks. A quick ACK
        # may then restore exactly the previous tuple before the next tick.
        # Never reuse a cached snapshot after a direct UI paint.
        self.last_render=None
        station=self.station
        states=station.current()
        demo=bool(self.bench)
        pending=any(link.pending for link in station.links.values())
        self.mode.configure(state="disabled" if pending else "readonly")
        self.demo_case.configure(state="disabled" if pending else "readonly")
        active=any(station.busy(r) for r in AMPS)
        for item in (self.swap_btn,self.both_btn):
            enable(item,not active)
        enable(self.drop_btn,active)
        for card in self.cards.values():
            card.paint(station,states,demo)
        for key,btn in self.pair_keys.items():
            enable(btn,station.enabled("AB",key,states))
        msg,total,delta=pair_summary(states.get("A"),states.get("B"))
        if total is not None and not self.samples_aligned():
            total=delta=None
        if not station.paired:
            msg,total,delta="Independent control   /   Group keys off",None,None
        set_text(self.summary,msg,AMBER if station.paired and len(states)==2 and msg!="Reported settings match" else INK)
        set_text(self.total,f"A + B   {format_value(total,' W')}     |     Difference   {format_value(delta,' W')}")
        set_text(self.caption,"Simulation only. Both USB devices and all readings are virtual. The TX sample sends no RF." if demo else
                 "A + B sums the amplifier readings during TX. Actual CO1-2 output and hardware synchronisation are unverified.")
        default=("Paired mode requires both amps in standby RX for adjustments. Check CO1-2 alarms at the hardware."
                 if station.paired else "Each amplifier responds only to its own keys. Level cycles the amplifier’s power setting.")
        if demo:
            default=("Use the group buttons to control the pair. Choose Independent to operate each amp separately."
                     if station.paired else "Each amplifier responds only to its own keys. Group buttons are disabled.")
        warning=any(k in station.group_note for k in ("unconfirmed","interrupted"))
        bridge=station.contact_note() if station.paired else ""
        if bridge:
            set_text(self.guard,bridge+". Paired changes paused. Check the CO1-2 interface.",AMBER)
        else:
            set_text(self.guard,station.group_note or default,AMBER if warning else SUB)
        self.serial.paint()

    def samples_aligned(self):
        links=self.station.links
        return (all(r in links and links[r].sample for r in AMPS) and
                abs(links["A"].sample.stamp-links["B"].sample.stamp)<=.6)

    def tick(self):
        self.timer=None
        chunks=self.station.pump()
        if not self.bench:
            self.serial.append(chunks)
            newly={}
            for role,link in self.station.links.items():
                if (link.sample or (role=="CO1" and link.opened)) and self.saved.get(role) is not link:
                    self.saved[role]=link
                    newly[role]=link.device
            if newly:
                self.save(newly)
                if any(r in newly for r in AMPS):
                    self.say("SPE status received. Use Display on each card to check the physical assignment. Disconnect both before swapping.")
        state=(id(self.station), tuple(self.station.current().items()),tuple(self.station.notes.items()),
               tuple(self.station.links),tuple(self.station.closing),self.station.group_note,
               tuple(bool(link.pending) for link in self.station.links.values()), self.station.received,
               self.station.contacts.state(time.monotonic()),self.samples_aligned())
        if state!=self.last_render or chunks:
            self.paint()
            self.last_render=state
        self.timer=self.page.after(100,self.tick)

    def shutdown(self,event):
        if event.widget is self.page:
            if self.timer is not None:
                self.page.after_cancel(self.timer)
                self.timer=None
            self.station.shutdown()

