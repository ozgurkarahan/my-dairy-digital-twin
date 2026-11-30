# The new 3D dairy: the contract for scene builders
The shared base of the dairy in 3D. A scene **uses** `plan.js`, `look.js`, `cards.js`, `reads.js`
and `dairy.css` and **changes none of them**.

## Scripts, in this order (classic scripts, no modules)
```html
<link rel="stylesheet" href="twin-dairy/dairy.css">   <!-- body class="dairy-page", canvas class="dairy-canvas" -->
<script src="vendor/three-0.187.0/three-r187.global.min.js"></script>   <!-- window.THREE, with HDRLoader -->
<script src="twin-dairy/plan.js"></script>    <!-- DAIRY.plan : sizes, positions, ids, bins, camera stops. No THREE -->
<script src="twin-dairy/look.js"></script>    <!-- DAIRY.look : palette, materials, renderer, light, environment -->
<script src="twin-dairy/cards.js"></script>   <!-- DAIRY.cards: the card, station panels, aisle counters -->
<script src="twin-dairy/reads.js"></script>   <!-- DAIRY.reads: GET /api/<name>, never a write -->
```
For a page in `frontend/`; a page inside `frontend/twin-dairy/` drops `twin-dairy/` and uses `../vendor/`. A scene hangs its
own things on `DAIRY.<its name>` (`DAIRY.model`, `DAIRY.coldStore`, ...) and makes no other global.
## Coordinates and positions (`DAIRY.plan`)
Metres. **x = east, z = south (north is -z), y = up.** Origin: centre of the 120 x 80 m building footprint, floor level.
Look at the flat drawing first: `plan.html`.
- `plan.hall(id)`: `{id, label, zone, x0, x1, z0, z1, h, outside, window}`; `window: 'none' | 'inside'` = **no outside window**.
  Ids: `process, lab, reception, vats, press, brine, ripening, changing, HALL-A, HALL-B, carton, cold, dock, office`; the
  records' hall names answer too: `plan.hall('A')` = `plan.hall('HALL-A')`, `plan.hall('B')` = `plan.hall('HALL-B')`.
- `plan.machine(id)`: `{x, y, z, w, d, h, rot, kind, hall, record}` for the record ids `SILO-1..6`, `PAST-1..3`, `VAT-1..8`,
  `LN-1..5`, `SL-1..4`, `GR-5` (line 5 has a grater), `BAY-1..2`, and for the drawn ones (`DOCK-1..5`, `SEP-n`, `CIP-1`,
  `BUF-n`, `DRAIN-n`, `PRESS-n`, `BRINE-n`, `RIPE-ROW-n`, `CASE-n`, `PAL-n`, `INTAKE-n`, `WHEY-n`). `x, z` = centre;
  `w` along x and `d` along z **as placed**; `rot` = `rotation.y` for a shape modelled with its length or flow along its
  own +x. `plan.anchor(id)` = top centre, for a card's line. Each id exists once (the file throws otherwise).
- A pallet's bin: `plan.binPosition(aisle, bay, level)` = centre `{x, y, z, face}` (null if no such bin);
  `plan.parseBin('COLD-B-12-2')`; `plan.aisles` (rack slab, lane, floor `letter` with `rot`, `counter` point); `plan.cold.pallet`.
- Also `plan.bayPosition(n)` (tanker), `plan.dockDoor(n).trailer`, `plan.lines['LN-3'].parts`, `plan.ripeningPosition(i)`,
  `plan.ripeningPalletsFor(kg)`, `plan.silo` (200,000 L each), `plan.paths`, `plan.galleries`, `plan.pipeBridges`, `plan.vehicles`,
  `plan.doors` / `plan.door(id)` (`kind: 'people' | 'goods'`), `plan.hatches`.
- Vehicles the records place (all `{x, z, rot}`, the vehicle's centre): `plan.bayPosition(1 | 2)` a tanker at a bay;
  `plan.queuePosition(0..2)` a tanker on the site but not at a bay; `plan.dockDoor(1..5).trailer` a trailer at a door (the
  records name no door: the page assigns one and says it is drawn); `plan.yardPosition(0..2)` a trailer waiting in its yard.
  Each gives `null` beyond its last place (show a count then, not another vehicle).
- Camera stops `plan.stops.model | reception | silos | pasteuriser | vats | slicer | cold | dock` = `{pos, target, fov, near,
  far, kind}`; set with `DAIRY.look.applyStop(camera, stop)`.
  `plan.stopFor(machineId)` = the eye-level stop in front of that machine: the record decides the pasteuriser, so
  `plan.stopFor('PAST-1')` is the stop `pasteuriser` (framed on `PAST-2`) moved in front of `PAST-1`; null if there is none.
- Check after any change of `plan.js`: `node tools/dairy3d_plan_check.js` (record ids, 960 bins, doors, waiting places).
## The still model (`DAIRY.model`: `model-kit.js`, `model-site.js`, `model-plant.js`)
```js
const k = new DAIRY.model.Kit(); DAIRY.model.buildSite(k, scene); DAIRY.model.buildPlant(k); k.build(scene);   // as in wave 1
if (DAIRY.model.cutaway(camera)) L.redrawShadows(renderer);   // after EVERY camera move; true = a wall group was switched
if (DAIRY.model.roofs(u)) L.redrawShadows(renderer);          // u = 0 roofs on ... 1 lifted off and gone (the default)
scene.add(DAIRY.model.tanker()); scene.add(DAIRY.model.trailer());   // a new THREE.Group each; trailer({cab: false}) stands on its legs
```
- **Walls that vanish.** Every outside wall has a low foot that always stands and a piece above it in a wall group
  (`DAIRY.model.layers['wall-north' | 'wall-east' | 'wall-south' | 'wall-west' | ...]`, 8 groups, about 20 draw calls).
  `cutaway(camera)` switches a group off as a whole when it stands between the camera and the floors, and on again with a
  little hysteresis (no flicker, no fade); it also switches the names on the floor off while the camera stands in the north.
  Without a call the model is wave 1's opening view (north and west standing). The caller redraws the shadow when it says true.
- **Roofs.** Group `layers.roof`: flat roofs with air units and roof lights, the reception canopy's roof, the gallery over the
  changing room. `roofs(0)` = the closed building (every wall stands, the roofs cast their shadow); in between they rise
  straight up (150 m at the end, no shadow, no transparency; from 0.5 the walls follow `cutaway` again); `roofs(1)` = hidden.
  For the move "the roofs lift off": call `roofs(u)` every frame and redraw the shadow only when it returns true.
- **Vehicles.** `tanker()`, `trailer()`: model detail, length along +x (cab at +x), origin on the ground at the centre, with
  their own soft shadow, `castShadow = false`. Geometry and materials are shared between copies: clone a material before
  changing it. The still model has **no** tanker and no trailer at a bay, on the weighbridge or at a dock door; plain scenery
  only: two trailers without a cab at the east end of the yard row, one tractor unit, the cars. Shapes for a kit: `DAIRY.model.shapes`.
- `kit.layer(name, fn)`: what `fn` adds becomes the group `name` (one mesh per material) instead of the merged plant.
## Look (`DAIRY.look`): the palette rule
Whites, pale warm greys, steel, one wood tone, dark cut faces. **Amber = the followed batch. Red = in scope.** Green only
in the PASS badge (a page element). A dark HOLD band only where `stock_type` is a hold. **Nothing else is coloured.**
Take every material from `look.mat` (all shown in `materials.html`); never write a colour in a scene. For per-instance
colours use `look.palette.palletPale | amber | red`.
```js
const L = DAIRY.look, renderer = L.makeRenderer(canvas);          // Neutral tone mapping, exposure 0.86, shadow drawn once
const scene = new THREE.Scene(); scene.background = new THREE.Color(L.background);
L.keyLight(scene, { bounds: DAIRY.plan.site.plate });              // one soft key with the shadow, a sky fill, three weak fills
await Promise.all([L.ready(), L.loadEnvironment(renderer, scene, 'studio')]);   // 'studio' for the model, 'hall' at eye level
L.redrawShadows(renderer);                                          // after anything that casts has changed; never per frame
```
Reflections: `scene.environmentIntensity` (set by `loadEnvironment`), never `material.envMapIntensity`. `L.brushed(u, v)` =
brushed steel for a face of u x v metres; `L.floorFor(zone)`; `L.contactShadow(rx, rz)` under anything that moves (and
`castShadow = false` on it); `L.groundText(text, width, {square})` for hall names and aisle letters (a long name is written smaller to fit).
`L.lamp(scene, [x, y, z], {intensity, reach, color})` = a weak warm point of light for inside a hall at eye level, no shadow
(two or three at most). Shadow type: `L.makeRenderer(canvas, {shadowType: 'pcf' | 'vsm' | 'basic'})` (default `'pcf'`; three.js
r187 has no PCFSoftShadowMap); size of the shadow map: `L.keyLight(scene, {mapSize: 2048})` (default 4096). Defaults unchanged.
**Budget** (plan, section 7): model view at most about 400,000 triangles and 300 draw calls. One `InstancedMesh` per kind for
cold-store pallets (960 bins), ripening pallets (2,496 places), posts, bolts. Separate, because records drive them: silos,
vats, pasteurisers, lines and cutters, tankers, trailers. Still scenery is merged by material. Facing walls switch off, no fade.
## Records, page elements, signals, pictures
`DAIRY.reads.get('dairy', {as_of: '2026-11-01T12:00'})` gives the answer's `data`; `run`, `db`, `as_of` default to the page's
own address; read per clock step, never per frame (`reads.count`). `DAIRY.cards.card({...})` shows the one card (fields in
`cards.js`); also `cards.panel`, `cards.counter`, `cards.headline`, `cards.standing()`; call `cards.update(camera, canvas)`
after each camera move. Text that must be read is 44 px or more at 1080 lines (`dairy.css` scales with the window).
A page sets `window.__ready = true` when its picture is complete, `window.__error = 'text'` on failure and `window.__info =
{triangles, calls}`; with `?spin=1` it draws every frame (otherwise only on change). Pictures and frame rates of these
pages were taken in headed Edge at 1920 x 1080 with a screenshot tool that is not part of this repository.

# Wave 2: the live page `frontend/twin-dairy.html` (names contract)
Each file below was built by one task (column "Built by").

| File | Hangs on | Built by | What |
|---|---|---|---|
| `twin-dairy.html` (in `frontend/`) | | 2A | the page: canvas, clock bar, script tags in the order below |
| `twin-dairy/data.js` | `DAIRY.data` | 2A | clock, reads, `stateAt`; draws nothing |
| `twin-dairy/page.js` | `DAIRY.page` | 2A | scene, camera, loop, clock bar, the twin's message link, the signals |
| `twin-dairy/live.js` | `DAIRY.live` | 2G | everything in the model that the records drive |
| `twin-dairy/panels.js` | `DAIRY.panels` | 2B | station panels, the one card, the standing line |
| `twin-dairy/follow.js`, `journey.js` | `DAIRY.follow`, `DAIRY.journey` | 2C | Follow by click, the guided journey's engine |
| `plan.js`, `look.js`, `model-kit.js`, `model-site.js`, `model-plant.js` | | 2D | the still model; walls that vanish, roofs |

Script order: three, `plan`, `look`, `cards`, `reads`, `model-kit`, `model-site`, `model-plant`, `data`, `live`, `panels`, `follow`, `journey`, `page`.
`page.js` calls a module only if it is there (`D.live && D.live.apply(...)`), so the page opens with any of them missing.

## The rule that makes play equal to a jump
Every figure on the page belongs to ONE read time, `state.as_of`, and the clock on the page shows that time. While the clock
plays it moves in steps; each step is one set of reads at exactly that minute, then `state = data.stateAt(rec, minute)`.
Steps never overlap (the next waits for the answers). Between steps only drawn movement runs. So a page that played to a
time and a page opened at that time hold the same `state`. Reads per step: `dairy` (days=2), `cold-pallets`, `moves` (days=4),
`lab`, `clean-sheets`, `silos`, `alarms`; `plant` (large) only when the page opens and on a jump. Never a write, never per frame.
**Step sizes (2A):** 5 clock minutes at 10 min/s, 30 at 1 h/s, 180 at 6 h/s (another speed: half of it), so about two
steps a second; after a step's answers the page waits out the rest of the step's time, so a slow answer slows the clock
and never skips a step. `__playTo` ends on its exact minute (the last step is shorter). Lines and a person's production
stops come from `plant`, so a stop recorded while playing shows from the next jump (none in run `demo-A`).

## `state` (plain data; a row is the record's own row from the read, its field names unchanged)
```
state = {
  as_of, minute, run, db, cursor, playing, speed, embed,
  capped,                                           // (2A) true when the asked time was past the run's cursor: shown at the cursor
  records_as_of,                                    // (2A) the read time of the records; = as_of alone, the twin's last hand-over inside it
  reception: { at_bay: [tanker_run row],          // t_arrive <= T < t_unload_end (or the API's calculated end)
               on_road: [tanker_run row],         // t_depart <= T < t_arrive
               intake_tests: [lab.intake_tests row],   // of the runs at a bay now, in recorded order (t_tested <= T)
               received_today: { litres, loads, basis: 'calculated' } },   // unloadings ended today up to T
  silos: { rows: [ silos.silos row + { receipts: [row], draws: [row] } ],  // today's receipts and draws of that silo
           total_litres, capacity_litres_assumed },                        // capacity from plan.silo, named assumed
  pasteurisers: [ { pasteuriser_id, state: 'running' | 'idle', row, last } ],   // row = the open run; last = the latest ended run
  vats:         [ { vat_id, state: 'making' | 'empty', row, last } ],
  ripening: { kg, make_lots, basis },
  lines: [ { line_id, hall, machine_id, kind, state: 'running' | 'stopped' | 'idle', reason, row, last,
             clean: { row, verified } | null,     // the machine's last deep clean in clean-sheets and whether it is verified
             swabs_awaited: [lab.samples row] } ],   // taken on this machine or line, no result recorded by T
  cold: { pallets: [cold-pallets row], count, held, lots, by_aisle: { A: n, ... }, in_scope: n | null },
  dock: { loading: [truck row],                   // t_load_start <= T < t_depart
          departed_today: n },
  alarm: alarms row | null,                       // the newest alarm recorded by T that is a detection, else null
  counts: { tankers_at_bay, tankers_on_road, silos_holding, pasteurisers_running, vats_making, lines_running,
            lines_stopped, lines_idle, pallets, pallets_held, trucks_loading },
  reads: { count, last_step }                     // requests made in all, and in the last step
}
```
`reception.at_bay` means ON SITE: arrived, unloading not ended. The records hold more tankers on site than bays (up to seven for two
bays): the model draws the first to arrive at each recorded bay and the others waiting in the yard (which one waits is drawn, not
recorded), and the panel says "on site". `drawn.tankers_at_bay` counts all of them and equals `counts.tankers_at_bay`;
`drawn.tankers_on_road` is always 0, because tankers on the road are out on the map, not in the model.
`window.__state` = `state` plus `drawn` (set by `live.js`: what is really in the scene, same keys as `counts`, and
`pallet_bins: ['COLD-F-32-1', ...]`) and `panels` (set by `panels.js`: `{ station: { title, value, unit, lines: [text] } }`,
the texts exactly as shown). `window.__ready` when the first picture is complete, `window.__error` on failure,
`window.__info = { triangles, calls }`.

## Module doors
```
ctx = { scene, camera, renderer, canvas, redraw() }        // redraw(): ask for one frame (the page draws on change, or always with spin=1)
D.data.start() -> Promise(state)      D.data.go(minuteOrIso) -> Promise(state)      D.data.play(bool), D.data.speed(minPerSec)
D.data.iso(minute), D.data.minute(iso), D.data.rec (the raw answers of the last step), D.data.on(fn)  // fn(state) after every step
D.live.init(ctx)      D.live.apply(state) -> drawn      D.live.frame(dtSeconds, state)   // drawn movement only
D.live.pick(ndcX, ndcY) -> { kind: 'tanker'|'silo'|'pasteuriser'|'vat'|'line'|'pallet'|'truck', id, row } | null
D.live.mark({ lots: [], make_lots: [], silo_lots: [], tanker_runs: [], pallets: [], trucks: [] } | null)   // amber on these, null clears
D.panels.init(ctx)    D.panels.apply(state) -> panels   D.panels.card(pick | null)       // the one card for a picked thing
D.panels.focus(station | null) (one panel open), D.panels.tone(station, 'amber' | null), D.panels.flashed (stations flashed at the last step)
   (2B) panels = { <station>: { title, value, unit, line (compact), lines (open), expanded, shown }, clock, figures: { <station>: raw numbers } }
   (2B) cards.onUpdate(fn): fn(camera, canvas) runs at the end of every cards.update (the panels lay themselves out there)
D.page.ctx, D.page.camera.to(stopNameOrObject, seconds) -> Promise, D.page.camera.cancel(), D.page.mode ('live' | 'follow' | 'journey')
```
Added by 2A (nothing above changed): `ctx.controls` (the orbit; a drag or the wheel cancels a glide); `D.live.frame` may return
`true` (or call `ctx.redraw()`) when it moved something, the page then draws that frame; `D.data.status()` = `{minute, playing,
speed, limit, cursor, capped, step}`; `D.data.playTo(minuteOrIso[, speed])`; `D.data.stateAt(rec, minute)`; `camera.to('opening')`
= the model view the page opens on. A camera stop is `P.stops[name]` or `{pos, target, fov}`; the glide moves position and
centre on straight lines with an ease in and out (no spin), the lens is widened on screens narrower than 16:9.
Inside the twin: `twin.html?...&mode=3d&v3=dairy` opens this page in its frame (`&run=` or `&db=` added to its address);
since wave 4 the twin opens this page also without `v3=dairy`; the old page `twin-3d.html` was deleted on 26 Nov 2026. The `records` message also carries `lab` and `cleanSheets`
(the twin's own last answers); the page reads `silos` and `alarms` itself at the handed `as_of`, once per hand-over.
Address: `twin-dairy.html?run=demo-A&as_of=2026-11-01T15:00` (or `db=twin`); `&embed=1` inside the twin; `&spin=1`, `&ui=0`,
`&fast=1`, `&still=1` as on the old page; `&play=1&speed=60` starts playing. Test hooks: `window.__go(iso)` (a promise
of the state), `window.__playTo(iso)` (plays from the current time and pauses there).
## Added by the picture pass (nothing above changed)
- **Address:** `&cam=az,el,dist,tx,tz,fov` opens on another view (degrees from the south, metres; a part left empty keeps
  the opening view's), for a picture. `camera.to('opening')` then means that view.
- **`D.live.scope({ pallets: [ids], lots: [ids] } | null)`**: red on the pallets of a scope that is GIVEN (the journey's alarm
  steps hand over the rule's answer from the story pack). `live.js` works out no scope. Kept across steps like `mark`.
- **The alarm's machine** (`state.alarm.equipment`) carries a red frame on the floor and a red lamp in the model at any time
  the records hold a detection: the same record as the red panel.
- **Amber on a thing that is not running:** a line, a pasteuriser or a vat whose LAST recorded run is a followed lot carries
  a still amber frame (no lamp, no movement) and counts in `drawn.marked`. Followed and in-scope pallets are drawn a
  little narrower than their bin, each face its own shade, so a block of them reads as pallets. The thin line turns
  amber as one piece along a station's stretch while a followed thing is drawn there.
- **While the journey runs** (`body.dairy-journey-on`) the picture holds the calendar, ONE card, the ribbon and the model:
  station panels, their leaders, the clock bar and the clock box are put away by `dairy.css` (the calendar shows the twin's
  clock at the step). `DAIRY.panels.focus` and `.tone` are still called, so leaving the journey needs nothing.
  A step's view may give `left` and `down` (shares of the half-width and half-height: where its subject stands);
  `DAIRY.journey.frame(on, view)` gives the camera stop of a view, for trying one.
- **Page elements:** the time is shown once (the clock box); the bar keeps its controls, its note on the run's limit is its
  tooltip. Alone on a wide screen the standing line stands in the bottom row between the bar and the journey's button.
  Follow's bar stands top left under the clock.

Test server of this wave: `http://127.0.0.1:8812` (shared, read-only, run `demo-A`, cursor 3 Nov 2026 18:30). Never start
a second server on the same runs folder; never ports 8765, 8766 or 8811.

# Wave 3: the eye-level stops, the cold store in the tour, the map (names contract)
Each file below was built by one task (column "Built by"). Nothing above changes.

| File | Hangs on | Built by | What |
|---|---|---|---|
| `stop-kit.js` | `DAIRY.stopKit` | 3-0 | what every eye-level scene shares, taken out of `stop-pasteuriser.js`: shapes, shading stored per corner, pictures made in code, the hall shell, lamps, the blurred floor copy, people, the machine's own screen |
| `stops.js`, `stops.css` | `DAIRY.stops` | 3-0 | the second picture layer (canvas `#dairy-stop` with its own renderer), one scene loaded at a time, the dissolve |
| `stop-pasteuriser.js` / `.html` | registers `pasteuriser` | 3-0 | wave 1's scene, now built on the kit and registered |
| `journey.js`, `page.js`, `twin-dairy.html` | | 3-0 | the journey's doors below; script and style tags |
| `stop-reception.js` / `.html` | registers `reception` | 3A | the bay, the tanker, the intake tests |
| `stop-vats.js` / `.html` | registers `vats` | 3B | the vat hall |
| `stop-slicer.js` / `.html` | registers `slicer` | 3C | line LN-3 with slicer SL-3 in high care |
| `tour-cold.js`, `tour-cold.css`, `live.js` | `DAIRY.tourCold` | 3D | steps 10, 11 and A3 on the model: section 6 of the plan, the dock |
| `tour-map.js`, `tour-map.css`, `frontend/src/twin-page/76-dairy-tour.js` (and the regenerated `twin-page.js`) | `DAIRY.tourMap` | 3E | steps 1, 2, 3, 12 and A4 on the twin's map |

Script order after `journey`: `stop-kit`, `stops`, `stop-pasteuriser`, `stop-reception`, `stop-vats`, `stop-slicer`, `tour-cold`, `tour-map`,
then `page`. Each has its own style file (never `dairy.css`: several builders work at once). A script that is missing does no harm.

## An eye-level scene (3A, 3B, 3C; the final shape, written by 3-0; the worked example is `stop-pasteuriser.js`)
```
D.stops.register(name, { make(env) -> Promise(handle),            // loading the script builds nothing
                         alone(q)  -> Promise({ machine, S, step, card, state }) })   // only for the scene's own page
  env    = { canvas, renderer,             // the second canvas and ITS renderer (the kit's: exposure 0.76, blurred shadow drawn once)
             kit: D.stopKit, machine: 'VAT-7', S: the journey's story or null,
             alone: bool, bare: bool, q }   // q: URLSearchParams of tuning aids; EMPTY inside the live page (its cam= is the model's)
  handle = { scene, camera,
             stop: { pos, target, fov, near, far },   // the camera's place; stops.js applies it (look.applyStop) at every window size
             anchor: [x, y, z],                       // the point in the scene where the journey's card line ends
             show(step, S, extra),          // the figures of this step on the machine's own screen; step.id '4', '7', 'A1' ... (step null on the own page)
             frame(dt) -> true if it moved something (drawn movement only; called every frame while the scene is on screen),
             figures() -> plain numbers as shown in the scene (for the checks),
             resize(w, h),                  // after the camera or the window changed: draw the floor copy again (copy.draw())
             dispose() }                    // what K.dispose(scene) cannot know: the floor copy (copy.dispose())
D.stops.has(name)                D.stops.prepare(name, { machine, S }) -> Promise(handle)      // builds hidden; lets the scene before it go
D.stops.enter(name, { machine, step, S, extra, shown(handle) }) -> Promise(true dissolved in | false cancelled or failed)
D.stops.leave() -> Promise       D.stops.current (name | null), .covers (fully shown), .handle, .canvas, .is(name, machine), .redraw()
```
The shortest scene (everything else is your hall and your machines):
```js
(function () {
  const T = THREE, D = DAIRY, L = D.look, P = D.plan, C = D.cards, R = D.reads, K = D.stopKit;
  if (!K || !D.stops) return;
  const { mesh, box, rbox, cyl, rod, pipe, plateMat, mat, PIPE } = K;      // shapes take their parent: mesh(geo, material, parent, [x,y,z], [rx,ry,rz], {cast, recv, ao, flat, keep})
  async function make(env) {
    const m = P.machine(env.machine), scene = new T.Scene(), camera = new T.PerspectiveCamera(38, 16 / 9, 0.3, 200), root = new T.Group();
    scene.background = new T.Color(L.background);
    const H = K.hall(root, { hall: 'vats', lamps: [[x, z], ...], lampY: 6.5, beams: [z, ...], floor: mat.floorRaw,       // walls: ['west', 'north'] for a hall open on a side; ceiling: false
      paintFloor: (g, F) => { F.blur(0.5); g.fillStyle = 'rgba(30,24,18,.62)'; F.rect(m, 0.4); F.blur(0); } });         // your own darks under the machines
    const screen = K.screen({ title: m.id + '   Cheese vat', empty: 'No make lot shown' });                              // the machine's own screen; mesh it with {keep: true}
    mesh(new T.PlaneGeometry(0.512, 0.32), screen.material, root, [m.x, 1.66, m.z + 1], null, { cast: false, recv: false, keep: true });
    /* ... your machines into root: look.mat materials only, K.PIPE for pipes, K.AMBER_PIPE for the followed batch ... */
    const still = new T.Group(); scene.add(still); K.bake(root, still);                    // merge by material + shading per corner point
    K.hemi(scene); K.spot(scene, [x, H.lampY - 0.05, z], 5.5, { shadow: true, target: [m.x, 0.6, m.z], angle: 0.82, pen: 0.9 });   // ONE lamp with the shadow
    K.spot(scene, [x2, H.lampY - 0.05, z2], 0.6);                                          // a few more without (0.4 to 0.8)
    const [, , folk] = await Promise.all([L.ready(), K.environment(env.renderer, scene), K.people(scene, [['man', 'm_idle_look_around_01', x, z, ry, 1.8]]).catch(() => [])]);
    const copy = K.floorCopy({ renderer: env.renderer, scene, camera, floor: H.floor, uniforms: H.uniforms, hide: folk.filter((o) => o.isMesh) });
    let shown = null;
    return { scene, camera, stop: { pos: [m.x + 8, 1.5, m.z + 3.5], target: [m.x, 1.5, m.z], fov: 40, near: 0.3, far: 200 }, anchor: [m.x, 1.7, m.z],
      show(step, S) { shown = { machine: m.id, kg: S.make.kg }; screen.set({ title: m.id + '   Cheese vat', left: ['MAKE LOT', S.make.make_lot_id], right: ['KG', C.num(S.make.kg)], rows: [], foot: 'Record MAKE/' + S.make.make_lot_id }); D.stops.redraw(); },
      frame(dt) { return false; }, figures() { return shown; }, resize() { copy.draw(); }, dispose() { copy.dispose(); } };
  }
  async function alone(q) { const d = await R.get('dairy', { as_of: '2026-09-20T23:59', days: 2 }); /* pick your row */ return { machine: 'VAT-7', S: { make: row }, step: null, card: { kicker: ..., value: ... } }; }
  D.stops.register('vats', { make, alone });
})();
```
and its page `stop-vats.html`: copy `stop-pasteuriser.html` (it loads `stops.css`, `stop-kit.js`, `stops.js`, your file, then
`<script>DAIRY.stops.alone('vats');</script>`). `alone` gives the page its renderer, window size, card (its line to
`handle.anchor`), the standing line, `spin=1`, `bare=1`, `lens=0`, `__ready`, `__error`, `__info` and `__state` (= your `state`).
- **What `stops.js` does for you:** builds the scene hidden, `renderer.compileAsync`, the shadow once, one picture, then the
  dissolve (0.7 s, `stops.css`); draws on change (`D.stops.redraw()`), every frame with `spin=1` or when `frame(dt)` returns
  true; keeps the card's line on your `anchor` through your camera; darkens the picture's corners (a page layer); frees the
  scene with `K.dispose(scene)` + your `dispose()` when another scene is prepared. One scene is loaded at a time; it stays
  loaded after `leave()` for a way back.
- **The kit (`stop-kit.js`, its head lists every door):** shapes `K.mesh box rbox cyl lathe smooth ringAt rod pipe foot
  actuatedValve`; `K.variant(lookMaterial, props, tag)` and `K.ctex(w, h, draw)` for a picture made in code; `K.plateMat([[text,
  px, weight]], w, h)` a name plate; `K.screen(spec) -> { material, set(spec) }` with `spec = { title, badge, tone: 'red',
  left: [label, value], right: [label, value], rows: [[label, value, small]] (three at most), foot, empty }`; `K.hall`;
  `K.bake`; `K.environment`, `K.hemi`, `K.spot`; `K.floorCopy`; `K.people` (`K.avatars`: `man`, `woman`, the Rocketbox
  medical figures with a white cap; add an entry for other clothing, files in `frontend/models/rocketbox/`); `K.num(key,
  default)` reads a tuning aid from `env.q`. Module-level state is fine (one scene is built at a time), but `make` may be
  called again after a `dispose`: build everything inside `make`.
- **Rules that keep the picture and the rate:** mark with `keep: true` every mesh that carries a picture, glass or must stay
  its own (it is left out of the merge); `flat: true` on walls and ceilings (no darkening towards the floor); moving things
  are not put in `root` (add them to `scene` after `K.bake`, `castShadow = false`, a `L.contactShadow` under them) and
  `frame(dt)` returns true only while they move. The pasteuriser scene: 163,000 triangles, 48 draw calls.
- One scene is its own `THREE.Scene` with its own camera and lamps on the second canvas; the model stays as it is underneath.
  The journey glides the model's camera to the raised view of the step, then the second canvas dissolves in (a style
  transition, no effects pipeline). Back: dissolve out, the model is still there.
- The record decides the machine: `env.machine` is the step's machine (`BAY-n`, `PAST-n`, `VAT-n`, `SL-n`), placed by `plan.js`.
  A scene for another machine is built anew (`A1` and `A2` share the slicer's scene: only `show` is called again).
- The ONE card stays the journey's (a page element over both canvases). A scene shows no card of its own inside the page; it
  gives `handle.anchor` (a point in its scene) for the card's line (dark grey at eye level, red on a red card). Its own page
  `stop-<name>.html?run=demo-A` shows the scene alone with the card, for pictures and frame rates (`&bare=1`, `&spin=1`;
  `&step=A1` is yours to read in `alone(q)` and hand back as `step: { id: 'A1' }`).
- Figures in a scene come from the story `S` (the pack) or, on the scene's own page, from the read; a scene never invents one.
  Drawn things are named in the file's head (hose, people, belt, blocks on the belt).
- Palette rule as above. People: two at most, Rocketbox, caps; clothing differs between the raw side and high care.
- Budget: 40 pictures a second or more at 1920 x 1080, three runs; shadows drawn once.
## The journey's doors (built by 3-0 in `journey.js`, table `DOORS`; each is used only if its module is there)
- A step may carry `scene: 'reception' | 'pasteuriser' | 'vats' | 'slicer'` and `machine(S)`: steps 4 (`BAY-n`), 6 (`PAST-n`),
  7 (`VAT-n`), 9 (`SL-n` of the pack run), A1, A2 (the alarm's `equipment`). Without the module, with `&fast=1` or with
  `&eye=0` the step stays wave 2's raised view. The scene is built while the step before it is read, or under the clock jump.
- `cold: true` on steps 10, 11, A3: after the clock jump the journey calls `D.tourCold.show(step, S, extra)`; it may return
  `{ view }` (a camera stop that replaces the step's) and may put its own page elements up (aisle counters, the headline, the
  label card of one pallet). `D.tourCold.hide()` when the journey goes to a step without `cold`, or ends. The journey's card stays.
- `map: true` on steps 1, 2, 12, A4, and `mapIn: true` on step 3 (the way in): `D.tourMap.show(step, S, extra) -> Promise(true
  while the map shows the step, false when the model is the picture)`; the journey then sets `where = 'map'` and puts the line
  "On the map in the full tour" away. `D.tourMap.hide()` when the journey goes to a step with neither, or ends (it is not
  called between two map steps, nor before step 3). Only inside the twin (`embed=1` with `v3=dairy`) can `show` be true.
- `step` handed to a door is the journey's own row (`step.id`, `step.title`, `step.at(S)`), `S` the story, `extra` what the
  step read (`extra.notice` at A4).
- `window.__journey.where` = `'model' | 'stop:<name>' | 'cold' | 'map'` (also `D.journey.where`). It is `'model'` from the
  key press until the step's own picture is there: `'stop:<name>'` from the start of the dissolve in, `'cold'` and `'map'`
  after the glide.
- `D.live.preview(state | null)` (3D, in `live.js`): draws a state of another read time (the cold store and the dock of a replayed
  minute) without moving the clock or `window.__state`; `null` puts the page's own state back. Only the journey's dock step calls it.
## The map part (3E)
The frame lies over the twin's map. On a map step the frame's canvas fades out and its page lets the map show through; the
calendar, the card and the ribbon stay in the frame. The frame tells the twin what to show with one message
`{ type: 'dairy-tour', step: '1' | '2' | '3' | '12' | 'A4' | null, ... }` (ids, times and places from the story pack and the
`notice` read; `null` = the tour left the map). The fragment `76-dairy-tour.js` answers only this message, so a twin page on
which no tour is started behaves as before. Nothing is written; the twin's clock is not played by the tour.
Built by 3E (25 Nov 2026): the message carries `id` and `phase: 'match'` (the map takes the model camera's view: `cam =
{bearing, pitch, mpp, fov, east, north}`, the lens included, so the cross-fade is at one angle and one scale at the centre)
or `'show'` (`data` = the step's places, litres, pallets; `pad` = the frame's free part in px); the twin answers
`{ src: 'twin', type: 'dairy-tour', id, k: 'got' | 'done', shown }`. `show` and `hide` may be called while the journey's
camera glides: each waits until the camera stands still and matches that view; they never move the model's camera. A call
overtaken by a newer one is skipped. Step 3 (the way in) resolves false once the model has faded in. Map labels and lines
are the twin's own MapLibre layers and markers (`dtour-*`), removed on `step: null`, which also puts the map back as it was.
**The tanker seen driving (made for a video).** `twin.html?...&mode=3d&v3=dairy&drive=1` (the twin hands `drive=1`, `drive_ms=` and
`eye=0` on to its frame): at step 2 the tanker drives its round on the map, the litres add up farm by farm, and the map's
note says that its place between the stops is drawn (no GPS). The place for a clock minute is the twin's own (`twRun`). Without
`drive=1` step 2 is as before. `window.__dtourDrive = { on, done, minute, farms }` on the twin page.
## Servers
`http://127.0.0.1:8812` stays the shared read-only server (run `demo-A`, private runs folder). Never press Play in `twin.html`
on it. A builder that must play the twin starts its own server on its own copy of the runs: 3E ports 8821 to 8829.
Never 8765, 8766, 8811.

# The plant model in the map (names contract)
My decision, 26 Nov 2026, on a mock-up: in `twin.html` the drawn
dairy gives way to the plant model at the same place on the map, with a figure on each thing that changes with the clock,
also when zoomed into the plant. The page's behaviour stays. Each file below was built by one task (column "Built by"); nothing above changes.

| File | Hangs on | Built by | What |
|---|---|---|---|
| `frontend/src/twin-page/77-plant-in-map.js` (and the regenerated `twin-page.js`) | | M1 | the switch, the frame over the map, the rectangle, Follow a lot handed over |
| `twin-dairy/inmap.js`, `inmap.css`, `page.js`, `twin-dairy.html` | `DAIRY.inmap` | M2 | the 3D page's in-map view: camera from the rectangle, see-through ground |
| `twin-dairy/labels.js`, `labels.css` | `DAIRY.labels` | M3 | a figure on every thing of the model |

Script order: `... journey, stop-*, tour-cold, tour-map, labels, inmap, page`. A missing script does no harm.
## How it works
- **Twin side (M1).** The default since 25 Nov 2026 (my decision): `twin.html` with no `plant=` parameter shows the
  model; only `&plant=2d` (or 0) gives the drawing (the recorded demo path passes with the model as the default). Since 26 Nov
  2026 (my decision) the small switch "Drawing | 3D model" on the dairy box's title is gone: the box always
  shows the model; the drawn dairy stays in the code for `plant=2d`. On: the drawn dairy inside the box and the drawn cold store
  and dock give way; a frame `twin-dairy.html?embed=1&inmap=1` (plus `run=` or `db=`) covers the map's whole view, see-through,
  with `pointer-events: none`, so the map is moved and zoomed as before. The twin hands over its clock and records with
  the `records` and `clock` messages it already sends to the 3D frame, so both show the same minute; nothing is read twice.
- **The rectangle.** On every map move (once per drawn frame at most) the twin sends
  `{ type: 'dairy-inmap', rect: { x, y, w, h }, follow: lotId | null }`: `rect` = where the model's base plate
  (`DAIRY.plan.site.plate`, its bounding box as seen by the in-map camera) must stand, in CSS pixels of the frame's own view.
  The twin works it out from ONE rectangle on the map (the dairy box, widened to take the cold store and dock) with the
  plate's own aspect, so the model keeps its shape. The frame answers `{ type: 'dairy-inmap-ready' }` once it has drawn.
- **Twin side, as built (M1, `77-plant-in-map.js`).** The box is `PIM_BOX` = 3200,900 to 12010,6300 world units (the map's own
  `geoPlate` box); its blue frame grows to it while the model shows; `rect` is fitted into it below 40 px kept for the title,
  with the aspect from the frame's answer (fallback 1.6295). Since 26 Nov 2026 (my decision: the drawn dairy must not be seen) the drawing is put away as soon as the frame is made; until `dairy-inmap-ready` arrives the box is empty with the note "Opening the 3D model…" (`#pim-note`), and this page's alarm ring and words wait too. Only when no answer has come after 8 seconds (`PIM_LATE`) does the drawing come back, as the fallback. Given way:
  every drawn shape and fixed label whose middle is in the box (title and the alarm's words kept), the laboratory link and the
  alarm ring on the drawn slicer 3, the clean-sheet badges, the drawn tankers and trucks inside the box with their tags (the twin's own pools `s2Pool` too). The
  tilted views (1, 2, 6) put the drawing away, and the frame goes with it (opacity follows the drawing's, no `rect` sent).
  The full-screen 2D | 3D switch wins: while it is on, the in-map frame is hidden and gets nothing. Checks: `TWIN.pim =
  { on, ready, shown, waiting, box, rect, follow, aspect, sent }` (`shown`: the model is up; `waiting`: the box is empty, the frame has not answered yet).
- **Frame side (M2).** `DAIRY.inmap.on` (address `inmap=1`), `DAIRY.inmap.set(rect)`, `DAIRY.inmap.camera` (looking down from
  the south, north up like the map, no perspective: an orthographic camera at a fixed steep angle, so the plate is a plain
  rectangle that can be laid on the map at any zoom). Body class `dairy-inmap`: station panels, clock box, bars, journey
  button and the standing line put away (the twin has its own); the ground outside the plate is not drawn (see-through).
  Alone, for tests and pictures: `twin-dairy.html?run=demo-A&as_of=...&inmap=1&rect=x,y,w,h`. `window.__inmap = { rect,
  plate: [[x, y] x 4 corners on screen] }` for the checks. Follow: `follow` in the message calls `DAIRY.follow.lot` / `.clear`.
- **Labels (M3).** `DAIRY.labels.init(ctx)`, `.apply(state)`, `.layout(camera, canvas)` (called from `cards.onUpdate`), on
  with `inmap=1` or `labels=1` (so they can be tried alone on the model). One label per thing with a record: vats 1 to 8,
  lines 1 to 5, silos 1 to 6 and their total, pasteurisers 1 to 3, tanker bays, ripening, cold store, dock; press and brine
  carry "not recorded". The twin's own label look (blue bold name, dark figure, small grey "(calculated)" where the figure
  is one). Three levels by the size of the plate on screen: far = totals per station only; middle = name and key figure;
  near = full (make lot, since, litres; lot, packs so far, rate; last lot when idle). No two labels may overlap: a rule
  moves or shortens them. A label flashes once when its figure changed at a clock step. `window.__state.labels = { id:
  { name, lines: [text], level, shown, form, tone } }`, the texts exactly as shown (of a label not shown: its form at this level; `shown` true/false,
  `form` 'near'|'middle'|'far'|'short' or null, `tone` null, 'amber' for the followed lot or 'red' for the alarm's machine). Every figure comes from `state` (data.js); none is invented.
- **Labels, as built (M3, `labels.js`).** Label ids: one per thing as the records name it (`VAT-1` to `VAT-8`, `LN-1` to `LN-5`, `SILO-1` to `SILO-6`,
  `PAST-1` to `PAST-3`), and the stations' own `vats`, `packing`, `HALL-A`, `HALL-B`, `silos`, `pasteurisers`, `bays`, `BAY-1`, `BAY-2`, `press`, `brine`,
  `ripening`, `cold`, `dock`, `alarm`. Doors: `DAIRY.labels.texts` (`{ id: { far, middle, near, short } }`, every form of every label), `.figures` (raw
  numbers), `.flashed` (ids flashed at the last clock step), `.rects()` (`[{ id, form, x, y, w, h }]` of the shown labels), `.plate` (the base plate's
  width on screen, px), `.level`, `.LEVELS` (`{ tiny: 360, middle: 900, near: 2400 }`). Below a plate width of 360 px no label is shown (the model is a
  thumbnail); from 360 px far, from 900 px middle, from 2400 px near. Checks: `tests/twin/page/dairy_check.py`, group `pagedairy`.
- **Drawn, not recorded:** the model, the thin moving line of the flow, the lamps; the page says so in the twin's bottom line.
- **A click on the model (26 Nov 2026).** The frame still takes no pointer; the twin's map keeps the mouse (pan,
  zoom, its tiles and markers). A click (no drag) on the drawing's place, on the frame's view, while the model is shown,
  not tilted and not in the full-screen 3D, is handed to the frame by a SYNCHRONOUS call (same origin):
  `DAIRY.inmap.pickAt(x, y, rect)` (x, y in the frame's CSS px; `rect` = the twin's newest rectangle, set first) answers
  `{ ready: false }` before the first picture, `{ blocked: true, label }` on a label that names no thing (a station's total,
  the alarm's labels A1 to A4), `{ hit: false }` on the empty ground, else `{ hit: true, kind, id, card, lots, make_lot,
  words, as_of }`. A label that names a thing (`VAT-*`, `LN-*`, `SILO-*`, `PAST-*`, a `BAY-*` with its tanker) answers for
  it. `card` = `DAIRY.panels.cardFor(pick)`: the full-screen 3D's own record card as plain words (kicker, value, unit,
  pass, sub, rows, hold, record, source, source_words, note), nothing new worked out. `lots` = `[{ lot, pallets | packs |
  running }]` from the records: a pallet its lot (pallets of it in the cold store); a line its running, else last, pack
  run's lot; a truck its recorded lots, most packs first (recorded at departure: none while it loads); a vat or
  pasteuriser the pack lots whose pack run names its make lot. `words` = the plain line when there is none.
  `DAIRY.inmap.cardOf(kind, id)` gives the same for a thing already picked, looked up again in the state at the clock, or
  `{ hit: false, gone: true }`. `DAIRY.inmap.spots(kind, n)` (checks only): points where `pickAt` answers a thing of that kind.
  The twin draws the card (`#pim-card`, the look of the map's info cards, with a ring `#pim-ring` on the point) beside the
  point, clear of the alarm's labels and inside the model's view; it moves with the map (the point is kept as a fraction of
  `rect`: the camera is orthographic and set from it) and is read again whenever the frame's `as_of` or `records_as_of`
  changes (a jump: the clock first); it closes when the thing is gone at the clock (not while the records are later than
  the clock), on Esc, its ×, a click on the empty ground, the full-screen 3D or a tilted view. Follow: one recorded pack
  lot, no lot followed and the drawer not open on another tab: followed at once (`twFollow`), as the drawing did; else a
  button "Follow lot X" per lot (a lot the twin's lot list does not hold gets none). No hover. Checks: `TWIN.pim.card =
  { kind, id, lots, auto, words, shown, x, y, as_of }`, `TWIN.pim.last` (the last click handed over).
## Servers
`http://127.0.0.1:8812` stays shared and read-only (never press Play in `twin.html` on it). M1 plays the twin only on its own
server with its own copy of the runs, ports 8821 to 8829. Never 8765, 8766, 8811.

# Wave 4: the alarm on the model (names contract)
I approved it on 25 Nov 2026, on a mock-up. When the records hold an alarm at the clock, four
numbered red labels stand on the plant model: **1** the alarm on its machine, **2** the lots in scope by the rule, **3** the
pallets in scope still in the cold store (red in their bins), **4** the pallets that already left and their customers. In the
twin's map all four show at once; in the guided journey they come one per step (A1 to A4). Each file below was built by one task (column "Built by"); nothing above changes.
Not in this wave (my decision): the low level, details and people, any eye-level work (the scenes stay as built).

| File | Hangs on | Built by | What |
|---|---|---|---|
| `twin-dairy/alarm.js`, `alarm.css` (new) | `DAIRY.alarm` | 4A-M | the four labels and what they hand to the model |
| `twin-dairy/data.js`, `live.js`, `labels.js`, `labels.css`, `panels.js`, `inmap.js`, `inmap.css`, `page.js`, `twin-dairy.html`, `frontend/src/twin-page/77-plant-in-map.js` | | 4A-M | the two reads in the clock step; red pallets, markers and machine frames; labels that give way; script and style tags |
| `twin-dairy/journey.js`, `tour-cold.js`, `tour-cold.css`, `tour-map.js`, `tour-map.css`, `frontend/src/twin-page/76-dairy-tour.js` | | 4A-J | steps A1 to A4 of the journey fed by the reads, not by the story pack |
| `frontend/src/twin-page/75-view-3d.js` | | 4E | the twin's 2D \| 3D switch opens `twin-dairy.html` |
| `tests/twin/page/dairy_check.py` | | 4A-T | the checks, each expected value from the reads fetched by the test |

`frontend/twin-page.js` is generated: whoever changed a fragment runs `python -B tools/page_build.py`. Script order: `... tour-map, labels, alarm, inmap, page`. A missing script does no harm.

## The rule: the page works out no scope
Every lot, pallet and customer on screen is the answer of a read at the page's one read time `state.as_of`:
- `alarms` (already read per step): `state.alarm` = the newest row with `classification: 'alarm'` recorded by the clock.
- `scope?trigger=<state.alarm.sample_id>&brief=1`: the rule's answer. `counts` (`affected`, `uncertain`, `suspect`, `clear`),
  `groups.affected | uncertain | suspect` = `[{ lot, why }]`, `windows[]` (`machine`, `from`, `to`, `from_basis`, `running`),
  `grater_windows[]`, `uncertainty_windows[]` (`machine`, `line`, `from`). About 6 KB, 0.3 to 0.6 s on a developer machine.
- `notice?lots=<every lot of groups.affected, uncertain and suspect>`: `totals` (`lots`, `customers`, `pallets_in_cold_store`,
  `pallets_despatched`, `pallets_on_trucks`, `trucks_on_road`), `lots[]` (`lot_id`, `line_id`, `pallets_in_cold_store`, ...),
  `customers[]` (`name`, `town` (may be null), `channel`, `pallets`, `pallets_arrived`, `on_road`, `trucks[]`). About 52 KB.

Allowed on the page: listing, counting and joining what the reads name (the pallets of `cold-pallets` whose `lot_id` is in the
scope's list, counted per aisle; the lines named by `notice.lots[].line_id`). Not allowed: deciding a lot, a window or a
customer. If a count made by joining differs from the read's own total, the read's figure is shown and `mismatch` says so.
Run `demo-A` at 3 Nov 2026 15:30, for orientation only (the tests read it themselves): 20 affected, 4 uncertain; lines LN-3 and
LN-5; 34 pallets in store (aisle C 7, D 27); 347 pallets despatched to 9 customers; 18 pallets on 3 trucks on the road.

## `state` (added by 4A-M in `data.js`; nothing above changed)
```
state.scope   : null | the scope answer's data, unchanged          // null when there is no alarm, or the read failed
state.notice  : null | the notice answer's data, unchanged
state.alarm_view : null | {
  trigger, as_of, failed: null | 'scope' | 'notice',                // a failed read: the label says "could not be read", no figure
  counts,                                                           // scope.counts, unchanged
  lots: { affected: [ids], uncertain: [ids], suspect: [ids], all: [ids] },
  window: { machine, from, to, from_basis, running },               // scope.windows[0]
  machines: { affected: [ids], uncertain: [ids] },                  // windows[].machine + grater_windows[].machine; uncertainty_windows[].machine
  lines: ['LN-3', 'LN-5'],                                          // notice.lots[].line_id, each once, sorted
  in_store: { pallets, by_aisle: { C: 7, D: 27 }, rows: [cold-pallets row], held, uncertain, mismatch: bool },   // pallets = notice.totals.pallets_in_cold_store
  left: { pallets, customers, on_road: { pallets, trucks }, list: [{ name, town, channel, pallets, pallets_arrived }] } }   // notice.totals and notice.customers
```
The two reads belong to the clock step: while `state.alarm` is not null every step reads them at exactly its minute, with the
others, so play still equals a jump; with no alarm they are not asked. Inside the twin (`embed=1`): once per hand-over, at the
handed `as_of`, like `silos` and `alarms`. `state.reads` counts them.

## Doors
```
D.alarm.init(ctx)      D.alarm.apply(state) -> labels      D.alarm.layout(camera, canvas)      // layout from cards.onUpdate
D.alarm.steps(n | null[, { compact: bool }])   // null (the default): all four labels. n = 0..4: only labels 1 to n (the journey).
                                               // compact: the round red numbers alone on their places, no text (the journey's card carries the text)
D.alarm.rects() -> [{ id: 'A1'..'A4', x, y, w, h }]      // the shown labels, for labels.js to keep clear of
D.alarm.on (bool: an alarm is shown), D.alarm.places -> { A1: [x, y, z], ... } (where each label points, model metres)
window.__state.alarm_labels = { A1: { n: 1, title, lines: [text], shown, compact }, A2: ..., A3: ..., A4: ... }   // the texts exactly as shown
window.__state.drawn.scope_pallets (red pallets in the scene), .scope_bins (['COLD-D-12-2', ...]), .scope_machines ([ids] with a red frame)
```
- **The four labels** (look of the mock: pale red plate, red rim, a round red number, a bold red title, one line under it; a red
  leader to its place). A1 on `state.alarm.equipment`: "Alarm · Listeria detected on SL-3" / swab, recorded time, lot.
  A2 on the packing lines: "In scope by the rule · 20 lots affected, 4 uncertain" / lines, "since" the window's `from` and its
  basis in a few words. A3 on the cold store: "Still here · 34 pallets in the cold store" / per aisle. A4 on the dock:
  "Already left · 347 pallets to 9 customers" / pallets and trucks on the road. Wording may be improved; figures may not.
  What was detected is worded from the alarm's own record (`evidence.detail`), never by the page.
- **On the model (`live.js`)**: `alarm.js` hands `live.scope({ lots: lots.all, pallets: [], uncertain: [ids] })`; a red pallet
  carries a thin vertical red marker above the racks (plan, section 6) and a clearer red from above; a pallet of an uncertain lot
  is a red outline; the machines of `machines.affected` carry the red frame the alarm's machine has, those of
  `machines.uncertain` a red outline. `live.js` still works out no scope: it draws the set it is given.
- **Labels (`labels.js`)**: its own `alarm` label is put away while A1 shows; a line whose lot at the clock is in `lots.affected`
  turns red (`tone: 'red'`), in `lots.uncertain` red outline (`tone: 'red-outline'`); no label may lie under an alarm label
  (`D.alarm.rects()` are obstacles; the alarm labels win). `cold` and `dock` keep their own figures.
- **Sizes**: in the map view (`inmap=1`) the alarm labels are map labels, a little larger than the others (14 to 15 px, as in the
  mock) and hidden below a plate width of 360 px like every label. On the page alone (live, not the journey) they are page
  elements read from the back of a room: title 44 px or more at 1080 lines; the red alarm panel of `panels.js` is then put
  away (label 1 says the same). Body class `dairy-alarm-on` while an alarm is shown.
- **The journey (4A-J)**: the alarm steps take the alarm, the scope, the pallets in store and the customers from `state`
  (`state.alarm`, `.scope`, `.notice`, `.alarm_view`) after the clock jump to the step's time; the story pack keeps steps 1 to
  12 only. The alarm's time is found by one read `alarms` at the run's cursor (no alarm in the run: the alarm steps are not
  offered). The journey's ONE card stays and carries the step's figures; at step A*n* it calls `D.alarm.steps(n, { compact:
  true })`, so the numbers 1 to n build up on the model, and `D.alarm.steps(null)` when it ends. The eye-level scenes of A1
  and A2 are not changed: they are handed `S.alarm` and `S.scope` filled from the reads in the pack's shape. A4 alone
  (no twin around it): the model's dock with number 4, the card lists the customers; inside the twin the map shows them as in
  wave 3. `window.__journey.alarm = { source: 'reads', trigger, as_of }`.
- **The switch (4E)**: `twin.html?...&mode=3d` and the 3D button open `twin-dairy.html`. The old page `twin-3d.html` was deleted on
  26 Nov 2026; `v3` in the address no longer chooses a page.
- **Drawn, not recorded:** the model, the place of a label, the markers above the pallets, the frames. Said in the standing line.
## As built by 4A-M (26 Nov 2026; the names above kept, these added)
- **`data.js`**: the two reads come after the step's other reads (they need the alarm of the step). While playing forward the
  scope read of the last step's trigger starts with the others and is used only when the step's alarm names the same trigger
  (the same read; never on a jump, so a time before the alarm asks nothing). `state.alarm_view` also has `pending: true` inside
  the twin while the reads of a new alarm have not answered (label 1 alone then). `state.cold.in_scope` = `alarm_view.in_store.pallets`.
- **`live.scope(set[, { later }])`**: the set may also carry `machines: [ids]` (red frame) and `machines_uncertain: [ids]` (thin red
  outline); a machine with both gets the frame. The same set again draws nothing new; `later: true` keeps it for the next apply.
  `alarm.js` hands `{ lots: lots.all, pallets: [], uncertain: lots.uncertain, machines: machines.affected, machines_uncertain:
  machines.uncertain }`; with `steps(n)`: machines from n = 2, lots from n = 3 (the alarm's own frame is always drawn).
  It clears only a set it handed itself. Also `drawn.scope_outlined`, `.scope_outline_bins`, `.scope_markers` (columns with a mast
  and a cap), `.scope_machines_outline`. The alarm's red lamp stands on its mast just north of the machine (no white lamp there),
  so nothing covers the machine from above.
- **`alarm.js` doors added**: `D.alarm.shown(id)`, `.dots()` (the labels' places on screen), `.keepClear()` (the alarm's machine,
  the red pallets and the places: panels.js and labels.js keep off them). `alarm_labels.<id>` also has `kicker`, `head` (title =
  kicker + ' · ' + head) and `failed`. A label whose place is outside the window is not shown (as labels.js); labels 2, 3 and 4
  try further places first (the other line's cutter, then the alarm's own line; each red column; the dock's parts).
- **Wording**: in the map the mock's one line under the title. On the page alone the head line (44 px) is shorter and the rest
  goes to the lines under it, the same words and figures: "34 pallets" / "in the cold store" / "aisle C 7 · aisle D 27".
- **Order in `page.js`**: `alarm` is initialised before `panels` (its `cards.onUpdate` runs first) and `alarm.apply` runs before
  `live.apply` in each step. The journey: `body.dairy-journey-on` without a `steps(n)` call puts the labels and the red set away.
## Changed by the picture pass (26 Nov 2026; names above kept, figures unchanged)
- **Page-alone sizes (`alarm.css`)**: head line still 44 u; kicker 16 u, lines 22 u, number 48 u, tighter padding. Label 1 alone
  has one line under the head (swab · lot · recorded time), label 2 two (lots and lines; since and its basis). The words and
  figures are those of the map labels. The compact numbers of the journey no longer carry the page plate's red rim.
- **Placing (`alarm.js`)**: on the page alone the first pass also keeps the labels off the stations' own points
  (`D.panels.feet()`, added to `panels.js`, model metres). Label 3's box is one per aisle (`targets().A3.keep`), its leader goes
  to the aisle it points at; in the map it tries below that aisle first. A place under a page element (ribbon, card, standing
  line) counts as out of view. The tour's aisle counters, pallet label and dock strip (`.dairy-count`, `.tc-label`, `.tc-dock`)
  are page elements for the labels. The compact numbers try beside the box of what they point at when their place is inside it.
- **One module owns the red set**: when `alarm.js` is on the page, `journey.js` never calls `live.scope` (its `mark` stays amber
  only); `alarm.js` hands the set through `steps(n)`, and the journey's end calls `steps(null)` after `dairy-journey-on` is gone,
  so the full set is drawn again at once. At A3 `tour-cold.js` draws no red marker of its own when `drawn.scope_markers` > 0:
  its aisle counters stand on `live.js`'s caps.
- **The twin's map (`77-plant-in-map.js`)**: the frame posts `{ type: 'dairy-inmap-alarm', on }` when the four labels come or
  go; while on (and the model shown) `#stage` has class `pim-alarm`, which hides the map's pulse ring at the dairy (`.geopulse`)
  and the drawing's alarm words (OV labels with class `alarm`, marked `data-pim-alarm`). `TWIN.pim.alarm` says it. With
  `plant=2d` nothing of this is made.
- **The journey's standing line** (page alone) wraps on two lines left of the button "Leave the journey" (`dairy.css`).
## Changed by the fixer (26 Nov 2026; figures, names and state keys unchanged except `in_view`)
- **No switch in the twin (my decision)**: `77-plant-in-map.js` no longer makes the switch "Drawing | 3D model"
  on the dairy box's title (nor its style); the box always shows the model. The drawn dairy stays in the code, reachable only
  by `plant=2d` (or `plant=0`), which the tests of the drawing add through `tests/twin/page/_page.py`.
- **A number stands only on its own place (`alarm.js`)**: in the journey (`steps(n, { compact: true })`) a round number uses
  only its own place, `D.alarm.places.<id>` (the first of its list); the other places (another line's cutter or packer, another
  red column, the dock's parts) are no longer tried for the numbers, so a number never moves onto another thing. When its place
  is out of the window or under the card, ribbon, standing line, clock or bars, the number is not shown. Nudging it beside its
  place (beside the box of the red pallets, clear of the tour's counters) stays. The full labels (map, page alone) still try
  their other places. The tour's aisle counters, pallet label and dock strip (`.dairy-count`, `.tc-label`, `.tc-dock`) are kept
  clear of but no longer count as hiding a place (they stand on the model's things).
- **New field** `window.__state.alarm_labels.<id>.in_view`: true or false, whether the label's place is in view (inside the
  window, not under a page element as above); null when the label is not asked for (`steps(n)` below it) or all labels are put away.
- **The followed lot stays amber (`labels.js`)**: wave 4 hands the alarm's scope to `live.js` at every alarm time, and the
  scope rule turned the cold store's label red over the followed lot's amber. Now the cold store's label stays amber while
  the followed lot's pallets are drawn there (live.js draws a followed pallet amber before red), red otherwise as before.
