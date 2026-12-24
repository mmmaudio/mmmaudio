"""Makes Ctrl-C quit scripts that use an `MMMAudio`, a `Scheduler` or an `OSCServer`, including while a Qt window is open.

Python waits for every non-daemon thread before it exits, and the threads of a `Scheduler` or an `OSCServer` never end by themselves. That is what keeps a script running after its last line, but it also means that they have to be stopped for Ctrl-C to work.
"""
import signal
import socket
import sys
import threading
import weakref

_owners = weakref.WeakSet()  # everything with a thread to stop
_on_ctrl_c = None
_wakeup_sockets = None

def watch(owner):
    """Have Ctrl-C stop the thread of `owner`.

    Args:
        owner: An object with a `request_stop` method, which should tell its thread to end without waiting for it.
    """
    _owners.add(owner)
    # leave a handler that the user has set alone
    if signal.getsignal(signal.SIGINT) is signal.default_int_handler:
        _install()

def set_handler(on_ctrl_c):
    """Run a function on Ctrl-C instead of raising KeyboardInterrupt.

    Args:
        on_ctrl_c: The function, called without arguments.
    """
    global _on_ctrl_c
    _on_ctrl_c = on_ctrl_c
    _install()

def stop_threads():
    """Tell the threads of every Scheduler and OSCServer to end."""
    for owner in list(_owners):
        owner.request_stop()

def end_qt_loop():
    """Make Qt's `app.exec()` return, if it is running. Can be called from any thread.

    Exiting Python from inside one of Qt's callbacks (such as a closeEvent) can crash, so the script should be left to continue after `app.exec()` instead.

    Returns:
        True if there was a loop to end.
    """
    qt = sys.modules.get("PySide6.QtCore")
    app = qt.QCoreApplication.instance() if qt is not None else None
    if app is None or app.thread().loopLevel() == 0:
        return False
    app.thread().exit(0)
    return True

def _handle(signum, frame):
    if _on_ctrl_c is not None:
        _on_ctrl_c()
        return
    # At an interactive prompt Ctrl-C only interrupts the current line
    if not (hasattr(sys, "ps1") or sys.flags.interactive):
        stop_threads()
    raise KeyboardInterrupt

def _install():
    if threading.current_thread() is not threading.main_thread():
        return  # Python only allows signal handlers to be set from the main thread
    signal.signal(signal.SIGINT, _handle)
    _wake_qt_on_ctrl_c()

def _wake_qt_on_ctrl_c():
    """Python runs signal handlers in the main thread, between two lines of Python. While Qt's event loop is running there may not be any, so a thread that is told about the signal straight away ends the event loop, which gets the main thread back to Python."""
    global _wakeup_sockets
    if _wakeup_sockets is not None:
        return
    receiver, sender = socket.socketpair()
    sender.setblocking(False)
    previous = signal.set_wakeup_fd(sender.fileno(), warn_on_full_buffer=False)
    if previous != -1:  # already used by something else, such as asyncio
        signal.set_wakeup_fd(previous)
        return
    _wakeup_sockets = (receiver, sender)

    def end_qt_on_ctrl_c():
        while True:
            signals = receiver.recv(64)
            if not signals:
                return
            if signal.SIGINT in signals and signal.getsignal(signal.SIGINT) is _handle:
                end_qt_loop()

    threading.Thread(target=end_qt_on_ctrl_c, daemon=True).start()
