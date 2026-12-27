"""A filtered saw wave with a small GUI."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))  # the MMMAudio folder

from mmm_python import *
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget


def main():
    mmm_audio = MMMAudio(128, graph_name="SimpleSynth", package_name=Path(__file__).parent.name, in_device=None)

    app = QApplication(sys.argv)
    window = QWidget()
    window.setWindowTitle("SimpleSynth")
    window.closeEvent = lambda event: (MMMAudio.exit_all(), event.accept())
    layout = QVBoxLayout(window)
    for key, spec, default in [
        ("freq", ControlSpec(40.0, 1000.0, 2.0), 110.0),
        ("cutoff", ControlSpec(50.0, 10000.0, 3.0), 1500.0),
        ("amp", ControlSpec(0.0, 0.5, 2.0), 0.2),
    ]:
        # key=key, so that each slider keeps its own key
        layout.addWidget(Handle(key, spec, default, lambda v, key=key: mmm_audio.send_float(key, v), run_callback_on_init=True))

    window.show()
    mmm_audio.start_audio()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
