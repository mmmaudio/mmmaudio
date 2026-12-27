from mmm_audio import *

struct PolySynthVoice(PolyObject):
    """One voice. Poly opens and closes its gate."""
    var world: World
    var osc: Osc[]
    var env: ADSREnv
    var gate: Bool
    var freq: Float64
    var vol: Float64

    def __init__(out self, world: World):
        self.world = world
        self.osc = Osc(self.world)
        self.env = ADSREnv(self.world)
        self.gate = False
        self.freq = 440.0
        self.vol = 0.0

    # Poly uses this to find a free voice
    def check_active(mut self) -> Bool:
        return self.env.is_active

    # Poly calls this for note ons and note offs
    def set_gate(mut self, gate: Bool):
        self.gate = gate

    def next(mut self) -> Float64:
        var env = self.env.next(0.01, 0.1, 0.6, 0.4, self.gate)
        if not self.env.is_active:
            return 0.0
        return self.osc.next[OscType.triangle](self.freq) * env * self.vol


struct PolySynth(Movable, Copyable):
    """Plays the standard MIDI messages, which are [channel, note, velocity]."""
    comptime num_voices = 16

    var world: World
    var m: Messenger
    var poly: Poly
    var voices: List[PolySynthVoice]

    def __init__(out self, world: World):
        self.world = world
        self.m = Messenger(self.world)
        self.poly = Poly(self.world, Self.num_voices)
        self.voices = [PolySynthVoice(self.world) for _ in range(Self.num_voices)]

    def next(mut self) -> MFloat[2]:
        # the "_all" versions get every message in the block, so chords aren't reduced to their last note
        def note_on(notes: List[List[Int]]) capturing -> None:
            for ref note in notes:
                var voice = self.poly.next_gate(self.voices, note[1], True)
                if voice >= 0:  # -1 if every voice is busy
                    self.voices[voice].freq = midicps(Float64(note[1]))
                    self.voices[voice].vol = Float64(note[2]) / 127.0
        self.m.address_callback_all[note_on]("midi_note_on")

        # after the note ons, so that a note that starts and ends in the same block doesn't hang
        def note_off(notes: List[List[Int]]) capturing -> None:
            for ref note in notes:
                _ = self.poly.next_gate(self.voices, note[1], False)
        self.m.address_callback_all[note_off]("midi_note_off")

        var out = 0.0
        for ref voice in self.voices:
            out += voice.next()
        return MFloat[2](out * 0.2)
