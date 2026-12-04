from pathlib import Path
import shutil
import sys

# Adds the parent directory of the current file to Python's search path
sys.path.append(str(Path(__file__).resolve().parent.parent))
from mmm_python import *

def main():
    q1 = input("Graph Name: ")
    q2 = input("Package Name: ")
    q3 = input("Installation path: ")
    Path(q3).mkdir(parents=True, exist_ok=True)
    Path(q3 + "/bin").mkdir(parents=True, exist_ok=True)
    engine, graph = MMMAudio.compile(q1, q2)

    print(engine.__file__, graph)

    shutil.copy2(engine.__file__, q3 + "/bin")
    shutil.copy2(graph, q3 + "/bin")

    split_engine = engine.__file__.split("/")
    split_engine = split_engine[-1]

    split_graph = graph.split("/")
    split_graph = split_graph[-1]


    code_content = f"""
import multiprocessing
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent)) #

from mmm_python import *

def get_resource_path(relative_path):

    if hasattr(sys, '_MEIPASS'):
        base_path = sys._MEIPASS
    else:
        base_path = os.getcwd()
    return base_path + relative_path



def main():

    if len(sys.argv) == 1:
        mmm_audio = MMMAudio(128, release=(get_resource_path("/{q3}/bin/{split_engine}"), get_resource_path("/{q3}/bin/{split_graph}")))
    else:
        mmm_audio = MMMAudio(128, release=(get_resource_path("/bin/{split_engine}"), get_resource_path("/bin/{split_graph}")))


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()

    """


    pyinstaller_settings = {
        "engine_path": str(Path(__file__).resolve().parent.parent) + f"/{q3}/bin/" + split_engine,
        "graph_path": str(Path(__file__).resolve().parent.parent) + f"/{q3}/bin/" + split_graph
    }



    with open(q3 + "/generated_script.py", "w", encoding="utf-8") as file:
        file.write(code_content)

    with open(q3 + "/pyinstaller_paths.mmm", "w", encoding="utf-8") as file:
        import json
        file.write(json.dumps(pyinstaller_settings))


if __name__ == "__main__":
    main()