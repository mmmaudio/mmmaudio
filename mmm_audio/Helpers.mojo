from mmm_audio import *
from emberjson import Value, Object
import emberjson as ej

struct SpeakerHelper(Movable, Copyable):
    """
    Helper Struct for loading speaker arrays from JSON files.
    """
    def __init__(out self):
        """Initialize the SpeakerHelper. All of its functions are static, so there is usually no need to create one."""
        pass

    @staticmethod
    def load_az_ht_array(path : String) -> List[MFloat[2]]:
        """
        Loads a speaker array from a JSON file. The array must be formatted as azimuth height pairs in radians.
        
        Args:
            path: A string to the JSON file to load.
        
        Returns:
            A List[MFloat[2]] of speaker azimuth height pairs.
        """
        var array : List[MFloat[2]]= []
        try:
            var json = Path(path).read_text()
            
            var loaded_array = from_json[ej.Array](json)
        
            for speaker in loaded_array:
                array.append(MFloat[2](speaker[0].float(), speaker[1].float()))
            
        except:
            print("There was an error when loading the 3D array.")
        return array^
    
    @staticmethod
    def load_az_array(path: String) -> List[Float64]:
        """
        Loads a speaker array from a JSON file. The array must be formatted as azimuths in radians.
        
        Args:
            path: A string to the JSON file to load.
        
        Returns:
            A List[Float64] of speaker azimuths.

        """
        var array = List[Float64]()

        try:
            var json = Path(path).read_text()
            
            var loaded_array = from_json[ej.Array](json)
        
            for speaker in loaded_array:
                array.append(speaker.float())
            
        except:
            print("There was an error when loading the 2D array.")
        return array^
        
    
    @staticmethod
    def load_xy_array(path : String) -> List[MFloat[2]]:
        """
        Loads a speaker array from a JSON file. The array must be formatted as x/y pairs in meters from origin.
        
        Args:
            path: A string to the JSON file to load.
        
        Returns:
            A List[MFloat[2]] of speaker x/y distance pairs.
        """
        var array : List[MFloat[2]]= []
        try:
            var json = Path(path).read_text()
            
            var loaded_array = from_json[ej.Array](json)
        
            for speaker in loaded_array:
                array.append(MFloat[2](speaker[0].float(), speaker[1].float()))
            
        except:
            print("There was an error when loading the 2D array.")
        return array^

    @staticmethod
    def load_xyz_array(path : String) -> List[MFloat[4]]:
        """
        Loads a speaker array from a JSON file. The array must be formatted as x/y/z triplets in meters from origin.
        
        Args:
            path: A string to the JSON file to load.
        
        Returns:
            A List[MFloat[4]] of speaker x/y/z distance triplets.
        """
        var array : List[MFloat[4]]= []
        try:
            var json = Path(path).read_text()
            
            var loaded_array = from_json[ej.Array](json)
        
            for speaker in loaded_array:
                array.append(MFloat[4](speaker[0].float(), speaker[1].float(), speaker[2].float(), 0.0))
            
        except:
            print("There was an error when loading the 3D array.")
        return array^