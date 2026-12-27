"""Envelope generator module.

This module provides an envelope generator class that can create complex envelopes with multiple segments, curves, and looping capabilities.
"""

from mmm_audio.MMMWorld_Module import *
from mmm_audio.Oscillators import Sweep
from mmm_audio.BooleanTests import RisingBoolDetector, Changed
from mmm_audio.Buffer_Module import SIMDBuffer, Buffer
from mmm_audio.Oversampling import *
from mmm_audio.Filters import *
from mmm_audio.Delays import Delay
from mmm_audio.constants import *
from mmm_audio.functions import *

def env[win_type: WindowType = WindowType.none, interp: Interp = Interp.none](world: World, x: Float64, points: Span[Tuple[Float64, Float64], _], curve: Float64 = 1.0) -> Float64:
    """Creates an envelope by linearly mapping an input value `x` based on a series of input-output points. This is just a function, so it should be paired with a Line or Phasor UGen to create an envelope generator.

    The function takes a variable number of (input, output) pairs and linearly maps the input `x` to the corresponding output value based on which segment of the input range `x` falls into. If `x` is outside the range of the provided points, it will be clamped to the nearest segment.

    There are optional parameters and arguments for applying a curve to the segments. See below for some possibilities:

    ```
    env_points = Array[Tuple[Float64, Float64], 4][(0.0, 0.0), (0.01, 1.0), (0.9, 1.0), (1.0, 0.0)]
    env(world, x, env_points) # standard linear envelope
    env(world, x, env_points, curve=2.0) # exponential curve
    env(world, x, env_points, curve=0.5) # logarithmic curve
    env[win_type=WindowType.sine, interp=Interp.linear](world, x, env_points) # standard envelope with sine shaped edges
    ```

    Parameters:
        win_type: An optional WindowType that specifies if the output should be processed through a window function. Default is WindowType.none (no windowing). If a window type is specified, the output values in the points should be in the range [0, 1] as they will be treated as positions within the window.
        interp: An optional Interp that specifies the type of interpolation to use if win_type is not none. Default is Interp.none (no interpolation).

    Args:
        world: The World object, required if win_type is not none for window processing.
        x: The input value to be mapped.
        points: A variable number of (input, output) pairs that define the envelope. The first value is the input breakpoint, and the second value is the corresponding output value. The input breakpoints must be in ascending order.
        curve: A Float64 value that applies a curve to the interpolation between points. Uses lincurve internally, so 1 is linear, >1 is exponential, >0 and <1 is logarithmic (normalized_line**curve). When using a curve other than 1, the optional win_type will not be taken into account, as the curve will override the windowing effect.

    Returns:
        The mapped output value corresponding to the input `x`.
    """
    var length = len(points)
    if length < 2:
        return x
    
    # Handle cases where x is outside the range of provided points
    # var temp = points[0]
    if x <= points[0][0]:
        return points[0][1]
    if x >= points[length-1][0]:
        return points[length-1][1]

    # Find the segment that x falls into
    for i in range(length - 1):
        var x0, y0 = points[i]
        var x1, y1 = points[i + 1]
        if x0 <= x <= x1:
            # normalize x to the range [0, 1] for the segment
            if curve == 1.0:
                var x_scaled1 = ((x - x0) / (x1 - x0))
                comptime if win_type != WindowType.none:
                    x_scaled1 = win_read[win_type, interp](world, x_scaled1/2)
                return y0 + (y1 - y0) * x_scaled1
            else:
                return lincurve(x, x0, x1, y0, y1, curve)
            
            
    return points[length - 1][1]

struct EnvParams(Movable, Copyable):
    """Parameters for the Env class.

    This struct defines the parameters of an envelope. An instance of
    this struct is used internally in the `Env` struct. It is also used
    in other places in the library when appropriate.
    """

    var values: List[Float64]
    var times: List[Float64]
    var curves: List[Float64]
    var loop: Bool
    var time_warp: Float64

    def __init__(out self, values: List[Float64] = [0,1,0], times: List[Float64] = [1,1], curves: List[Float64] = [1], loop: Bool = False, time_warp: Float64 = 1.0):
        """Initialize EnvParams.

        Args:
            values: List of envelope values at each breakpoint.
            times: List of durations (in seconds) for each segment between adjacent breakpoints. This List should be one element shorter than the `values` List.
            curves: List of curve shapes for each segment. Positive values for convex "exponential" curves, negative for concave "logarithmic" curves. (if the output of the envelope is negative, the curve will be inverted).
            loop: Bool to indicate if the envelope should loop.
            time_warp: Time warp factor to speed up or slow down the envelope. Default is 1.0 meaning no warp. A value of 2.0 will make the envelop take twice as long to complete. A value of 0.5 will make the envelope take half as long to complete.
        """
        
        self.values = values.copy()  # Make a copy to avoid external modifications
        self.times = times.copy()
        self.curves = curves.copy()
        self.loop = loop
        self.time_warp = time_warp

struct Env(Movable, Copyable):
    """Envelope generator with an arbitrary number of segments."""

    var sweep: Sweep[1]  # Sweep for tracking time
    var rising_bool_detector: RisingBoolDetector[1]  # Track the last trigger state
    var is_active: Bool  # Flag to indicate if the envelope is active
    var _times: List[Float64]  # List of segment durations - this is a private variable. Don't touch it.
    var dur: Float64  # Total duration of the envelope
    var freq: Float64  # Frequency multiplier for the envelope
    var trig_point: Float64  # Point at which the asr envelope was triggered
    var params: EnvParams
    var eoc: Bool
    var world: World

    def __init__(out self, world: World):
        """Initialize the Env struct.

        Args:
            world: Pointer to the MMMWorld.
        """

        self.world = world
        self.sweep = Sweep(world)
        self.rising_bool_detector = RisingBoolDetector()  # Initialize rising bool detector
        self.is_active = False
        self._times = List[Float64]() 
        self.dur = 0.0  
        self.freq = 0.0
        self.trig_point = 0.0
        self.params = EnvParams()
        self.params.values=[0,1,0]
        self.params.times=[1,1]
        self.eoc = False
        self._reset_vals()

    @doc_hidden
    def _reset_vals(mut self):
        """Reset internal values."""

        if self._times.__len__() != (self.params.times.__len__() + 1):
            self._times.clear()
        while self._times.__len__() < (self.params.times.__len__() + 1):
            self._times.insert(0, 0.0)  # Ensure times list has the same length as the input times
        for i in range(self.params.times.__len__()):
            self._times[i+1] = self._times[i] + self.params.times[i]  # Copy values from input times

        self.dur = self._times[len(self._times) - 1]  # Set total duration to the last value in times
        if self.dur > 0.0:
            self.freq = 1.0 / self.dur
        else:
            self.freq = 0.0

    def next[win_type: WindowType = WindowType.none, interp: Interp = Interp.none](mut self, trig: Bool = True) -> Float64:
         """Generate the next envelope value. Uses the internal `params` struct for envelope parameters. See `EnvParams` for more details on the parameters. Uses an internal phasor to track the progression of the envelope, which is reset on each trigger.

        Parameters:
            win_type: Used to apply a window type to the envelope curves. Default is WindowType.none, which means linear ramps. See `WindowType` struct for available window types.
            interp: Interpolation type to apply to the window. Default is Interp.none, which means no interpolation. See `Interp` struct for available interpolation types.
        
        Args:
            trig: Trigger to start the envelope.
        
        Returns:
            The next envelope value.
        """
        var phase = 0.0
        self.eoc = False
        if not self.is_active:
            if self.rising_bool_detector.next(trig):
                self.sweep.phase = 0.0  # Reset phase on trigger
                self.is_active = True  # Start the envelope
                self._reset_vals()
            else:
                return self.params.values[0]
        else:
            if self.rising_bool_detector.next(trig):
                self.sweep.phase = 0.0  # Reset phase on trigger
                self._reset_vals()
            else:    
                phase = self.sweep.next(self.freq / self.params.time_warp)

        if self.params.loop and phase >= 1.0:  # Check if the envelope has completed
            self.sweep.phase = 0.0  # Reset phase for looping
            phase = 0.0
            self.eoc = True
        elif not self.params.loop and phase >= 1.0:
            self.eoc = True
            if self.params.values[len(self.params.values) - 1] == self.params.values[0]:
                self.is_active = False  # Stop the envelope if not looping and last value is the same as first
                return self.params.values[0]  # Return the first value if not looping
            else:
                return self.params.values[len(self.params.values) - 1]  # Return the last value if not looping

        var env = self._apply_phase(phase)
        comptime if win_type != WindowType.none:
            env *= win_read[win_type, interp](self.world, env*0.5)
        
        return env

    def next[win_type: WindowType = WindowType.none, interp: Interp = Interp.linear](mut self, trig: Bool, phase: MFloat[1]) -> MFloat[1]:
        """Generate the next envelope value with a provided phase rather than using the internal phasor. Works well with a Line UGen. Uses the internal `params` struct for envelope parameters. See `EnvParams` for more details on the parameters.

        Parameters:
            win_type: Used to apply a window type to the envelope curves. Default is WindowType.none, which means linear ramps. See `WindowType` struct for available window types.
            interp: Interpolation type to apply to the window. Default is Interp.linear. See `Interp` struct for available interpolation types.

        Args:
            trig: Trigger to start the envelope.
            phase: The current phase of the envelope, between 0 and 1. This allows the user to control the progression of the envelope externally rather than using the internal phasor.
        
        Returns:
            The envelope value at the specified phase.
        """
        if self.rising_bool_detector.next(trig):
            self._reset_vals()
        if phase >= 1.0:
            return self.params.values[self.params.values.__len__() - 1]
            
        var env = self._apply_phase(phase)

        comptime if win_type != WindowType.none:
            env *= win_read[win_type, interp](self.world, env*0.5)
        
        return env

    @doc_hidden
    def _apply_phase(mut self, phase: MFloat[1]) -> MFloat[1]:
        var segment = 0
        var phase2 = phase * self.dur
        while segment < len(self._times) - 1 and phase2 >= self._times[segment + 1]:
            segment += 1

        # by the above logic, segment should never be able to be the last index of times or values 
        var out = lincurve(phase2, self._times[segment], self._times[segment + 1], self.params.values[segment], self.params.values[segment + 1], self.params.curves[segment % len(self.params.curves)])
        return out

    def get_phase(self) -> Float64:
        """Get the current phase of the envelope.

        Returns:
            The current envelope phase, clamped to the range 0 to 1.
        """
        return clip(self.sweep.phase, 0.0, 1.0)

    @staticmethod
    def get_env_buffer[num_chans: SIMDLength = 1, win_type: WindowType = WindowType.none, interp: Interp = Interp.linear](world: World, size: Int, *env_defs: EnvParams) -> SIMDBuffer[num_chans]:
        """Get a SIMDBuffer of envelope values.

        Parameters:
            num_chans: Number of SIMD channels in the output buffer.
            win_type: A WindowType to apply to the envelope. See [WindowType](MMMMAudio.md#struct-windowtype) struct for available window types.
            interp: Interpolation mode used when reading the window. See [Interp](MMMMAudio.md#struct-interp) struct for available interpolation types.

        Args:
            world: Pointer to the MMMWorld.
            size: Size of the output table.
            env_defs: One or more EnvParams structs defining the envelope parameters to generate the table from.

        Returns:
            A SIMDBuffer containing `num_chans` of envelope values.
        """
        var env = Env(world)
        var buffer = SIMDBuffer[num_chans].zeros(size)
        print(env_defs.__len__())
        for i in range(min(env_defs.__len__(), num_chans)):
            print(i)
            env.params = env_defs[i].copy()
            
            for j in range(size):
                var phase = Float64(j) / Float64(size - 1)
                buffer.data[j][i] = env.next[win_type, interp](True, phase)
        return buffer^

def win_read[window_type: WindowType = WindowType.sine, interp: Interp = Interp.none](world: World, phase: MFloat[1]) -> MFloat[1]:
    """Reads a window function from MMMWorld's default Window by indexing into it with the provided phase.

    Parameters:
        window_type: The type of window to look up. See `WindowType` struct for available window types.
        interp: Interpolation type to apply to the window. Default is Interp.none, which means no interpolation. See `Interp` struct for available interpolation types.

    Args:
        world: Pointer to the MMMWorld.
        phase: The current phase of the window, between 0 and 1.

    Returns:
        The window value at the specified phase.
    """
    var val = world[].windows().at_phase[window_type=window_type, interp=interp](world, phase)
    return val

def buf_read[num_chans: SIMDLength, interp: Interp = Interp.linear, bWrap: Bool = True](world: World, env_buffer: SIMDBuffer[num_chans], phase: MFloat[1], prev_phase: MFloat[1] = 0.0) -> MFloat[num_chans]:
    """Reads a buffer by indexing into it with the provided phase.

    Parameters:
        num_chans: Number of SIMD channels stored in the buffer.
        interp: Interpolation mode used for buffer lookup. See [Interp](MMMMAudio.md#struct-interp) struct for available interpolation types.
        bWrap: Whether the read should wrap around the buffer edges.

    Args:
        world: Pointer to the MMMWorld.
        env_buffer: The buffer containing the envelope values.
        phase: The phase at which to read the buffer, between 0 and 1.
        prev_phase: The previous phase, used for sinc interpolation. Otherwise, this argument can be ignored.

    Returns:
        The envelope value at the specified phase.
    """
    comptime if interp.is_sinc():
        var val = env_buffer.at_phase[interp=interp,bWrap=bWrap](world, phase, prev_phase)
        return val
    else:
        var val = env_buffer.at_phase[interp=interp,bWrap=bWrap](world, phase, 0.0)
        return val

# min_env is just a function, not a struct
def min_env[win_type: WindowType = WindowType.none, interp: Interp = Interp.none](world: World, phase: MFloat[1] = 0.0, ramp_amount: MFloat[1] = 0.01) -> MFloat[1]:
    """Simple envelope.

    Envelope that creates a simple trapezoidal envelope with linear ramps. The attack and release ramps are determined by the `ramp_amount` parameter.

    Parameters:
        win_type: Used to apply a window type to the envelope curves. Default is WindowType.none, which means linear ramps. See `WindowType` struct for available window types.
        interp: Interpolation type to apply to the window. Default is Interp.none, which means no interpolation. See `Interp` struct for available interpolation types.

    Args:
        world: Pointer to the MMMWorld.
        phase: Current env position between 0 (beginning) and 1 (end).
        ramp_amount: Duration of the attack and release ramps as a proportion of the total envelope duration. Values between 0 and 0.5.

    Returns:
        Envelope value at the current ramp position.
    """
    var r_a2 = clip(ramp_amount, 0.0, 0.5)
    var env: MFloat[1]
    if phase < r_a2:
        env = phase / r_a2
    elif phase > (1.0 - r_a2):
        env = (1.0 - phase) / r_a2
    else:
        env = 1.0

    comptime if win_type != WindowType.none:
        env *= win_read[win_type, interp](world, env/2.)

    return env

struct ASREnv(Movable, Copyable):
    """Simple ASR envelope generator."""
    var sweep: Sweep[1] 
    var bool_changed: Changed[Bool]  # To detect changes in the gate signal
    var freq: Float64 
    var is_active: Bool
    var eoc: Bool
    var eoc_rbd: RisingBoolDetector[1]
    var world: World

    def __init__(out self, world: World):
        """Initialize the ASREnv struct.
        
        Args:
            world: Pointer to the MMMWorld.
        """
        self.sweep = Sweep(world)
        self.bool_changed = Changed(False)  # Initialize with False
        self.freq = 0.0  
        self.is_active = False
        self.eoc = False  # End of Cycle flag
        self.eoc_rbd = RisingBoolDetector() 
        self.world = world

    def next[win_type: WindowType = WindowType.none, interp: Interp = Interp.none](mut self, attack: Float64, sustain: Float64, release: Float64, gate: Bool, curve: MFloat[2] = 1) -> Float64:
        """Simple ASR envelope generator.
        
        Parameters:
            win_type: Used to apply a window type to the envelope curves. Default is WindowType.none, which means linear ramps. See `WindowType` struct for available window types.
            interp: Interpolation type to apply to the window. Default is Interp.none. See `Interp` struct for available interpolation types.

        Args:
            attack: Attack time in seconds.
            sustain: Sustain level (0 to 1).
            release: Release time in seconds.
            gate: Gate signal (True or False).
            curve: Can pass a Float64 for equivalent curve on rise and fall or MFloat[2] for different rise and fall curve. Curve values greater than 1.0 will create an exponential curve, while values between 0 and 1.0 will create a logarithmic curve. 1.0 is linear.

        Returns:
            The current ASR envelope value.
        """

        if self.bool_changed.next(gate):
            if gate:
                self.is_active = True
                self.freq = 1.0 / attack
            else:
                self.freq = -1.0 / release

        _ = self.sweep.next(self.freq, gate)
        
        self.sweep.phase = clip(self.sweep.phase, 0.0, 1.0)
        self.is_active = self.sweep.phase > 0.0 or gate
        self.eoc = self.eoc_rbd.next(not self.is_active)

        var ramp: MFloat[1]
        if gate:
            ramp = lincurve(self.sweep.phase, 0.0, 1.0, 0.0, 1.0, curve[0])
        else:
            ramp = lincurve(self.sweep.phase, 0.0, 1.0, 0.0, 1.0, curve[1])

        comptime if win_type != WindowType.none:
            ramp *= win_read[win_type, interp](self.world, ramp*0.5)

        return ramp * sustain

struct ADSREnv(Movable, Copyable, PolyReset):
    """Gated attack / decay / sustain / release envelope generator.

    The gate can be reopened at any point, including part way through a release. The attack
    then starts from wherever the envelope currently sits rather than jumping to zero, so
    retriggering does not click.
    """

    var sweep: Sweep[1]
    var gate_changed: Changed[Bool]
    var stage: Int
    var value: Float64
    var segment_start: Float64
    var is_active: Bool
    """True from the moment the gate opens until the release has finished."""
    var eoc: Bool
    """End of cycle: True for the single sample on which the release completes."""
    var eoc_rbd: RisingBoolDetector[1]
    var world: World

    comptime idle = 0
    comptime attacking = 1
    comptime decaying = 2
    comptime sustaining = 3
    comptime releasing = 4

    def __init__(out self, world: World):
        """Initialize the ADSREnv struct.

        Args:
            world: Pointer to the MMMWorld.
        """
        self.sweep = Sweep(world)
        self.gate_changed = Changed(False)
        self.stage = Self.idle
        self.value = 0.0
        self.segment_start = 0.0
        self.is_active = False
        self.eoc = False
        self.eoc_rbd = RisingBoolDetector()
        self.world = world

    def reset(mut self):
        """Return to rest, so a recycled polyphony voice does not inherit the last note."""
        self.stage = Self.idle
        self.value = 0.0
        self.segment_start = 0.0
        self.is_active = False
        self.eoc = False
        self.sweep.phase = 0.0

    @doc_hidden
    @always_inline
    def _segment[
        win_type: WindowType = WindowType.none, interp: Interp = Interp.none
    ](mut self, seconds: Float64, curve: Float64) -> Float64:
        """Advance the current segment and return its progress, 0 to 1, after shaping."""
        # A segment of zero seconds runs the phase far past 1 in a single sample, which the
        # clip below turns into an immediate arrival rather than a divide by zero.
        _ = self.sweep.next(1.0 / max(seconds, 1e-9))
        self.sweep.phase = clip(self.sweep.phase, 0.0, 1.0)
        var ramp = lincurve(self.sweep.phase, 0.0, 1.0, 0.0, 1.0, curve)
        comptime if win_type != WindowType.none:
            ramp *= win_read[win_type, interp](self.world, ramp * 0.5)
        return ramp

    def next[
        win_type: WindowType = WindowType.none, interp: Interp = Interp.none
    ](
        mut self,
        attack: Float64,
        decay: Float64,
        sustain: Float64,
        release: Float64,
        gate: Bool,
        curve: MFloat[2] = 1,
    ) -> Float64:
        """Advance the envelope one sample.

        Parameters:
            win_type: Used to apply a window type to the envelope curves. Default is WindowType.none, which means linear ramps. See `WindowType` struct for available window types.
            interp: Interpolation type to apply to the window. Default is Interp.none. See `Interp` struct for available interpolation types.

        Args:
            attack: Attack time in seconds, from the current value up to full.
            decay: Decay time in seconds, from full down to the sustain level.
            sustain: Sustain level (0 to 1), held for as long as the gate is open.
            release: Release time in seconds, from the current value down to zero.
            gate: Gate signal. True holds the note, False releases it.
            curve: Can pass a Float64 for equivalent curve on rise and fall or MFloat[2] for different rise and fall curve. Curve values greater than 1.0 will create an exponential curve, while values between 0 and 1.0 will create a logarithmic curve. 1.0 is linear.

        Returns:
            The current envelope value, 0 to 1.
        """
        # The stage has to be tracked explicitly. Inferring it from the value does not work:
        # as soon as the decay drops below full it would look like an unfinished attack.
        if self.gate_changed.next(gate):
            self.sweep.phase = 0.0
            self.segment_start = self.value
            if gate:
                self.stage = Self.attacking
                self.is_active = True
            else:
                self.stage = Self.releasing

        var level = clip(sustain, 0.0, 1.0)

        if self.stage == Self.attacking:
            var shaped = self._segment[win_type, interp](attack, curve[0])
            self.value = self.segment_start + (1.0 - self.segment_start) * shaped
            if self.sweep.phase >= 1.0:
                self.value = 1.0
                self.segment_start = 1.0
                self.sweep.phase = 0.0
                self.stage = Self.decaying

        elif self.stage == Self.decaying:
            var shaped = self._segment[win_type, interp](decay, curve[1])
            self.value = self.segment_start + (level - self.segment_start) * shaped
            if self.sweep.phase >= 1.0:
                self.value = level
                self.stage = Self.sustaining

        elif self.stage == Self.sustaining:
            self.value = level

        elif self.stage == Self.releasing:
            var shaped = self._segment[win_type, interp](release, curve[1])
            self.value = self.segment_start * (1.0 - shaped)
            if self.sweep.phase >= 1.0:
                self.value = 0.0
                self.stage = Self.idle
                self.is_active = False

        self.eoc = self.eoc_rbd.next(not self.is_active)
        return self.value


struct Compressor[num_chans: SIMDLength, ov_samp: TimesOversampling = TimesOversampling.none, filter_type: OversamplingFilter = OversamplingFilter.iir](Movable, Copyable):
    """Compressor from Nathan Ho's [Negative Compression web post](https://nathan.ho.name/posts/negative-compression/).
    
    Parameters:
        num_chans: Number of channels of input/output.
        ov_samp: TimesOversampling factor for oversampling the input signal before compression.
        filter_type: [OversamplingFilter](Oversampling.md#struct-oversamplingfilter) type for the oversampling filter, used only when `ov_samp` is not `none`. Default is IIR, which adds only a few samples of latency but delays high frequencies more than low ones. FIR delays every frequency by the same amount, so use it when the compressed signal is mixed back with the original, as in parallel compression. Going up and back down, the FIR adds 44.5 samples at x2, 50.75 at x4, 53.375 at x8 and 54.4375 at x16 at 48 kHz and above, and more below 48 kHz (80.5 at x2 at 44.1 kHz). The latency is always fractional, so a dry signal needs an accurate fractional delay to line up in the treble. [ParallelCompressor](Envelopes.md#struct-parallelcompressor) handles this for you.
    """

    var amp: Amplitude[Self.num_chans]
    var lag: LagUD[1]
    var denom: Float64
    var sidechain: MFloat[1]
    var changed: Changed[MFloat[1]]
    var changed2: Changed[MFloat[1]]

    var upsampler: Upsampler[Self.num_chans, Self.ov_samp, Self.filter_type]
    var downsampler: Downsampler[Self.num_chans, Self.ov_samp, Self.filter_type]

    def __init__(out self, world: World):
        """Initialize the Compressor struct.

        Args:
            world: Pointer to the MMMWorld.
        """
        self.amp = Amplitude[Self.num_chans](world)
        
        self.lag = LagUD[1](world)
        self.lag.sample_rate = world[].sample_rate * Float64(Self.ov_samp.times)

        self.denom = sqrt(Float64(Self.num_chans))
        self.sidechain = 1.0

        self.changed = Changed(0.01)
        self.changed2 = Changed(0.1)

        self.lag.set_lag_times(0.01, 0.1)
        # amp runs at the oversampled rate, but calculates its times for the world's sample rate
        self.amp.set_params(0.001 * Float64(Self.ov_samp.times), 0.01 * Float64(Self.ov_samp.times))

        self.upsampler = Upsampler[Self.num_chans, Self.ov_samp, Self.filter_type](world)
        self.downsampler = Downsampler[Self.num_chans, Self.ov_samp, Self.filter_type](world)

    def get_latency(self) -> Float64:
        """How far the output lags the input with the FIR filter, the same at every frequency: the Upsampler's and the Downsampler's latency added together. Delay a dry signal by this much to line it up with the compressed one. Only available with `OversamplingFilter.fir`, since the IIR's delay depends on frequency (see [OversamplingFilter](Oversampling.md#struct-oversamplingfilter)).

        Returns:
            The delay in samples at the base sample rate. It is fractional (e.g. 50.75 at x4), and is 0 when `ov_samp` is `none`.
        """
        comptime assert Self.filter_type == OversamplingFilter.fir, "Compressor.get_latency() is only available with OversamplingFilter.fir"
        return self.upsampler.get_latency() + self.downsampler.get_latency()

    def next(mut self, input: MFloat[Self.num_chans], threshold: MFloat[1] = -20.0, ratio: MFloat[1] = 4.0, attack: MFloat[1] = 0.01, release: MFloat[1] = 0.1, knee_width: MFloat[1] = 0.0) -> MFloat[Self.num_chans]:
        """Returns the compressed signal, which is the original signal multiplied by the negative compression gain.
        
        Args:
            input: MFloat[Self.num_chans] audio signal to be compressed.
            threshold: MFloat[1] threshold in dBFS above which compression occurs.
            ratio: MFloat[1] compression ratio. For example, a ratio of 4.0 means that for every 4 dB the input signal exceeds the threshold, the output will only exceed the threshold by 1 dB.
            attack: MFloat[1] attack time in seconds for the compressor's envelope follower.
            release: MFloat[1] release time in seconds for the compressor's envelope follower.
            knee_width: MFloat[1] width of the knee in dB. A value of 0 means a hard knee, while higher values create a softer knee N/2 decibels around the threshold.
        
        Returns:
            MFloat[Self.num_chans] compressed audio signal, which is the original signal multiplied by the negative compression gain.
        """

        comptime if Self.ov_samp == TimesOversampling.none:
            var gain = self.next_neg_comp(input, threshold, ratio, attack, release, knee_width)
            return input * gain
        else:
            var x2: MFloat[Self.num_chans]
            var y: MFloat[Self.num_chans]
            comptime for i in range(Self.ov_samp.times):
                # upsample the input
                x2 = self.upsampler.next(input, i)
                y = self.next_neg_comp(x2, threshold, ratio, attack, release, knee_width) * x2
                self.downsampler.add_sample(y)
            return self.downsampler.get_sample()

    def next_neg_comp(mut self, input: MFloat[Self.num_chans], threshold: MFloat[1] = -20.0, ratio: MFloat[1] = 4.0, attack: MFloat[1] = 0.01, release: MFloat[1] = 0.1, knee_width: MFloat[1] = 0.0) -> MFloat[1]:
        """Returns the negative compression gain (in amplitude units, not dB) for the input signal, which can be multiplied with the original signal or used as a sidechain.
        
        Args:
            input: MFloat[Self.num_chans] audio signal to be compressed.
            threshold: MFloat[1] threshold in dBFS above which compression occurs.
            ratio: MFloat[1] compression ratio. For example, a ratio of 4.0 means that for every 4 dB the input signal exceeds the threshold, the output will only exceed the threshold by 1 dB.
            attack: MFloat[1] attack time in seconds for the compressor's envelope follower.
            release: MFloat[1] release time in seconds for the compressor's envelope follower.
            knee_width: MFloat[1] width of the knee in dB. A value of 0 means a hard knee, while higher values create a softer knee N/2 decibels around the threshold.

        Returns:
            MFloat[1] negative compression gain in amplitude units, which can be multiplied with the original signal or used as a sidechain.
        """

        var ratio2 = max(ratio, 1.0)  # Ensure ratio is at least 1:1

        var c1 = self.changed.next(attack)
        var c2 = self.changed2.next(release)
        if c1 or c2:
            self.lag.set_lag_times(release, attack) # backwards because gain reduction is 1 when there is no gain reduction so the attack goes down and the release goes up

        var amp = self.amp.next(input).reduce_add() / self.denom
        var amp_db = ampdb(max(amp, dbamp(MFloat[1](-100.0)))) 
        var val = amp_db - threshold

        var gain_reduction: Float64
        if val <= -knee_width / 2:
            gain_reduction = 0.0
        elif val >= knee_width / 2:
            gain_reduction = val * (1.0 / ratio2 - 1)
        else:
            gain_reduction = (1.0 / ratio2 - 1) * (val + knee_width / 2) ** 2 / (2 * knee_width)
        self.sidechain = dbamp(self.lag.next(gain_reduction))

        return self.sidechain
    
struct ParallelCompressor[num_chans: SIMDLength, ov_samp: TimesOversampling = TimesOversampling.none](Movable, Copyable):
    """A parallel compressor: a [Compressor](Envelopes.md#struct-compressor) mixed with the uncompressed signal. When oversampling, the compressor uses the linear-phase FIR filter and the dry signal is delayed by the compressor's latency, so the two line up at every frequency and sum without comb filtering.

    Parameters:
        num_chans: Number of channels of input/output.
        ov_samp: TimesOversampling factor for oversampling the input signal before compression.
    """

    var compressor: Compressor[Self.num_chans, Self.ov_samp, OversamplingFilter.fir]
    var pad: Delay[Self.num_chans, Interp.none]
    var pad_samps: Int
    """Delay at the high rate, from 1 to `ov_samp.times` samples, that makes the compressed path's latency a whole number of base-rate samples."""
    var dry: Delay[Self.num_chans, Interp.none]
    var latency: Int

    def __init__(out self, world: World):
        """Initialize the ParallelCompressor struct.

        Args:
            world: Pointer to the MMMWorld.
        """
        self.compressor = Compressor[Self.num_chans, Self.ov_samp, OversamplingFilter.fir](world)
        # the FIR latency is a whole number of high-rate samples, so padding by the remainder
        # of a base-rate sample makes it a whole number of base-rate samples
        var times = Self.ov_samp.times
        var latency_hi = Int(round(self.compressor.get_latency() * Float64(times)))
        self.pad_samps = times - latency_hi % times
        self.latency = (latency_hi + self.pad_samps) // times
        self.pad = Delay[Self.num_chans, Interp.none](world, max_delay_samples=times + 1)
        self.dry = Delay[Self.num_chans, Interp.none](world, max_delay_samples=self.latency + 1)

    def get_latency(self) -> Int:
        """How far the output lags the input. Both the compressed and the dry signal are delayed by this much.

        Returns:
            The delay in samples at the base sample rate, 0 when `ov_samp` is `none`.
        """
        comptime if Self.ov_samp == TimesOversampling.none:
            return 0
        return self.latency

    def next(mut self, input: MFloat[Self.num_chans], threshold: MFloat[1] = -20.0, ratio: MFloat[1] = 4.0, attack: MFloat[1] = 0.01, release: MFloat[1] = 0.1, knee_width: MFloat[1] = 0.0, dry_gain: MFloat[1] = 1.0, compressed_gain: MFloat[1] = 1.0) -> MFloat[Self.num_chans]:
        """Returns the dry signal plus the compressed signal, each scaled by its gain.

        Args:
            input: MFloat[Self.num_chans] audio signal to be compressed.
            threshold: MFloat[1] threshold in dBFS above which compression occurs.
            ratio: MFloat[1] compression ratio. For example, a ratio of 4.0 means that for every 4 dB the input signal exceeds the threshold, the output will only exceed the threshold by 1 dB.
            attack: MFloat[1] attack time in seconds for the compressor's envelope follower.
            release: MFloat[1] release time in seconds for the compressor's envelope follower.
            knee_width: MFloat[1] width of the knee in dB. A value of 0 means a hard knee, while higher values create a softer knee N/2 decibels around the threshold.
            dry_gain: MFloat[1] gain (in amplitude units) of the uncompressed signal.
            compressed_gain: MFloat[1] gain (in amplitude units) of the compressed signal.

        Returns:
            MFloat[Self.num_chans] mix of the dry and compressed signals.
        """
        comptime if Self.ov_samp == TimesOversampling.none:
            var gain = self.compressor.next_neg_comp(input, threshold, ratio, attack, release, knee_width)
            return input * dry_gain + input * gain * compressed_gain
        else:
            # Compressor.next(), with the padding delay after upsampling
            comptime for i in range(Self.ov_samp.times):
                var x2 = self.pad.next(self.compressor.upsampler.next(input, i), MInt[Self.num_chans](self.pad_samps))
                var y = self.compressor.next_neg_comp(x2, threshold, ratio, attack, release, knee_width) * x2
                self.compressor.downsampler.add_sample(y)
            var compressed = self.compressor.downsampler.get_sample()
            var dry = self.dry.next(input, MInt[Self.num_chans](self.latency))
            return dry * dry_gain + compressed * compressed_gain
