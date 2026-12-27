"""L12 perf-3 / perf-9: load SciPy and matplotlib's figure code before they are needed.

The statistics engine and the Fiji-agreement statistics import them at first use, which took
1-3 seconds; on the UI thread the window was frozen for as long. ``start()`` loads them on a
background thread once the window is shown; ``load()`` is for a job that needs them now.
Only third-party modules are loaded here, never the toolkit's own. No Qt.
"""
import gc
import importlib
import threading

MODULES = ("matplotlib.figure", "matplotlib.backends.backend_agg", "matplotlib.style", "scipy.stats")

_lock = threading.Lock()
_thread = None
_done = False


def ready():
    """True when everything is loaded (or was tried): using it no longer costs seconds."""
    return _done


def load():
    """Import the modules on the calling thread, or wait for the thread that is doing it. A module
    that is missing is left to whoever uses it, who has the message for it."""
    global _done
    with _lock:
        if _done:
            return
        for name in MODULES:
            try:
                importlib.import_module(name)
            except Exception:                                # noqa: BLE001
                pass
        _done = True


def start():
    """Load them on a background thread; returns at once. Nothing waits for the thread: it is a
    daemon, so closing the app ends it. Only where the garbage collector has been taken off the
    other threads (app/main_gc.py, the real app): importing allocates a lot, and a collection on
    this thread could destroy Qt objects. Elsewhere the first use loads the modules, as before."""
    global _thread
    if _done or _thread is not None or gc.isenabled():
        return
    _thread = threading.Thread(target=load, name="warm-imports", daemon=True)
    _thread.start()
