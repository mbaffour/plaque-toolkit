# webapp/ — Plaque Toolkit on the web

A browser version of the **measurement** tool: upload a plate photo → set the dish size → detect &
measure with the **Precise** engine → download CSV / annotated image. It runs the repo's Precise
engine directly (`precise.pipeline.run_inprocess`; in-house and not validated, see the main README),
so results match the desktop Full app. Runs on any
device with a browser, including Chromebooks.

## Files
| file | what |
|---|---|
| `app.py` | the Shiny-for-Python app (UI + calls the engine) |
| `requirements.txt` | web deps (torch/torchvision come from the CPU index — see Dockerfile) |
| `Dockerfile` | Hugging Face Space (Docker SDK) — clones the repo + serves the app |
| `README_HF.md` | the README (with HF metadata header) to put on the Space |
| `DEPLOY.md` | **step-by-step** to put it online for free (Hugging Face Spaces) |

## Run it locally
From the repo root, in the `plaqueapp` env (has torch + the engine):
```bash
shiny run --launch-browser webapp/app.py
```
Then upload a plate, set the dish diameter, and click **Measure**.

The annotated plate has numbered outlines at their measured size, shows the detected dish (dashed circle: what the mm scale came from) and has a legend key: download it (JPG or PNG), copy the legend text under it, or switch
on **Place key on figure**. Uploads are limited to 30 MB and 60 megapixels. The page has no Plaque size
choice: it runs the Precise engine, whose detection is fixed.

## Put it online
See [`DEPLOY.md`](DEPLOY.md) — free Hugging Face Space, ~5 min of one-time setup, then a public URL
that works on any device (incl. Chrome OS).

## Notes
- **Precise on free CPU** works but is slow (~20–60 s/plate) and the host sleeps when idle.
- The interactive add/erase editing of the desktop app isn't in this v1 (auto-detect + download);
  it can be added later.
- Nothing is kept: the photo and results are held in temporary folders only while the page is open,
  and deleted when it is closed. If the server is stopped abruptly, temporary files can remain until
  the host clears them.
