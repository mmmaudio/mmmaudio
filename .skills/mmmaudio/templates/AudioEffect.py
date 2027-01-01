"""A feedback delay. Made for the REPL: run it line by line, from the MMMAudio folder."""

from mmm_python import *

# in_device=None if you don't use the live input. The input and output have to run at the same sample rate.
mmm_audio = MMMAudio(128, graph_name="AudioEffect", package_name="PACKAGE")
mmm_audio.start_audio()

mmm_audio.send_floats("delay_time", [0.2, 0.3])
mmm_audio.send_float("feedback", 0.8)
mmm_audio.send_float("mix", 0.5)

mmm_audio.send_bool("live", True)  # use headphones, or it will feed back

mmm_audio.stop_audio()
