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
    var note_ons: List[List[Int]]
    var note_offs: List[List[Int]]

    def __init__(out self, world: World):
        self.world = world
        self.m = Messenger(self.world)
        self.poly = Poly(self.world, Self.num_voices)
        self.voices = [PolySynthVoice(self.world) for _ in range(Self.num_voices)]
        self.note_ons = List[List[Int]]()
        self.note_offs = List[List[Int]]()

    def next(mut self) -> MFloat[2]:
        # update_all gets every message in the block, so chords aren't reduced to their last note
        self.m.update_all("midi_note_on", self.note_ons)
        self.m.update_all("midi_note_off", self.note_offs)

        # sets up each voice that starts. next_notes opens and closes the gates, and empties both lists
        def start_voice(mut voice: PolySynthVoice, note: List[Int]) capturing -> None:
            voice.freq = midicps(Float64(note[1]))
            voice.vol = Float64(note[2]) / 127.0
        self.poly.next_notes[start_voice](self.voices, self.note_ons, self.note_offs)

        var out = 0.0
        for ref voice in self.voices:
            out += voice.next()
        return MFloat[2](out * 0.2)
