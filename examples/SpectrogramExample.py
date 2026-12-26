"""Plays Shiverer.wav through the Spectrogram in FFT_Processes.mojo and displays it.

The menu switches between a scrolling spectrogram and the current spectrum.

Mojo sends the magnitudes of every FFT window to Python as one list of floats, under the key "spectrogram.mags".
Hover over the display to read the values at the cursor.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from mmm_python import *
from PySide6.QtWidgets import QApplication, QComboBox, QHBoxLayout, QVBoxLayout, QWidget


def main():
    mmm_audio = MMMAudio(128, graph_name="SpectrogramExample", package_name="examples", in_device=None)

    app = QApplication(sys.argv)
    window = QWidget()
    window.setWindowTitle("Spectrogram of Shiverer.wav")
    window.resize(1000, 600)
    window.closeEvent = lambda event: (MMMAudio.exit_all(), event.accept())

    controls = QHBoxLayout()
    controls.addWidget(Handle("Volume", ControlSpec(0.0, 1.0, 2.0), 0.5,
                              lambda v: mmm_audio.send_float("volume", v), run_callback_on_init=True))
    controls.addWidget(Handle("Play rate", ControlSpec(-2.0, 2.0), 1.0,
                              lambda v: mmm_audio.send_float("play_rate", v), run_callback_on_init=True))
    # "spectrogram" and 100 windows per second must match the Spectrogram in SpectrogramExample.mojo
    view = SpectrogramView(mmm_audio, "spectrogram", windows_per_second=20)
    modes = QComboBox()
    modes.addItems(SpectrogramView.MODES)
    modes.currentTextChanged.connect(view.set_mode)
    controls.addWidget(modes)
    layout = QVBoxLayout(window)
    layout.addLayout(controls)
    layout.addWidget(view, 1)

    window.show()
    mmm_audio.start_audio()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
