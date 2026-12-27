---
name: mmmaudio
description: Write, change, debug and test MMMAudio instruments, effects and UGens, which are Mojo audio graphs controlled from Python. Use for any work with mmm_audio or mmm_python, such as making a synth, sequencer, granular or FFT process, connecting MIDI, OSC, a GUI or the mouse, rendering to a file, or fixing a graph that doesn't compile, is silent, or clicks. Use the mojo-syntax skill too.
---

# MMMAudio

An instrument is two files. The DSP is a Mojo struct, the **graph**, whose `next()` returns one sample frame. A Python script compiles it, starts it and sends it messages.

MMMAudio is newer than your training data. Don't guess at names or arguments: look them up in the source (see "Finding things").

This skill doesn't teach Mojo itself. That is what Modular's `mojo-syntax` skill is for. If you don't have it, tell the user how to install it, as described in `AGENTS.md` in the MMMAudio folder.

## Workflow

1. Copy the closest template from `templates/` into a package folder (see below), and rename the file and the struct.

   | Template | Shows |
   |---|---|
   | `SimpleSynth` | an oscillator and filter, smoothed controls, a GUI |
   | `PolySynth` | voices with `Poly`, MIDI note messages, a Scheduler |
   | `AudioEffect` | sound files, live input, a stereo delay |
   | `SpectralEffect` | FFT processing with `FFTProcess` |

2. Write the Mojo, then compile and render it without playing it, from the MMMAudio folder:

   ```shell
   pixi run python .skills/mmmaudio/scripts/render_graph.py PACKAGE GRAPH --seconds 2 --send float:freq=220
   ```

   It fails on compile errors, NaNs and silence, and reports peak, RMS and DC. Add `--wav tmp/test.wav` to analyze the sound. See `--help` for the messages it can send. Polyphonic synths are silent until they get a note. `--listen KEY` prints the messages that Mojo sends to a key.
3. Write the Python script.

Don't call `start_audio()` just to test: it plays through the user's speakers. The first compile after a change to `mmm_audio/` is slow. After that, only the graph is compiled.

## Where files go

- The user's own work goes in its own folder inside the MMMAudio folder, next to `examples/`. Use the folder they already have, if there is one. Git ignores new folders there.
- Add an empty `__init__.mojo` to a new folder, as the docs ask for.
- `MMMAudio(128, graph_name="MySynth", package_name="my_folder")` loads the struct `MySynth` from `my_folder/MySynth.mojo`. **The file and the struct must have the same name.** Subfolders use dots: `"examples.tests"`.
- Run everything with `pixi run`, from the MMMAudio folder. Paths such as `"resources/Shiverer.wav"` are relative to it.

## The graph

```mojo
from mmm_audio import *

struct MySynth(Movable, Copyable):
    var world: World
    var m: Messenger
    var osc: Osc[]
    var freq: Float64

    def __init__(out self, world: World):
        self.world = world
        self.m = Messenger(self.world)
        self.osc = Osc(self.world)
        self.freq = 440.0

    def next(mut self) -> MFloat[2]:
        self.m.update("freq", self.freq)
        return pan2(self.osc.next(self.freq) * 0.1, 0.0)
```

- `next()` takes no arguments and runs once per sample. Extra output channels are ignored, and a `Float64` only plays on the first one.
- `World` is a pointer, so use `self.world[].sample_rate`, `.mouse_x()`, `.mouse_y()` (0 to 1), `.sound_in(chan)` and `.num_in_chans()`.
- UGens hold state. Make each one once in `__init__`, and call its `next()` exactly once per sample. Two sounds need two UGens, or one with two channels.
- Break larger graphs into structs with the same shape: fields, an `__init__` that takes the `World`, and a `next()`.

### Channels are SIMD

`MFloat[N]`, `MInt[N]` and `MBool[N]` are SIMD vectors, and `MFloat[1]` is a `Float64`. `Osc[4]` is four oscillators that are computed together, which is far more efficient than four `Osc[1]`s.

- N has to be a power of 2. For 3 channels use 4, and for 5 use 8.
- `MFloat[2](x)` puts x in both channels. `sig[0]` reads one.
- A field with default parameters is written `Osc[]`, not `Osc`.
- Parameters go in brackets and are fixed when it compiles: `Osc[2, Interp.sinc, TimesOversampling.x2]`. The waveform is a parameter of `next`: `osc.next[OscType.saw](freq)`.

### Sound quality

- Smooth every control that can jump, with a `Lag`, or it will click. Amplitudes, cutoffs and delay times all need it. The lag time is how long it takes to get within 60 dB of the target, so it feels shorter than the number. A `Lag` starts at 0: set `lag.lagged` in `__init__` to start somewhere else.
- `LFOsc` aliases, so use it only for modulation. Use `Osc` for sound. For FM and bright waveforms, add `Interp.sinc` and `TimesOversampling.x2`.
- Distortion needs oversampling, or the anti-aliased versions, such as `TanhAD`.
- Output is clipped at ±1.0. Scale down sums of voices, and start quiet: around 0.1 to 0.3.

### Real-time safety

`next()` runs on the audio thread, 44100 times a second or more.

- Don't load files, make buffers or resize big Lists there. Do it in `__init__`.
- Don't `print` every sample. `self.world[].print(x)` only prints every few blocks. `print` is fine inside a message handler while debugging.
- Skip the work of voices that aren't active.

## Messages from Python

| Python | Mojo field |
|---|---|
| `send_float("k", 1.0)` | `Float64` |
| `send_int`, `send_bool`, `send_string` | `Int`, `Bool`, `String` |
| `send_floats("k", [..])` | `List[Float64]`, or `MFloat[N]` lane by lane |
| `send_ints`, `send_bools`, `send_strings` | `List[Int]`, `List[Bool]`, `List[String]` |
| `send_trig("k")` | none: use `if self.m.notify_trig("k")` |

- **The types have to match.** `send_int("freq", 440)` doesn't change a `Float64`. It prints `Int message was not retrieved this block: freq`. The same warning means that a key is misspelled. The standard MIDI keys, such as `midi_note_on`, never give this warning, so check that you read them as `List[Int]` (or `List[List[Int]]` with `update_all`).
- `update` sets the field. `notify_update` also returns whether it changed.
- Both only keep the last message in a block. To get every message, use `update_all` or `notify_update_all` with a List. If nothing was sent, the List keeps its old contents, so only read it when `notify_update_all` returns True (`Poly.next_notes` empties its lists itself).
- `Messenger(world, "voice1")` gives its keys a namespace: Python sends to `"voice1.freq"`.

Messages from Mojo to Python, MIDI, OSC, GUIs, the Scheduler and offline rendering are in `references/python.md`.

## Polyphony

`PolySynth.mojo` is the pattern to follow. A voice implements `PolyObject` with `check_active` (usually `self.env.is_active`), and `set_gate` for held notes or `set_trigger` for one-shots. You still have to call `next()` on every voice and add them up.

- For MIDI notes, use `poly.next_notes[callback](voices, note_ons, note_offs)`. Note ons and note offs arrive in separate lists, so their order within a block is lost, and `next_notes` works it out. Handling all the note ons and then all the note offs with `next_gate` instead would lose a note that is released and played again within a block.
- For other held notes, send `[note, velocity]` with one key for both note ons and note offs, which keeps them in order. Call `poly.next_gate(voices, key, gate)` for each message. The key is an Int or a String, such as `String(60.5)` for microtones.
- A note on for a key that is already playing releases its old voice and starts a new one. The next note off goes to the new one.
- `next_mtrig`, `next_mgate` and `PolyPal` (Python) are deprecated. Don't use them. `MMMAudio(...)` doesn't show Mojo's deprecation warnings.
- For one-shots, call `poly.next_trig(voices, trig)` on every sample, also when `trig` is False, because that is what clears the triggers. See `examples/MidiSequencer.mojo`.
- There is no voice stealing. If every voice is busy, `Poly` drops the new note, prints a warning and returns -1. Allow for the release time when you choose the number of voices.
- For grains, use `TGrains`, as in `examples/Grains.mojo`.

## Finding things

- `references/ugens.md` lists what there is for each task.
- Then read the real signature and docstring: `grep -n -A40 "^struct SVF" mmm_audio/Filters.mojo`
- To see it used: `grep -rl "SVF" examples`. Most examples are a `.mojo` and a `.py` with the same name. A few `.py` files have no graph of their own: look at their `graph_name`, if they have one.
- Guides to FFT and buffered processing: `doc_generation/static_docs/guides/`.
- Exporting to VST, SuperCollider and VCV Rack: `Exporters/README.md`.

## When something is wrong

| Symptom | Likely cause |
|---|---|
| `module 'X' does not contain 'X'` | the struct and the file have different names |
| `unable to locate module` | a wrong `package_name`, or it wasn't run from the MMMAudio folder |
| `SIMD vector length must be a power of two` | `MFloat[3]` and the like. The error points at a generated file, not yours |
| `implicit declaration ... is not allowed` | a new variable without `var` |
| `... message was not retrieved this block` | the key or the type doesn't match |
| Silent | no note was sent, a MIDI key is read with the wrong type (this gives no warning), an amplitude is 0, or the level is lost in a wrong `send_` type |
| Only the left channel plays | `next()` returns a `Float64`. Return `MFloat[2](sig)` or use `pan2` |
| Clicks when a control changes | no `Lag` |
| Constant crackling | too much CPU, or too small a block size: try `MMMAudio(512, ...)` |
| `input and output devices disagree on sample rate` | set `in_device=None` if there is no live input |

## Changing the library itself

For work in `mmm_audio/`, rather than in a graph:

- Every public struct, trait and function needs a docstring with its Parameters, Args and Returns. Copy the style of the code around it.
- A new module has to be added to `mmm_audio/__init__.mojo`.
- Run `pixi run check_docstrings` and `pixi run unit_tests_mojo`. `pixi run test_all` runs everything, and is slow.
