from mmm_audio import *

struct AudioEffect(Movable, Copyable):
    """A stereo feedback delay on a sound file or the live input."""
    var world: World
    var m: Messenger
    var buffer: SIMDBuffer[2]
    var player: Play
    var delay: FB_Delay[2]
    var delay_lag: Lag[2]
    var delay_time: MFloat[2]
    var feedback: Float64
    var mix: Float64
    var live: Bool

    def __init__(out self, world: World):
        self.world = world
        self.m = Messenger(self.world)
        self.buffer = SIMDBuffer[2].load("resources/Shiverer.wav")
        self.player = Play(self.world)
        self.delay = FB_Delay[2](self.world, 2.0)  # the longest delay time, in seconds
        self.delay_lag = Lag[2](self.world, 1.0)  # slow, because changing a delay time bends the pitch
        self.delay_time = MFloat[2](0.3, 0.45)
        self.delay_lag.lagged = self.delay_time  # start there, and not at 0
        self.feedback = 0.5
        self.mix = 0.4
        self.live = False

    def next(mut self) -> MFloat[2]:
        self.m.update("delay_time", self.delay_time)  # send_floats, one value per channel
        self.m.update("feedback", self.feedback)
        self.m.update("mix", self.mix)
        self.m.update("live", self.live)

        var dry: MFloat[2]
        if self.live and self.world[].num_in_chans() > 0:
            dry = MFloat[2](self.world[].sound_in(0))
        else:
            dry = self.player.next[num_chans=2](self.buffer, 1.0, True)

        # FB_Delay multiplies its input by the feedback too, so with a feedback of 0 there is no echo at all
        var wet = self.delay.next(dry, self.delay_lag.next(self.delay_time), MFloat[2](self.feedback))
        return (dry * (1.0 - self.mix) + wet * self.mix) * 0.5
