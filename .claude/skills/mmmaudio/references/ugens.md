# What to use for each task

This is an index, so check the source for the arguments: `grep -n -A40 "^struct NAME" mmm_audio/FILE`. The file is in the last column. Examples are in `examples/`.

## Sound sources

| Task | Use | File |
|---|---|---|
| Sine, triangle, saw or square | `Osc` | `Oscillators.mojo` |
| Custom wavetables | `Osc` with `next_vwt` and a `Buffer` or `SIMDBuffer` (WavetableOsc) | `Oscillators.mojo` |
| Morph between waveforms | `Osc` with `next_basic_waveforms` (VariableOsc) | `Oscillators.mojo` |
| Noise | `WhiteNoise`, `PinkNoise`, `BrownNoise`, `LFSRNoise` | `Noise.mojo` |
| Formants, pulsar synthesis | `PAF`, `Pulsar` | `Synthesizers.mojo` |
| Play a sound file | `Play` with `SIMDBuffer` (few channels) or `Buffer` | `Player.mojo`, `Buffer_Module.mojo` |
| Granular | `TGrains`, `Grain` (Grains) | `Polyphony.mojo` |
| Record live input | `Recorder` (Record, PlayRecExample) | `Recorder_Module.mojo` |

## Control and triggers

| Task | Use | File |
|---|---|---|
| LFO | `LFOsc`, or `Osc` for a sine | `Oscillators.mojo` |
| Random LFO | `LFNoise`, `TRand`, `TExpRand` | `Oscillators.mojo`, `Noise.mojo` |
| Ramps | `Phasor`, `Sweep`, `Line` | `Oscillators.mojo` |
| Regular triggers | `Impulse` or `Phasor` with `next_bool` | `Oscillators.mojo` |
| Random triggers | `Dust` with `next_bool` | `Oscillators.mojo` |
| Envelope for a held note | `ADSREnv`, `ASREnv` | `Envelopes.mojo` |
| Envelope for a trigger | `Env`, set up with its `params` | `Envelopes.mojo` |
| Smooth a control | `Lag`, `LagUD` | `Filters.mojo` |
| Sample and hold | `Latch` | `Distortion.mojo` |
| Edges, toggles, changes | `RisingBoolDetector`, `ToggleBool`, `Changed` | `BooleanTests.mojo` |
| Sequences | `Pseq`, `Prand`, `Pxrand` | `Patterns.mojo` |
| Voices | `Poly`, `PolyObject` (MidiKeyboard for held notes, MidiSequencer for one-shots) | `Polyphony.mojo` |

## Filters

| Task | Use | File |
|---|---|---|
| General purpose | `SVF` with `lpf`, `hpf`, `bpf`, and more with `next[FilterType...]` | `Filters.mojo` |
| EQ | `Biquad` (BiquadEQ) | `Filters.mojo` |
| Warm resonant lowpass | `VAMoogLadder` | `Filters.mojo` |
| Gentle, cheap | `OnePole`, `VAOnePole` | `Filters.mojo` |
| Remove DC | `DCTrap` | `Filters.mojo` |

## Effects

| Task | Use | File |
|---|---|---|
| Delay | `Delay` for a single echo, or your own loop with `read` and `write`. `FB_Delay` for feedback (see below) | `Delays.mojo` |
| Comb, allpass | `Comb`, `LP_Comb`, `Allpass` | `Delays.mojo` |
| Reverb | `Freeverb`, `DattorroReverb` | `ReverbsDelayFX.mojo` |
| Phaser, flanger | `Phaser`, `Flanger` | `ReverbsDelayFX.mojo` |
| Distortion | `TanhAD`, `SoftClipAD`, `HardClipAD`, `WaveShaper`, `BuchlaWavefolder`, `bitcrusher` | `Distortion.mojo` |
| Dynamics | `Compressor`, `ParallelCompressor` | `Envelopes.mojo` |
| Pitch shift | `PitchShift` | `Polyphony.mojo` |
| Spectral | `FFTProcess` with a `FFTProcessable`, `ComplexFFTProcess` | `FFTProcess_Module.mojo`, `ComplexFFTProcess_Module.mojo` |
| Process blocks of samples | `BufferedProcess` | `BufferedProcess_Module.mojo` |

## Mixing and space

| Task | Use | File |
|---|---|---|
| Mono to stereo | `pan2`. `pan_stereo` balances a stereo signal | `Pan.mojo` |
| Spread many voices over stereo | `splay` | `Pan.mojo` |
| Rings of speakers | `pan_az` | `Pan.mojo` |
| Speakers anywhere | `dbap2D`, `dbap3D`, `VBAP2D`, `VBAP3D` | `Pan.mojo` |

## Analysis and machine learning

| Task | Use | File |
|---|---|---|
| Level | `LagUD` on `abs(sig)`, or `RMSTracker` for meters. Not `Amplitude` (see below) | `Filters.mojo`, `Utilities.mojo` |
| Onsets | `Onsets` (cheap), `OnsetDetection` (spectral) | `Filters.mojo`, `ML/OnsetDetection_Module.mojo` |
| Pitch | `YIN` | `ML/Analysis.mojo` |
| Timbre | `SpectralCentroid`, `SpectralFlux`, `MelBands`, `MFCC`, `Chroma` | `ML/Analysis.mojo` |
| Send a spectrogram to Python | `Spectrogram` | `FFT_Processes.mojo` |
| Neural network | `MLP` | `ML/MLP_Module.mojo` |

## Known problems

Check whether these are still true before relying on them:

- **`Amplitude` doesn't smooth.** Its output is practically `abs(input)`, because `_time_to_coef` and `OnePole.next` disagree about what the coefficient means. `Compressor` and `Onsets` use it, so test them carefully. For an envelope follower, use `LagUD` on `abs(sig)`.
- **`FB_Delay` multiplies its input by the feedback**, and not only the repeats. With a feedback of 0 it is silent, and the feedback also sets the level of the first echo. If that isn't what you want, build the loop from a `Delay`.

## Functions

These are in `functions.mojo`. Most work on every channel of an `MFloat[N]`, and Python has versions of many of them.

- Units: `dbamp`, `ampdb`, `midicps`, `cpsmidi`
- Mapping: `linlin`, `linexp`, `explin`, `expexp`, `lincurve`
- Range: `clip`, `wrap`, `fold`
- Random: `rrand`, `exprand`, `coin`, `choose`, `wchoose`
- Choosing a signal: `select`
- Fixing NaNs: `sanitize`
