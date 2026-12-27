"""Compile a graph, render it without playing it, and report on the audio.

Run it from the MMMAudio folder:

    pixi run python .claude/skills/mmmaudio/scripts/render_graph.py PACKAGE GRAPH [--seconds 2] [--send ...] [--wav out.wav]

--send TYPE:KEY=VALUE[@SECONDS] sends a message, at the start or after SECONDS. It can be repeated. TYPE is float, int,
bool or string, or floats, ints, bools or strings with the values separated by commas. For a trig, use trig:KEY[@SECONDS].

    --send float:freq=220 --send ints:midi_note_on=1,60,100 --send ints:midi_note_off=1,60,0@1.0 --send trig:reset@0.5

--listen KEY prints the messages that the graph sends to Python with that key. It can be repeated.

The exit code is 1 if the graph doesn't compile, or if the output has NaNs or infinities or is silent. Live input is
always silence here, and the mouse is wherever it really is. An output device is needed, but the graph isn't heard.
"""

import argparse
import sys
import time
import wave
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))

import numpy as np

CASTS = {"float": float, "int": int, "string": str, "bool": lambda v: v.lower() in ("1", "true", "yes")}


def parse_message(text):
    kind, _, rest = text.partition(":")
    rest, _, at = rest.rpartition("@") if "@" in rest else (rest, "", "0")
    key, _, value = rest.partition("=")
    if kind == "trig":
        return float(at), "send_trig", (key,)
    if kind in CASTS:
        return float(at), f"send_{kind}", (key, CASTS[kind](value))
    if kind.endswith("s") and kind[:-1] in CASTS:
        return float(at), f"send_{kind}", (key, [CASTS[kind[:-1]](v) for v in value.split(",")])
    raise argparse.ArgumentTypeError(f"unknown message type in {text!r}")


def db(x):
    return f"{20 * np.log10(x):.1f} dB" if x > 0 else "-inf dB"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("package")
    parser.add_argument("graph")
    parser.add_argument("--seconds", type=float, default=2.0)
    parser.add_argument("--send", action="append", default=[], type=parse_message)
    parser.add_argument("--listen", action="append", default=[], metavar="KEY")
    parser.add_argument("--channels", type=int, default=2)
    parser.add_argument("--blocksize", type=int, default=128)
    parser.add_argument("--timeout", type=float, default=300.0, help="how long the graph may take to compile, in seconds")
    parser.add_argument("--wav")
    args = parser.parse_args()

    from mmm_python import MMMAudio

    mmm_audio = MMMAudio(args.blocksize, num_output_channels=args.channels, in_device=None, graph_name=args.graph,
                         package_name=args.package, audio_init_timeout=1.0)
    try:
        deadline = time.time() + args.timeout
        while not mmm_audio.process_ready.wait(0.5) and mmm_audio.is_process_alive() and time.time() < deadline:
            pass
        rate = mmm_audio.sample_rate.value
        if not mmm_audio.process_ready.is_set() or rate == 0:  # a graph that doesn't compile is "ready" at 0 Hz
            print("FAILED: the graph didn't start. See the errors above.")
            return 1
        received = {key: [] for key in args.listen}
        for key in received:
            mmm_audio.register_response_callback(key, received[key].extend)
        total = int(args.seconds * rate)
        messages = sorted(args.send, key=lambda m: m[0])
        chunks, done, seconds = [], 0, 0.0
        while done < total:
            while messages and messages[0][0] * rate <= done:
                _, method, values = messages.pop(0)
                getattr(mmm_audio, method)(*values)
            # render up to the next message, in whole blocks
            until = min([total, done + rate] + [int(m[0] * rate) for m in messages[:1]])
            count = max(1, -(-(until - done) // args.blocksize)) * args.blocksize
            start = time.perf_counter()
            chunks.append(mmm_audio.get_samples(count))
            seconds += time.perf_counter() - start
            done += count
            if received:
                mmm_audio.poll_incoming_msgs(list(received))
    finally:
        mmm_audio.stop_process()

    audio = np.concatenate(chunks)
    bad = int((~np.isfinite(audio)).sum())
    clean = np.nan_to_num(audio, nan=0.0, posinf=0.0, neginf=0.0)
    peak = float(np.abs(clean).max()) if clean.size else 0.0
    print(f"\n{args.package}.{args.graph}: {len(audio) / rate:.2f} s, {audio.shape[1]} channels, {rate} Hz")
    for i in range(audio.shape[1]):
        chan = clean[:, i]
        print(f"  channel {i}: peak {db(np.abs(chan).max())}, RMS {db(np.sqrt((chan ** 2).mean()))}, DC {chan.mean():+.4f}")
    print(f"  rendered in {seconds:.2f} s, {100 * seconds * rate / len(audio):.0f}% of real time (includes Python overhead)")
    for key, values in received.items():
        print(f"  received {len(values)} messages from {key!r}" + (f", first {values[0]}, last {values[-1]}" if values else ""))
    problems = []
    if bad:
        problems.append(f"{bad} NaN or infinite samples")
    if peak < 1e-6:
        problems.append("silent")
    if peak > 1.0:
        print("  WARNING: the peak is above 0 dB, so this clips when it is played")
    if args.wav:
        Path(args.wav).parent.mkdir(parents=True, exist_ok=True)
        with wave.open(args.wav, "wb") as f:
            f.setparams((audio.shape[1], 2, rate, 0, "NONE", "not compressed"))
            f.writeframes((np.clip(clean, -1, 1) * 32767).astype("<i2").tobytes())
        print(f"  wrote {args.wav}")
    print("FAILED: " + ", ".join(problems) if problems else "OK")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
