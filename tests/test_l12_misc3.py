"""L12 misc3: the photo web app, the Analyze tab and the label store (verification findings)."""
import importlib.util
import os

import cv2
import numpy as np
import pandas as pd
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------ V-web-4: the dish colour in the key
@pytest.fixture(scope="module")
def web():
    pytest.importorskip("shiny")
    spec = importlib.util.spec_from_file_location("l12_misc3_webapp",
                                                  os.path.join(ROOT, "webapp", "app.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_dish_colour_word_is_no_outline_class_s_word(web):
    from plaque_stats import legend_key
    pgui = web._engine().pgui
    words = [legend_key.colour_name("#%02X%02X%02X" % rgb) for _n, rgb, _s in pgui.PLAQUE_CLASSES.values()]
    assert legend_key.colour_name("#%02X%02X%02X" % web.DISH_RGB) == "red"
    assert len(set(words + ["red"])) == len(words) + 1


@pytest.mark.parametrize("lawn", [45, 200])
def test_the_key_colour_words_differ_pairwise_and_the_dish_is_drawn(web, tmp_path, monkeypatch, lawn):
    from plaque_stats import legend_key
    pgui = web._engine().pgui
    rows = [(200, 250, 60, "plaqseg"), (600, 250, 60, "pst"), (350, 550, 70, "plaqseg"),
            (390, 550, 70, "plaqseg")]
    df = pd.DataFrame([[x, y, 0.0, s, d] for x, y, d, s in rows],
                      columns=["X", "Y", "DIAMETER_MM", "SOURCE", "DIAMETER_PXL"])
    written, real = [], pgui.write_figure
    monkeypatch.setattr(pgui, "write_figure", lambda a, p: written.append(a) or real(a, p))
    _path, key = web._plate_figure(np.full((900, 900, 3), lawn, np.uint8), df, None,
                                   {"center": (450.0, 450.0), "radius": 400.0}, str(tmp_path))
    words = legend_key._colour_words(key["entries"])
    assert len(words) == 4 and len(set(words)) == 4
    assert words[-1] == "red" and key["entries"][-1]["label"] == web.DISH_NAME
    assert np.all(written[0] == np.array(web.DISH_RGB[::-1], np.uint8), axis=-1).sum() > 500
    assert "%s (red, dashed line)" % web.DISH_NAME in web._key_text(key)


# ------------------------------------------------------------ V-web-6: nothing sideways at 390 px
def test_the_page_title_may_wrap_on_a_narrow_screen(web):
    # measured in Chrome at 390 px: the one element wider than the page was the title (19 px)
    from htmltools import TagList
    page = TagList(web.app_ui).render()
    head = "".join(str(d.head) for d in page["dependencies"] if d.head is not None) + page["html"]
    assert ".bslib-page-title{white-space:normal" in head
    assert "bslib-page-title" in page["html"]
