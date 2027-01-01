from mmm_audio import *

comptime window_size = 1024
comptime windows_per_second = 20.0 # must match the SpectrogramView in SpectrogramExample.py

struct SpectrogramExample(Movable, Copyable):
    var world: World
    var m: Messenger
    var buffer: SIMDBuffer[2]
    var play_buf: Play
    var spectrogram: Spectrogram[window_size]
    var play_rate: Float64
    var volume: Float64
    var volume_lag: Lag[1]

    def __init__(out self, world: World):
        self.world = world
        self.m = Messenger(self.world)
        self.buffer = SIMDBuffer[2].load("resources/Shiverer.wav")
        self.play_buf = Play(self.world)

        # every window is sent to Python as "spectrogram.mags"
        self.spectrogram = Spectrogram[window_size](self.world, "spectrogram", windows_per_second)

        self.play_rate = 1.0
        self.volume = 0.5
        self.volume_lag = Lag[1](self.world, 0.05)

    def next(mut self) -> MFloat[2]:
        self.m.update("play_rate", self.play_rate)
        self.m.update("volume", self.volume)

        var out = self.play_buf.next[num_chans=2](self.buffer, self.play_rate, True)
        self.spectrogram.next[num_chans=2](out) # analyzed before the volume, so the display doesn't depend on it
        return out * self.volume_lag.next(self.volume)
