from pathlib import Path
import shutil
import sys

# Adds the parent directory of the current file to Python's search path
sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
from mmm_python import *


def quick_build(path):
    dir = str(Path(__file__).resolve().parent.parent.parent) + "/" + path
    paths = None

    with open(dir + "/pyinstaller_paths.mmm", "r", encoding="utf-8") as file:
        paths = json.load(file)
    pass
    
    Path(dir + "/bin/" + paths["engine_filename"]).unlink(missing_ok=True)
    Path(dir + "/bin/" + paths["graph_filename"]).unlink(missing_ok=True)
    
    try_comp = MMMAudio.compile(paths["graph"], paths["package"])

    if try_comp:
        engine, graph = try_comp
 
    tmp_eng = shutil.copy2(str(engine.__file__), dir + "/bin")
    tmp_graph = shutil.copy2(graph, dir + "/bin")


    Path(tmp_eng).rename(dir + "/bin/" + paths["engine_filename"])
    Path(tmp_graph).rename(dir + "/bin/" + paths["graph_filename"])


def main():
    q1 = input("Path to template folder with binaries to rebuild: ")
    dir = str(Path(__file__).resolve().parent.parent.parent) + "/" + q1
    paths = None

    with open(dir + "/pyinstaller_paths.mmm", "r", encoding="utf-8") as file:
        paths = json.load(file)
    pass

    Path(dir + "/bin/" + paths["engine_filename"]).unlink(missing_ok=True)
    Path(dir + "/bin/" + paths["graph_filename"]).unlink(missing_ok=True)

    try_comp = MMMAudio.compile(paths["graph"], paths["package"])
    
    if try_comp:
        engine, graph = try_comp
    
    tmp_eng = shutil.copy2(str(engine.__file__), dir + "/bin")
    tmp_graph = shutil.copy2(graph, dir + "/bin")


    Path(tmp_eng).rename(dir + "/bin/" + paths["engine_filename"])
    Path(tmp_graph).rename(dir + "/bin/" + paths["graph_filename"])

if __name__ == "__main__":
    main()