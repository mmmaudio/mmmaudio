from pathlib import Path
import shutil
import sys

# Adds the parent directory of the current file to Python's search path
sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
from mmm_python import *


def main():
    q1 = input("Path to template folder with binaries to rebuild: ")
    dir = str(Path(__file__).resolve().parent.parent.parent) + "/" + q1
    paths = None
    print(dir)
    with open(dir + "/pyinstaller_paths.mmm", "r", encoding="utf-8") as file:
        paths = json.load(file)
    pass

    Path(dir + "/bin/" + paths["engine_filename"]).unlink()
    Path(dir + "/bin/" + paths["graph_filename"]).unlink()

    engine, graph = MMMAudio.compile(paths["graph"], paths["package"])

    tmp_eng = shutil.copy2(engine.__file__, dir + "/bin")
    tmp_graph = shutil.copy2(graph, dir + "/bin")

    print(tmp_eng, tmp_graph)

    Path(tmp_eng).rename(dir + "/bin/" + paths["engine_filename"])
    Path(tmp_graph).rename(dir + "/bin/" + paths["graph_filename"])

if __name__ == "__main__":
    main()