"""SHA-256 check of the bundled model weights, run BEFORE they are loaded (L12 SEC-S6).

A .pt file is a Python pickle: loading a replaced one can run code. The three files shipped with
the toolkit are pinned here; a bundled file that differs is refused. Weights the user points to
(PLAQSEG_WEIGHTS / --weights) load as before, with a notice that they were not verified.

The hashes are constants in code, not a data file, so a frozen build cannot leave them out.
When a shipped model is replaced, update its line (``shasum -a 256 <file>``).
No torch / ultralytics imports: every environment can run the check.
"""
import hashlib
import os
import sys

if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    ROOT = sys._MEIPASS
else:
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MANIFEST = {
    "_plaqseg/models/small.pt": "b7c072c404e279ef84055c355ab803eede6c18dd9d2505baf9b213c82477ab1b",
    "_plaqseg/models/nano.pt": "cb64ac4cbf1d7fd02adab6f5db947477c23d0e44526ee5b3aea3f5d493ccd59f",
    "_research/clf/plaque_clf.pt": "d92b84a0e44fe305e6416d02b3bbf1710d524551bb08ebb67c2e67018e7df2af",
}

CLF_WEIGHTS = os.path.join(ROOT, "_research", "clf", "plaque_clf.pt")

_NOTICED = set()
_VERIFIED = set()           # for verify_once: not rehashed on every plate


class WeightsError(RuntimeError):
    """A bundled weights file is missing or is not the one the toolkit shipped."""


def bundled_name(path):
    """The MANIFEST key if ``path`` IS one of the bundled files (however it is spelled), else
    None. Decided by the file, not by how it was passed: the two-env runner always passes the
    default weights as an argument."""
    for rel in MANIFEST:
        shipped = os.path.join(ROOT, *rel.split("/"))
        try:
            if os.path.samefile(path, shipped):
                return rel
        except OSError:             # one of the two does not exist
            if os.path.normcase(os.path.realpath(path)) == \
                    os.path.normcase(os.path.realpath(shipped)):
                return rel
    return None


def verify(path):
    """True for a bundled file that matches, False for custom weights (notice printed once per
    file). Raises WeightsError for a bundled file that is missing or differs."""
    path = str(path)
    rel = bundled_name(path)
    if rel is None:
        if path not in _NOTICED:
            _NOTICED.add(path)
            print("Model weights %s: custom weights, not verified." % os.path.basename(path),
                  flush=True)
        return False
    try:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
        got = h.hexdigest()
    except OSError:
        # ultralytics would try to DOWNLOAD a missing file by its name
        raise WeightsError("Precise cannot run: the model file %s is missing or unreadable. "
                           "Download the toolkit again to restore it." % rel)
    if got != MANIFEST[rel]:
        raise WeightsError(
            "Not loading %s: it is not the file shipped with the toolkit (its SHA-256 differs), "
            "so it may be damaged, incompletely downloaded or replaced. Download the toolkit "
            "again to restore it. To use your own model, save it under another name and point "
            "PLAQSEG_WEIGHTS at it (detector only)." % rel)
    return True


def verify_once(path):
    """verify(), remembering a success. Used where a model may ALREADY be cached from a load
    that did not come through here (the app's warm-up loads the classifier directly)."""
    if str(path) not in _VERIFIED:
        verify(path)
        _VERIFIED.add(str(path))
