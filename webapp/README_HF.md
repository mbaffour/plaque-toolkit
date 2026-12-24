---
title: Plaque Toolkit
emoji: 🧫
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
license: agpl-3.0
---

# Plaque Toolkit — measure plaques online

Upload a Petri-dish photo, set the dish diameter, and measure bacteriophage plaques with the
**Precise** engine (PST detector + PlaqSeg YOLO + a ResNet precision gate) — the same code as the
desktop app. Runs in any browser, including Chromebooks.

**Precise is in-house and not validated**, and PlaqSeg itself is not peer-reviewed. The only citable mode
is **Published**, in the desktop app and on the command line.

- **Size metric:** area-equivalent diameter, `d = 2·√(A/π)` (mm). The toolkit's comparison with manual
  Fiji tracing (100 plaques, ICC 0.974) does not record which engine was used, so it is not a
  validation of Precise.
- **Note:** CPU inference — ~20–60 s per plate, and the Space sleeps when idle (first run ~1 min).
- **Source & licence:** <https://github.com/mbaffour/plaque-toolkit> · AGPL-3.0 (weights CC-BY-NC-SA,
  non-commercial research). PlaqSeg detector: Carbon16/PlaqSegDesktop.

> This Space builds itself from the public repo (see `Dockerfile`). Nothing is kept: the photo and
> results are held in temporary folders only while the page is open, and deleted when it is closed.
> If the server is stopped abruptly, temporary files can remain until the host clears them.
