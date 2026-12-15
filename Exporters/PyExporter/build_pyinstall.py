from pathlib import Path
from gui import BuildDialog
from PySide6.QtWidgets import QApplication, QWidget, QDialog, QVBoxLayout, QCheckBox, QMainWindow
import PyInstaller.__main__
from PyInstaller.utils.hooks import collect_submodules, collect_dynamic_libs, collect_data_files
import sys
import os
import json
import shutil
import time
app = QApplication([])
bins, datas, hiddenimports, excludes = [], [], [], []
ppath = None
def main():
    global bins, datas, hiddenimports, ppath
    # path = input("Path to source folder (the folder generated when creating a template): ")
    # resources = input("Path to folder holding resources (audio files, json files, etc): ")
    hiddenimports += collect_submodules('Exporters.PyExporter')
    if sys.argv[1] == "True":
        rebuild_from_spec()
        return

    dlg = BuildDialog()
    
    if dlg.exec():
        path, resources, extra_bins = dlg.get_output()
        bins += extra_bins
    else:
        return

   
    datas += [(str(Path(__file__).resolve().parent) + "/default_settings.json", "data")]
    ppath = str(Path(__file__).resolve().parent.parent.parent)
    path = path.removeprefix(ppath).removeprefix("/")
    


    with open(ppath + "/" + path + "/pyinstaller_paths.mmm", "r", encoding="utf-8") as file:
        paths = json.load(file)
    
    tmp = shutil.copy(paths["py_file"], ppath)
    
    if not resources == "":
        datas += [resources + "*", "resources"]
        resources = resources.removeprefix(ppath).removeprefix("/")
        shutil.copytree(ppath + "/" + resources, ppath + "/" + path + "/dist/" + resources, dirs_exist_ok=True)

    print(paths["template"])
    with open(f"{paths["template"]}/additional_commands.json", "r", encoding="utf-8") as file:
        template_additions = json.load(file)
    
    for command in template_additions["additional commands"]:
        exec(command)
    
    time.sleep(1)
    
    bins += [(paths["engine_path"], "bin"), (paths["graph_path"], "bin")]

    spec_file = create_spec_file(paths["graph"], paths["py_file"])

    with open(path + f"/{paths["graph"]}.spec", "w", encoding= "utf-8") as file:
        file.write(spec_file)

   
    with open(path + "/extra_modules.mmm", encoding="utf-8") as file:
        extra_modules = json.load(file)
        
        for module in extra_modules["modules"]:
            hiddenimports += collect_submodules(module)

    return

    if sys.platform.startswith("linux"):
 
        PyInstaller.__main__.run([
            "--clean",
            f"--distpath={path}/dist",
            path + f"/{paths["graph"]}.spec"
        ])

        
        
        # Creates an installer script (required for projects that use resources)
        with open(ppath + "/" + path + "/dist/install.sh", "w", encoding="utf-8") as file:
            file.write(f"""
#!/bin/bash

FILENAME={paths["graph"]}
TARGET_DIR="$HOME/.local/share/applications"
TARGET_FILE="$TARGET_DIR/$FILENAME.desktop"

mkdir -p "$TARGET_DIR"

cat << EOF > "$TARGET_FILE"
[Desktop Entry]
Type=Application
Name={paths["graph"]}
Exec=$PWD/MidiKeyboard
Path=$PWD
EOF

chmod +x "$TARGET_FILE"

if command -v update-desktop-database &> /dev/null; then
    update-desktop-database "$TARGET_DIR"
fi
            """)

    elif sys.platform == "darwin":
        
            PyInstaller.__main__.run([
                "--clean",
                f"--distpath={path}/dist",
                path + f"/{paths["graph"]}.spec"
            ])
    
    
    Path(tmp).unlink()
    # Path(ppath + "/" + paths["graph"] +".spec").unlink(missing_ok=True)

    pass



def create_spec_file(name, py_file_path):
    global bins, datas, hiddenimports, excludes, ppath

    if sys.platform == "darwin":
        bins += [(f"{ppath}/.pixi/envs/default/lib/libportaudio.dylib", ".")]
        hiddenimports += collect_submodules('numpy')
        hiddenimports += collect_submodules('pythonosc')
        hiddenimports += collect_submodules('hid')
        hiddenimports += collect_submodules('pyautogui')
        hiddenimports += collect_submodules('mmm_python')
        hiddenimports += collect_submodules('Exporters.PyExporter')
        hiddenimports += ['matplotlib.backends.backend_qtagg']



    spec_string = f"""
binaries={bins}
datas={datas}
hiddenimports={hiddenimports}
excludes={excludes}
block_cipher = None

a = Analysis(['{py_file_path}'],
             pathex=[".pixi/envs/default/lib/"],
             binaries=binaries,
             datas=datas,
             hiddenimports=hiddenimports,
             hookspath=[],
             hooksconfig={{}},
             runtime_hooks=[],
             excludes=excludes,
             win_no_prefer_redirects=False,
             win_private_assemblies=False,
             cipher=block_cipher,
             noarchive=False)
pyz = PYZ(a.pure, a.zipped_data,
             cipher=block_cipher)
    """
    if sys.platform.startswith("linux"):
        spec_string += f"""# -*- mode: python ; coding: utf-8 -*-
exe = EXE(pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="{name}",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None)
        """
        
    elif sys.platform == "darwin":
        spec_string += f"""
exe = EXE(pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='{name}',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None)

coll = COLLECT(exe,
        a.binaries,
        a.zipfiles,
        a.datas,
        strip=False,
        upx=True,
        upx_exclude=[],
        name='simple')
    
app = BUNDLE(
    coll,
    name="{name}.app",
    icon=None,
    bundle_identifier="com.mmm_audio.{name}",
    info_plist={{
        "NSHighResolutionCapable": True,
    }},
)
        """
        
    return spec_string


def rebuild_from_spec():
    
    
    dlg = BuildDialog(True)
    
    if dlg.exec():
            path, resources, extra_bins = dlg.get_output(True)
    else:
        return
    
    ppath = str(Path(__file__).resolve().parent.parent.parent)
    path = path.removeprefix(ppath).removeprefix("/")
    
    with open(ppath + "/" + path + "/pyinstaller_paths.mmm", "r", encoding="utf-8") as file:
            paths = json.load(file)
    
    tmp = shutil.copy(paths["py_file"], ppath)
    
    if sys.platform.startswith("linux"):
     
            PyInstaller.__main__.run([
                "--clean",
                f"--distpath={path}/dist",
                path + f"/{paths["graph"]}.spec"
            ])
    
            
            # Creates an installer script (required for projects that use resources)
            with open(ppath + "/" + path + "/dist/install.sh", "w", encoding="utf-8") as file:
                file.write(f"""
    #!/bin/bash
    
    FILENAME={paths["graph"]}
    TARGET_DIR="$HOME/.local/share/applications"
    TARGET_FILE="$TARGET_DIR/$FILENAME.desktop"
    
    mkdir -p "$TARGET_DIR"
    
    cat << EOF > "$TARGET_FILE"
    [Desktop Entry]
    Type=Application
    Name={paths["graph"]}
    Exec=$PWD/MidiKeyboard
    Path=$PWD
    EOF
    
    chmod +x "$TARGET_FILE"
    
    if command -v update-desktop-database &> /dev/null; then
        update-desktop-database "$TARGET_DIR"
    fi
                """)
    
    elif sys.platform == "darwin":
        
            PyInstaller.__main__.run([
                "--clean",
                f"--distpath={path}/dist",
                path + f"/{paths["graph"]}.spec"
            ])
    
    Path(tmp).unlink()
    pass

if __name__ == "__main__":
    main()
