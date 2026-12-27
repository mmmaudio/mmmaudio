from mmm_audio import *

struct SimpleSynth(Movable, Copyable):
    """A filtered saw wave with smoothed controls."""
    var world: World
    var m: Messenger
    var osc: Osc[1, Interp.linear, TimesOversampling.x2]
    var filter: SVF[]
    var freq: Float64
    var cutoff: Float64
    var amp: Float64
    var cutoff_lag: Lag[]
    var amp_lag: Lag[]

    def __init__(out self, world: World):
        self.world = world
        self.m = Messenger(self.world)
        self.osc = Osc[1, Interp.linear, TimesOversampling.x2](self.world)
        self.filter = SVF(self.world)
        self.freq = 110.0
        self.cutoff = 1500.0
        self.amp = 0.2
        self.cutoff_lag = Lag(self.world, 0.05)
        self.amp_lag = Lag(self.world, 0.05)
        self.cutoff_lag.lagged = self.cutoff  # a Lag starts at 0, so without this the cutoff would sweep up at the start

    def next(mut self) -> MFloat[2]:
        self.m.update("freq", self.freq)
        self.m.update("cutoff", self.cutoff)
        self.m.update("amp", self.amp)

        var sig = self.osc.next[OscType.saw](self.freq)
        sig = self.filter.lpf(sig, self.cutoff_lag.next(self.cutoff), 1.0)
        return pan2(sig * self.amp_lag.next(self.amp), 0.0)
