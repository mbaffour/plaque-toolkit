"""L12 SP-1: run the Analyze tab's statistics and ZIP writing off the UI thread.

The job runs in a ``Worker`` while the caller waits in a local event loop, so the window keeps
painting and answering and the caller still gets the result (or the engine's own exception) as
an ordinary return value. The job must not touch any widget, and it draws without pyplot.
"""
import contextlib
import copy
import gc
import inspect
import threading

from PySide6.QtCore import QEventLoop, QThreadPool

from app.workers import Worker

_local = threading.local()


def make_pool(parent):
    """One worker thread with the app's large stack (CT-R1 F1: the 512 KB default overflows in
    LAPACK under matplotlib's layout code)."""
    from app.ui import WORKER_STACK_BYTES          # not at import time: app.ui imports the tab
    pool = QThreadPool(parent)
    pool.setMaxThreadCount(1)
    pool.setStackSize(WORKER_STACK_BYTES)
    return pool


def run_in_worker(pool, fn):
    """``fn()`` on a pool thread; returns its value or raises what it raised, on this thread.
    Worker.error only carries text, so the exception object itself is brought back here: the
    tab's messages are then word for word what they were."""
    import matplotlib
    outcome = []

    def job():
        try:
            outcome.append((True, fn()))
        except (Exception, SystemExit) as e:                   # noqa: BLE001
            outcome.append((False, e))

    loop = QEventLoop()
    worker = Worker(job)
    worker.signals.finished.connect(loop.quit)
    worker.signals.error.connect(loop.quit)
    # a Qt object must never be garbage-collected on the worker thread
    collecting = gc.isenabled()
    gc.collect()
    gc.disable()
    try:
        with matplotlib.rc_context():       # rcParams are process-wide: leave them as they were
            pool.start(worker)
            if not outcome:
                loop.exec()
            pool.waitForDone()              # also when the app quit under the local loop
    finally:
        if collecting:
            gc.enable()
    if not outcome:
        raise RuntimeError("the background job ended without a result")
    ok, value = outcome[0]
    if not ok:
        raise value
    return value


class _ThreadPlt:
    """Stands in for ``pyplot`` inside the engine: on the job's thread ``subplots`` makes a plain
    Figure on an Agg canvas (no pyplot state, no GUI backend) and ``close`` has nothing to do.
    Every other thread gets the real pyplot."""

    def __init__(self, real):
        self._real = real

    def subplots(self, nrows=1, ncols=1, **kw):
        if not getattr(_local, "off_pyplot", False):
            return self._real.subplots(nrows, ncols, **kw)
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
        # the engine may ask for its own Figure subclass (L12 SP-6: one that remembers its saved size)
        fig = kw.pop("FigureClass", Figure)(figsize=kw.pop("figsize", None))
        FigureCanvasAgg(fig)
        return fig, fig.subplots(nrows, ncols, **kw)

    def close(self, fig=None):
        if not getattr(_local, "off_pyplot", False):
            self._real.close(fig)

    def __getattr__(self, name):
        return getattr(self._real, name)


@contextlib.contextmanager
def off_pyplot(ps):
    """While this block runs (inside a job), the engine ``ps`` draws without pyplot."""
    real = ps.plt
    ps.plt = _ThreadPlt(real)
    _local.off_pyplot = True
    try:
        yield
    finally:
        _local.off_pyplot = False
        ps.plt = real


@contextlib.contextmanager
def replaced(module, **functions):
    """Inside a job, while this block runs, ``module.<name>`` is the given function on the job's
    thread (every other thread keeps the original). A name the module lacks raises."""
    real = {name: getattr(module, name) for name in functions}

    def dispatch(name, new):
        def call(*a, **k):
            return (new if getattr(_local, "off_pyplot", False) else real[name])(*a, **k)
        return call
    try:
        for name, new in functions.items():
            setattr(module, name, dispatch(name, new))
        yield
    finally:
        for name, fn in real.items():
            setattr(module, name, fn)


class Computed:
    """L12 SP-10: one engine statistics call, kept so that the ZIP does not compute it again.
    ``value`` is the caller's to change; ``replay`` hands out untouched copies, and only for a
    call with the same data and the same options (anything else is computed afresh)."""
    _COLUMNS = ("group", "subgroup", "replicate", "value")

    def __init__(self, fn, *args, **kwargs):
        self._signature = inspect.signature(fn)
        self._call = self._bound(args, kwargs)
        self.value = fn(*args, **kwargs)
        self._kept = copy.deepcopy(self.value)

    def _bound(self, args, kwargs):
        bound = self._signature.bind(*args, **kwargs)
        bound.apply_defaults()
        call = dict(bound.arguments)
        df = call.pop("df", None)
        if df is None:                     # a function of another shape: never replayed
            return None
        return df[[c for c in self._COLUMNS if c in df]].reset_index(drop=True), call

    def replay(self, real):
        def fn(*args, **kwargs):
            now, kept = self._bound(args, kwargs), self._call
            if now is not None and kept is not None and now[0].equals(kept[0]) and now[1] == kept[1]:
                return copy.deepcopy(self._kept)
            return real(*args, **kwargs)
        return fn
