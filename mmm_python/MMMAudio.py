"""
MMMAudio with Dedicated Process
Runs audio processing in a separate process on its own CPU core
"""
import asyncio
import threading
import sys, os

import numpy as np
import ctypes
import multiprocessing as mp
import queue
from math import ceil
from typing import Optional, Tuple, List
from enum import IntEnum, unique
from collections import namedtuple

from mmm_python import ctrl_c

class MouseGetter:
    _instance = None  # Singleton instance
    
    def __init__(self, system):
        self.width = 0
        self.height = 0
        self.system = system
        self.pyautogui = None
        self.evdev_device = None
        self.use_pyauto = False

        system = system.lower()

        if system in ["darwin", "windows"]:
            import pyautogui
            # print(f"Using pyautogui for mouse tracking on {system}")
            self.pyautogui = pyautogui
            self.width, self.height = pyautogui.size()
            # print(self.width, self.height)
            self.use_pyauto = True
            
        elif system == "linux":
            session_type = os.environ.get("XDG_SESSION_TYPE", "").lower()
            
            if session_type == "wayland":
                print("Wayland detected. Global mouse tracking may not work without additional setup.")
            else:
                import pyautogui
                self.pyautogui = pyautogui
                self.width, self.height = pyautogui.size()
                self.use_pyauto = True

    @classmethod
    def get_instance(cls):
        """Get or create the singleton MouseGetter instance."""
        if cls._instance is None:
            cls._instance = cls(sys.platform)
        return cls._instance

    def position(self):
        if not self.use_pyauto or self.pyautogui is None:
            return (0.5, 0.5)  # Default center position
        x, y = self.pyautogui.position()
        # Prevent DivisionByZero if sizing failed
        if self.width == 0 or self.height == 0:
            return (x, y)
        return (x / self.width, y / self.height)
            

@unique  # each value is an index into command_handlers
class AudioCommand(IntEnum):
    STOP_PROCESS = 0
    START_AUDIO = 1
    STOP_AUDIO = 2
    SEND_BOOL = 3
    SEND_BOOLS = 4
    SEND_FLOAT = 5
    SEND_FLOATS = 6
    SEND_INT = 7
    SEND_INTS = 8
    SEND_TRIG = 9
    SEND_STRING = 10
    SEND_STRINGS = 11
    GET_SAMPLES = 12
    UPDATE_MOUSE = 13  # New command for mouse updates
    SET_SCREEN_DIMS = 14  # New command for screen dimensions
    GET_DEVICES = 15 # Command for getting audio devices when exported using PyInstaller
    POLL_MSGS = 16
    SET_LISTENING = 17  # Whether any callbacks are registered for messages from Mojo

class MMMAudio:
    """
    MMMAudio class that runs in its own dedicated process.
    All audio processing happens in a separate process,
    while the main process can send commands and parameter changes.
    """

    instances = []
    _mouse_thread = None
    _mouse_stop_flag = None
    _mouse_getter = None

    @classmethod
    def get_audio_devices(cls, print_them=True):
        """Get a list of available audio devices with their input/output capabilities.

        Args:
            print_them: If True, prints the devices to the console.

        Returns:
            A named tuple containing two dictionaries: (in_devices, out_devices).
            Each dictionary maps device index to a list of [name, max_channels, sample_rate].
        """
        ret_devices = namedtuple('Devices', ['in_devices', 'out_devices'])(dict(), dict())

        # portaudio_ffi is a standalone Mojo module - it pulls in no graph and
        # no part of mmm_audio, so asking for the device list costs one small
        # compile rather than a whole graph's worth.
        import mojo.importer
        from mmm_audio import portaudio_ffi

        in_devices, out_devices = portaudio_ffi.get_audio_devices()
        ret_devices[0].update({int(i): list(info) for i, info in in_devices.items()})
        ret_devices[1].update({int(i): list(info) for i, info in out_devices.items()})

        if print_them:
            for i in sorted(set(ret_devices[0]) | set(ret_devices[1])):
                if i in ret_devices[0]:
                    name, channels, rate = ret_devices[0][i]
                    print(f"Input  Device {i}: \"{name}\", Channels: {channels}, Sample Rate: {rate} Hz")
                if i in ret_devices[1]:
                    name, channels, rate = ret_devices[1][i]
                    print(f"Output Device {i}: \"{name}\", Channels: {channels}, Sample Rate: {rate} Hz")
                print("")

        return ret_devices

    def py_get_audio_devices(self):
        self.command_queue.put((AudioCommand.GET_DEVICES, None))
       
        devices = {}
        # Wait for response
        try:
            response = self.response_queue.get(timeout=30.0)
            if response[0] == "DEVICES":

                for i in range(len(response[1])//3):
                    idx = i * 3

                    devices[response[1][idx]] = {"max_input_channels": response[1][idx + 1]}
                    devices[response[1][idx]]["max_output_channels"] = response[1][idx + 2]

                return devices
            else:
                print(f"[Main] Unexpected response: {response[0]}")
                # return np.zeros((samples, self.num_output_channels))
        except Exception as e:
            print(f"[Main] Error getting samples: {e}")
            # return np.zeros((samples, self.num_output_channels))

    def __init__(
        self,
        blocksize: int = 64,
        num_input_channels: int = 2,
        num_output_channels: int = 2,
        in_device: str | None = "default",
        out_device: str | None = "default",
        graph_name: str = "FeedbackDelays",
        package_name: str = "examples",
        audio_init_timeout: float = 10.0,
        release: None | tuple[str, str] = None
    ):
        self.ctx = mp.get_context("spawn")

        # Store configuration
        self.blocksize = blocksize
        self.num_input_channels = num_input_channels
        self.num_output_channels = num_output_channels
        self.in_device = in_device
        self.out_device = out_device
        self.graph_name = graph_name
        self.package_name = package_name
        
        # Process control - ALL from self.ctx
        self.process = None
        self.stop_flag = self.ctx.Event()
        self.audio_running = self.ctx.Value(ctypes.c_bool, False)
        self.process_ready = self.ctx.Event()
        self.command_queue = self.ctx.Queue()
        self.response_queue = self.ctx.Queue()
        # Messages from Mojo get their own queue, so the polling thread and calls
        # like get_samples() can't take each other's replies
        self.message_queue = self.ctx.Queue()
        self.sample_rate = self.ctx.Value(ctypes.c_int, 0)
        self.release = release
        # Shared values for real-time parameter control
        self.shared_float_params = {}
        self.shared_int_params = {}
        
        
        from mmm_python import Scheduler
        self.response_callbacks = {}
        self.response_key_flags = []
        self.response_scheduler = Scheduler(daemon=True)  # polling shouldn't keep Python running
        self.poll_rate = 0.01

        MMMAudio.instances.append(self)

        ctrl_c.set_handler(self._handle_ctrl_c)

        self.start_process(audio_init_timeout)

    @classmethod
    def compile(cls, graph_name: str, package_name: str):
        """Compile the Mojo graph and create the bridge module."""
        import os, sys
        print(f"[Compile] Starting compile for {graph_name} from {package_name}", flush=True)
        try:
            from mmm_python.graph_bridge import load_graph_bridge

            engine, graph_lib = load_graph_bridge(graph_name, package_name)
            print(f"Compiled Mojo graph '{graph_name}' from package '{package_name}'. It is ready to run.")
            return engine, graph_lib
        except Exception as e:
            print(f"[Compile] Error: {e}", flush=True)
            import traceback
            traceback.print_exc()
            sys.stdout.flush()
            return None

    @classmethod
    def exit_all(cls):
        """Stop all instances, every Scheduler and every OSCServer, and exit"""
        print("\nStopping all audio instances...")
        ctrl_c.stop_threads()
        cls.stop_mouse()
        for instance in cls.instances:
            instance.stop_audio()
            instance.stop_process()
        # in a Qt callback, the script exits after app.exec() returns
        if not ctrl_c.end_qt_loop():
            sys.exit(0)

    @classmethod
    def start_mouse(cls):
        """Start mouse tracking in the main process and send updates to all instances."""
        if cls._mouse_thread is not None and cls._mouse_thread.is_alive():
            # print("[Main] Mouse tracking already running")
            return cls._mouse_getter.width, cls._mouse_getter.height
        
        cls._mouse_getter = MouseGetter.get_instance()
        cls._mouse_stop_flag = threading.Event()
        
        # Send screen dimensions to all instances
        if cls._mouse_getter.use_pyauto:
            for instance in cls.instances:
                instance.set_screen_dims(cls._mouse_getter.width, cls._mouse_getter.height)
        
        async def get_mouse_position(delay: float = 0.01):
            while not cls._mouse_stop_flag.is_set():
                try:
                    x, y = cls._mouse_getter.position()
                    # Send mouse position to all instances via their command queues
                    for instance in cls.instances:
                        # don't pile up positions in the queue while a graph is still compiling
                        if instance.process_ready.is_set():
                            instance.update_mouse_pos(x, y)
                except Exception as e:
                    pass
                await asyncio.sleep(delay)
        
        if cls._mouse_getter.use_pyauto:
            cls._mouse_thread = threading.Thread(
                target=asyncio.run,
                args=(get_mouse_position(0.01),),
                daemon=True
            )
            cls._mouse_thread.start()
            # print("[Main] Mouse tracking started")
        
        return cls._mouse_getter.width, cls._mouse_getter.height

    @classmethod
    def stop_mouse(cls):
        """Stop the mouse tracking thread."""
        if cls._mouse_stop_flag is not None:
            cls._mouse_stop_flag.set()
        if cls._mouse_thread is not None:
            cls._mouse_thread.join(timeout=1.0)
            cls._mouse_thread = None
        # print("[Main] Mouse tracking stopped")

    def _handle_ctrl_c(self):
        """Stop everything and exit when Ctrl+C is pressed"""
        print("\nReceived Ctrl+C, stopping audio...")
        self.exit_all()
        
    def start_process(self, audio_init_timeout: float = 10.0):
        """Start the audio process"""
        if self.process is not None and self.process.is_alive():
            print("[Main] Audio process already running")
            return
        
        self.stop_flag.clear()
        self.process_ready.clear()
        
        self.process = self.ctx.Process(
            target=MMMAudio._audio_process_main,
            args=(
                self.blocksize,
                self.num_input_channels,
                self.num_output_channels,
                self.in_device,
                self.out_device,
                self.graph_name,
                self.package_name,
                self.stop_flag,
                self.audio_running,
                self.process_ready,
                self.command_queue,
                self.response_queue,
                self.message_queue,
                self.sample_rate,
                self.release
            )
        )
        self.process.start()
        print(f"[Main] Audio process started (PID: {self.process.pid})")
        
        if MMMAudio._mouse_thread is None or not MMMAudio._mouse_thread.is_alive():
            MMMAudio.start_mouse()
        elif MMMAudio._mouse_getter.use_pyauto:
            # mouse already running for another instance - this one still needs the dims
            self.set_screen_dims(MMMAudio._mouse_getter.width, MMMAudio._mouse_getter.height)

        # Wait for process to be ready
        if self.process_ready.wait(timeout=audio_init_timeout):
            print(f"[Main] Audio process ready, sample rate: {self.sample_rate.value}")
        else:
            print("[Main] Warning: Audio process still initializing (compile is taking a while) - it will start when ready")
    
    def stop_process(self):
        """Stop the audio process and clean up resources"""
        if self.process is None:
            return
        
        print("[Main] Stopping audio process...")
        self.stop_flag.set()
        
        # Send stop command
        self.command_queue.put((AudioCommand.STOP_PROCESS, None))
        
        self.process.join(timeout=5.0)
        if self.process.is_alive():
            print("[Main] Force terminating audio process")
            self.process.terminate()
            self.process.join(timeout=1.0)
        
        print("[Main] Audio process stopped")
        self.process = None
    
    def start_audio(self):
        """Start audio streaming in the audio process"""
        from mmm_python import Scheduler
        
        
        self.response_scheduler.stop_routs()
        
        
        
        async def receive_message_loop():
            while True:
                if len(self.response_callbacks):
                    
                    self.poll_incoming_msgs(list(self.response_callbacks))
                        # self.clear_out_msgs()
                await asyncio.sleep(self.poll_rate)
        self.response_scheduler.start_thread()
        self.response_scheduler.sched(receive_message_loop())
        # self.response_scheduler = asyncio.create_task(receive_message_loop())
        
        self._send_listening()
        self.command_queue.put((AudioCommand.START_AUDIO, None))
    
    def stop_audio(self):
        """Stop audio streaming in the audio process"""
        
        self.response_scheduler.stop_routs()
        
        self.command_queue.put((AudioCommand.STOP_AUDIO, None))
    
    def is_running(self) -> bool:
        """Check if audio is currently running"""
        return self.audio_running.value
    
    def is_process_alive(self) -> bool:
        """Check if the audio process is alive"""
        return self.process is not None and self.process.is_alive()
    
    # =========================================================================
    # Message sending methods
    # =========================================================================
    
    def send_bool(self, key: str, value: bool):
        """Send a bool message to the Mojo audio engine."""
        self.command_queue.put((AudioCommand.SEND_BOOL, (key, value)))
    
    def send_bools(self, key: str, values: List[bool]):
        """Send a list of bool messages to the Mojo audio engine."""
        self.command_queue.put((AudioCommand.SEND_BOOLS, (key, values)))
    
    def send_float(self, key: str, value: float):
        """Send a float to the Mojo audio engine."""
        self.command_queue.put((AudioCommand.SEND_FLOAT, (key, value)))
    
    def send_floats(self, key: str, values: List[float]):
        """Send a list of floats to the Mojo audio engine."""
        self.command_queue.put((AudioCommand.SEND_FLOATS, (key, values)))
    
    def send_int(self, key: str, value: int):
        """Send an integer to the Mojo audio engine."""
        self.command_queue.put((AudioCommand.SEND_INT, (key, value)))
    
    def send_ints(self, key: str, values: List[int]):
        """Send a list of integers to the Mojo audio engine."""
        self.command_queue.put((AudioCommand.SEND_INTS, (key, values)))
    
    def route_raw_midi(self, message: List[int], namespace: str = None):
        """Forward a raw MIDI message (such as the bytes given to a supriya_midi MidiIn callback) to the MMMAudio audio engine with send_ints() messages.

        Args:
            message (List[int]): The raw MIDI message as a list of integers.
            namespace (str, optional): A namespace prefix for the MIDI messages. Defaults to None.

        Messages are send with the following keys. These keys are standardized for MIDI messages.
        This is so that a graph can consistently handle MIDI messages regardless of the source. (Python or a DAW when exporting to a VST plugin)

        | name                    | values                       |
        |-------------------------|------------------------------|
        | "midi_note_on"          | [channel, note, velocity]    |
        | "midi_note_off"         | [channel, note, velocity]    |
        | "midi_cc"               | [channel, controller, value] |
        | "midi_pitch_bend"       | [channel, value] (0 to 16383, 8192 is no bend) |
        | "midi_poly_aftertouch"  | [channel, note, pressure]    |
        | "midi_channel_pressure" | [channel, pressure]          |
        | "midi_program_change"   | [channel, program]           |

        All messages are sent with send_ints, so read them in the graph with
        Messenger.notify_update_all into a List[List[Int]].

        A note on with a velocity of 0 is sent as a note off. System messages are ignored.
        """
        if namespace is not None:
            n_s = namespace+"."
        else:
            n_s = ""
        if len(message) < 2 or message[0] < 0x80 or message[0] >= 0xF0:
            return
        kind = message[0] & 0xF0
        channel = (message[0] & 0x0F) + 1
        if kind in (0xC0, 0xD0):
            self.send_ints(n_s + ("midi_program_change" if kind == 0xC0 else "midi_channel_pressure"), [channel, message[1]])
            return
        if len(message) < 3:
            return
        if kind == 0x90 and message[2] > 0:
            self.send_ints(n_s + "midi_note_on", [channel, message[1], message[2]])
        elif kind in (0x80, 0x90):
            self.send_ints(n_s + "midi_note_off", [channel, message[1], message[2] if kind == 0x80 else 0])
        elif kind == 0xA0:
            self.send_ints(n_s + "midi_poly_aftertouch", [channel, message[1], message[2]])
        elif kind == 0xB0:
            self.send_ints(n_s + "midi_cc", [channel, message[1], message[2]])
        elif kind == 0xE0:
            self.send_ints(n_s + "midi_pitch_bend", [channel, message[1] | (message[2] << 7)])

    def send_trig(self, key: str):
        """Send a trigger message to the Mojo audio engine."""
        self.command_queue.put((AudioCommand.SEND_TRIG, (key,)))
    
    def send_string(self, key: str, value: str):
        """Send a string message to the Mojo audio engine."""
        self.command_queue.put((AudioCommand.SEND_STRING, (key, value)))
    
    def send_strings(self, key: str, args: List[str]):
        """Send a list of string messages to the Mojo audio engine."""
        self.command_queue.put((AudioCommand.SEND_STRINGS, (key, args)))
    
    def update_mouse_pos(self, x: float, y: float):
        """Send mouse position update to the audio process."""
        self.command_queue.put((AudioCommand.UPDATE_MOUSE, (x, y)))
    
    def set_screen_dims(self, width: int, height: int):
        """Send screen dimensions to the audio process."""
        self.command_queue.put((AudioCommand.SET_SCREEN_DIMS, (width, height)))
    
    # =========================================================================
    # Message receiving methods
    # =========================================================================
    
    
    def register_response_callback(self, key: str, callback):
        """
        Register a callback function when Python receives a message from Mojo on a specific address. 
        
        Arguments:
            key: The key that the message is sent to.
            callback: A callback function to be ran when a message is received on the specified key. It is passed a list of everything sent to the key since the last poll, oldest first: values for send_float/int/bool/string, lists for send_floats/ints/bools/strings, and a single True for send_trig, however many trigs were sent.

        If the Messenger in Mojo has a namespace, the key is "namespace.key". Messages sent while no callbacks are registered are discarded. Once there is one, messages to any other key are discarded with a warning.

        Callbacks run on the thread that polls Mojo, not on the main thread. GUI widgets can only be changed from the main thread, so in a GUI the callback should emit a Qt signal, as in examples/tests/TestRMSDisplay.py.
        """
        self.response_callbacks[key] = callback
        self._send_listening()
    
    def deregister_response_callback(self, key: str):
        """
        Remove a callback.
        """
        self.response_callbacks.pop(key, None)
        self._send_listening()

    def _send_listening(self):
        """Tell Mojo whether there are any callbacks, so that it only sends messages that will be read."""
        self.command_queue.put((AudioCommand.SET_LISTENING, bool(self.response_callbacks)))
        
    def poll_incoming_msgs(self, keys: list):
        """
        Poll Mojo for outgoing messages. If a callback function is registered to a specific key, run that callback function for the incoming data.
        """
        
        self.command_queue.put((AudioCommand.POLL_MSGS, (keys,)))
        
        try:
            replies = [self.message_queue.get(timeout=1.0)]
        except queue.Empty:
            return  # the audio process is busy, so the reply is picked up by a later poll
        
        # Catch up on any replies that earlier polls didn't wait for
        while True:
            try:
                replies.append(self.message_queue.get_nowait())
            except queue.Empty:
                break
        
        for received in replies:
            for key, vals in received.items():
                callback = self.response_callbacks.get(key)
                if callback is None:
                    continue
                try:
                    callback(vals)
                except Exception as e:
                    print(f"[Main] Error in the response callback for '{key}': {e!r}")
    
    # =========================================================================
    # Methods that need response from audio process
    # =========================================================================
    
    def get_samples(self, samples: int) -> np.ndarray:
        """Get samples from the audio process (blocking call)."""
        self.command_queue.put((AudioCommand.GET_SAMPLES, samples))
        
        # Wait for response
        try:
            response = self.response_queue.get(timeout=30.0)
            if response[0] == "SAMPLES":
                return response[1]
            else:
                print(f"[Main] Unexpected response: {response[0]}")
                return np.zeros((samples, self.num_output_channels))
        except Exception as e:
            print(f"[Main] Error getting samples: {e}")
            return np.zeros((samples, self.num_output_channels))
    
    def plot(self, samples: int, clear: bool = True):
        """Plot samples from the audio process."""
        import matplotlib.pyplot as plt
        
        returned_samples = self.get_samples(samples)
        
        num_channels = returned_samples.shape[1] if len(returned_samples.shape) > 1 else 1
        
        # Calculate height: 3 inches per channel, but cap at 800 pixels (~8 inches at 100 dpi)
        plot_height = min(3 * num_channels, 8)
        
        fig, axes = plt.subplots(num_channels, 1, figsize=(10, plot_height))
        if num_channels == 1:
            axes = [axes]
        
        
        for ch in range(num_channels):
            ax = axes[ch]
            if num_channels > 1:
                ax.plot(returned_samples[:, ch])
            else:
                ax.plot(returned_samples)
            min_val = np.min(returned_samples[:, ch])
            max_val = np.max(returned_samples[:, ch])
            ax.set_ylim(min_val, max_val)
            ax.set_title(f'Channel {ch}')
            ax.set_xlabel("Samples")
            ax.set_ylabel("Amplitude")
            ax.grid()
        
        plt.tight_layout()
        plt.show(block=False)
        
        return returned_samples
    
    @classmethod
    def fake_mouse(cls, x_size: float = 300, y_size: float = 300):
        """Create a GUI slider that sends fake mouse positions to all instances."""
        from mmm_python.GUI import Slider2D
        from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout

        # Use existing QApplication if it exists, otherwise create a new one
        app = QApplication.instance()
        if app is None:
            app = QApplication([])
            app_created = True
        else:
            app_created = False

        app.quitOnLastWindowClosed = True 

        # Create the main window
        window = QWidget()
        window.setWindowTitle("Fake Mouse Position Controller")
        window.resize(int(x_size), int(y_size))

        # Create layout
        layout = QVBoxLayout()

        slider2d = Slider2D(x_size, y_size)

        def on_slider_change(x, y):
            # Send to all MMMAudio instances
            for instance in cls.instances:
                instance.update_mouse_pos(x, y)

        slider2d.valueChanged.connect(on_slider_change)
        layout.addWidget(slider2d)
        window.setLayout(layout)
        window.show()

        # Only run exec() if we created the app (no existing event loop)
        if app_created:
            app.exec()
        
        return window  # Return window so it can be kept alive if needed

    # =========================================================================
    # Static method that runs in the separate process
    # =========================================================================
        
    @staticmethod
    def _audio_process_main(
        blocksize: int,
        num_input_channels: int,
        num_output_channels: int,
        in_device: str,
        out_device: str,
        graph_name: str,
        package_name: str,
        stop_flag,
        audio_running,
        process_ready,
        command_queue,
        response_queue,
        message_queue,
        sample_rate_value,
        release : None | tuple[str, str] = None
    ):
        """
        Main function for the audio process.
        """
        print("[Child] Process started", flush=True)
        import sys
        print(f"[Child] Python: {sys.version}", flush=True)
        import os
        import traceback
        pid = os.getpid()
        
        try:
            print(f"[PID {pid}] Audio process starting...")
            sys.stdout.flush()
            
            # Move all imports inside the try block
            import numpy as np
            from math import ceil

            sys.stdout.flush()

            # =========================================================================
            # Initialize Mojo bridge - PortAudio lives entirely on the Mojo side
            # =========================================================================
            if not release:
                compiled = MMMAudio.compile(graph_name, package_name)
            else:
                from mmm_python.graph_bridge import load_extension, ENGINE_NAME
                compiled = load_extension(ENGINE_NAME, release[0]), release[1]
            if compiled is None:
                raise RuntimeError(
                    f"could not compile graph '{graph_name}' from package '{package_name}'"
                )
            engine, graph_lib = compiled

            # =========================================================================
            # Initialize the Mojo audio bridge
            #
            # An empty device name means "leave this direction closed". The
            # bridge resolves the rest against PortAudio, clamps the channel
            # counts to what the devices actually have, and takes the sample
            # rate from the devices themselves.
            # =========================================================================

            d = {
                "block_size": blocksize,
                "num_in_chans": num_input_channels,
                "num_out_chans": num_output_channels,
                "in_device": in_device or "",
                "out_device": out_device or "",
                "graph_lib": graph_lib,
            }
            mmm_audio_bridge = engine.MMMAudioBridge(d)

            config = mmm_audio_bridge.get_config()
            sample_rate = int(config["sample_rate"])
            actual_input_channels = int(config["num_in_chans"])
            actual_output_channels = int(config["num_out_chans"])
            sample_rate_value.value = sample_rate

            print(f"[PID {pid}] Using input device: {config['in_device']}")
            print(f"[PID {pid}] Using output device: {config['out_device']}")
            print(f"[PID {pid}] Sample rate: {sample_rate}, Block size: {blocksize}")
            print(f"[PID {pid}] Input channels: {actual_input_channels}, Output channels: {actual_output_channels}")
            sys.stdout.flush()

            # =========================================================================
            # Open the PortAudio stream
            #
            # It stays open for the life of the process, writing silence until
            # start_audio; that way starting and stopping the graph doesn't
            # reopen the device. The callback runs on PortAudio's own thread
            # without touching Python, so there is no queue between input and
            # output any more and no lock to hold here - the bridge serializes
            # the audio thread against these commands itself.
            # =========================================================================

            mmm_audio_bridge.open_audio_stream()
            sys.stdout.flush()

            # =========================================================================
            # Signal ready
            # =========================================================================
            process_ready.set()
            
            print(f"[PID {pid}] Audio process ready")
            sys.stdout.flush()
            
            # =========================================================================
            # Command handlers
            # =========================================================================

            def handle_stop_process(args):
                print(f"[PID {pid}] Received stop command")
                sys.stdout.flush()
                return False

            def handle_start_audio(args):
                mmm_audio_bridge.start_audio()
                audio_running.value = True
                print(f"[PID {pid}] Audio activated")
                sys.stdout.flush()
                return True

            def handle_stop_audio(args):
                mmm_audio_bridge.stop_audio()
                audio_running.value = False
                print(f"[PID {pid}] Audio deactivated")
                sys.stdout.flush()
                return True

            def handle_send_bool(args):
                key, value = args
                mmm_audio_bridge.update_bool_msg([key, value])
                return True
            
            def handle_send_bools(args):
                key, values = args
                key_vals = [key]
                key_vals.extend(values)
                mmm_audio_bridge.update_bools_msg(key_vals)
                return True

            def handle_send_float(args):
                key, value = args
                mmm_audio_bridge.update_float_msg([key, value])
                return True

            def handle_send_floats(args):
                key, values = args
                key_vals = [key]
                key_vals.extend(values)
                mmm_audio_bridge.update_floats_msg(key_vals)
                return True

            def handle_send_int(args):
                key, value = args
                mmm_audio_bridge.update_int_msg([key, value])
                return True

            def handle_send_ints(args):
                key, values = args
                key_vals = [key]
                key_vals.extend([int(i) for i in values])
                mmm_audio_bridge.update_ints_msg(key_vals)
                return True

            def handle_send_trig(args):
                key = args[0]
                mmm_audio_bridge.update_trig_msg([key])
                return True

            def handle_send_string(args):
                key, value = args
                mmm_audio_bridge.update_string_msg([key, str(value)])
                return True

            def handle_send_strings(args):
                key, values = args
                key_vals = [key]
                key_vals.extend(values)
                mmm_audio_bridge.update_strings_msg(key_vals)
                return True

            def handle_get_samples(args):
                samples = args
                blocks = ceil(samples / blocksize)
                waveform = np.zeros(
                    samples * actual_output_channels,
                    dtype=np.float64
                ).reshape(samples, actual_output_channels)

                # next() reads the input buffer as float32, so it has to be
                # float32 here too
                in_buf = np.zeros(
                    (blocksize, actual_input_channels),
                    dtype=np.float32
                )
                temp_out = np.zeros(
                    (blocksize, actual_output_channels),
                    dtype=np.float64
                )

                # Rendering offline advances the same graph the audio thread
                # is running. The bridge's graph lock keeps the two from
                # overlapping, but left running they'd hand blocks back and
                # forth and the waveform would come back stitched together out
                # of every other block - so stop the graph for the duration.
                was_running = bool(audio_running.value)
                if was_running:
                    mmm_audio_bridge.stop_audio()
                try:
                    for i in range(blocks):
                        mmm_audio_bridge.next(in_buf, temp_out)
                        for j in range(temp_out.shape[0]):
                            if i * blocksize + j < samples:
                                waveform[i * blocksize + j] = temp_out[j]
                finally:
                    if was_running:
                        mmm_audio_bridge.start_audio()

                response_queue.put(("SAMPLES", waveform))
                return True

            def handle_update_mouse(args):
                x, y = args
                mmm_audio_bridge.update_mouse_pos([x, y])
                return True

            def handle_set_screen_dims(args):
                width, height = args
                mmm_audio_bridge.set_screen_dims((width, height))
                return True

            def handle_get_devices(args):
                devices = mmm_audio_bridge.py_get_devices()
                response_queue.put(("DEVICES", devices))
                return True

            
            def handle_poll_incoming_msgs(args):
                received = {key: [] for key in args[0]}
                # Reads the outgoing messages and clears them in one locked step
                mmm_audio_bridge.receive_messages(received)
                message_queue.put({key: vals for key, vals in received.items() if vals})
                return True
            
                
            def handle_set_listening(args):
                mmm_audio_bridge.set_listening(args)
                return True

            command_handlers = [
                handle_stop_process,      # 0
                handle_start_audio,       # 1
                handle_stop_audio,        # 2
                handle_send_bool,         # 3
                handle_send_bools,        # 4
                handle_send_float,        # 5
                handle_send_floats,       # 6
                handle_send_int,          # 7
                handle_send_ints,         # 8
                handle_send_trig,         # 9
                handle_send_string,       # 10
                handle_send_strings,      # 11
                handle_get_samples,       # 12
                handle_update_mouse,      # 13
                handle_set_screen_dims,   # 14
                handle_get_devices,       # 15
                handle_poll_incoming_msgs,  # 16
                handle_set_listening,     # 17
            ]

            # =========================================================================
            # Command processing loop
            # =========================================================================
            while not stop_flag.is_set():
                try:
                    try:
                        command, args = command_queue.get(timeout=0.1)
                    except:
                        continue

                    try:
                        command_index = int(command)
                    except (TypeError, ValueError):
                        print(f"[PID {pid}] Unknown command: {command}")
                        sys.stdout.flush()
                        continue

                    if command_index < 0 or command_index >= len(command_handlers):
                        print(f"[PID {pid}] Unknown command: {command}")
                        sys.stdout.flush()
                        continue

                    should_continue = command_handlers[command_index](args)
                    if not should_continue:
                        break
                
                except Exception as e:
                    print(f"[PID {pid}] Command error: {e}")
                    sys.stdout.flush()
            
            # =========================================================================
            # Cleanup (called when stop command is received or on error)
            # =========================================================================
            print(f"[PID {pid}] Cleaning up...")
            sys.stdout.flush()
            
            mmm_audio_bridge.close_audio_stream()
            audio_running.value = False

            print(f"[PID {pid}] Audio process terminated")
            sys.stdout.flush()

        except Exception as e:
            print(f"[PID {pid}] FATAL ERROR in audio process:")
            print(f"[PID {pid}] {type(e).__name__}: {e}")
            traceback.print_exc()
            sys.stdout.flush()
            
            # Signal ready anyway so parent doesn't hang forever
            try:
                process_ready.set()
            except:
                pass
            return

def list_audio_devices():
    print("Deprecated: Use MMMAudio.get_audio_devices()")
