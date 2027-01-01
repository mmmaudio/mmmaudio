"""Tests that scripts exit when they should: by themselves, or when Ctrl-C is pressed."""

import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

def test_daemon_scheduler_lets_python_exit():
    root = str(Path(__file__).parent.parent)
    subprocess.run([sys.executable, "-c", "from mmm_python import Scheduler; Scheduler(daemon=True)"], cwd=root, timeout=30, check=True)

WAIT = "    while True: time.sleep(0.2)"
# Each of these runs forever until Ctrl-C is pressed
CTRL_C_SCRIPTS = {
    "scheduler": ["s = Scheduler(); s.sched(routine(s))", "    print('READY')", WAIT],
    "scheduler after the script has ended": ["s = Scheduler(); s.sched(routine(s))", "    print('READY')"],
    "OSC server": ["s = OSCServer(port=0); s.start()", "    print('READY')", WAIT],
    "OSC server after the script has ended": ["s = OSCServer(port=0); s.start()", "    print('READY')"],
    "Qt window": [
        "from PySide6.QtWidgets import QApplication, QWidget",
        "    s = Scheduler(); app = QApplication([]); window = QWidget(); window.show()",
        "    print('READY')",
        "    app.exec()",
    ],
}

def test_ctrl_c():
    root = str(Path(__file__).parent.parent)
    environment = {**os.environ, "PYTHONPATH": root, "QT_QPA_PLATFORM": "offscreen", "PYTHONUNBUFFERED": "1"}
    with tempfile.TemporaryDirectory() as folder:
        running = {}
        for i, (name, lines) in enumerate(CTRL_C_SCRIPTS.items()):
            script, log = Path(folder, f"{i}.py"), Path(folder, f"{i}.txt")
            script.write_text("\n".join([
                # a shell can start programs with Ctrl-C ignored, which they pass on
                "import signal, time", "signal.signal(signal.SIGINT, signal.default_int_handler)",
                "from mmm_python import *",
                "async def routine(s):", "    while True: await s.wait(0.1)",
                "if __name__ == '__main__':", "    " + lines[0], *lines[1:],
            ]))
            with open(log, "w") as output:
                running[name] = (subprocess.Popen([sys.executable, str(script)], cwd=root, env=environment, stdout=output, stderr=output), log)
        try:
            for name, (process, log) in running.items():
                deadline = time.time() + 60
                while "READY" not in log.read_text():
                    assert process.poll() is None and time.time() < deadline, f"{name} didn't start:\n{log.read_text()}"
                    time.sleep(0.1)
            time.sleep(1)
            for name, (process, log) in running.items():
                assert process.poll() is None, f"{name} ended before Ctrl-C:\n{log.read_text()}"
                process.send_signal(signal.SIGINT)
            for name, (process, log) in running.items():
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    raise AssertionError(f"Ctrl-C didn't stop: {name}\n{log.read_text()}")
                assert "Task was destroyed" not in log.read_text(), name
        finally:
            for process, _ in running.values():
                process.kill()
