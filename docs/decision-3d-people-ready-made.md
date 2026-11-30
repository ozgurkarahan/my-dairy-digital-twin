# Decision: the people in the 3D dairy are ready-made models

Decided on 24 November 2026.

## What was decided

The people in the 3D dairy are ready-made 3D models, not figures drawn in code. I compared both in hall B and chose the models.

Earlier the same day I had asked to take all four realism steps further: floor, light, people and objects.

## What the sample used

- Microsoft Rocketbox avatars and animations, MIT licence (github.com/microsoft/Microsoft-Rocketbox): Chef_Female_01, Medical_Male_01, Medical_Female_01, about 8,000 triangles each, posed with six animation files.
- A three.js bundle that also holds FBXLoader, GLTFLoader and SkeletonUtils, built from the pinned three 0.187.0.
- A white hairnet cap shaped in code on each model's head.
- Measured on one Windows machine (Adreno X1-85 GPU, 1920 x 1080, clock playing): 40 to 41 frames a second with floor, light, objects and model people, against 54 without them.

## Open points at the time

- Whether the 21 MB of model files go into the repository (the licence allows it; the licence file must go with them), and converting FBX to GLB to make them smaller.
- No Rocketbox pose for operating a control panel or pulling a pallet truck.
- One avatar wears dark trousers and shoes; the women's tunic has short sleeves.
- The pallet truck and the small objects are still drawn in code.
- The sample covers hall B only; seen from above the walls are too bright with the new light.
- The floor mirror draws the hall twice and is the main cost in frame rate.

## Built into the page (24 November 2026)

- The sample became part of the 3D page of that time: the light and the floor's mirror image, the floor, the objects and the people, with a switch for the plain look.
- The model files are in the repository, converted from FBX to GLB: 4.3 MB instead of 21 MB (`frontend/models/rocketbox/`, with the licence and a README that credits Microsoft Rocketbox).
- Closed from the open points: the chef avatar's dark trousers and shoes are now white; seen from above the pools of light are turned down, so the walls no longer burn out; hall A has the same floor, light, signs, objects and three people; a few people and objects stand in the cheese rooms and on the dock.
- Still open then: no pose for working a control panel or pulling the pallet truck; short sleeves on two models; the pallet truck and small objects drawn in code; nobody in the cold store itself.

That 3D page was replaced by the 3D dairy (`frontend/twin-dairy.html`; see [the look of the new 3D dairy](decision-3d-dairy-new-look.md)) and deleted on 26 November 2026. The 3D dairy's eye-level stops use the same Rocketbox models.
