from mmm_audio import *

comptime num_channels = 20
comptime rms_per_second = 30.0

struct BeatingSines(Movable, Copyable):
    """A pair of beating sine waves with slow volume and pan LFOs, like StereoBeatingSines2 in ManyOscillators.

    `next` returns the pair before it is panned, so its RMS doesn't depend on the pan position.
    """
    var world: World
    var osc_s: Osc[4, interp=Interp.linear] # the two sines we hear, the volume LFO and the pan LFO
    var center_freq: Float64
    var beat_scale: Float64 # so that every pair beats at a different speed
    var vol_freq: Float64
    var pan_freq: Float64
    var gate_lag: Lag[1] # so that muting doesn't click
    var pan: Float64

    def __init__(out self, world: World, center_freq: Float64):
        self.world = world
        self.osc_s = Osc[4, interp=Interp.linear](self.world)
        self.center_freq = center_freq
        self.beat_scale = rrand(0.2, 1.0)
        self.vol_freq = rrand(0.05, 0.2)
        self.pan_freq = rrand(0.03, 0.1)
        self.gate_lag = Lag[1](self.world, 0.02)
        self.pan = 0.0

    @always_inline
    def next(mut self, detune: Float64, lfo_depth: Float64, gate: Bool) -> Float64:
        var offset = detune * self.beat_scale
        var oscs = self.osc_s.next(
            MFloat[4](self.center_freq + offset, self.center_freq - offset, self.vol_freq, self.pan_freq)
        )
        self.pan = oscs[3]

        var volume = 1.0 - lfo_depth * (0.5 - oscs[2] * 0.5)
        return (oscs[0] + oscs[1]) * 0.5 * volume * self.gate_lag.next(1.0 if gate else 0.0)

struct RMSDisplay(Movable, Copyable):
    var world: World
    var m: Messenger
    var synths: List[BeatingSines]

    var freqs: List[Float64]
    var gates: List[Bool]
    var detune: Float64
    var lfo_depth: Float64
    var volume: Float64
    var volume_lag: Lag[1]

    var sigs: Array[Float64, num_channels] # the current sample of each channel
    var rms_tracker: RMSTracker[num_channels]

    def __init__(out self, world: World):
        self.world = world
        self.m = Messenger(self.world)

        self.freqs = [exprand(100.0, 1000.0) for _ in range(num_channels)]
        self.synths = [BeatingSines(self.world, self.freqs[i]) for i in range(num_channels)]
        self.gates = [True for _ in range(num_channels)]
        self.detune = 5.0
        self.lfo_depth = 1.0
        self.volume = 0.5
        self.volume_lag = Lag[1](self.world, 0.05)

        self.sigs = Array[Float64, num_channels](fill=0.0)
        # sends the RMS of all 20 channels to Python as one list, "synths.rms"
        self.rms_tracker = RMSTracker[num_channels](self.world, "synths", rms_per_second)

    def next(mut self) -> MFloat[2]:
        if self.m.notify_update("freqs", self.freqs):
            for i in range(min(num_channels, len(self.freqs))):
                self.synths[i].center_freq = self.freqs[i]
        self.m.update("gates", self.gates)
        self.m.update("detune", self.detune)
        self.m.update("lfo_depth", self.lfo_depth)
        self.m.update("volume", self.volume)

        var mix = MFloat[2](0.0, 0.0)
        for i in range(num_channels):
            var gate = self.gates[i] if i < len(self.gates) else True
            var sig = self.synths[i].next(self.detune, self.lfo_depth, gate)
            self.sigs[i] = sig
            mix += pan2(sig, self.synths[i].pan)

        self.rms_tracker.next(self.sigs) # RMS tracker will send the latest RMS values to Python at the init specified rate

        return mix * (self.volume_lag.next(self.volume) / sqrt(Float64(num_channels)))
