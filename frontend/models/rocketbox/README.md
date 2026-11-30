# The people of the 3D page

Credits: the avatars and animations are from **Microsoft Rocketbox** (`github.com/microsoft/Microsoft-Rocketbox`),
Copyright (c) 2020 Microsoft, MIT licence. The licence text is `LICENSE.md` in this folder and goes wherever these
files go.

`frontend/twin-dairy/stop-kit.js` places them at the eye-level stops (first placed by the old 3D page, deleted on 26 November 2026; my choice, recorded in `docs/decision-3d-people-ready-made.md`).
They are drawn, not recorded: the twin's records name no person.

| File | What it is |
|---|---|
| `Chef_Female_01.glb`, `Medical_Male_01.glb`, `Medical_Female_01.glb` | Three avatars: mesh (about 7,500 triangles) and skeleton, no pictures inside |
| `poses.glb` | One skeleton and six pose clips: `m_idle_look_around_01`, `m_idle_neutral_01`, `m_gestic_talk_neutral_01`, `f_idle_neutral_01`, `f_documents_idle`, `f_walk_neutral` (one still pose) |
| `f110_*.jpg`, `m152_*`, `f152_*` | The avatars' colour pictures (body, head, and for the two medical avatars hair and lashes with see-through parts) |
| `LICENSE.md` | The MIT licence of Microsoft Rocketbox |

## How the files were made

From the Rocketbox downloads (FBX models and animations, 2048 px TGA pictures; 116 MB, not kept in this repository):

1. Pictures reduced to 1024 px and saved as JPG (PNG where a picture has see-through parts).
2. `node tools/three_bundle/people.mjs <folder with the FBX files>` reads the three avatars and the six animations and
   writes the four GLB files: the mesh turned upright and indexed, each clip cut to the stretch the page plays (at most
   8 seconds, 15 keys a second) with the walk across the floor taken out. 20 MB of FBX became 3.1 MB of GLB.
3. `python tools/three_bundle/people_whites.py <source jpg> f110_body_color.jpg` changed one picture: the chef avatar's
   dark trousers and black shoes are lifted to light grey, as high-care staff wear whites. No other picture is changed.

The white hairnet cap is not in the files: the page shapes it on each model's head.
