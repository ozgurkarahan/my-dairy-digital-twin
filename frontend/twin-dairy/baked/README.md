# Baked light for the eye-level stops

Decided on 25 November 2026 (`docs/decision-3d-dairy-new-look.md`): every eye-level stop takes its light
from a Blender bake. One folder per stop here (`pasteuriser/` is the first, from the trial of issue 247). The working
example is `../stop-pasteuriser-baked.js`; copy its parts, do not write them again.

## What a stop must do to be bakeable

1. **Hang its own name on `DAIRY`** with `still` (the list of baked meshes), `exportMesh(i)` and `probe` (where the
   full-circle picture is taken, in page metres), as `DAIRY.stopPasteuriserBaked` does.
2. **Keep still scenery and moving things apart.** Everything that never moves goes through `bake(from, into)`, which
   merges it by material. People, the amber batch and anything that moves stay outside and keep one small live lamp.
3. **Six large surfaces as light pictures**: one mesh and one material each, named `floor`, `ceiling`, `wall-w`,
   `wall-e`, `wall-n`, `wall-s`, with plain 0 to 1 texture coordinates and no painted light in their pictures.
   `tools/dairy3d_bake.py` knows these six names (`sizes` in `build`); another large surface needs a line there.
4. **Everything else by corner point**: `bake` cuts faces to 0.5 m at most and joins the points again. Keep small parts
   plain (boxes for kerbs and columns): at 0.3 m the trial reached 1.9 million triangles.
5. **Lamp faces** go in `UNBAKED`: they are the light, the bake reads them as lamps that shine one way.
6. **Stop with a message** when the number of points differs from `bake.json`, or when the hero is not the machine the
   bake was made for. A bake fits one set of shapes.
7. With `&export=1` the page builds the scenery only and waits for the export tool.

## To bake

A twin server must serve the page (reads only). Blender is on the machine, not in the repository:
`<tools>\blender-5.3.0-windows-arm64\blender.exe` (version, source and checksum in
`pasteuriser/README.md`). Work folder outside the repository, about 20 MB.

```
python -B tools/dairy3d_bake_export.py "http://127.0.0.1:<port>/twin-dairy/<stop page>.html?run=demo-A&export=1" <work folder> <name on DAIRY>
<blender folder>\blender.exe -b --factory-startup --python-exit-code 1 -P tools/dairy3d_bake.py -- <work folder> frontend/twin-dairy/baked/<stop>
```

About 10 minutes on a developer machine (light pictures 5, corner points 1.5, full-circle picture 4), about 2.4 MB per stop.
`--only lm`, `--only vc` or `--only probe` bakes one part again.

## Tuning in the page, not in the bake

The files hold light without colour; the page multiplies. Address parameters of the trial page, with its defaults:
`k` 0.78 (overall), `env` 1.0 (reflections), `occ` 0.9 and `occmin` 0.05 (how much shade dims reflections),
`wr` 0.93 and `wb` 1.15 (white balance), `lamp` 2.6 (lamp faces). Change these before baking again.

## What went wrong in the trial, so it does not again

- Blender crashes on triangles with a repeated point: the bake tool removes them; keep that.
- White specks came from the backs of lamp faces; they shine one way now.
- The bake has no noise filter: the light pictures are blurred instead (walls and ceiling more than the floor).
- Points inside another shape bake black: they are filled from their neighbours.
- The screen, the sign and the amber line read better with live light: keep them out of the bake or give them their own glow.
- The person is not in the bake and has only a round shadow: the critic's first giveaway.
