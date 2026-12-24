"""What the app says when something fails: one plain sentence (what happened, what to do), with the
technical text behind "Show Details..." (L12 UX-U10, ROB-F16), always as PLAIN text (SEC-S14: Qt
guesses whether a message is rich text, so a file name such as ``<img src=...>.tif`` was rendered
and loaded the picture)."""
import os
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


def show_error(parent, title, text, details=""):
    """Show an error. With `details` it is a box with a "Show Details..." button; it does not
    block (nothing waits for its answer). Returns that box, else None."""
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
    box.open()
    return box
