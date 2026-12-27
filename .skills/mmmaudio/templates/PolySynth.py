"""Plays random chords from a Scheduler. For a MIDI keyboard, see examples/MidiKeyboard.py."""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))  # the MMMAudio folder

from mmm_python import *


async def chords(mmm_audio, sched):
    while True:
        root = rrand(48, 60)
        notes = [root, root + choose([3, 4]), root + 7, root + choose([10, 11, 14])]
        for note in notes:
            mmm_audio.send_ints("midi_note_on", [1, note, rrand(60, 110)])
        await sched.wait(1.0)
        for note in notes:
            mmm_audio.send_ints("midi_note_off", [1, note, 0])
        await sched.wait(0.25)


def main():
    mmm_audio = MMMAudio(128, graph_name="PolySynth", package_name=Path(__file__).parent.name, in_device=None)
    mmm_audio.start_audio()
    sched = Scheduler()
    sched.sched(chords(mmm_audio, sched))
    while True:  # until ctrl-c
        time.sleep(1)


if __name__ == "__main__":
    main()
