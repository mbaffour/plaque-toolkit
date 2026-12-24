"""A stand-in for the background small-plaque check's process (app/small_check.py), for the tests
of the Measure tab: a real process that says when it started, waits for its gate and answers `n`."""
import os
import sys

_PROCESS = """
import os, sys, time
log, gate, n, path, published = sys.argv[1:]
with open(log, "a", encoding="utf-8") as fh:
    fh.write("%d\\t%s\\t%s\\n" % (os.getpid(), os.path.basename(path), published))
end = time.time() + 90
while not os.path.exists(gate) and time.time() < end:
    time.sleep(0.02)
print("a line of the engine's own")
print("SMALL_PASS_COUNT " + n)
"""


class SmallPass:
    """`calls`: [(file name, published)] of the processes that have started; `pids`: theirs."""

    def __init__(self, folder):
        self.log, self.gate, self.n = str(folder / "log.txt"), str(folder / "gate"), 42

    def command(self, path, published=False):
        return sys.executable, ["-c", _PROCESS, self.log, self.gate, str(self.n), path,
                                "1" if published else "0"]

    def _started(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log, encoding="utf-8") as fh:
            return [ln.rstrip("\n").split("\t") for ln in fh if ln.endswith("\n")]

    @property
    def calls(self):
        return [(name, published == "1") for _pid, name, published in self._started()]

    @property
    def pids(self):
        return [int(pid) for pid, _n, _p in self._started()]

    def open_gate(self):
        open(self.gate, "w").close()


def alive(pid):
    """Is there still a process `pid`? (One that ended but was not collected counts as alive.)"""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True
