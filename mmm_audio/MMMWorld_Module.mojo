from std.python import PythonObject
import std.time
from std.collections import Set
from mmm_audio.Oscillators import OscBuffers
from mmm_audio.Windows_Module import Windows
from mmm_audio.Messenger_Module import MessengerManager, WorldIsMessagable
from mmm_audio.SincInterpolator_Module import SincInterpolator
from mmm_audio.constants import World
from std.memory.alloc import unsafe_alloc
from std.origin import MutUntrackedOrigin
from std.os import abort

struct Environment(Movable, Copyable):
    """The state that is shared by everything in the audio graph: the audio settings, the current input samples, the mouse position, the position in the audio block, the message queues, and the lookup tables for oscillators, windows and sinc interpolation.

    It is created by the audio engine. Users should access it through the functions of [MMMWorld](MMMWorld.md#struct-mmmworld).
    """
    var block_size: Int
    var num_in_chans: Int
    var num_out_chans: Int
    var sound_in: List[Float64]
    var screen_dims: List[Float64]  
    var mouse_x: Float64
    var mouse_y: Float64
    var block_state: Int
    var sample_count: Int
    var top_of_block: Bool
    var last_print_time: Float64
    var print_flag: Int
    var last_print_flag: Int
    var print_counter: UInt16

    var osc_buffers: OscBuffers
    var windows: Windows
    var messenger_manager: MessengerManager
    var out_messenger_manager: MessengerManager
    var sinc_interpolator: SincInterpolator[4, 14]
    var sinc_interpolator16: SincInterpolator[8, 15]

    def __init__(out self, block_size: Int = 64, num_in_chans: Int = 2, num_out_chans: Int = 2):
        """Initialize the Environment and compute its lookup tables.

        Args:
            block_size: The number of samples in an audio block.
            num_in_chans: The number of audio input channels.
            num_out_chans: The number of audio output channels.
        """
        self.block_size = block_size
        self.num_in_chans = num_in_chans
        self.num_out_chans = num_out_chans
        self.sound_in = [0.0 for _ in range(num_in_chans)]
        self.screen_dims = [800.0, 600.0]  # Default screen dimensions
        self.mouse_x = 0.0
        self.mouse_y = 0.0
        self.block_state = 0
        self.sample_count = 0
        self.top_of_block = True
        self.last_print_time = 0.0
        self.print_flag = 0
        self.last_print_flag = 0
        self.print_counter = 0

        self.osc_buffers = OscBuffers()
        self.windows = Windows()
        self.sinc_interpolator = SincInterpolator[4, 14]()
        self.sinc_interpolator16 = SincInterpolator[8, 15]()
        self.messenger_manager = MessengerManager()
        self.out_messenger_manager = MessengerManager()

struct MMMWorld(Movable, Copyable, WorldIsMessagable):
    """The MMMWorld struct holds global audio processing parameters and state.

    In pretty much all usage, don't edit this struct.
    """
    var sample_rate: Float64
    var sample_dur_seconds: Float64
    var environment_ptr: Optional[Pointer[mut=True, Environment, MutUntrackedOrigin]]

    def windows(self) -> ref[self.environment_ptr.value()[].windows] Windows:
        """Returns a reference to the Windows struct for accessing predefined windows.

        Returns:
            A reference to the Windows struct.
        """
        return self.environment_ptr.value()[].windows

    def sinc_interpolator(self) -> ref[self.environment_ptr.value()[].sinc_interpolator] SincInterpolator[4, 14]:
        """Returns a reference to the SincInterpolator struct for performing sinc interpolation.

        Returns:
            A reference to the SincInterpolator struct.
        """
        return self.environment_ptr.value()[].sinc_interpolator

    def sinc_interpolator16(self) -> ref[self.environment_ptr.value()[].sinc_interpolator16] SincInterpolator[8, 15]:
        """Returns a reference to the 16-tap SincInterpolator used by `Interp.sinc16`.

        Returns:
            A reference to the 16-tap SincInterpolator struct.
        """
        return self.environment_ptr.value()[].sinc_interpolator16

    def osc_buffers(self) -> ref[self.environment_ptr.value()[].osc_buffers] OscBuffers:
        """Returns a reference to the OscBuffers struct for accessing oscillator buffers.

        Returns:
            A reference to the OscBuffers struct.
        """
        return self.environment_ptr.value()[].osc_buffers

    def messenger_manager(self) -> ref[self.environment_ptr.value()[].messenger_manager] MessengerManager:
        """Returns a reference to the MessengerManager struct for managing messages.

        Returns:
            A reference to the MessengerManager struct.
        """
        return self.environment_ptr.value()[].messenger_manager

    def out_messenger_manager(self) -> ref[self.environment_ptr.value()[].out_messenger_manager] MessengerManager:
        """Returns a reference to the MessengerManager struct for sending messages.

        Returns:
            A reference to the MessengerManager struct.
        """
        return self.environment_ptr.value()[].out_messenger_manager

    def __init__(out self, sample_rate: Float64,
        environment_ptr: Optional[Pointer[mut=True, Environment, MutUntrackedOrigin]] = None,
        verbose: Bool = True,
    ):
        """Initializes the MMMWorld struct.

        Args:
            sample_rate: The audio sample rate.
            environment_ptr: A pointer to the Environment struct, which holds information about the current audio block and input buffers.
            verbose: Print the sample rate and whether the Environment is set. Plugins turn this off.
        """
        
        self.sample_rate = sample_rate
        self.sample_dur_seconds = 1.0 / sample_rate
        self.environment_ptr = environment_ptr

        if verbose:
            print("MMMWorld initialized with sample rate:", self.sample_rate)
            if self.environment_ptr != None:
                print("Environment pointer is set.")
            else:
                print("Environment pointer is not set.")


    @always_inline
    def mouse_x(self) -> Float64:
        """Returns the current mouse x position as a value between 0.0 and 1.0.
        
        Returns:
            The current mouse x position as a value between 0.0 and 1.0.
        """
        if self.environment_ptr:
            return self.environment_ptr.value()[].mouse_x
        
        print("Warning: Environment pointer is None. Returning default mouse_x value of 0.0.")
        return 0.0

    @always_inline
    def mouse_y(self) -> Float64:
        """Returns the current mouse y position as a value between 0.0 and 1.0.
        
        Returns:
            The current mouse y position as a value between 0.0 and 1.0.
        """
        if self.environment_ptr:
            return self.environment_ptr.value()[].mouse_y
        
        print("Warning: Environment pointer is None. Returning default mouse_y value of 0.0.")
        return 0.0

    def messenger_manager_ptr(self) -> MutPointer[MessengerManager, MutUntrackedOrigin]:
        """A pointer to the Environment's MessengerManager, for `Messenger` (see `WorldIsMessagable`).

        Returns:
            A pointer to the MessengerManager.
        """
        if not self.environment_ptr:
            abort("MMMWorld has no Environment, so a Messenger can't be created from it.")
        return MutPointer[MessengerManager, MutUntrackedOrigin](
            unsafe_from_address=Int(Pointer(to=self.environment_ptr.value()[].messenger_manager))
        )

    def out_messenger_manager_ptr(self) -> MutPointer[MessengerManager, MutUntrackedOrigin]:
        """A pointer to the Environment's MessengerManager, for `Messenger` (see `WorldIsMessagable`).

        Returns:
            A pointer to the MessengerManager.
        """
        if not self.environment_ptr:
            abort("MMMWorld has no Environment, so a Messenger can't be created from it.")
        return MutPointer[MessengerManager, MutUntrackedOrigin](
            unsafe_from_address=Int(Pointer(to=self.environment_ptr.value()[].out_messenger_manager))
        )


    def top_of_block_ptr(self) -> MutPointer[Bool, MutUntrackedOrigin]:
        """A pointer to the Environment's top-of-block flag, for `Messenger` (see `WorldIsMessagable`).

        Returns:
            A pointer to the flag.
        """
        if not self.environment_ptr:
            abort("MMMWorld has no Environment, so a Messenger can't be created from it.")
        return MutPointer[Bool, MutUntrackedOrigin](
            unsafe_from_address=Int(Pointer(to=self.environment_ptr.value()[].top_of_block))
        )

    @always_inline
    def top_of_block(self) -> Bool:
        """Returns true if the current sample is the first sample of the audio block.
        
        Returns:
            True if the current sample is the first sample of the audio block, false otherwise.
        """
        if self.environment_ptr:
            return self.environment_ptr.value()[].top_of_block

        print("Warning: Environment pointer is None. Returning default top_of_block value of False.")
        return False
    
    @always_inline
    def block_state(self) -> Int:
        """Returns the block state.
        
        Returns:
            An integer that increments by 1 at the start of each audio block. Resets to 0 after reaching 2^31 - 1.
        """
        if self.environment_ptr:
            return self.environment_ptr.value()[].block_state

        print("Warning: Environment pointer is None. Returning default block_state value of 0.")
        return 0

    @always_inline
    def sample_count(self) -> Int:
        """Returns the number of samples processed since the audio engine started. It increases by 1 every sample, so it can be used to tell whether something already happened during the current sample.

        Returns:
            The index of the current sample since the audio engine started, or -1 if there is no Environment.
        """
        if self.environment_ptr:
            return self.environment_ptr.value()[].sample_count
        return -1

    @always_inline
    def num_in_chans(self) -> Int:
        """Returns the number of input channels.
        
        Returns:
            The number of input channels.
        """
        if self.environment_ptr:
            return self.environment_ptr.value()[].num_in_chans

        print("Warning: Environment pointer is None. Returning default num_in_chans value of 0.")
        return 0

    @always_inline
    def num_out_chans(self) -> Int:
        """Returns the number of output channels.
        
        Returns:
            The number of output channels.
        """

        if self.environment_ptr:
            return self.environment_ptr.value()[].num_out_chans

        print("Warning: Environment pointer is None. Returning default num_out_chans value of 0.")
        return 0

    @always_inline
    def sound_in(self, chan: Int) -> Float64:
        """Returns the input sample value for a given channel.

        Args:
            chan: The input channel to read from. Must be less than num_in_chans.
        
        Returns:
            The input sample value for the given channel.
        """

        if self.environment_ptr:
            return self.environment_ptr.value()[].sound_in[chan]

        print("Warning: Environment pointer is None. Returning default sound_in value of 0.0.")
        return 0.0

    @always_inline
    def print[*Ts: Writable](self, *values: *Ts, n_blocks: UInt16 = 10, sep: StringSlice[ImmStaticOrigin] = " ", end: StringSlice[ImmStaticOrigin] = "\n") -> None:
        """Print values to the console at the top of the audio block every n_blocks.

        Parameters:
            Ts: Types of the values to print. Can be of any type that implements Mojo's `Writable` trait. This parameter is inferred by the values passed to the function. The user doesn't need to specify it.

        Args:
            values: Values to print. Can be of any type that implements Mojo's `Writable` trait. This is a "variadic" argument meaning that the user can pass in any number of values (not as a list, just as comma separated arguments).
            n_blocks: Number of audio blocks between prints. Must be specified using the keyword argument.
            sep: Separator string between values. Must be specified using the keyword argument.
            end: End string to print after all values. Must be specified using the keyword argument.
        """
        
        if self.environment_ptr:
            if self.environment_ptr.value()[].top_of_block and self.environment_ptr.value()[].print_counter % n_blocks == 0:
                comptime for i in range(values.__len__()):
                    print(values[i], end=sep if i < values.__len__() - 1 else end)
        else:
            print("Warning: Environment pointer is None. Cannot print values.")

    def create_subworld(self, times_ov_samp: TimesOversampling = TimesOversampling.none) -> Pointer[MMMWorld, MutUntrackedOrigin]:
        """Create another MMMWorld instance using a different TimesOversampling.

        This is mostly used to create an oversampled subworld with a higher sample rate based on the main world.

        Args:
            times_ov_samp: A [TimesOversampling](MMMWorld.md#struct-timesoversampling) struct to indicate times oversampling.

        Returns:
            A pointer to the newly created MMMWorld struct.
        """
        var new_world = unsafe_alloc[MMMWorld](1) 
        new_world.unsafe_write(MMMWorld(
            sample_rate=self.sample_rate * Float64(times_ov_samp.times), 
            environment_ptr = self.environment_ptr,
            verbose = False
        ))

        return new_world

@fieldwise_init
struct Interp(Equatable, ImplicitlyCopyable):
    """Interpolation types for use in various UGens.

    Specify an interpolation type by typing it explicitly.

    | Interpolation Type | Notes                                       |
    | ------------------ | ------------------------------------------- |
    | Interp.none        |                                             |
    | Interp.linear      |                                             |
    | Interp.quad        |                                             |
    | Interp.cubic       |                                             |
    | Interp.lagrange4   |                                             |
    | Interp.sinc        | 8-tap sinc |
    | Interp.sinc16      | 16-tap sinc. More accurate than `Interp.sinc` when reading at or near normal speed, such as Buffer playback, at about 40% more CPU. No better for oscillators, which read their wavetables much faster |
    
    """
    var _value: Int

    comptime none = Interp(0)
    comptime linear = Interp(1)
    comptime quad = Interp(2)
    comptime cubic = Interp(3)
    comptime lagrange4 = Interp(4)
    comptime sinc = Interp(5)
    comptime sinc16 = Interp(6)

    @doc_hidden
    def __eq__(self, other: Self) -> Bool:
        return self._value == other._value

    @doc_hidden
    def __ne__(self, other: Self) -> Bool:
        return not (self == other)

    def is_sinc(self) -> Bool:
        """Whether this is one of the sinc interpolation types, which need the previous read position.

        Returns:
            True for `Interp.sinc` and `Interp.sinc16`.
        """
        return self == Interp.sinc or self == Interp.sinc16

@fieldwise_init
struct WindowType(Equatable, ImplicitlyCopyable):
    """Window types for predefined windows found in world[].windows.

    Specify a window type by typing it explicitly.

    | Window Type         | 
    | ------------------- |
    | WindowType.none     | 
    | WindowType.rect     | 
    | WindowType.hann     | 
    | WindowType.hamming  | 
    | WindowType.blackman | 
    | WindowType.kaiser   | 
    | WindowType.sine     | 
    | WindowType.tri      | 
    | WindowType.pan2     | 
    | WindowType.gaussian | 
    | WindowType.user_defined |
    """

    var _value: Int

    comptime none = WindowType(0)
    comptime rect = WindowType(1)
    comptime hann = WindowType(2)
    comptime hamming = WindowType(3)
    comptime blackman = WindowType(4)
    comptime kaiser = WindowType(5)
    comptime sine = WindowType(6)
    comptime tri = WindowType(7)
    comptime pan2 = WindowType(8)
    comptime gaussian = WindowType(9)
    comptime user_defined = WindowType(10)

    @doc_hidden
    def __eq__(self, other: Self) -> Bool:
        return self._value == other._value

    @doc_hidden
    def __ne__(self, other: Self) -> Bool:
        return not (self == other)

@fieldwise_init
struct OscType(Equatable, ImplicitlyCopyable, Intable):
    """Oscillator types for selecting waveform types.

    Specify an oscillator type by typing it explicitly.
    For example, to specify a sine, one could use the number `0`, 
    but it is clearer to type `OscType.sine`.

    | Oscillator Type              | Value |
    | ---------------------------- | ----- |
    | OscType.sine                 | 0     |
    | OscType.triangle             | 1     |
    | OscType.saw                  | 2     |
    | OscType.square               | 3     |
    """
    var _value: Int

    comptime sine: OscType = OscType(0)
    comptime triangle: OscType = OscType(1)
    comptime saw: OscType = OscType(2)
    comptime square: OscType = OscType(3)

    @doc_hidden
    def __eq__(self, other: Self) -> Bool:
        return self._value == other._value

    @doc_hidden
    def __ne__(self, other: Self) -> Bool:
        return not (self == other)

    @doc_hidden
    def __int__(self) -> Int:
        return self._value

@fieldwise_init
struct TimesOversampling(Equatable, ImplicitlyCopyable):
    """The amount of oversampling used by a struct, passed as a parameter.

    Use one of the predefined values: `TimesOversampling.none` (no oversampling), `x2`, `x4`, `x8` or `x16`.
    """
    var times: Int

    comptime none = TimesOversampling(1)
    comptime x2 = TimesOversampling(2)
    comptime x4 = TimesOversampling(4)
    comptime x8 = TimesOversampling(8)
    comptime x16 = TimesOversampling(16)

    @doc_hidden
    def __eq__(self, other: Self) -> Bool:
        return self.times == other.times

    @doc_hidden
    def __ne__(self, other: Self) -> Bool:
        return not (self == other)

    @staticmethod
    def get_freq_mul(world: World, ov_samp: TimesOversampling) -> Float64:
        """Get the frequency multiplier for a given oversampling setting.
        
        Args:
            world: A pointer to the MMMWorld instance, used to access the sample rate.
            ov_samp: A TimesOversampling struct to use for computing the frequency multiplier.
        
        Returns:
            The frequency multiplier corresponding to the oversampling setting.
        """
        return (1.0 /  world[].sample_rate) / Float64(ov_samp.times)