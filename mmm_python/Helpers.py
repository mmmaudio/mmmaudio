import json
import numpy as np
from matplotlib import pyplot as plt
from scipy.spatial import ConvexHull
from math import cos, sin, pi


class SpeakerHelper:

    def __init__(self):
        """
        Save, Load, and Visualize speaker arrays.
        """
        pass

    @staticmethod
    def save_array(array: list, path: str, to_radians: bool = False):
        """
        Saves an array of speaker positions in azimuths as a JSON file.
        Arugments:
            array: A list, or list of lists/tuples, of azimuth/azimuth height/xy/or xyz values for speaker positions.
            path: The path to save the array to.
            to_radians: If True, converts the incoming array from degrees to radians.
        """
        speaker_array = {}

        for i, speaker in enumerate(array):
            if to_radians:
                speaker[0] *= pi / 180
                if len(speaker) > 1:
                    speaker[1] *= pi / 180

            speaker_array[str(i)] = speaker

        with open(path, "w") as file:
            json.dump(speaker_array, file, indent=4)

    @staticmethod
    def load_array(path: str) -> list:
        """
        Load a list of speaker azimuths from a JSON file.

        Args:
            path: The path to the JSON file to load.
        """

        speaker_array = []

        with open(path, "r") as file:
            loaded_dict = json.load(file)

        for key in loaded_dict:
            speaker_array.append(loaded_dict[key])

        return speaker_array

   

    @staticmethod
    def show_3d_array(array: list[list], az_in_radians: bool = True):
        """
        Displays a visualization of a 3D array. Shows the speaker triplets for a 3D VBAP array using matplotlib.

        Args:
            array: The VBAP3D array as a list of azimuth/height pairs.
            az_in_radians: If your azimuth/height pairs are in degrees set this to false.
        """

        if not az_in_radians:
            for speaker in array:
                speaker[0] *= pi / 180
                speaker[1] *= pi / 180

        speaker_vectors = np.array(
            [[cos(x[0]) * cos(x[1]), sin(x[0]) * cos(x[1]), sin(x[1])] for x in array]
        )

        qhull = ConvexHull(speaker_vectors)
        qhull.simplices
        triplets = []

        for triplet in qhull.simplices:
            if (
                speaker_vectors[triplet[0]][2] == 0.0
                and speaker_vectors[triplet[1]][2] == 0.0
                and speaker_vectors[triplet[2]][2] == 0
            ):
                pass
            else:
                triplets.append(triplet)

        fig = plt.figure()
        ax = fig.add_subplot(projection="3d")

        xs = [vec[0] for vec in speaker_vectors]
        ys = [vec[1] for vec in speaker_vectors]
        zs = [vec[2] for vec in speaker_vectors]

        ax.scatter(xs, ys, zs)  # type: ignore

        for i in range(len(triplets)):
            speaker_1 = triplets[i][0]
            speaker_2 = triplets[i][1]
            speaker_3 = triplets[i][2]

            ax.plot3D(
                [xs[speaker_1], xs[speaker_2]],
                [ys[speaker_1], ys[speaker_2]],
                [zs[speaker_1], zs[speaker_2]],
            )

            ax.plot3D(
                [xs[speaker_2], xs[speaker_3]],
                [ys[speaker_2], ys[speaker_3]],
                [zs[speaker_2], zs[speaker_3]],
            )

            ax.plot3D(
                [xs[speaker_1], xs[speaker_3]],
                [ys[speaker_1], ys[speaker_3]],
                [zs[speaker_1], zs[speaker_3]],
            )

        for i in range(len(speaker_vectors)):
            ax.text(xs[i], ys[i], zs[i], "Speaker" + str(i), color="black", fontsize=10)
        plt.show()

    @staticmethod
    def show_2d_array(array: list, az_in_radians: bool = True):
        import matplotlib.pyplot as plt

        fig, axis = plt.subplots()
        x = []
        y = []

        if not isinstance(array[0], list):
            for az in array:
                x.append(sin(az))
                y.append(cos(az))

            for i in range(len(x)):
                axis.text(x[i] + 0.025, y[i] + 0.005, str(i))

        else:
            
            if az_in_radians:
                for az_dist in array:
                    
                    az = az_dist[0]
                    dist = az_dist[1]

                    px = sin(az)
                    py = cos(az)
                
                    x.append(px * dist)
                    y.append(py * dist)
            else:
                for xy in array:
                    x.append(xy[0])
                    y.append(xy[1])

        axis.text(-0.05, -0.05, "\u2191", fontsize=32)
        axis.scatter(x, y)
        plt.show()

    @staticmethod
    def generate_circular_array(
        num_speakers: int,
        offset: float = 0.0,
        from_degrees: bool = False,
        as_pairs: bool = False,
        filename: None | str = None,
    ) -> list:
        """
        Formats equidistant speaker positions in a circular array for a given number of speakers. By default, returns azimuth positions in a clockwize sequence.

        Args:
            num_speakers: The number of speakers in the array.
            offset: An offset angle for the array.
            from_degrees: If True, will convert the incoming offset from degrees into radians.
            as_pairs: If True, will map the speakers in pairs instead of a clockwize sequence.
            filename: An optional file name to save the generated array to.

        Returns:
            A list of speaker azimuths in radians.
        """

        step = pi / num_speakers
        out = []

        if from_degrees:
            offset = offset * (180 / pi)

        if as_pairs:
            for i in range(int(num_speakers / 2)):
                out.append(-1 * (step * (1 + (i * 2)) + offset))
                out.append(step * (1 + (i * 2)) + offset)

        else:
            for i in range(num_speakers):
                out.append(step * (1 + (i * 2)) + offset)

        if filename:
            SpeakerHelper.save_array(out, filename)

        return out

    @staticmethod
    def generate_spherical_array(
        num_speakers: list,
        heights: list,
        offsets: None | list = None,
        filename: None | str = None,
    ):
        """
        Generates a spherical array with equidistant rings from a list of speaker numbers per ring and their heights in azimuths.

        Args:
            num_speakers: A list of number of speakers per ring.
            heights: A list of heights in radians.
            offsets: An optional list of offsets for each ring in radians.
            filename: An optional string for the path to a file to save the generated array to.

        Returns:
            A list of azimuth/height pairs. Speakers are in clockwise order for each ring.
        """
        rings = []
        for i, ring in enumerate(num_speakers):

            if offsets:
                azs = SpeakerHelper.generate_circular_array(
                    ring,
                    offsets[i],
                )

                for az in azs:
                    rings.append(
                        [
                            az,
                            heights[i],
                        ]
                    )
            else:
                azs = SpeakerHelper.generate_circular_array(ring)
                for az in azs:
                    rings.append(
                        [
                            az,
                            heights[i],
                        ]
                    )

        return rings

    @staticmethod
    def car_to_pol(array: list[list]):
        """
        Converts an array of speaker positions in Cartesian coordinates to an array of speaker positions in Polar coordinates."

        Args:
            array: The speaker array of [x, y] or [x, y, z] coordinates in meters.
        """
        import math

        out = []
        for speaker in array:

            if len(speaker) == 2:
                dist = math.hypot(speaker[0], speaker[1])
                az = math.atan2(speaker[1], speaker[0])
                out.append([az, dist])

            elif len(speaker) == 3:
                dist = math.sqrt((speaker[0] * speaker[0]) + (speaker[1] * speaker[1]) + (speaker[2] * speaker[2]) )
                az = math.atan2(speaker[2], speaker[0])
                ht = math.asin(speaker[1]/dist)
                
                out.append([az, ht, dist])
                pass
            else:
                raise ValueError("Speakers must be in 2D or 3D coordinates")
