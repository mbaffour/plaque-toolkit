"""What the app says, as plain text (L12 SEC-S14): Qt guesses whether a message or tooltip is rich
text, so a file name such as ``<img src=...>.tif`` was rendered (and loaded the picture)."""
from html import escape


def plain(text):
    """`text` so that Qt shows exactly these characters, in a place without a text-format switch
    (tooltips, QMessageBox's static functions). Ordinary text comes back unchanged."""
    text = str(text)
    if "<" not in text:
        return text
    return "<p style='white-space:pre-wrap'>%s</p>" % escape(text).replace("\n", "<br>")
