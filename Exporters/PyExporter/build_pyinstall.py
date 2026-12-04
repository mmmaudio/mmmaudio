from pathlib import Path
import PyInstaller.__main__
import sys
import os
import json
import shutil


def main():
    path = sys.argv[2]
    graph = sys.argv[1]
    sep = os.pathsep
    ppath = str(Path(__file__).resolve().parent.parent.parent)
    with open(ppath + "/" + path + "/pyinstaller_paths.mmm", "r", encoding="utf-8") as file:
        paths = json.load(file)

    
    print(ppath)
    tmp = shutil.copy(paths["py_file"], ppath)


    eng_rel = Path(paths["engine_path"]).relative_to(ppath)
    graph_rel = Path(paths["graph_path"]).relative_to(ppath)

    PyInstaller.__main__.run([
        "--onefile",
        "--clean",
        f"--add-bin={paths["graph_path"]}{sep}bin",
        f"--add-bin={paths["engine_path"]}{sep}bin",
        tmp
    ])

    Path(tmp).unlink()

    pass

if __name__ == "__main__":
    main()