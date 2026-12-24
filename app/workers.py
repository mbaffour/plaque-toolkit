"""Background workers so the UI thread never blocks on a 12-24 MP detection/batch run."""
import traceback

from PySide6.QtCore import QObject, QProcess, QRunnable, Signal, Slot


class WorkerSignals(QObject):
    finished = Signal(object)
    error = Signal(str)
    progress = Signal(str)


def exit_message(exc):
    """The text a SystemExit carries. The engines stop with ``raise SystemExit("reason")``
    (they are command-line tools first), so the reason is in ``code``; a bare exit status
    gets a sentence instead of an empty dialog."""
    code = getattr(exc, "code", None)
    if isinstance(code, str) and code.strip():
        return code.strip()
    if code in (None, 0):
        return "The engine stopped before finishing and gave no reason."
    return "The engine stopped before finishing (exit status %s)." % (code,)


class Worker(QRunnable):
    def __init__(self, fn, *args, **kwargs):
        super().__init__()
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.signals = WorkerSignals()
        self._cancelled = False

    def cancel(self):
        """Nobody wants the result any more (L12 leak3): a job still waiting for its thread is skipped, one
        already running reports nothing when it ends (an engine cannot be stopped half way)."""
        self._cancelled = True

    @Slot()
    def run(self):
        # CT-R1 F2: the engines reject bad input with SystemExit, which is a BaseException,
        # not an Exception. It used to escape this method on the pool thread: the app then
        # either crashed (segfault) or sat for ever with Run disabled and no message. Every
        # way the job can end now reaches the GUI as `finished` or `error`; only
        # KeyboardInterrupt (Ctrl+C on a console launch) is left alone.
        if self._cancelled:
            return
        try:
            result = self.fn(*self.args, **self.kwargs)
        except KeyboardInterrupt:
            raise
        except SystemExit as e:
            self._emit_error(exit_message(e))
            return
        except BaseException as e:               # noqa: BLE001 -- must never kill the app
            self._emit_error(f"{e}\n\n{traceback.format_exc()}")
            return
        if self._cancelled:
            return
        try:
            self.signals.finished.emit(result)
        except RuntimeError:                     # the window was closed while we worked
            pass

    def _emit_error(self, text):
        if self._cancelled:
            return
        try:
            self.signals.error.emit(text)
        except RuntimeError:                     # the window was closed while we worked
            pass


class ProcessJob(QObject):
    """One program run beside the app: `done(self, printed text)` when it ends by itself. stop()
    ends it at once and nothing is reported any more. No thread of ours waits for it, so it can
    never hold up other work (L12 V-desktop-1). A program that cannot start, or fails, says ""."""
    done = Signal(object, str)

    def __init__(self, command, parent=None):
        super().__init__(parent)
        self._stopped = False
        self.proc = QProcess(self)
        self.proc.setStandardErrorFile(QProcess.nullDevice())
        self.proc.finished.connect(self._ended)
        self.proc.errorOccurred.connect(self._failed)
        self.proc.setProgram(command[0]); self.proc.setArguments(list(command[1]))

    def start(self):                             # apart from __init__: `done` may come at once
        self.proc.start()

    def stop(self, wait=False):
        """`wait`: return only when the process is gone (a matter of milliseconds after a kill)."""
        self._stopped = True
        self.proc.kill()
        if wait:
            self.proc.waitForFinished(2000)

    def _failed(self, error):
        if error == QProcess.FailedToStart:      # the one error that is not followed by `finished`
            self._ended(-1)

    def _ended(self, code, _status=None):
        text = "" if code else bytes(self.proc.readAllStandardOutput()).decode("utf-8", "replace")
        if not self._stopped:
            self._stopped = True
            self.done.emit(self, text)
        self.deleteLater()
