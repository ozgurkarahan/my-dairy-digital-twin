# Decision: the look of the new 3D dairy

Decided on 24 November 2026, with two follow-ups on 25 November 2026. The page is `frontend/twin-dairy.html`; its code is in `frontend/twin-dairy/`.

## What was decided

I compared three proof pictures of the dairy in the browser and chose picture B. Asked whether the camera should also come down to eye level, I chose:

**B with five eye-level stops.** The plant is the cut-away model under studio light (picture B) for the whole journey. At the pasteuriser, the vats, the slicer, the cold store and reception the camera comes down to a realistic view with the record (picture A).

## The condition that came with it

The first build day had to prove that the eye-level view beats the earlier 3D page, shown side by side. If it did not, the page would fall back to B only: the camera stays on the model and moves closer to each machine for its record.

## Downloads (same day)

Two environment pictures from Poly Haven (`studio_small_08`, `empty_warehouse_01`, CC0), one brushed-steel texture from ambientCG (`Metal009`, CC0), and `npm install` in `tools/three_bundle/` to rebuild the three.js bundle with the loader for those pictures. Nothing else: no models, no Blender, no other library. The files are in `frontend/vendor/polyhaven/` and `frontend/vendor/ambientcg-Metal009/`.

## A live view of the twin, not a static model (same day)

I wanted the 3D dairy as part of the digital twin: not a static model, but a live one, with figures and information flowing from each step. The 3D dairy therefore runs on the twin's clock and the back end's reads like the 2D view, with a panel of current figures at every step. Following one batch is a mode on top.

## A read for the silos (same day)

A new read-only `GET /api/silos` on the twin's server (silo lots, receipts, draws, a calculated level), so that the silos show figures like every other step. It is described in `backend/TWIN-API.md`.

## The plan (same day)

I approved the build plan the same day. It was built in waves, with the first day's pictures shown before the second wave.

Also settled: the guided journey follows the alarm's lot `L263053A` by default (any batch can be followed by a click); the earlier 3D page stays in place, and the twin's 2D | 3D switch moves to the new page only when I accept it. The switch now opens the new page, and the earlier 3D page was deleted on 26 November 2026.

## Eye level: go (25 November 2026)

I looked at the first day's pictures and a short glide film over the model, and kept the five eye-level stops (reception, pasteuriser, vats, slicer, cold store). The model remains the main view; the fallback to the model only is not used.

## Baked light for the inside views: yes (25 November 2026)

A trial baked the light of the eye-level pasteuriser view in Blender and put it beside the live-lit view. An independent reviewer found the baked view clearly, not largely, more photographic. I decided to bake the five inside views.

So each of the five eye-level stops (reception, pasteuriser, vats, slicer, cold store) is to take its light from a Blender bake. What comes with it: about 2 to 3 more days of work in total, a re-bake of about 10 minutes after every change of a shape, and about 2.4 MB per view. The model seen from above keeps its live studio light. The pasteuriser stop is the first one baked (`frontend/twin-dairy/baked/pasteuriser/`).

Approved for this: Blender itself only (5.3.0, the official Windows on Arm build, installed outside the repository); no add-on, model, texture or other library. How to bake a stop: the README in `frontend/twin-dairy/baked/`.
