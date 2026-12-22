"""AmpSuite Mobile 4.8.3 LAN preview."""
from queue import Empty

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.progressbar import ProgressBar
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from amp_connection import control_allowed
from mobile_core import DEMO, Session, meters

BG = (.059, .059, .102, 1)
CARD = (.078, .129, .192, 1)
CYAN = (.0, .706, .847, 1)
TEXT = (.89, .93, .97, 1)
MUTED = (.56, .66, .75, 1)
AMBER = (1, .72, .3, 1)


def label(text="", size=14, color=TEXT, height=28, bold=False):
    return Label(text=text, color=color, font_size=dp(size), bold=bold,
                 size_hint_y=None, height=dp(height))


def button(text, callback):
    b = Button(text=text, size_hint_y=None, height=dp(48),
               background_normal="", background_color=(.13, .23, .31, 1),
               color=TEXT, font_size=dp(15))
    b.bind(on_release=lambda *_: callback())
    return b


class Meter(BoxLayout):
    def __init__(self):
        super().__init__(orientation="vertical", padding=dp(12), spacing=dp(3),
                         size_hint_y=None, height=dp(112))
        with self.canvas.before:
            Color(*CARD)
            self.shape = RoundedRectangle(radius=[dp(10)])
        self.bind(pos=self._shape, size=self._shape)
        self.caption = label(size=12, color=MUTED, height=22, bold=True)
        self.readout = label(size=24, color=CYAN, height=34, bold=True)
        self.bar = ProgressBar(max=100, value=0, size_hint_y=None, height=dp(12))
        self.scale = label(size=11, color=MUTED, height=18)
        for item in (self.caption, self.readout, self.bar, self.scale):
            self.add_widget(item)

    def _shape(self, *_):
        self.shape.pos, self.shape.size = self.pos, self.size

    def display(self, reading):
        title, val, lo, hi, unit, decimals = reading
        self.caption.text = title
        if val is None:
            self.readout.text = "—"
            self.bar.value = 0
            self.bar.opacity = .3
        else:
            self.readout.text = f"{val:.{decimals}f}" + (f" {unit.strip()}" if unit else "")
            self.bar.value = max(0, min(100, (val-lo)/(hi-lo)*100))
            self.bar.opacity = 1
        self.scale.text = f"{lo:g}  –  {hi:g}" + ("  •  Outside scale" if val is not None and not lo <= val <= hi else "")


class AmpSuiteMobile(App):
    title = "M9XDT AmpSuite Mobile"
    session = None
    status = None
    preview = False

    def build(self):
        Window.clearcolor = BG
        outer = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(8))
        outer.add_widget(label("M9XDT · AmpSuite", 24, CYAN, 40, True))
        outer.add_widget(label("v4.8.3  •  Mobile LAN preview", 12, MUTED, 20))
        row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
        self.ip = TextInput(hint_text="SPE LAN-UNIT IPv4 address", multiline=False,
                            font_size=dp(16), padding=(dp(8), dp(11)), size_hint_x=.68)
        self.link = button("Connect", self.toggle_connection)
        self.link.size_hint_x = .32
        row.add_widget(self.ip); row.add_widget(self.link)
        outer.add_widget(row)
        self.notice = label("Disconnected", 14, MUTED, 42)
        self.notice.bind(width=lambda w,v: setattr(w,"text_size",(v,None)))
        self.notice.halign = "center"
        outer.add_widget(self.notice)
        scroll = ScrollView(do_scroll_x=False)
        body = BoxLayout(orientation="vertical", spacing=dp(8), size_hint_y=None)
        body.bind(minimum_height=body.setter("height"))
        scroll.add_widget(body); outer.add_widget(scroll)
        self.states = label("No amplifier connected", 18, TEXT, 32, True)
        self.details = label("", 13, MUTED, 42)
        self.details.bind(width=lambda w,v: setattr(w,"text_size",(v,None)))
        self.details.halign = "center"
        body.add_widget(self.states); body.add_widget(self.details)
        self.cards = [Meter() for _ in range(5)]
        body.add_widget(self.cards[0])
        body.add_widget(self.cards[1])
        bottom = GridLayout(cols=2, spacing=dp(8), size_hint_y=None)
        bottom.bind(minimum_height=bottom.setter("height"))
        for card in self.cards[2:]: bottom.add_widget(card)
        body.add_widget(bottom)
        body.add_widget(label("Front panel", 16, TEXT, 30, True))
        actions = GridLayout(cols=2, spacing=dp(8), size_hint_y=None)
        actions.bind(minimum_height=actions.setter("height"))
        self.actions = {}
        for action, text in (("standby","Standby"),("operate","Operate"),
                             ("input","Input"),("antenna","Antenna"),("power","Power level"),
                             ("tune","TUNE"),("light_on","Light on"),("light_off","Light off"),
                             ("lcd","Read LCD")):
            b = button(text, lambda a=action: self.request(a))
            self.actions[action] = b; actions.add_widget(b)
        body.add_widget(actions)
        self.demo = button("Preview meters", self.toggle_preview)
        body.add_widget(self.demo)
        body.add_widget(label("LAN / trusted VPN only • no PTT or firmware editing", 12, MUTED, 34))
        Clock.schedule_interval(self.poll, .1)
        self.refresh()
        return outer

    def refresh(self):
        status = DEMO if self.preview else self.status
        if status:
            self.states.text = f"{status[0]}  •  {status[1]}  •  {status[2]}"
            self.states.color = AMBER if status[-1] != "N / N" or status[2]=="TX" else CYAN
            self.details.text = f"Band {status[3]}   Input {status[6]}   Antenna {status[7]}\nATU {status[9]}  •  Warning / alarm {status[-1]}"
        else:
            self.states.text = "No amplifier connected"
            self.states.color = TEXT
            self.details.text = ""
        for card, reading in zip(self.cards, meters(status)):
            card.display(reading)
        active = self.session is not None and self.status and not self.session.stop.is_set() and not self.session.pending
        for action, b in self.actions.items():
            b.disabled = not bool(active and (action == "lcd" or control_allowed(action, self.status)))
        self.demo.disabled = self.session is not None
        self.demo.text = "Stop meter preview" if self.preview else "Preview meters"

    def toggle_preview(self):
        if self.session is not None: return
        self.preview = not self.preview
        self.notice.text = "Simulated readings · controls disabled" if self.preview else "Disconnected"
        self.refresh()

    def toggle_connection(self):
        if self.session is not None:
            self.disconnect()
            return
        try:
            session = Session(self.ip.text)
        except ValueError as exc:
            self.notice.text = str(exc)
            return
        self.preview = False
        self.status = None
        self.session = session
        self.notice.text = "Connecting…"
        self.link.text = "Disconnect"
        self.ip.disabled = True
        session.start()
        self.refresh()

    def disconnect(self):
        if self.session is not None:
            self.session.close()
            self.status = None
            self.link.disabled = True
            self.notice.text = "Disconnecting…"
            self.refresh()

    def request(self, action):
        session, status = self.session, self.status
        if not session or not status or session.stop.is_set() or session.pending:
            return
        def send():
            if self.session is session and self.status and session.send(action, status):
                self.notice.text = "Reading amplifier…" if action == "lcd" else "Checking amplifier state…"
                self.refresh()
        if action in ("operate", "tune"):
            message = ("Put the amplifier in Operate? Verify the antenna and band on the amplifier; AmpSuite does not key PTT."
                       if action == "operate" else
                       "Confirm the amplifier is in Standby and RX with the intended antenna and internal ATU, and no external tuner. TUNE is only sent if the live LCD verifies the home screen.")
            box = BoxLayout(orientation="vertical", spacing=dp(10), padding=dp(12))
            msg = Label(text=message, halign="center", valign="middle")
            msg.bind(size=lambda w,v: setattr(w,"text_size",v))
            box.add_widget(msg)
            row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
            popup = Popup(title="Confirm front-panel action",content=box,size_hint=(.92,.48))
            row.add_widget(button("Cancel",popup.dismiss))
            def ok():
                popup.dismiss(); send()
            row.add_widget(button("Confirm",ok)); box.add_widget(row); popup.open()
        else:
            send()

    def poll(self, _dt):
        s = self.session
        if not s: return
        try:
            while True:
                kind, payload = s.events.get_nowait()
                if kind == "status" and not s.stop.is_set():
                    if self.status is None: self.notice.text = "Connected · validated status"
                    self.status = payload
                elif kind == "note" and not s.stop.is_set():
                    self.notice.text = payload
                elif kind == "done":
                    s.pending = False
                elif kind == "error":
                    self.notice.text = f"Connection lost: {payload}"
                    self.status = None
                elif kind == "lcd" and not s.stop.is_set():
                    box = TextInput(text=payload,readonly=True,font_size=dp(13))
                    Popup(title="Amplifier LCD • read only", content=box, size_hint=(.95,.55)).open()
                elif kind == "closed":
                    self.session = None
                    self.status = None
                    self.link.text = "Connect"
                    self.link.disabled = False
                    self.ip.disabled = False
                    if not self.notice.text.startswith("Connection lost:"):
                        self.notice.text = "Disconnected"
                    break
        except Empty:
            pass
        self.refresh()

    def on_pause(self):
        self.disconnect()
        return True

    def on_stop(self):
        if self.session: self.session.close()


if __name__ == "__main__":
    AmpSuiteMobile().run()
