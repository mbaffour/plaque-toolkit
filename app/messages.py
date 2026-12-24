"""What the app says when something fails: one plain sentence (what happened, what to do), with the
technical text behind "Show Details..." (L12 UX-U10, ROB-F16), always as PLAIN text (SEC-S14: Qt
guesses whether a message is rich text, so a file name such as ``<img src=...>.tif`` was rendered
and loaded the picture)."""
import errno
import os
import traceback
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

_TRACEBACK = "Traceback (most recent call last):"


def plain(text):
    """`text` so that Qt shows exactly these characters, in a place without a text-format switch
    (tooltips, QMessageBox's static functions). Ordinary text comes back unchanged."""
    text = str(text)
    if "<" not in text:
        return text
    return "<p style='white-space:pre-wrap'>%s</p>" % escape(text).replace("\n", "<br>")


def split_error(msg):
    """(reason, technical details or '') of a Worker error: an unexpected exception arrives as
    its text + traceback, a stop with a written reason (SystemExit) as the reason alone."""
    head, mark, _tail = str(msg).partition(_TRACEBACK)
    return head.strip(), (str(msg).strip() if mark else "")


def _known_cause(low):
    """(what happened, what to do) for an exception text we can explain, or None."""
    if any(k in low for k in ("cannot identify image file", "could not be read", "truncated",
                              "broken data stream", "unsupported or corrupt")):
        return ("it is not a readable image (the file may be empty or damaged)",
                "Open the original photo, or export it again as TIFF, PNG or JPEG.")
    if "no such file" in low or "filenotfounderror" in low:
        return ("the file is no longer there", "Check that it was not moved or renamed, and that "
                "its drive is connected.")
    if "permission denied" in low or "read-only file system" in low:
        return ("the app may not read or write in that folder",
                "Copy the photos to a folder of your own and use that.")
    if "decompression bomb" in low or "cv_io_max_image_pixels" in low:
        return ("the image has too many pixels", "Save a smaller copy and open that.")
    if "memoryerror" in low or "insufficient memory" in low:
        return ("the computer ran out of memory", "Close other programs, or save a smaller copy "
                "of the image and open that.")
    return None


def image_error(msg, path):
    """(sentence, details) for a photo that could not be measured on the Measure tab."""
    reason, details = split_error(msg)
    name = os.path.basename(str(path or "")) or "The image"
    cause = _known_cause(str(msg).lower() if details else reason.lower())
    if cause:
        return "%s could not be opened: %s. %s" % (name, cause[0], cause[1]), details or reason
    if not details:                              # the engine stopped with a reason of its own
        return reason, ""
    return ("%s could not be measured because of an unexpected error. Try another Engine or "
            "another photo; if it happens again, report it with the details below." % name), details


def job_error(msg, what):
    """(sentence, details) for a folder job (`what` = 'The batch', ...) that could not finish."""
    reason, details = split_error(msg)
    if not details:
        return reason, ""
    cause = _known_cause(str(msg).lower())
    if cause:
        return "%s could not finish: %s. %s" % (what, cause[0], cause[1]), details
    return ("%s could not finish because of an unexpected error. Try again; if it happens again, "
            "report it with the details below." % what), details


def exception_text(exc):
    """A caught exception as a Worker would report it: its text, then the traceback."""
    return "%s\n\n%s" % (exc, "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))


def save_cause(exc):
    """(what happened, what to do) for a file that could not be written."""
    low, code = str(exc).lower(), getattr(exc, "errno", None)
    if code == errno.ENOSPC or "disk full" in low or "no space left" in low:
        return ("there is no room left there (disk full)",
                "Free some space or choose another folder, then save it again.")
    if isinstance(exc, PermissionError) or code == errno.EROFS or "permission denied" in low:
        return ("the app may not write there, or the file is open in another program",
                "Close that program or choose another folder, then save it again.")
    if isinstance(exc, (FileNotFoundError, NotADirectoryError)):
        return "that folder is no longer there", "Choose another folder, then save it again."
    return "an unexpected error", ("Try another folder or format; if it happens again, report it "
                                   "with the details below.")


def save_error(exc, what, path):
    """(sentence, details) for a file the user asked for (`what` = 'the legend key', ...) that could
    not be written to `path`."""
    return ("Could not save %s as %s: %s. %s" % ((what, os.path.basename(str(path))) + save_cause(exc)),
            exception_text(exc))


def folder_save_error(exc, what, folder):
    """(sentence, details) for a set of files (`what` = 'the results of x.tif', ...) that could not
    all be written into `folder`; the file it stopped at is named when the system says which."""
    cause, advice = save_cause(exc)
    name = getattr(exc, "filename", None)
    at = " (%s)" % os.path.basename(name) if isinstance(name, str) and os.path.basename(name) else ""
    return ("Could not save %s in the folder “%s”: %s%s. %s" % (
        what, os.path.basename(os.path.normpath(str(folder))), cause, at, advice), exception_text(exc))


def show_error(parent, title, text, details="", other_folder=None):
    """Show an error. With `details` it is a box with a "Show Details..." button; it does not
    block (nothing waits for its answer). Returns that box, else None. `other_folder` = what a
    "Choose another folder…" button does, for files that could not be written."""
    if not details:
        QMessageBox.critical(parent, title, plain(text))
        return None
    box = QMessageBox(parent)
    box.setAttribute(Qt.WA_DeleteOnClose)
    box.setIcon(QMessageBox.Critical)
    box.setWindowTitle(title)
    box.setTextFormat(Qt.PlainText)
    box.setText(text)
    box.setDetailedText(details)
    box.setStandardButtons(QMessageBox.Ok)
    if other_folder is not None:
        box.addButton("Choose another folder…", QMessageBox.ActionRole).clicked.connect(
            lambda _=False: other_folder())
    box.open()
    return box
