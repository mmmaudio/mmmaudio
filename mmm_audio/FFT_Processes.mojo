from mmm_audio.constants import *
from mmm_audio.ComplexFFTProcess_Module import ComplexFFTProcessable, ComplexFFTProcess
from mmm_audio.FFTProcess_Module import FFTProcessable, FFTProcessor, FFTProcess
from mmm_audio.Delays import Delay
from mmm_audio.MMMWorld_Module import WindowType, Interp
from std.complex import ComplexSIMD
from std.math import cos, sin

struct HilbertWindow(ComplexFFTProcessable):
    """A window for the Hilbert transform process."""
    var m: Messenger
    var radians: Float64
    var window_size: Int

    def __init__(out self, world: World, window_size: Int):
        """Initialize the HilbertWindow.

        Args:
            world: Pointer to the MMMWorld instance.
            window_size: The size of the FFT window in samples.
        """
        self.m = Messenger(world)
        self.radians = pi_over2
        self.window_size = window_size

    def get_messages(mut self) -> None:
        """Does nothing, as HilbertWindow has no messages to receive. The angle is set by `Hilbert.next`."""
        pass

    def next_frame(mut self, mut complex: List[ComplexSIMD[DType.float64, 1]]) -> None:
        """Rotate the phase of every bin by `radians`. The DC and Nyquist bins are set to 0.

        Args:
            complex: The complex frequency bins of the FFT, changed in place.
        """
        complex[0] *= ComplexSIMD[DType.float64, 1](0.0, 0.0)
        complex[self.window_size//2] *= ComplexSIMD[DType.float64, 1](0.0, 0.0)

        for i in range(1, self.window_size//2):
            complex[i] *= ComplexSIMD[DType.float64, 1](cos(self.radians), sin(self.radians))

struct Hilbert[window_type: WindowType = WindowType.sine](Movable, Copyable):
    """A Hilbert transform process with a windowed input signal.
    
    Parameters:
        window_type: The type of window to apply to the input signal. Default is WindowType.sine.
    """
    var world: World
    var hilbert: ComplexFFTProcess[HilbertWindow,True,Self.window_type,Self.window_type]
    var window_size: Int
    var hop_size: Int
    var delay: Delay[1, Interp.none]
    var delay_time: MFloat[]

    def __init__(out self, window_size: Int, hop_size: Int, world: World):
        """Initialize the Hilbert transform.

        Args:
            window_size: The size of the FFT window in samples. This has to be a power of 2.
            hop_size: The number of samples between FFT windows.
            world: Pointer to the MMMWorld instance.
        """
        self.world = world
        self.window_size = window_size
        self.hop_size = hop_size
        self.delay_time = Float64(self.window_size)/self.world[].sample_rate

        self.delay = Delay[1, Interp.none](self.world, Int(self.window_size))

        self.hilbert = ComplexFFTProcess[
                HilbertWindow,
                True,
                Self.window_type,
                Self.window_type
            ](self.world,HilbertWindow(self.world, self.window_size), self.window_size, self.hop_size)

    def next(mut self, input: MFloat[1], radians: Float64) -> Tuple[Float64, Float64]:
        """Process one sample through the Hilbert transform.
        
        Args:
            input: The input sample to process.
            radians: The angle in radians to rotate the Hilbert transform output by.

        Returns:
            The delayed dry sample and the Hilbert-transformed output sample.
        """
        self.hilbert.buffered_process.process.process.radians = radians
        var o = self.hilbert.next(input)
        var delayed: Float64 = self.delay.next(input, MInt[1](self.window_size))
        return Tuple(delayed, o)

struct SpectralFreezeWindow[window_size: Int](FFTProcessable):
    """A stereo spectral freeze, to be used as the process of an [FFTProcess](FFTProcess.md/#struct-fftprocess).

    While `frozen` is False, the audio passes through unchanged. While `frozen` is True, the magnitudes of the last window before the freeze are repeated, and the phases keep advancing at the rate they had at that moment.

    Parameters:
        window_size: The size of the FFT window in samples. This has to be a power of 2.
    """
    var world: World
    var stored_mags: List[MFloat[2]]
    var prev_phases: List[MFloat[2]]
    var diff_phases: List[MFloat[2]]
    var mono_mags: List[Float64]
    var frozen: Bool
    
    def __init__(out self, world: World):
        """Initialize the SpectralFreezeWindow. It starts out not frozen.

        Args:
            world: Pointer to the MMMWorld instance.
        """
        self.world = world
        self.prev_phases = [MFloat[2](0.0) for _ in range(Self.window_size)]
        self.diff_phases = [MFloat[2](0.0) for _ in range(Self.window_size)]
        self.stored_mags = [MFloat[2](0.0) for _ in range(Self.window_size)]
        self.mono_mags = [0.0 for _ in range(Self.window_size)]
        self.frozen = False

    def next_stereo_frame(mut self, mut mags: List[MFloat[2]], mut phases: List[MFloat[2]]) -> None:
        """Store the current frame, or replace it with the stored one if `frozen` is True.

        Args:
            mags: The magnitudes of the left and right channels, changed in place.
            phases: The phases of the left and right channels, changed in place.
        """
        for i in range(Self.window_size//2):
            self.mono_mags[i] = (mags[i][0] + mags[i][1])

        if not self.frozen:
            for i in range(Self.window_size//2 + 1):
                self.diff_phases[i] = phases[i]-self.prev_phases[i]
                self.prev_phases[i] = phases[i]
                self.stored_mags[i] = mags[i]
        else:
            for i in range(Self.window_size//2 + 1):
                self.prev_phases[i] = self.prev_phases[i] + self.diff_phases[i]
                phases[i] = self.prev_phases[i]
                
            mags = self.stored_mags.copy()

@doc_hidden
struct SpectrogramWindow[window_size: Int](FFTProcessable):
    """The process inside of `Spectrogram`. Sends the magnitudes of every FFT window to Python.
    
    Parameters:
        window_size: The size of the FFT window in samples. This has to be a power of 2.
    """
    var world: World
    var m: Messenger

    def __init__(out self, world: World):
        self.world = world
        self.m = Messenger(self.world)

    def get_messages(mut self) -> None:
        pass

    def set_namespace(mut self, namespace: String) -> None:
        self.m.namespace = namespace

    def next_frame(mut self, mut mags: List[MFloat[1]], mut phases: List[MFloat[1]]) -> None:
        self.m.send_floats("mags", mags)

struct Spectrogram[window_size: Int = 1024](Movable, Copyable):
    """Sends the FFT magnitudes of a signal to Python at a specified rate. This only analyzes the signal, so it doesn't output any audio.

    Python receives the `window_size // 2 + 1` magnitudes of every window as one list keyed to "namespace.mags". To display them, make a `SpectrogramView` (in mmm_python/GUI.py) with the same namespace and `windows_per_second`, as in examples/SpectrogramExample.py. Otherwise, use `MMMAudio.register_response_callback`.

    Parameters:
        window_size: The size of the FFT window in samples. This has to be a power of 2. Larger windows are more precise in frequency, but less precise in time.
    """
    var world: World
    var spectrogram_win: FFTProcess[SpectrogramWindow[Self.window_size],ifft=False,input_window_shape=WindowType.hann,output_window_shape=WindowType.hann]

    def __init__(out self, world: World, namespace: String, windows_per_second: Float64 = 100.0):
        """Initialize the Spectrogram.

        Args:
            world: A pointer to the MMMWorld.
            namespace: The namespace for the messages sent to Python, which are received as "namespace.mags".
            windows_per_second: How many FFT windows to analyze and send to Python every second. This is rounded to a whole number of samples between windows. If that is more than `window_size`, the samples in between are not analyzed.
        """
        self.world = world
        var hop_size = max(1, Int(self.world[].sample_rate / windows_per_second))
        self.spectrogram_win = FFTProcess[
                SpectrogramWindow[Self.window_size],
                ifft=False,
                input_window_shape=WindowType.hann,
                output_window_shape=WindowType.hann
            ](self.world,process=SpectrogramWindow[Self.window_size](self.world),window_size=Self.window_size,hop_size=hop_size)

        self.spectrogram_win.get_process().set_namespace(namespace)

    def next[num_chans: Int](mut self, signal: SIMD[DType.float64,num_chans]):
        """Process the next input sample.

        Parameters:
            num_chans: The number of channels of the input. This can't be inferred, so for a stereo signal use `next[num_chans=2](signal)`.

        Args:
            signal: The next input sample. All of the channels are averaged to mono.
        """
        var mono = signal.reduce_add() / Float64(num_chans)
        _ = self.spectrogram_win.next(mono)