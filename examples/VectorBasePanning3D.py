"""
An example of 3D Vector Base Amplitude Panning using VBAP3D. This example is for a 7.1.4 Dolby Atmos surround sound array. The source's position is expressed in azimuth/height pairs in radians; where (0, 0) is directly in front of the listener at head level, negative azimuth values move the source counter clockwise, positive azimuth values move the source clockwise, negative height values move the source below head level, and positive height values move the source above head level.
"""

from mmm_python import *
from math import pi

mmm_audio = MMMAudio(128, num_output_channels=11, graph_name="VectorBasePanning3D", package_name="examples")

mmm_audio.start_audio()
degrees_to_radians = pi/180

mmm_audio.send_float("az", -0.45 * pi)
mmm_audio.send_float("ht", -0.2 * 2 * pi)
mmm_audio.send_float("az", -0.25  * pi)
mmm_audio.send_float("az", 185 * degrees_to_radians + (1.0 * pi))


#Enable/disable mouse
mmm_audio.send_bool("mouse", True)
mmm_audio.send_bool("mouse", False)

# for Wayland use the fake mouse
MMMAudio.fake_mouse()

mmm_audio.stop_audio()

mmm_audio.plot(48000)

# This implementation of VBAP uses the Quickhull algorithm to determine speaker triplets. For further explanantion see this paper by Hongchan Choi: https://repository.gatech.edu/atmire-ds/25e3c444-6cde-4c2b-a4e0-f015cb46211c/page/2
# Executing the code below shows a 3d representation of all speaker triplets.


# A 7.1.4 Atmos Array (azimuth positions in degrees)
speaker_positions = [
    
    [0.0, 0],#Center
    [25, 0],# L
    [-25, 0],# R
    [90, 0], # LS
    [-90, 0], # RS
    [135 , 0], # LB
    [-135, 0], # RB
    [40, 35], #LTF
    [-40, 35], #RTF
    [120, 35], #LTR
    [-120, 35] #RTF

]

from mmm_python.Helpers import SpeakerHelper

SpeakerHelper.save_array(speaker_positions, "tmp/7-1-4-atmos.json", to_radians=True)

SpeakerHelper.show_vbap3d_array(SpeakerHelper.load_array("tmp/7-1-4-atmos.json"))


