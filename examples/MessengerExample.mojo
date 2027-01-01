from mmm_audio import *
# from std.random import random_si64

struct Tone(Movable,Copyable):
    var world: World
    var osc: Osc[]
    var freq: Float64
    var m: MessengerInstance
    var gate: Bool

    def __init__(out self, world: World, namespace: String):
        self.world = world
        self.osc = Osc(self.world)
        self.freq = 440.0
        self.m = Messenger.new(self.world,namespace)
        self.gate = False

    def next(mut self) -> Float64:

        if self.m[].notify_update("freq", self.freq) :
            print("Tone freq updated to ", self.freq)

        if self.m[].notify_update("gate", self.gate) :
            print("Tone gate updated to ", self.gate)

        var sig = self.osc.next(self.freq) if self.gate else 0.0

        return sig

struct MessengerExample(Copyable, Movable):
    var world: World
    var m: MessengerInstance
    var m_namespaced: MessengerInstance # has the namespace "namespaced"
    var namespaced_floats: List[Float64]
    var tones: List[Tone]
    
    var bool: Bool
    var bools: List[Bool]
    var float: Float64
    var floats: List[Float64]
    var int: Int
    var ints: List[Int]
    var string: String
    var strings: List[String]
    var counter: Float64

    def __init__(out self, world: World):
        self.world = world
        self.m = Messenger.new(self.world)
        self.m_namespaced = Messenger.new(self.world, "namespaced")
        self.namespaced_floats = [0.0, 0.0]

        self.tones = List[Tone]()
        for i in range(2):
            self.tones.append(Tone(self.world, "tone_" + String(i)))

        self.bool = False
        self.bools = [False, False]
        self.float = 0.0
        self.floats = [0.0, 0.0]
        self.int = 0
        self.ints = [0, 0]
        self.string = ""
        self.strings = ["", ""]
        self.counter = 0
    
    def next(mut self) -> MFloat[2]:

        
        if self.m[].notify_update("bool", self.bool) :
            print("Bool value is now: " + String(self.bool))

        if self.m[].notify_update("float", self.float) :
            print("Float value is now: " + String(self.float))

        if self.m[].notify_update("floats", self.floats) :
            print("Updated floats to ")
            for f in self.floats:
                print("  ", f)

        def floats_list_of_lists(vals: List[List[Float64]]) -> None:
            for val in vals:
                print("Received a list of floats: ", val)
        self.m[].address_callback_all("float_list_of_lists", floats_list_of_lists)

        if self.m[].notify_update("int", self.int) :
            print("Updated int to ", self.int)

        if self.m[].notify_update("ints", self.ints) :
            print("Updated ints to:", end="")
            for i in self.ints:
                print("  ", i, end="")
            print("")

        if self.m[].notify_update("string", self.string) :
            print("Updated string to ", self.string)

        if self.m[].notify_update("strings", self.strings) :
            print("Updated strings to ")
            for s in self.strings:
                print("  ", s)

        if self.m[].notify_trig("trig"):
            print("Received trig")

        
        def recv_floats(vals: List[Float64]) {mut self} -> None:
            for val in vals:
                self.floats.append(val)
            print("Appended the following floats to self.floats: ", vals, " self.floats is now holding: ", self.floats)

        self.m[].address_callback("callback", recv_floats)

        # A Messenger with a namespace uses it in both directions. Python sends to "namespaced.floats", 
        # and the ints sent back here arrive in Python as "namespaced.ints".
        if self.m_namespaced[].notify_update("floats", self.namespaced_floats):
            print("Updated namespaced.floats to ", self.namespaced_floats)
            self.m_namespaced[].send_ints("ints", [Int(round(f)) for f in self.namespaced_floats])

        # Send a new message out every 2 seconds
        if self.counter % (self.world[].sample_rate * 2) == 0:
            self.m[].send_floats("list_from_mojo", [rrand(0.0,1.0), rrand(0.0,1.0)])
            self.m[].send_floats("list_from_mojo", [rrand(0.0,1.0), rrand(0.0,1.0)])
            
        # Send a new message out every 4 seconds
        if self.counter % (self.world[].sample_rate * 4) == 0:
            self.m[].send_string("string_from_mojo", ["Hello World!", "nihao shijie.", "My life for Aiur.", "We require more vespene gas."][rrand(0,3)])
        
        self.counter += 1

        var out = MFloat[2](0.0, 0.0)
        for i in range(2):
            out[i] = self.tones[i].next()

        return out * dbamp(-20.0)
