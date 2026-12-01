from mmm_audio import *
from emberjson import Value, Object
import emberjson as ej

struct SpeakerHelper(Movable, Copyable):

    def __init__(out self):
        pass

    @staticmethod
    def load_vbap3d_array(path : String) raises -> List[MFloat[2]]:
        """
        Loads a speaker array from a JSON file. The array must be formatted as azimuth values in radians.
        
        Args:
            path: A string to the JSON file to load.
        
        Returns:
            A List[MFloat[2]] of speaker azimuths to be used with VBAP3D.

        Raises:
            On import error.
        """
        var array : List[MFloat[2]]= []
        try:
            var json = Path(path).read_text()
            
            var loaded_array = from_json[ej.Array](json)
        
            for speaker in loaded_array:
                array.append(MFloat[2](speaker[0].float(), speaker[1].float()))
            
        except:
            print("There was an error when loading the VBAP3D array.")
        return array^
    

