from mmm_audio import *

struct MessengerTestGraph(Movable, Copyable):
    """Sends a message of every type to Python when it gets the trig "send". Used by UnitTests.py."""
    var world: World
    var m: Messenger
    var synth: Messenger # has a namespace
    var value: Int

    def __init__(out self, world: World):
        self.world = world
        self.m = Messenger(self.world)
        self.synth = Messenger(self.world, "synth")
        self.value = 0

    def next(mut self) -> MFloat[2]:
        self.m.update("value", self.value)
        if self.m.notify_trig("send"):
            self.m.send_float("float", 1.5)
            self.m.send_floats("floats", [1.0, 2.0])
            self.m.send_int("int", self.value)
            self.m.send_ints("ints", [1, 2, 3])
            self.m.send_bool("bool", True)
            self.m.send_bools("bools", [True, False])
            self.m.send_string("string", "hello")
            self.m.send_strings("strings", ["a", "b"])
            self.m.send_trig("trig")
            self.synth.send_int("int", -self.value)
        return MFloat[2](0.0, 0.0)
