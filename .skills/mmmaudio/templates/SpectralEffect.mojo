from mmm_audio import *

comptime window_size = 2048
comptime hop_size = window_size // 4

struct SpectralGate(FFTProcessable):
    """Removes every bin that is quieter than a fraction of the loudest one."""
    var m: Messenger
    var threshold: Float64

    def __init__(out self, world: World):
        self.m = Messenger(world)
        self.threshold = 0.05

    # called at the top of each audio block, so messages go here and not in next_frame
    def get_messages(mut self) -> None:
        self.m.update("threshold", self.threshold)

    # called once per hop. Change the lists in place.
    def next_frame(mut self, mut magnitudes: List[Float64], mut phases: List[Float64]) -> None:
        var peak = 0.0
        for mag in magnitudes:
            peak = max(peak, mag)
        for ref mag in magnitudes:
            if mag < peak * self.threshold:
                mag = 0.0


struct SpectralEffect(Movable, Copyable):
    var world: World
    var buffer: Buffer
    var player: Play
    var fft: FFTProcess[SpectralGate]

    def __init__(out self, world: World):
        self.world = world
        self.buffer = Buffer.load("resources/Shiverer.wav")
        self.player = Play(self.world)
        self.fft = FFTProcess[SpectralGate](self.world, SpectralGate(self.world), window_size, hop_size)

    def next(mut self) -> MFloat[2]:
        var sig = self.player.next(self.buffer, 1.0, True)
        return MFloat[2](self.fft.next(sig) * 0.5)
