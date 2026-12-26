"""Tools for monitoring a signal, which measure it in Mojo and send the result to Python."""

from std.math import sqrt
from mmm_audio.constants import *
from mmm_audio.Messenger_Module import Messenger

struct RMSTracker[num_chans: Int = 1](Movable, Copyable):
    """Tracks the RMS amplitude of one or more channels and sends it to Python at a specified rate.

    Each value is the RMS of all the samples since the previous one, so no peaks are missed at slow rates. RMSTracker.rms returns the latest computed RMS values for each channel.

    Python receives one list with the RMS of every channel as "namespace.rms", through `MMMAudio.register_response_callback` or, in a GUI, `GUIMessageReceiver`. It is a list even if there is only one channel.

    Parameters:
        num_chans: The number of channels to track. This can be any number if the input is an Array. SIMD inputs need a power of 2.
    """
    var world: World
    var m: Messenger
    var rms: List[Float64]
    """The most recent RMS of each channel."""
    var sums: Array[Float64, Self.num_chans] # running sum of squares for each channel
    var window_size: Int
    var count: Int

    def __init__(out self, world: World, namespace: String, updates_per_second: Float64 = 30.0):
        """Initialize the RMSTracker.

        Args:
            world: A pointer to the MMMWorld.
            namespace: The namespace for the messages sent to Python, which are received as "namespace.rms".
            updates_per_second: How many times per second to measure the RMS and send it to Python.
        """
        self.world = world
        self.m = Messenger(self.world, namespace)
        self.rms = List[Float64](length=Self.num_chans, fill=0.0)
        self.sums = Array[Float64, Self.num_chans](fill=0.0)
        self.window_size = max(1, Int(self.world[].sample_rate / updates_per_second))
        self.count = 0

    @always_inline
    def next[n: SIMDLength, //](mut self, input: MFloat[n]) -> None:
        """Process the next sample of every channel.

        Parameters:
            n: The size of the input, which has to be `num_chans`. Inferred from the input.

        Args:
            input: The next input samples, one for each channel.
        """
        comptime assert Int(n) == Self.num_chans, "the input of RMSTracker needs to have num_chans channels"
        var squares = input * input
        for i in range(Self.num_chans):
            self.sums[i] += squares[i]
        self._advance()

    @always_inline
    def next(mut self, input: Array[Float64, Self.num_chans]) -> None:
        """Process the next sample of every channel.

        Args:
            input: The next input samples, one for each channel.
        """
        for i in range(Self.num_chans):
            self.sums[i] += input[i] * input[i]
        self._advance()

    @doc_hidden
    @always_inline
    def _advance(mut self) -> None:
        """Count one sample, and measure and send the RMS at the end of every window."""
        self.count += 1
        if self.count == self.window_size:
            for i in range(Self.num_chans):
                self.rms[i] = sqrt(self.sums[i] / Float64(self.window_size))
                self.sums[i] = 0.0
            self.m.send_floats("rms", self.rms)
            self.count = 0
