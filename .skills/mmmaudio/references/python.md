# The Python side

`from mmm_python import *` gives you `MMMAudio`, `Scheduler`, `OSCServer`, `NRT`, the GUI widgets, the patterns, and functions such as `midicps`, `linexp` and `rrand`.

## Starting

```python
mmm_audio = MMMAudio(128, num_output_channels=2, in_device=None, graph_name="MySynth", package_name="my_folder")
mmm_audio.start_audio()
```

- The first argument is the block size.
- `in_device=None` keeps the input closed. Do this unless the graph uses `sound_in`: it avoids microphone permissions and sample rate conflicts.
- The channel counts are limited to what the device has. A graph with 4 outputs only gives 2 channels on a stereo device, also when it is rendered offline.
- `MMMAudio.get_audio_devices()` lists the devices. A device can be given by part of its name.
- The audio runs in its own process, started with `spawn`. In a file that runs as a script, everything has to be in a `main()` under `if __name__ == "__main__":`. Without it, the child process runs the script again.
- Scripts have to keep running: end with a GUI's `app.exec()` or a loop that sleeps.
- Many examples are made for the REPL instead, to be run line by line. These don't need a `main()`.

## Messages from Mojo

In Mojo, `self.m.send_float("level", x)`, and `send_floats`, `send_int` and so on. Don't send every sample: use a slow `Impulse`.

```python
def on_level(values):  # everything sent since the last poll, oldest first
    print(values[-1])

mmm_audio.register_response_callback("level", on_level)
```

The callback runs on another thread, so **it can't touch widgets**. In a GUI use a `GUIMessageReceiver`:

```python
receiver = GUIMessageReceiver(mmm_audio, "level")
receiver.received.connect(label_update_function)
```

If the Messenger in Mojo has a namespace, the key is `"namespace.key"`.

## GUI

The GUI is PySide6. `Handle(label, ControlSpec(min, max, exp), default, callback)` is a slider with a label and a value. An `exp` above 1.0 gives finer control of low values, which suits frequencies. `run_callback_on_init=True` sends the default to Mojo, so that both sides agree.

Also in `mmm_python/GUI.py`: `BipolarSpec`, `Slider2D`, `RMSMeter`, `HistoryPlot`, `SpectrogramView`, `MPlot` and `MWaveform`. A `HistoryPlot` starts out full of its minimum value. If that is misleading, call `add_value` `history.values.maxlen` times first.

End the program when the window closes:

```python
window.closeEvent = lambda event: (MMMAudio.exit_all(), event.accept())
```

## MIDI

Use the standard keys, so that the graph also works in an exported plugin. They are all sent with `send_ints`:

| Key | Values |
|---|---|
| `midi_note_on`, `midi_note_off` | channel, note, velocity |
| `midi_cc` | channel, controller, value |
| `midi_pitch_bend` | channel, value (0 to 16383, and 8192 is no bend) |

`mmm_audio.route_raw_midi(msg)` turns the bytes from a MIDI device into these messages. See `examples/MidiKeyboard.py`, which uses `supriya_midi`. The device name in it has to be changed.

## Scheduling

```python
sched = Scheduler()

async def melody():
    notes = Pseq([60, 63, 67])  # not iterable: call next()
    while True:
        mmm_audio.send_float("freq", midicps(notes.next()))
        await sched.wait(0.25)

routine = sched.sched(melody())
routine.cancel()
```

Use `await sched.wait(t)` and not `asyncio.sleep(t)`, which drifts. Never use `time.sleep` in a routine.

## OSC

`OSCServer("0.0.0.0", 5005, handler).start()`, after `start_audio()`. The handler is called as `handler(source, address, *values)`. See `examples/PlayExample.py`.

## Rendering to a file

```python
from pathlib import Path

Path("tmp").mkdir(exist_ok=True)  # save_to_wav doesn't make folders
NRT.save_to_wav(mmm_audio, "tmp/out.wav", duration_seconds=10)
```

Don't call `start_audio()` first. It can also play a JSON score: see `examples/WavetableOscNRT.py`. `mmm_audio.get_samples(n)` returns the next n samples as an array of (samples, channels), and `mmm_audio.plot(n)` plots them. Live input is silent in all of these.

## Testing without sound

- Mojo: `scripts/render_graph.py`. In a test script of your own, call `mmm_audio.stop_process()` in a `finally`, or a failure leaves the audio process running.
- Ask `get_samples` for multiples of the block size. It throws away the rest of the last block, which sounds like a click if you join the pieces.
- Messages from Mojo only arrive by themselves after `start_audio()`. Offline, register the callback, then alternate `get_samples(n)` and `mmm_audio.poll_incoming_msgs(["key"])`.
- A GUI: run it with `QT_QPA_PLATFORM=offscreen`, with `MMMAudio.start_audio` replaced by a function that does nothing.
