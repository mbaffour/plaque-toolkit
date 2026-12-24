"""Python's cyclic garbage collector runs on the GUI thread only.

Why (December 2026, three crash reports and a reproduction in the improvement loop): the
collector runs on whichever thread happens to allocate, often a pool worker measuring a plate.
When the garbage holds Qt objects (a dropped table model and its sort proxy, an old figure
canvas), the worker destroys them; the dying object queues a signal to its partner on the GUI
thread, and the partner is destroyed while that signal is being delivered: a segmentation
fault in Qt's event delivery. Collecting on the GUI thread removes it (16 of 16 crashes
before, 0 of 12 after, on the reproduction).

``install(app)`` switches the automatic collector off and runs the same generations, by
Python's own thresholds, from a timer of the GUI thread. Objects freed by reference count are
not affected.

The thresholds alone are not enough (found on CI with Python 3.12, 24 December 2026): Python's
counter of young objects goes DOWN whenever an older object is freed by reference count, so
after a burst of garbage followed by a large release (the previous photo's editor going away)
it reads near zero although the garbage is still there. The automatic collector acts at the
peak; a timer only sees the value left over. So every SWEEP_TICKS ticks without a collection
the youngest generation is collected anyway; that is cheap, and the older generations follow by
Python's own counts.
"""
import gc

from PySide6.QtCore import QTimer

_timer = None
SWEEP_TICKS = 10                       # ticks (seconds, by default) between unconditional sweeps
_quiet = 0                             # ticks since the last collection


def install(app, ms=1000):
    """Call once, right after the QApplication exists. A second call does nothing."""
    global _timer
    if _timer is not None:
        return
    gc.disable()                       # process-wide: no thread collects by itself
    # L12 leak3: not a child of the application: PySide starts a small clean-up timer whenever an object that
    # calls Python goes away, and for a child of the application that is after Qt's event loop is
    # gone ("QObject::startTimer: Timers can only be used with threads started with QThread").
    _timer = QTimer()
    _timer.setInterval(ms)
    _timer.timeout.connect(step)
    _timer.start()


def step():
    """What the automatic collector would do, by its own thresholds, on this (the GUI) thread.
    Returns the generation collected, or None."""
    global _quiet
    gc.disable()                       # in case something switched it back on
    counts, limits = gc.get_count(), gc.get_threshold()
    for gen in (2, 1, 0):
        # a threshold of 0 means "not used" (the oldest generation on Python 3.14)
        if limits[gen] > 0 and counts[gen] > limits[gen]:
            gc.collect(gen)
            _quiet = 0
            return gen
    _quiet += 1
    if _quiet >= SWEEP_TICKS:          # garbage the young-object counter no longer shows
        gc.collect(0)
        _quiet = 0
        return 0
    return None
