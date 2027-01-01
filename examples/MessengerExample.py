"""
This example demonstrates the Messenger functionality in MMM-Audio, and the many kinds of messages that can be sent to control parameters in the audio graph.

We are able to send:
- Boolean values - .send_bool()
- Float values - .send_float()
- Lists of floats - .send_floats()
- Integer values - .send_int()
- Lists of integers - .send_ints()
- String values - .send_string() 
- Lists of strings - .send_strings()
- Trigger messages - .send_trig()

"""

from mmm_python import *

a = MMMAudio(128, graph_name="MessengerExample", package_name="examples")

a.start_audio()

a.send_bool("bool",True)
a.send_bool("bool",False)

a.send_float("float", 440.0)
a.send_float("float", 880.0)

a.send_floats("floats", [440.0, 550.0, 660.0])
a.send_floats("floats", [880.0, 990.0, 1100.0])

# will only receive the last value sent in a block
if True:
    a.send_floats("floats", [440.0, 550.0, 660.0])
    a.send_floats("floats", [880.0, 990.0, 1100.0])

# use an ..._all() receiver to receive all values sent in one audio block
if True:
    a.send_floats("float_list_of_lists", [440.0, 550.0, 660.0])
    a.send_floats("float_list_of_lists", [880.0, 990.0, 1100.0])

a.send_int("int", 42)
a.send_int("int", 84)

a.send_ints("ints", [1, 22, 3, 4, 5])
a.send_ints("ints", [5, 4, 3, 2, 1])
a.send_ints("ints", [100,200])

a.send_string("string", "Hello, World!")
a.send_string("string", "Goodbye, World!")

a.send_strings("strings", ["hello", "there", "general", "kenobi"])
a.send_strings("strings", ["goodbye", "there", "general", "grievous"])

a.send_trig("trig")

# default midi messages will not print any error even if they are not handled by the graph
# route_raw_midi() is used to send raw MIDI messages received from external MIDI devices
a.route_raw_midi([0x90, 60, 127]) # note on, middle C, velocity 127
a.send_ints("midi_note_off", [1, 60, 0])      # note off, channel 1, middle C
a.send_ints("midi_cc", [1, 1, 127])           # channel 1, cc 1, value 127
a.send_ints("midi_pitch_bend", [1, 8192])     # channel 1, no bend

# everything else will
a.send_ints("unknown", [0xF0, 0, 0]) # unknown message

a.send_bool("tone_0.gate",True)
a.send_bool("tone_1.gate",True)
a.send_float("tone_0.freq",440 * 1.059)
a.send_float("tone_1.freq",midicps(74))
a.send_bool("tone_0.gate",False)
a.send_bool("tone_1.gate",False)


# A callback function can also be used for complex message handling (such as appending values to a list).
a.send_floats("callback", [1.0, 2.0, 3.0])


a.stop_audio()



# Messages can be received from Mojo, when received they will run a callback function for the given address. Mojo pools the outgoing messages and delivers them as a list when polled. This can either be a list of lists (if send_floats/strings/ints/bools is used) or a list of values. For the most consistent behavior these callbacks should be registered before the audio process starts (they can be edited while running with no issues)

from mmm_python import *

a = MMMAudio(128 * 8, graph_name="MessengerExample", package_name="examples")

def list_mojo_callback(vals):
    # The callback is passed a list of lists of all values sent from Mojo since the last poll.
    val = vals[0]
    print("Received values " + str(val) +  " from Mojo.")

def mojo_callback(vals):
    val = vals[0]
    print("Mojo says: " + val)

a.register_response_callback("list_from_mojo", list_mojo_callback)

a.register_response_callback("string_from_mojo", mojo_callback)

# This Messenger has the namespace "namespaced" in Mojo, so its keys start with "namespaced." for sending and for receiving
def namespaced_callback(vals):
    for ints in vals:
        print("Received ints " + str(ints) + " from namespaced.ints")

a.register_response_callback("namespaced.ints", namespaced_callback)

a.start_audio()

# Mojo rounds these floats and sends them back as ints
a.send_floats("namespaced.floats", [1.2, 2.7, 440.4])

a.stop_audio()