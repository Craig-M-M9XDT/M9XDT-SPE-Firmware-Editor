"""Display statistics from received telemetry samples, not RF measurements."""
from collections import deque
from analogue_meters import number
from meter_appearance import METER_NAMES


class MeterSamples:
    def __init__(self, power_seconds=3.0, drag_seconds=2.0):
        self.power_seconds = power_seconds
        self.drag_seconds = drag_seconds
        self.power = deque()
        self.trails = [deque() for _ in METER_NAMES]
        self.model = None
        self.rf_ticks = None

    def clear(self):
        self.power.clear()
        for trail in self.trails:
            trail.clear()
        self.model = None
        self.rf_ticks = None

    def add(self, status, readings, stamp):
        if not status:
            self.clear()
            return
        if status[0] != self.model:
            self.clear()
            self.model = status[0]
        # A peak or average from MAX must not appear on the smaller LOW face.
        if self.rf_ticks != readings[0].ticks:
            self.power.clear()
            self.trails[0].clear()
            self.rf_ticks = readings[0].ticks
        power = number(status[4])
        if status[2] != "TX" or power is None or power < 0:
            self.power.clear()
            self.trails[0].clear()
        else:
            self.power.append((stamp, power))
        for i, reading in enumerate(readings):
            if reading.value is None or (i == 0 and status[2] != "TX"):
                self.trails[i].clear()
            else:
                self.trails[i].append((stamp, reading.value))
        self.prune(stamp)

    def prune(self, now):
        for history, span in [(self.power,self.power_seconds), *[(q,self.drag_seconds) for q in self.trails]]:
            while history and now-history[0][0] > span:
                history.popleft()

    def values(self, now):
        self.prune(now)
        if not self.power:
            return None, None
        values = [value for _, value in self.power]
        return sum(values)/len(values), max(values)

    def peaks(self, now):
        self.prune(now)
        return [max((v for _,v in trail), default=None) for trail in self.trails]
