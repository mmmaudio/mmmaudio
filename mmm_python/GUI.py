from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QSlider, QPushButton, QLabel, QHBoxLayout, QMainWindow, QWidget, QVBoxLayout, QSizePolicy
from PySide6.QtCore import Qt, QObject, Signal, QSize
from PySide6.QtGui import QPainter, QPen, QBrush, QColor, QFont, QFontMetrics, QImage, QLinearGradient, QPainterPath, QPalette, QPolygonF
from PySide6.QtCore import QPointF, QRectF
from collections import deque
from time import perf_counter
import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from matplotlib import colors as mcolors

from .functions import ampdb, clip, linlin, explin, linexp

class ControlSpec:
    """
    Defines the range and response curve for a control parameter.
    
    Args:
        min: Minimum value of the control parameter.
        max: Maximum value of the control parameter.
        exp: Exponent for the response curve. 1.0 = linear, <1.0 = logarithmic, >1.0 = exponential.
    """
    def __init__(self, min: float = 0.0, max: float = 1.0, exp: float = 1.0):
        if min >= max:
            raise ValueError("ControlSpec min must be less than max")
        if exp <= 0:
            raise ValueError("ControlSpec exp must be positive")
        self.min = min
        self.max = max
        self.exp = exp
    
    def normalize(self, val: float) -> float:
        """Take in an unnormalized value and return a value between 0.0 and 1.0"""
        norm_val = linlin(val, self.min, self.max, 0.0, 1.0)
        return clip(norm_val ** (1.0 / self.exp), 0.0, 1.0)

    def unnormalize(self, norm_val: float) -> float:
        """Take in a normalized value between 0.0 and 1.0 and return an unnormalized value"""
        curved_norm = clip(norm_val, 0.0, 1.0) ** self.exp
        return linlin(curved_norm, 0.0, 1.0, self.min, self.max)

class BipolarSpec(ControlSpec):
    """
    A control that goes from -max to max with 0 in the center. The curve is applied on each side of 0, so exponential is possible.

    Args:
        max: Maximum value of the control parameter. The minimum is -max.
        exp: Exponent for the response curve on each side of 0. 1.0 = linear, >1.0 = finer control near 0, <1.0 = finer control near the ends.
    """
    def __init__(self, max: float = 1.0, exp: float = 1.0):
        super().__init__(-max, max, exp)

    def normalize(self, val: float) -> float:
        """Take in an unnormalized value and return a value between 0.0 and 1.0 (0.5 for 0)"""
        val = clip(val, self.min, self.max)
        dist = (abs(val) / self.max) ** (1.0 / self.exp)
        return 0.5 + 0.5 * dist if val >= 0 else 0.5 - 0.5 * dist

    def unnormalize(self, norm_val: float) -> float:
        """Take in a normalized value between 0.0 and 1.0 and return an unnormalized value"""
        norm_val = clip(norm_val, 0.0, 1.0)
        value = self.max * (abs(norm_val - 0.5) * 2.0) ** self.exp
        return value if norm_val >= 0.5 else -value

class Handle(QWidget):
    """A convenience widget that combines a label, a slider, and a value display.

    Horizontal: label, slider and value side by side. Vertical: label above the slider and value below it,
    so vertical handles can sit next to each other like a row of faders."""
    def __init__(self, label: str, spec: ControlSpec = ControlSpec(), default: float = 0.0, callback=None, orientation=Qt.Horizontal, resolution: int = 1000, display_resolution: int = 2, run_callback_on_init: bool = False):
        super().__init__()
        self.resolution = resolution
        self.handle = QSlider(orientation)
        self.display_resolution = display_resolution
        self.display = QLabel(f"{default:.{display_resolution}f}")
        self.label = QLabel(label)
        if orientation == Qt.Vertical:
            self.layout = QVBoxLayout()
            self.layout.setContentsMargins(0, 0, 0, 0)
            self.label.setAlignment(Qt.AlignCenter)
            self.display.setAlignment(Qt.AlignCenter)
            self.layout.addWidget(self.label)
            self.layout.addWidget(self.handle, 1, Qt.AlignHCenter)
            self.layout.addWidget(self.display)
        else:
            self.layout = QHBoxLayout()
            self.layout.addWidget(self.label)
            self.layout.addWidget(self.handle)
            self.layout.addWidget(self.display)
        self.setLayout(self.layout)
        self.handle.setMinimum(0)
        self.handle.setMaximum(resolution)
        self.spec = spec
        self.handle.setValue(round(spec.normalize(clip(default, spec.min, spec.max)) * resolution))
        self.callback = callback
        self.handle.valueChanged.connect(self.update)
        if run_callback_on_init:
            self.update()
        
    def update(self):
        """Show the current value in the display and pass it to the callback. This is called whenever the slider moves."""
        v = self.get_value()
        self.display.setText(f"{v:.{self.display_resolution}f}")
        if self.callback:
            self.callback(v)

    def get_value(self):
        """Get the current value of the control, in the range of its ControlSpec"""
        return self.spec.unnormalize(self.handle.value() / self.resolution)
    
    def set_value(self, value: float):
        """Set the value of the control and move the slider to it. The callback is called if the slider moves.

        Args:
            value: The new value, in the range of the ControlSpec. Values outside of the range are clipped.
        """
        value = self.spec.normalize(clip(value, self.spec.min, self.spec.max))
        self.handle.setValue(round(value * self.resolution))
        
class Slider2D(QWidget):
    """A custom 2D slider widget"""
    
    # Signal emitted when the slider value changes
    valueChanged = Signal(float, float)
    pressed = Signal(bool)
    
    def __init__(self, width=300, height=300, parent=None):
        super().__init__(parent)
        self.setMinimumSize(width, height)
        self.setMaximumSize(width, height)
        
        # Slider position (0.0 to 1.0 for both x and y)
        self._x = 0.5
        self._y = 0.5
        
        self._handle_radius = 10
        
    def get_values(self):
        """Get current X and Y values (0.0 to 1.0)"""
        return self._x, self._y
    
    def set_values(self, x, y):
        """Set X and Y values (0.0 to 1.0)"""
        self._x = max(0.0, min(1.0, x))
        self._y = max(0.0, min(1.0, y))
        self.update()
        self.valueChanged.emit(self._x, self._y)
    
    def _pos_to_values(self, pos):
        """Convert widget position to slider values"""
        margin = self._handle_radius
        width = self.width() - 2 * margin
        height = self.height() - 2 * margin
        
        x = (pos.x() - margin) / width
        y = 1.0 - (pos.y() - margin) / height  # Invert Y so bottom is 0
        
        return max(0.0, min(1.0, x)), max(0.0, min(1.0, y))
    
    def _values_to_pos(self):
        """Convert slider values to widget position"""
        margin = self._handle_radius
        width = self.width() - 2 * margin
        height = self.height() - 2 * margin
        
        x = margin + self._x * width
        y = margin + (1.0 - self._y) * height  # Invert Y so bottom is 0
        
        return QPointF(x, y)
    
    def paintEvent(self, event):
        """Paint the slider"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        
        # Draw background
        painter.fillRect(self.rect(), Qt.lightGray)
        
        # Draw border
        pen = QPen(Qt.black, 2)
        painter.setPen(pen)
        painter.drawRect(self.rect())
        
        # Draw grid lines
        pen = QPen(Qt.gray, 1)
        painter.setPen(pen)
        
        # Vertical lines
        for i in range(1, 4):
            x = self.width() * i / 4
            painter.drawLine(x, 0, x, self.height())
        
        # Horizontal lines
        for i in range(1, 4):
            y = self.height() * i / 4
            painter.drawLine(0, y, self.width(), y)
        
        # Draw center lines
        pen = QPen(Qt.darkGray, 2)
        painter.setPen(pen)
        center_x = self.width() / 2
        center_y = self.height() / 2
        painter.drawLine(center_x, 0, center_x, self.height())
        painter.drawLine(0, center_y, self.width(), center_y)
        
        # Draw handle
        handle_pos = self._values_to_pos()
        brush = QBrush(Qt.blue)
        painter.setBrush(brush)
        pen = QPen(Qt.darkBlue, 2)
        painter.setPen(pen)
        painter.drawEllipse(handle_pos, self._handle_radius, self._handle_radius)
    
    def mousePressEvent(self, event):
        """Handle mouse press"""
        if event.button() == Qt.LeftButton:
            self.pressed.emit(True)
            x, y = self._pos_to_values(event.position())
            self.set_values(x, y)
    
    def mouseMoveEvent(self, event):
        """Handle mouse move"""
        if self.pressed:
            x, y = self._pos_to_values(event.position())
            self.set_values(x, y)
    
    def mouseReleaseEvent(self, event):
        """Handle mouse release"""
        if event.button() == Qt.LeftButton:
            self.pressed.emit(False)
        

class MPlot(QWidget):
    """
    A 2D scatter plot that can be clicked and dragged on, and can highlight one of its points.

    The callback is called when the mouse is pressed, dragged or scrolled inside of the plot. Its arguments are:
        - `view`: This MPlot.
        - `x`, `y`: The position of the mouse, in the coordinates of the plot.
        - `button`: The mouse button that is pressed, or the scroll direction.
        - `is_dragging`: True if the mouse is being dragged, False for a press or a scroll.
        - `key`: The modifier keys that are held down, joined with "+" (e.g. "shift+cmd"), or None.
        - `dblclick`: True for a double click.
        - `step`: The number of scroll steps, or None if this isn't a scroll.

    Args:
        points: A NumPy array of shape (num_points, 2) with the x and y of each point.
        mouse_callback: The function to call for mouse events.
        xlabel: The label of the x axis.
        ylabel: The label of the y axis.
        parent: The parent widget.
    """
    def __init__(self, points, mouse_callback=None, xlabel=None, ylabel=None, parent=None):
        super().__init__(parent)
        self.mouse_callback = mouse_callback
        self._pressed_button = None
        self._modifiers = set()
        self._points = points

        self.fig = Figure(figsize=(5, 4), dpi=100)
        self.canvas = FigureCanvas(self.fig)
        self.canvas.setFocusPolicy(Qt.StrongFocus)
        self.canvas.setFocus()
        self.ax = self.fig.add_subplot(111)
        self.ax.set_aspect("equal", adjustable="box")

        self._scatter = self.ax.scatter(points[:, 0], points[:, 1], s=4, zorder=1)
        self._highlight_color = mcolors.to_rgba("orange")
        self._highlight_index = None
        self._highlight_marker = self.ax.scatter(
            [],
            [],
            s=30,
            color=self._highlight_color,
            edgecolors="black",
            linewidths=0.5,
            zorder=3,
            animated=True,  # excluded from normal draws; we blit it ourselves
        )
        self._bg = None  # cached background for blitting
    
        if xlabel:
            self.ax.set_xlabel(xlabel)
        if ylabel:
            self.ax.set_ylabel(ylabel)

        self.canvas.mpl_connect("draw_event", self._on_draw)
        self.canvas.mpl_connect("motion_notify_event", self._on_motion)
        self.canvas.mpl_connect("button_press_event", self._on_press)
        self.canvas.mpl_connect("button_release_event", self._on_release)
        self.canvas.mpl_connect("key_press_event", self._on_key_press)
        self.canvas.mpl_connect("key_release_event", self._on_key_release)
        self.canvas.mpl_connect("scroll_event", self._on_scroll)

        layout = QVBoxLayout(self)
        layout.addWidget(self.canvas)
        policy = self.sizePolicy()
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return width

    def sizeHint(self):
        return QSize(500, 500)

    def _on_motion(self, event):
        # event.xdata, event.ydata are in data coords; None if outside axes
        if self._pressed_button is None:
            return
        self._emit_point(event, is_dragging=True)

    def _on_press(self, event):
        if event.inaxes != self.ax:
            return
        self._pressed_button = event.button
        self._emit_point(event, is_dragging=False)

    def _on_release(self, event):
        if event.button == self._pressed_button:
            self._pressed_button = None

    def _on_scroll(self, event):
        if event.inaxes != self.ax:
            return
        self._emit_point(event, is_dragging=False)

    def _on_key_press(self, event):
        self._update_modifiers(event, pressed=True)

    def _on_key_release(self, event):
        self._update_modifiers(event, pressed=False)

    def _update_modifiers(self, event, pressed):
        if not event.key:
            return
        keys = event.key.split("+")
        for key in keys:
            if pressed:
                self._modifiers.add(key)
            else:
                self._modifiers.discard(key)

    def _emit_point(self, event, is_dragging):
        if event.inaxes != self.ax or event.xdata is None or event.ydata is None:
            return
        key = self._modifiers_from_event(event)
        button = event.button if event.button is not None else self._pressed_button
        step = getattr(event, "step", None)
        step = step if step != 0 else None
        dblclick = getattr(event, "dblclick", False)
        if self.mouse_callback:
            self.mouse_callback(
                self,
                event.xdata,
                event.ydata,
                button,
                is_dragging,
                key,
                dblclick,
                step,
            )

    def _modifiers_from_event(self, event):
        gui_event = getattr(event, "guiEvent", None)
        if gui_event is not None:
            mods = gui_event.modifiers()
            names = []
            if mods & Qt.ShiftModifier:
                names.append("shift")
            if mods & Qt.ControlModifier:
                names.append("cmd")
            if mods & Qt.AltModifier:
                names.append("alt")
            if mods & Qt.MetaModifier:
                names.append("ctrl")
            return "+".join(names) if names else None
        if self._modifiers:
            return "+".join(sorted(self._modifiers))
        return None

    def _on_draw(self, event):
        """Cache the background (without the animated highlight) after every full redraw."""
        self._bg = self.canvas.copy_from_bbox(self.ax.bbox)
        # Re-blit the highlight if one is active so it reappears after a resize/zoom
        if self._highlight_index is not None:
            self.ax.draw_artist(self._highlight_marker)
            self.canvas.blit(self.ax.bbox)

    def highlight_index(self, idx):
        """Highlight one of the points, replacing the previous highlight.

        Args:
            idx: The index of the point. Does nothing if this is None or out of range.
        """
        if idx is None or idx < 0 or idx >= len(self._points):
            return
        self._highlight_index = idx
        self._highlight_marker.set_offsets(self._points[idx])
        if self._bg is not None:
            # Fast path: restore static background, paint only the orange dot
            self.canvas.restore_region(self._bg)
            self.ax.draw_artist(self._highlight_marker)
            self.canvas.blit(self.ax.bbox)
        else:
            # Fallback before the first full draw has happened
            self.canvas.draw_idle()


class MWaveform(QWidget):
    """
    A plot of a whole waveform with lines at its slice points, that can highlight a section of it.

    Args:
        wave: A 1D NumPy array of samples.
        slice_points: The positions of the slices in samples, or None for no lines.
        parent: The parent widget.
    """
    def __init__(self, wave, slice_points, parent=None):
        super().__init__(parent)
        self._slice_points = slice_points
        self._wave_length = len(wave)

        fig = Figure(figsize=(6, 3), dpi=100)
        self.canvas = FigureCanvas(fig)
        self.ax = fig.add_subplot(111)

        self.ax.plot(wave, color="black", linewidth=0.6, alpha=0.85)

        if slice_points is not None and len(slice_points) > 0:
            self.ax.vlines(
                slice_points,
                ymin=wave.min(),
                ymax=wave.max(),
                color="steelblue",
                linewidth=0.6,
                alpha=0.6,
                zorder=2,
            )

        # Create a persistent highlight Polygon (animated=True excludes it from normal draws)
        self._slice_highlight = self.ax.axvspan(
            0, 1, color="orange", alpha=0.25, zorder=3, animated=True, visible=False
        )
        self._bg = None  # cached background for blitting

        self.ax.set_xlabel("Samples")
        self.ax.set_ylabel("Amplitude")

        self.canvas.mpl_connect("draw_event", self._on_draw)
        layout = QVBoxLayout(self)
        layout.addWidget(self.canvas)

    def _on_draw(self, event):
        """Cache the static background after every full redraw."""
        self._bg = self.canvas.copy_from_bbox(self.ax.bbox)
        if self._slice_highlight.get_visible():
            self.ax.draw_artist(self._slice_highlight)
            self.canvas.blit(self.ax.bbox)

    def highlight(self, start_frame, num_frames):
        """Highlight a section of the waveform, replacing the previous highlight. The section is cut off at the ends of the waveform.

        Args:
            start_frame: The first sample of the section.
            num_frames: The length of the section in samples. Does nothing if this is 0 or less.
        """
        if num_frames <= 0 or self._wave_length <= 0:
            return

        start_frame = int(max(0, start_frame))
        end_frame = int(min(start_frame + num_frames, self._wave_length))
        if start_frame >= end_frame:
            return

        # axvspan returns a Rectangle — update its position and width in-place
        self._slice_highlight.set_x(start_frame)
        self._slice_highlight.set_width(end_frame - start_frame)
        self._slice_highlight.set_visible(True)

        if self._bg is not None:
            self.canvas.restore_region(self._bg)
            self.ax.draw_artist(self._slice_highlight)
            self.canvas.blit(self.ax.bbox)
        else:
            self.canvas.draw_idle()


class GUIMessageReceiver(QObject):
    """Receives the messages Mojo sends to a key, and passes them to the GUI.

    Response callbacks run on the thread that polls Mojo, but widgets can only be touched from the GUI thread. This registers a callback for the key and emits its signals on the GUI thread, so they can be connected to anything that changes a widget:

        receiver = GUIMessageReceiver(mmm_audio, "rms")
        receiver.received.connect(self.show_rms)

    Create it on the GUI thread. It needs a running Qt application, so without a GUI use `MMMAudio.register_response_callback` directly. A key has only one callback, so to use a message in several places, connect them all to the same receiver.

    Signals:
        - `received`: Emitted once for every message, oldest first, with the value or list that was sent.
        - `received_all`: Emitted once per poll, with a list of every message sent since the last one. Use this to redraw once for many messages.

    Args:
        mmm_audio: The MMMAudio instance to receive messages from.
        key: The key the messages are sent to. If the Messenger in Mojo has a namespace, this is "namespace.key".
    """

    received = Signal(object)
    received_all = Signal(object)
    _polled = Signal(object)

    def __init__(self, mmm_audio, key: str, parent=None):
        super().__init__(parent)
        # crosses to the GUI thread here, so that even lambdas connected to the public signals run on it
        self._polled.connect(self._deliver, Qt.QueuedConnection)
        mmm_audio.register_response_callback(key, self._polled.emit)

    def _deliver(self, messages):
        self.received_all.emit(messages)
        for message in messages:
            self.received.emit(message)


class SpectrogramView(QWidget):
    """Displays the FFT windows sent by a `Spectrogram` in Mojo (see mmm_audio/FFT_Processes.mojo).

    There are two modes, which can be switched at any time with `set_mode`:

    - "scrolling": a spectrogram of the last few seconds, with time from left to right, frequency from bottom to top and level as color.
    - "spectrum": the current spectrum (the classic bouncing spectrum), with frequency from left to right and level from bottom to top. It rises immediately and falls at the speed of `decay`.

    The view receives the messages for its namespace itself, so each `Spectrogram` in a graph can have its own view. Hover over the display to read the time, frequency and level at the cursor.

    Args:
        mmm_audio: The MMMAudio instance running the graph with the `Spectrogram`.
        namespace: The namespace given to the `Spectrogram` in Mojo.
        mode: "scrolling" or "spectrum".
        windows_per_second: Must match the `windows_per_second` of the `Spectrogram`. Used for the time axis of the scrolling mode.
        seconds: How much time is on screen in the scrolling mode.
        min_freq: Low end of the log frequency axis in Hz.
        max_freq: High end of the log frequency axis in Hz.
        min_db: The bottom of the level scale. The top is 0 dB, a full scale sine wave.
        decay: How fast the spectrum mode falls, in dB per second. 0 holds the peaks forever, and float("inf") shows every window as it is. Can be changed at any time by setting `decay`.
        plot_size: The exact (width, height) of the plot in pixels, not counting the axes around it. By default the view resizes with its layout. See `set_plot_size`.
    """

    MODES = ("scrolling", "spectrum")
    MIN_SIZE = (500, 300)  # of the whole view, when it is resizable
    ROWS = 512  # points on the frequency axis
    FREQ_TICKS = [20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000]
    BACKGROUND = QColor("#0d0d0d")
    INK = QColor("#ffffff")
    INK_SECONDARY = QColor("#c3c2b7")
    GRID = QColor("#2c2c2a")
    LINE = QColor("#3987e5")
    FILL = QColor(57, 135, 229, 60)
    RAMP = ["#0d0d0d", "#0d366b", "#256abf", "#6da7ec", "#cde2fb"]  # quiet to loud

    def __init__(self, mmm_audio, namespace: str, mode: str = "scrolling", windows_per_second: float = 100.0, seconds: float = 10.0,
                 min_freq: float = 40.0, max_freq: float = 20000.0, min_db: float = -90.0, decay: float = 60.0, plot_size: tuple[int, int] | None = None, parent=None):
        super().__init__(parent)
        self.mmm_audio = mmm_audio
        self.namespace = namespace
        self.windows_per_second = windows_per_second
        self.seconds = seconds
        self.decay = decay
        self.min_freq = min_freq
        self.max_freq = max_freq
        self.min_db = min_db
        self.columns = max(1, round(seconds * windows_per_second))
        self.pixels = np.zeros((self.ROWS, self.columns), dtype=np.uint8)  # 0 is min_db, 255 is 0 dB
        self.spectrum = np.full(self.ROWS, min_db)  # what the spectrum mode shows in dB, from low to high frequencies
        self.colors = self._color_table()
        self.num_bins = 0  # found from the first window
        self.cursor = None
        self.plot_size = None
        self.setMinimumSize(*self.MIN_SIZE)
        self.setMouseTracking(True)
        self.set_mode(mode)
        if plot_size is not None:
            self.set_plot_size(plot_size)

        self.receiver = GUIMessageReceiver(mmm_audio, f"{namespace}.mags", parent=self)
        self.receiver.received_all.connect(self.add_spectrum)

    def set_mode(self, mode: str):
        """Switch between "scrolling" and "spectrum". Both are kept up to date, so nothing is lost by switching."""
        if mode not in self.MODES:
            raise ValueError(f"SpectrogramView mode must be one of {self.MODES}, not {mode!r}")
        self.mode = mode
        if self.plot_size is not None:
            self.set_plot_size(self.plot_size)  # the axes take up a different amount of space in each mode
        self.update()

    def set_plot_size(self, plot_size: tuple[int, int] | None):
        """Fix the plot to an exact (width, height) in pixels, or make the view resizable again with None.

        The axes are added around the plot, so the view itself is larger. In the scrolling mode, a size of (`columns`, `ROWS`) shows every FFT window and frequency row as exactly one pixel.
        """
        if plot_size is None:
            self.setMinimumSize(*self.MIN_SIZE)
            self.setMaximumSize(16777215, 16777215)  # Qt's default, which means no maximum
        else:
            width, height = plot_size
            if width < 1 or height < 1:
                raise ValueError(f"SpectrogramView plot_size must be at least 1 by 1, not {plot_size}")
            left, top, right, bottom = self._margins()
            self.setFixedSize(left + width + right, top + height + bottom)
        self.plot_size = plot_size

    def _color_table(self):
        stops = np.array([QColor(c).getRgb()[:3] for c in self.RAMP])
        positions = np.linspace(0, 255, len(self.RAMP))
        channels = [np.interp(np.arange(256), positions, stops[:, i]) for i in range(3)]
        return [QColor(*map(round, rgb)).rgb() for rgb in zip(*channels)]

    def _set_num_bins(self, num_bins: int):
        """Find the FFT bins that each row of the log frequency axis covers."""
        self.num_bins = num_bins
        window_size = (num_bins - 1) * 2
        self.full_scale = window_size / 4  # the magnitude of a full scale sine wave through the Hann window
        edges = self.min_freq * (self.max_freq / self.min_freq) ** np.linspace(1, 0, self.ROWS + 1)  # top to bottom
        edges = np.minimum(edges * window_size / self.mmm_audio.sample_rate.value, num_bins - 1)
        self.centers = np.sqrt(edges[:-1] * edges[1:])
        self.first = np.ceil(edges[1:]).astype(int)
        self.last = np.floor(edges[:-1]).astype(int)

    def add_spectrum(self, mags):
        """Scroll the display and add a new spectrum on the right. `mags` has one list of FFT magnitudes per window."""
        mags = np.asarray(mags)
        if mags.shape[1] != self.num_bins:
            self._set_num_bins(mags.shape[1])
        mags = mags[-self.columns:]
        db = 20.0 * np.log10(np.maximum(mags / self.full_scale, 1e-10))
        n = len(db)
        self.pixels[:, :-n] = self.pixels[:, n:].copy()
        for i, window in enumerate(db):
            # low rows are narrower than a bin, so interpolate. High rows cover several, so show the loudest.
            column = np.interp(self.centers, np.arange(self.num_bins), window)
            for row in np.flatnonzero(self.last > self.first):
                column[row] = window[self.first[row]:self.last[row] + 1].max()
            self.pixels[:, self.columns - n + i] = np.clip((1.0 - column / self.min_db) * 255.0, 0, 255)
            decayed = self.spectrum - self.decay / self.windows_per_second
            self.spectrum = np.clip(np.maximum(column[::-1], decayed), self.min_db, 0.0)
        self.update()

    def _margins(self):
        """The space for the axes: left, top, right, bottom. The scrolling mode has the level scale on the right."""
        return 56, 32, 76 if self.mode == "scrolling" else 24, 32

    def _plot_rect(self) -> QRectF:
        left, top, right, bottom = self._margins()
        return QRectF(self.rect()).adjusted(left, top, -right, -bottom)

    def _freq_ticks(self):
        """The label of every frequency tick, and its position from 0.0 (min_freq) to 1.0 (max_freq)."""
        for freq in self.FREQ_TICKS:
            if self.min_freq <= freq <= self.max_freq:
                label = f"{freq // 1000}k" if freq >= 1000 else str(freq)
                yield label, np.log(freq / self.min_freq) / np.log(self.max_freq / self.min_freq)

    def mouseMoveEvent(self, event):
        self.cursor = event.position()
        self.update()

    def leaveEvent(self, event):
        self.cursor = None
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.BACKGROUND)
        if self.mode == "scrolling":
            self._paint_scrolling(painter, self._plot_rect())
        else:
            self._paint_spectrum(painter, self._plot_rect())

    def _paint_spectrum(self, painter, plot):
        # level axis
        for i in range(4):
            y = plot.top() + plot.height() * i / 3
            painter.setPen(self.GRID)
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(self.INK_SECONDARY)
            painter.drawText(QRectF(0, y - 10, plot.left() - 10, 20), Qt.AlignRight | Qt.AlignVCenter, f"{self.min_db * i / 3 + 0.0:.0f}")
        painter.drawText(QRectF(0, 4, plot.left() - 10, 20), Qt.AlignRight | Qt.AlignVCenter, "dB")

        # frequency axis
        for label, position in self._freq_ticks():
            x = plot.left() + plot.width() * position
            painter.setPen(self.GRID)
            painter.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
            painter.setPen(self.INK_SECONDARY)
            painter.drawText(QRectF(x - 30, plot.bottom() + 6, 60, 20), Qt.AlignCenter, label)
        painter.drawText(QRectF(0, plot.bottom() + 6, plot.left() - 10, 20), Qt.AlignRight | Qt.AlignVCenter, "Hz")

        # each point is in the center of the frequencies it covers
        xs = plot.left() + plot.width() * (np.arange(self.ROWS) + 0.5) / self.ROWS
        ys = plot.top() + plot.height() * self.spectrum / self.min_db
        line = QPolygonF([QPointF(x, y) for x, y in zip(xs, ys)])
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(self.FILL)
        painter.drawPolygon(QPolygonF([QPointF(xs[0], plot.bottom()), *line, QPointF(xs[-1], plot.bottom())]))
        painter.setPen(QPen(self.LINE, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawPolyline(line)

        if self.cursor and plot.contains(self.cursor):
            position = (self.cursor.x() - plot.left()) / plot.width()
            freq = self.min_freq * (self.max_freq / self.min_freq) ** position
            level = self.spectrum[min(int(position * self.ROWS), self.ROWS - 1)]
            painter.setPen(QPen(self.INK_SECONDARY, 1, Qt.DotLine))
            painter.drawLine(QPointF(self.cursor.x(), plot.top()), QPointF(self.cursor.x(), plot.bottom()))
            painter.setPen(self.INK)
            text = f"{freq:.0f} Hz   {'≤ ' if level <= self.min_db else ''}{level:.0f} dB"
            painter.drawText(QRectF(plot.left(), 4, plot.width(), 20), Qt.AlignRight | Qt.AlignVCenter, text)

    def _paint_scrolling(self, painter, plot):
        image = QImage(self.pixels.data, self.columns, self.ROWS, self.columns, QImage.Format_Indexed8)
        image.setColorTable(self.colors)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawImage(plot, image)

        # frequency axis
        painter.setPen(self.INK_SECONDARY)
        for label, position in self._freq_ticks():
            y = plot.bottom() - plot.height() * position
            painter.drawText(QRectF(0, y - 10, plot.left() - 10, 20), Qt.AlignRight | Qt.AlignVCenter, label)
            painter.drawLine(QPointF(plot.left() - 6, y), QPointF(plot.left() - 1, y))
        painter.drawText(QRectF(0, 4, plot.left() - 10, 20), Qt.AlignRight | Qt.AlignVCenter, "Hz")

        # time axis
        for i in range(6):
            t = self.seconds * i / 5
            x = plot.right() - plot.width() * i / 5
            painter.drawLine(QPointF(x, plot.bottom()), QPointF(x, plot.bottom() + 5))
            painter.drawText(QRectF(x - 30, plot.bottom() + 6, 60, 20), Qt.AlignCenter, f"-{t:g} s" if i else "now")

        # level scale
        scale = QRectF(plot.right() + 14, plot.top(), 12, plot.height())
        gradient = QLinearGradient(scale.bottomLeft(), scale.topLeft())
        for i, color in enumerate(self.RAMP):
            gradient.setColorAt(i / (len(self.RAMP) - 1), QColor(color))
        painter.fillRect(scale, gradient)
        for i in range(4):
            y = scale.top() + scale.height() * i / 3
            painter.drawText(QRectF(scale.right() + 6, y - 10, 44, 20), Qt.AlignLeft | Qt.AlignVCenter, f"{self.min_db * i / 3 + 0.0:.0f}")
        painter.drawText(QRectF(scale.left(), 4, 50, 20), Qt.AlignLeft | Qt.AlignVCenter, "dB")

        if self.cursor and plot.contains(self.cursor):
            x = (self.cursor.x() - plot.left()) / plot.width()
            y = (self.cursor.y() - plot.top()) / plot.height()
            freq = self.max_freq * (self.min_freq / self.max_freq) ** y
            pixel = self.pixels[min(int(y * self.ROWS), self.ROWS - 1), min(int(x * self.columns), self.columns - 1)]
            level = self.min_db * (1.0 - pixel / 255.0)
            painter.setPen(QPen(self.INK_SECONDARY, 1, Qt.DotLine))
            painter.drawLine(QPointF(plot.left(), self.cursor.y()), QPointF(plot.right(), self.cursor.y()))
            painter.drawLine(QPointF(self.cursor.x(), plot.top()), QPointF(self.cursor.x(), plot.bottom()))
            painter.setPen(self.INK)
            text = f"{(x - 1.0) * self.seconds:.2f} s   {freq:.0f} Hz   {'≤ ' if pixel == 0 else ''}{level:.0f} dB"
            painter.drawText(QRectF(plot.left(), 4, plot.width(), 20), Qt.AlignRight | Qt.AlignVCenter, text)


class RMSMeter(QWidget):
    """A level meter: a bar with a peak hold, and the level in dB as a number.

    Call `set_rms` with every new amplitude, from the GUI thread. The number and the peak hold use the widget's text color, from its palette or a stylesheet (`RMSMeter { color: white; }`), so the meter works on light and dark backgrounds.

    Args:
        orientation: Qt.Horizontal or Qt.Vertical.
        number_position: Where the number goes. "above" or "after" the bar if horizontal, "above" or "below" it if vertical.
        min_db: The bottom of the level scale. The top is 0 dB.
        bar_thickness: The thickness of the bar in pixels.
        color: The color of the bar, as a QColor or anything QColor accepts, like "#3987e5" or "red". See `set_color`.
        font_size: The size of the number in pixels.

    These class attributes can also be changed, for every meter (`RMSMeter.PEAK_HOLD_SECONDS = 2.0`) or for only one (`meter.PEAK_HOLD_SECONDS = 2.0`):

    - `PEAK_HOLD_SECONDS`: How long the peak marker stays in place before it falls.
    - `PEAK_FALL_DB_PER_SECOND`: How fast the peak marker falls after that.
    - `TRACK`: The QColor of the empty part of the bar.
    - `GAP`: The space between the bar and the number in pixels. Set this before creating the meter, because it is part of its size.
    """

    PEAK_HOLD_SECONDS = 1.0
    PEAK_FALL_DB_PER_SECOND = 20.0
    GAP = 6
    TRACK = QColor(128, 128, 128, 60)

    def __init__(self, orientation=Qt.Horizontal, number_position: str = "above", min_db: float = -60.0, bar_thickness: int = 10, color="#3987e5", font_size: int = 14, parent=None):
        super().__init__(parent)
        positions = ("above", "after") if orientation == Qt.Horizontal else ("above", "below")
        if number_position not in positions:
            raise ValueError(f"number_position must be one of {positions} for this orientation, not {number_position!r}")
        self.orientation = orientation
        self.number_position = number_position
        self.min_db = min_db
        self.bar_thickness = bar_thickness
        self.set_color(color)
        self.db = min_db
        self.peak = min_db
        self.peak_time = self.last_time = perf_counter()

        self.number_font = QFont(self.font())
        self.number_font.setPixelSize(font_size)
        self.number_font.setBold(True)
        metrics = QFontMetrics(self.number_font)
        self.number_height = metrics.height()
        # wide enough for any level, so that the bar doesn't move when the number changes
        self.number_width = 4 + max(metrics.horizontalAdvance(t) for t in (f"< {min_db:.0f} dB", f"{min_db - 0.1:.1f} dB"))

        if orientation == Qt.Vertical:
            self.setMinimumSize(max(self.number_width, bar_thickness), self.number_height + self.GAP + 56)
            self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        else:
            if number_position == "above":
                self.setMinimumSize(self.number_width, self.number_height + self.GAP + bar_thickness)
            else:
                self.setMinimumSize(self.number_width + 60, max(self.number_height, bar_thickness))
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def sizeHint(self):
        return self.minimumSize().expandedTo(QSize(0, 160) if self.orientation == Qt.Vertical else QSize(160, 0))

    def set_color(self, color):
        """Change the color of the bar."""
        color = QColor(color)
        if not color.isValid():
            raise ValueError("RMSMeter color is not a valid color")
        self.color = color
        self.update()

    def set_rms(self, amp: float):
        """Show a new RMS amplitude."""
        self.db = max(ampdb(amp), self.min_db)  # ampdb is -inf for silence
        now = perf_counter()
        if self.db >= self.peak:
            self.peak = self.db
            self.peak_time = now
        else:
            # fall for the time since the last update, not counting any of it that was still part of the hold
            falling = min(now - self.last_time, now - self.peak_time - self.PEAK_HOLD_SECONDS)
            if falling > 0:
                self.peak = max(self.peak - self.PEAK_FALL_DB_PER_SECOND * falling, self.db)
        self.last_time = now
        self.update()

    def _rects(self):
        """The areas of the bar and the number, and the alignment of the number."""
        w, h = self.width(), self.height()
        thick, high, gap = self.bar_thickness, self.number_height, self.GAP
        if self.orientation == Qt.Vertical:
            above = self.number_position == "above"
            bar = QRectF((w - thick) / 2, high + gap if above else 0, thick, h - high - gap)
            return bar, QRectF(0, 0 if above else h - high, w, high), Qt.AlignCenter
        if self.number_position == "above":
            top = (h - high - gap - thick) / 2
            return QRectF(0, top + high + gap, w, thick), QRectF(0, top, w, high), Qt.AlignRight | Qt.AlignVCenter
        return QRectF(0, (h - thick) / 2, w - self.number_width - gap, thick), QRectF(w - self.number_width, 0, self.number_width, h), Qt.AlignRight | Qt.AlignVCenter

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        bar, number, alignment = self._rects()
        ink = self.palette().color(QPalette.WindowText)

        painter.setFont(self.number_font)
        painter.setPen(ink)
        painter.drawText(number, alignment, f"{self.db:.1f} dB" if self.db > self.min_db else f"< {self.min_db:.0f} dB")

        vertical = self.orientation == Qt.Vertical
        length = bar.height() if vertical else bar.width()
        norm = lambda db: clip((db - self.min_db) / -self.min_db, 0.0, 1.0)
        # an area of the bar, from start to start + size along its length
        part = lambda start, size: QRectF(bar.left(), bar.bottom() - start - size, bar.width(), size) if vertical else QRectF(bar.left() + start, bar.top(), size, bar.height())

        painter.setPen(Qt.NoPen)
        radius = min(4, self.bar_thickness / 2)
        painter.setBrush(self.TRACK)
        painter.drawRoundedRect(bar, radius, radius)
        if self.db > self.min_db:
            painter.setBrush(self.color)
            painter.drawRoundedRect(part(0, max(length * norm(self.db), 4)), radius, radius)
        if self.peak > self.min_db:
            painter.setBrush(ink)
            painter.drawRect(part((length - 2) * norm(self.peak), 2))


class HistoryPlot(QWidget):
    """A scrolling line of the last few seconds of any value that is updated at a steady rate: a level, a pitch, an envelope, an LFO...

    Call `add_value` with every new value, from the GUI thread. There is one point per value, so this isn't meant for audio samples. See `MWaveform` for the waveform of a whole buffer.

    Args:
        min_val: The value at the bottom of the plot.
        max_val: The value at the top of the plot. Values outside of the range are drawn at the edge.
        updates_per_second: How often `add_value` will be called.
        seconds: How much time is on screen.
    """

    LINE = QColor("#3987e5")
    BASELINE = QColor(128, 128, 128, 60)

    def __init__(self, min_val: float = 0.0, max_val: float = 1.0, updates_per_second: float = 30.0, seconds: float = 5.0, parent=None):
        super().__init__(parent)
        if min_val >= max_val:
            raise ValueError("HistoryPlot min_val must be less than max_val")
        self.min_val = min_val
        self.max_val = max_val
        size = max(2, round(seconds * updates_per_second))
        self.values = deque([min_val] * size, maxlen=size)
        self.setMinimumSize(60, 30)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def sizeHint(self):
        return QSize(160, 60)

    def add_value(self, value: float):
        """Scroll the plot and add a new value on the right."""
        self.values.append(clip(value, self.min_val, self.max_val))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        plot = QRectF(self.rect()).adjusted(1, 1, -1, -1)  # room for the width of the line
        painter.setPen(QPen(self.BASELINE, 1))
        painter.drawLine(plot.bottomLeft(), plot.bottomRight())
        path = QPainterPath()
        for i, value in enumerate(self.values):
            x = plot.left() + plot.width() * i / (len(self.values) - 1)
            y = plot.bottom() - plot.height() * (value - self.min_val) / (self.max_val - self.min_val)
            path.lineTo(x, y) if i else path.moveTo(x, y)
        painter.setPen(QPen(self.LINE, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawPath(path)
