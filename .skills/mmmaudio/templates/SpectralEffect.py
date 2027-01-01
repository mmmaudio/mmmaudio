"""A spectral gate. Made for the REPL: run it line by line, from the MMMAudio folder."""

from mmm_python import *

mmm_audio = MMMAudio(128, graph_name="SpectralEffect", package_name="PACKAGE", in_device=None)
mmm_audio.start_audio()

mmm_audio.send_float("threshold", 0.3)
mmm_audio.send_float("threshold", 0.0)

mmm_audio.stop_audio()
