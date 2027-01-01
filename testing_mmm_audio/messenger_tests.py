"""Tests for the messages sent from Mojo to Python."""

import queue

import numpy as np
from mmm_python import MMMAudio
from mmm_python.MMMAudio import AudioCommand

BLOCK_SIZE = 64
MESSAGE_KEYS = ["float", "floats", "int", "ints", "bool", "bools", "string", "strings", "trig", "synth.int"]

class OfflineGraph:
    """Renders MessengerTestGraph a block at a time in this process, without an audio device."""

    def __init__(self):
        from mmm_python.graph_bridge import load_graph_bridge
        engine, graph_lib = load_graph_bridge("MessengerTestGraph", "testing_mmm_audio")
        self.bridge = engine.MMMAudioBridge({
            "block_size": BLOCK_SIZE, "num_in_chans": 2, "num_out_chans": 2,
            "in_device": "", "out_device": "", "graph_lib": graph_lib,
        })
        self.in_buffer = np.zeros((BLOCK_SIZE, 2), dtype=np.float32)
        self.out_buffer = np.zeros((BLOCK_SIZE, 2), dtype=np.float64)

    def send(self, value):
        """Render one block in which the graph sends all of its messages."""
        self.bridge.update_int_msg(["value", value])
        self.bridge.update_trig_msg(["send"])
        self.bridge.next(self.in_buffer, self.out_buffer)

    def receive(self, keys=MESSAGE_KEYS):
        received = {key: [] for key in keys}
        self.bridge.receive_messages(received)
        return received

def test_messages_from_mojo():
    graph = OfflineGraph()

    # nothing is kept until Python listens
    graph.send(1)
    graph.bridge.set_listening(True)
    assert not any(graph.receive().values())

    # every type arrives, and a namespace is part of the key
    graph.send(2)
    assert graph.receive() == {
        "float": [1.5], "floats": [[1.0, 2.0]], "int": [2], "ints": [[1, 2, 3]], "bool": [True], "bools": [[True, False]],
        "string": ["hello"], "strings": [["a", "b"]], "trig": [True], "synth.int": [-2],
    }

    # each message arrives once
    assert not any(graph.receive().values())

    # messages from several blocks are all kept, in order
    for value in [3, 4, 5]:
        graph.send(value)
    received = graph.receive()
    assert received["int"] == [3, 4, 5]
    assert received["floats"] == [[1.0, 2.0]] * 3
    assert received["trig"] == [True]

    # listening again when already listening keeps what is waiting
    graph.send(6)
    graph.bridge.set_listening(True)
    assert graph.receive()["int"] == [6]

    # stopping discards what is waiting, and what is sent before listening again
    graph.send(7)
    graph.bridge.set_listening(False)
    graph.send(8)
    graph.bridge.set_listening(True)
    assert not any(graph.receive().values())

def test_response_callbacks():
    # only the main process' side of MMMAudio, with the audio process' replies put in by hand
    audio = object.__new__(MMMAudio)
    audio.command_queue, audio.message_queue = queue.Queue(), queue.Queue()
    audio.response_callbacks = {}
    got = []

    audio.register_response_callback("a", lambda vals: got.append(("a", vals)))
    assert audio.command_queue.get_nowait() == (AudioCommand.SET_LISTENING, True)
    audio.register_response_callback("bad", lambda vals: 1 / 0)
    assert audio.command_queue.get_nowait() == (AudioCommand.SET_LISTENING, True)

    # every waiting reply is handled, repeats included, and a failing callback doesn't stop the others
    audio.message_queue.put({"bad": [1], "a": [1]})
    audio.message_queue.put({"a": [1], "unregistered": [2]})
    audio.message_queue.put({})
    audio.poll_incoming_msgs(["a", "bad"])
    assert audio.command_queue.get_nowait() == (AudioCommand.POLL_MSGS, (["a", "bad"],))
    assert got == [("a", [1]), ("a", [1])]
    assert audio.message_queue.empty()

    audio.deregister_response_callback("bad")
    assert audio.command_queue.get_nowait() == (AudioCommand.SET_LISTENING, True)
    audio.deregister_response_callback("a")
    assert audio.command_queue.get_nowait() == (AudioCommand.SET_LISTENING, False)
