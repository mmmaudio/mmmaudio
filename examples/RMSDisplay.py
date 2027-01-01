"""Plays 20 channels of beating sine wave pairs (as in ManyOscillators) and displays the RMS amplitude of each one.

The RMSTracker in RMSDisplay.mojo measures the RMS of every channel and sends all 20 back to Python as one list of floats, 30 times
a second. There are two tabs: one shows the level in dB, a peak hold and the last few seconds of every channel, the other
only has vertical meters. The levels are measured before the
panning and the volume slider.

Click a display to mute or unmute its channel.
"""

import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from mmm_python import *
from mmm_python.GUI import ControlSpec, GUIMessageReceiver, Handle, HistoryPlot, RMSMeter
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QTabWidget, QVBoxLayout, QWidget

NUM_CHANNELS = 20
COLUMNS = 5
BAR_COLUMNS = 10  # in the tab with the vertical meters
RMS_PER_SECOND = 30  # must match rms_per_second in RMSDisplay.mojo
HISTORY_SECONDS = 5
MIN_DB = -60.0

WINDOW = QColor("#0d0d0d")
SURFACE = QColor("#1a1a19")
INK = QColor("#ffffff")
INK_SECONDARY = QColor("#c3c2b7")


def random_freqs() -> list[float]:
    """20 frequencies from low to high, spread exponentially between 100 and 1000 Hz."""
    return sorted(100.0 * 10.0 ** random.random() for _ in range(NUM_CHANNELS))


class ChannelDisplay(QFrame):
    """What the displays for one channel have in common: a label, an RMSMeter, and muting with a click. The subclasses arrange them and write the label."""

    clicked = Signal(int)

    def __init__(self, channel: int, meter: RMSMeter):
        super().__init__()
        self.channel = channel
        self.meter = meter
        self.freq = 0.0
        self.muted = False
        self.label = QLabel()
        self.update_label()

        self.setStyleSheet(f"ChannelDisplay {{ background: {SURFACE.name()}; border-radius: 6px; }} RMSMeter {{ color: {INK.name()}; }}")
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Click to mute or unmute this channel")

    def set_rms(self, amp: float):
        self.meter.set_rms(amp)

    def set_freq(self, freq: float):
        self.freq = freq
        self.update_label()

    def set_muted(self, muted: bool):
        self.muted = muted
        self.update_label()

    def update_label(self):
        raise NotImplementedError

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.channel)


class HistoryChannelDisplay(ChannelDisplay):
    """The frequency of the channel, a horizontal RMSMeter and a HistoryPlot of the level."""

    def __init__(self, channel: int):
        super().__init__(channel, RMSMeter(Qt.Horizontal, "after", MIN_DB))
        self.history = HistoryPlot(MIN_DB, 0.0, RMS_PER_SECOND, HISTORY_SECONDS)
        self.setMinimumSize(170, 110)
        layout = QVBoxLayout(self)
        layout.addWidget(self.label)
        layout.addWidget(self.meter)
        layout.addWidget(self.history, 1)

    def set_rms(self, amp: float):
        super().set_rms(amp)
        self.history.add_value(self.meter.db)

    def update_label(self):
        self.label.setText(f"{self.channel + 1}  ·  {self.freq:.0f} Hz" + ("  ·  muted" if self.muted else ""))


class VerticalChannelDisplay(ChannelDisplay):
    """The channel number and a vertical RMSMeter."""

    def __init__(self, channel: int):
        super().__init__(channel, RMSMeter(Qt.Vertical, "below", MIN_DB))
        self.label.setAlignment(Qt.AlignCenter)
        layout = QVBoxLayout(self)
        layout.addWidget(self.label)
        layout.addWidget(self.meter, 1, Qt.AlignHCenter)

    def update_label(self):
        self.label.setText("muted" if self.muted else str(self.channel + 1))


class RMSWindow(QWidget):
    """The 20 displays, with controls for the synths above them."""

    def __init__(self, mmm_audio: MMMAudio):
        super().__init__()
        self.mmm_audio = mmm_audio
        self.updates = 0
        self.last_count = 0
        self.last_time = time.perf_counter()

        self.setWindowTitle("RMS of 20 channels, sent from Mojo")
        self.setStyleSheet(f"RMSWindow {{ background: {WINDOW.name()}; }} QLabel {{ color: {INK_SECONDARY.name()}; }}")

        controls = QHBoxLayout()
        for name, label, spec, default in [
            ("volume", "Volume", ControlSpec(0.0, 1.0, 2.0), 0.3),
            ("detune", "Beating (Hz)", ControlSpec(0.0, 5.0), 2.0),
            ("lfo_depth", "LFO depth", ControlSpec(0.0, 1.0), 1.0),
        ]:
            controls.addWidget(Handle(label, spec, default, callback=lambda v, name=name: mmm_audio.send_float(name, v), run_callback_on_init=True))
        for text, action in [
            ("New frequencies", self.new_freqs),
            ("Mute all", lambda: self.set_all_muted(True)),
            ("Unmute all", lambda: self.set_all_muted(False)),
        ]:
            button = QPushButton(text)
            button.clicked.connect(lambda checked=False, action=action: action())
            controls.addWidget(button)

        # both tabs show the same channels and are always kept up to date
        self.muted = [False] * NUM_CHANNELS
        self.channels = [HistoryChannelDisplay(i) for i in range(NUM_CHANNELS)]
        self.bars = [VerticalChannelDisplay(i) for i in range(NUM_CHANNELS)]
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet(
            f"QTabWidget::pane {{ border: none; }} QTabWidget::tab-bar {{ left: 0px; }}"
            f"QTabBar::tab {{ color: {INK_SECONDARY.name()}; padding: 6px 14px; border-bottom: 2px solid transparent; }}"
            f"QTabBar::tab:selected {{ color: {INK.name()}; border-bottom-color: #3987e5; }}"
        )
        self.tabs.addTab(self.make_grid(self.channels, COLUMNS), "Meters and history")
        self.tabs.addTab(self.make_grid(self.bars, BAR_COLUMNS), "Vertical meters")

        self.status = QLabel("Waiting for Mojo...")
        layout = QVBoxLayout(self)
        layout.addLayout(controls)
        layout.addWidget(self.tabs, 1)
        layout.addWidget(self.status)
        self.resize(1000, 640)

        self.new_freqs()
        self.send_gates()

        self.receiver = GUIMessageReceiver(mmm_audio, "synths.rms", parent=self)
        self.receiver.received.connect(self.show_rms)  # one list of 20 floats per message

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.show_status)
        self.timer.start(1000)

    def make_grid(self, displays: list[ChannelDisplay], columns: int) -> QWidget:
        page = QWidget()
        grid = QGridLayout(page)
        grid.setContentsMargins(0, 8, 0, 0)
        grid.setSpacing(8)
        for i, display in enumerate(displays):
            grid.addWidget(display, i // columns, i % columns)
            display.clicked.connect(self.toggle_mute)
        return page

    def show_rms(self, rms: list[float]):
        # takes the list of RMS values for each channel and updates all displays and bars accordingly
        self.updates += 1
        for display, bar, amp in zip(self.channels, self.bars, rms, strict=True):
            display.set_rms(amp)
            bar.set_rms(amp)

    def show_status(self):
        now = time.perf_counter()
        rate = (self.updates - self.last_count) / (now - self.last_time)
        self.last_count, self.last_time = self.updates, now
        self.status.setText(f"{rate:.0f} updates per second from Mojo (expected {RMS_PER_SECOND})   ·   {MIN_DB:.0f} to 0 dB, last {HISTORY_SECONDS} seconds   ·   click a display to mute it")

    def new_freqs(self):
        freqs = random_freqs()
        self.mmm_audio.send_floats("freqs", freqs)
        for display, freq in zip(self.channels, freqs):
            display.set_freq(freq)

    def send_gates(self):
        self.mmm_audio.send_bools("gates", [not muted for muted in self.muted])

    def toggle_mute(self, channel: int):
        self.set_muted(channel, not self.muted[channel])
        self.send_gates()

    def set_all_muted(self, muted: bool):
        for channel in range(NUM_CHANNELS):
            self.set_muted(channel, muted)
        self.send_gates()

    def set_muted(self, channel: int, muted: bool):
        self.muted[channel] = muted
        self.channels[channel].set_muted(muted)
        self.bars[channel].set_muted(muted)


def main():
    mmm_audio = MMMAudio(128, graph_name="RMSDisplay", package_name="examples", in_device=None)
    app = QApplication([])
    window = RMSWindow(mmm_audio)
    mmm_audio.start_audio()
    window.show()
    app.exec()
    mmm_audio.stop_audio()
    mmm_audio.stop_process()


if __name__ == "__main__":
    main()
