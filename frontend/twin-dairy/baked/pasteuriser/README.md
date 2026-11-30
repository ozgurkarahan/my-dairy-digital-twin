# Baked light of the eye-level pasteuriser view (trial, issue 247)

Read by `frontend/twin-dairy/stop-pasteuriser-baked.js` only. Every file here is **made by a script** and can be made
again; none is edited by hand and none comes from a download.

| File | What it holds |
|---|---|
| `bake.json` | the scale of the values, the list of meshes and files, the bake's settings and times |
| `still-vc.bin` | the light on every corner point of the still scenery (machines, pipes, beams...), three bytes a point |
| `floor.jpg`, `ceiling.jpg`, `wall-w/e/n/s.jpg` | the light on the six large surfaces (light maps) |
| `hall-probe.hdr` | a full-circle picture of the hall taken from the aisle: what the steel reflects |

To make them again (a twin server must serve the page; Blender is a tool on the machine, not in the repository):

```
python -B tools/dairy3d_bake_export.py "http://127.0.0.1:<port>/twin-dairy/stop-pasteuriser-baked.html?run=demo-A&export=1" <work folder outside the repository>
<blender folder>\blender.exe -b --factory-startup --python-exit-code 1 -P tools/dairy3d_bake.py -- <work folder> frontend/twin-dairy/baked/pasteuriser
```

Blender: version 5.3.0, the official Windows on Arm build, `https://download.blender.org/release/Blender5.3/blender-5.3.0-windows-arm64.zip`
(302,503,373 bytes, sha256 `c2e2ec602356fe2a33325538dc58c5a0c0ae068dfd0b3874d65de933df918452`, the same as in the release's
own `blender-5.3.0.sha256`). Licence GPL; it is used as a tool and no file of Blender is served by the page.

The bake fits the shapes the page builds for PAST-1. If a shape changes, the page says so and stops: export and bake again.
