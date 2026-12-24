"""The background "would Plaque size Small find many more plaques?" count (L12 ACC-3), in a process
of its own (V-desktop-1). It is a whole detection of 10-40 s: on the window's worker thread and under
the engine lock it held up the next image, a Re-detect, a Batch or a Compare for that long. A process
of its own shares neither, keeps its own copy of the engine's process-wide settings, and can be
stopped at any moment (it writes no file).

command() is what the Measure tab starts (workers.ProcessJob); main() is what runs there. The
process is a fresh interpreter ("spawn", never a fork of the app) that never imports the app's main
script. No Qt here: the child does not need it."""
import os
import sys
import threading
import time

ANSWER = "SMALL_PASS_COUNT"
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_CHILD = ("import sys; sys.path[:] = [sys.argv[1]] + [p for p in sys.path if p]; "
          "from app import small_check; small_check.main()")


def enabled():
    """False when PLAQUE_NO_SMALL_CHECK is set to any non-empty value ("0" too), and in a packaged
    (frozen) app: there the program file is the app itself, so it would open a second window."""
    return bool(not os.environ.get("PLAQUE_NO_SMALL_CHECK") and not getattr(sys, "frozen", False)
                and sys.executable)


def command(path, published=False):
    """(program, arguments) of the process that counts `path` with the Small pass."""
    flags = ["-B"] if sys.dont_write_bytecode else []
    return sys.executable, flags + ["-c", _CHILD, _ROOT, os.path.abspath(path),
                                    "1" if published else "0", str(os.getpid())]


def read_answer(text):
    """The count in what the process printed, or None (the engine may print lines of its own)."""
    for line in reversed(text.splitlines()):
        word, _sep, n = line.strip().partition(" ")
        if word == ANSWER and n.isdigit():
            return int(n)
    return None


def _end_with(parent_pid):
    """End this process when the app is gone without having stopped it (killed, crashed). Windows
    does not tell a child so; there the process ends by itself, after its one detection."""
    while os.getppid() == parent_pid:
        time.sleep(0.5)
    os._exit(1)


def main():
    path, published, parent = sys.argv[2], sys.argv[3] == "1", int(sys.argv[4])
    if os.name == "posix":
        threading.Thread(target=_end_with, args=(parent,), daemon=True).start()
        os.nice(10)                              # the user's own work goes first
    from app import engine_api
    n = engine_api.small_pass_count(path, published=published)
    sys.stdout.write("\n%s %d\n" % (ANSWER, n))
    sys.stdout.flush()
    os._exit(0)
