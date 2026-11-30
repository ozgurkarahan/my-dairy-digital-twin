/* The new 3D dairy: the cold store, readable in two seconds (plan of 24 November 2026, section 6; issue 223).
   Classic script; hangs its own things on DAIRY.coldStore. Uses plan.js, look.js, cards.js, reads.js as they are.

   The page computes no scope. It shows what two reads return:
     cold-pallets                      every pallet in the store at the clock, with its bin and stock type
     scope (only with ?trigger=...)    the rule's answer for that alarm: affected[] and uncertain[] lot ids
   Two modes, chosen by the address:
     ?run=demo-A&as_of=2026-11-01T20:00&lot=L263053A        journey: pallets of that lot are amber
     ?run=demo-A&as_of=2026-11-03T15:00&trigger=S-26-1159   alarm: pallets of affected lots are red (with a thin
                                                            marker above the rack), of uncertain lots a red outline
   A dark band only on pallets whose recorded stock_type is a hold; it is a second fact, never a colour.
   Other parameters: card=0 (no pallet card), zeros=1 (a quiet 0 on an aisle with none), lane=1 (a soft floor mark beside the concerned bays), spin=1 (draw every
   frame), cam=turn,down,distance,targetX,targetZ,lens and light=x,y,z (try another camera or light).
   Drawn, not recorded: the sizes and positions of racks, lanes and bins (plan.js), the low walls, the light. */
(function () {
  'use strict';
  var D = window.DAIRY, T = window.THREE, P = D.plan, L = D.look, C = D.cards, R = D.reads;
  var cold = (D.coldStore = {});
  var q = new URLSearchParams(window.location.search);
  var HOLD = { 'quality hold': true, blocked: true };       // the recorded stock types that are a hold (TWIN-API, cold-pallets)

  function fail(e) {
    var text = String((e && e.message) || e);
    window.__error = text;
    var d = document.createElement('div'); d.className = 'dairy-error'; d.textContent = text; document.body.appendChild(d);
    if (window.console) console.error(e);
  }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = String(text); return e; }

  /* many boxes of one material in one draw call: list of [x, y, z, sx, sy, sz] */
  var unitBox = new T.BoxGeometry(1, 1, 1);
  function boxes(material, list, geo) {
    var m = new T.InstancedMesh(geo || unitBox, material, Math.max(1, list.length)), o = new T.Object3D();
    list.forEach(function (b, i) { o.position.set(b[0], b[1], b[2]); o.scale.set(b[3], b[4], b[5]); o.updateMatrix(); m.setMatrixAt(i, o.matrix); });
    m.count = list.length; m.instanceMatrix.needsUpdate = true; m.castShadow = true; m.receiveShadow = true;
    m.frustumCulled = false;
    return m;
  }

  /* ---------- the still scene: floor, low walls, one pale slab per rack row, the aisle letters ---------- */
  function buildRoom(scene) {
    var m = L.mat, hall = P.hall('cold'), K = P.cold, g = new T.Group();
    function flat(mat, x0, x1, z0, z1, y) {
      var geo = new T.PlaneGeometry(x1 - x0, z1 - z0); geo.rotateX(-Math.PI / 2);
      var f = new T.Mesh(geo, mat); f.position.set((x0 + x1) / 2, y, (z0 + z1) / 2); f.receiveShadow = true; g.add(f); return f;
    }
    var dockX1 = hall.x1 + 8;
    flat(m.board, -260, 320, -200, 260, -0.06);                                   // the white board of the model
    flat(L.floorFor('cold'), hall.x0, hall.x1, hall.z0, hall.z1, 0);
    flat(L.floorFor('dock'), hall.x1, dockX1, hall.z0, hall.z1, 0);
    /* walls cut low, with the dark cut face on top; the dock side (towards the camera) is open */
    var wh = 1.1, wt = 0.3, walls = [], cuts = [];
    function wall(x0, x1, z0, z1) {
      walls.push([(x0 + x1) / 2, wh / 2, (z0 + z1) / 2, x1 - x0, wh, z1 - z0]);
      cuts.push([(x0 + x1) / 2, wh + 0.02, (z0 + z1) / 2, x1 - x0, 0.04, z1 - z0]);
    }
    wall(hall.x0 - wt, hall.x1, hall.z0 - wt, hall.z0);                            // north
    wall(hall.x0 - wt, hall.x1, hall.z1, hall.z1 + wt);                            // south
    wall(hall.x0 - wt, hall.x0, hall.z0, hall.z1);                                // west, the far end
    g.add(boxes(m.wall, walls)); g.add(boxes(m.cut, cuts));
    /* racks: a low plinth per row and nothing above it (level lines were tried: at this size they read as scratches). No slab, no posts, no beams:
       nothing stands between the viewer and a pallet. */
    var racks = [];
    P.aisles.forEach(function (a) {
      var r = a.rack, len = r.x1 - r.x0, cx = (r.x0 + r.x1) / 2, rz = (r.z0 + r.z1) / 2, back = a.rackSide === 'south' ? 1 : -1;
      racks.push([cx, K.levelBase / 2, rz, len, K.levelBase, K.rackDepth + 0.1]);
      var t = L.groundText(a.aisle, cold.letterSize, { square: true, weight: 700, color: L.css(L.palette.ink) });
      t.rotation.y = a.letter.rot; t.position.set(cold.letterX, a.letter.y, a.letter.z); g.add(t);
    });
    /* a quiet line down the middle of each lane, from its letter to the far end: the eye follows it to a far stack */
    var lines = P.aisles.map(function (a) { var x0 = a.lane.x0 + 0.4, x1 = cold.letterX - 2.0; return [(x0 + x1) / 2, 0.012, a.letter.z, x1 - x0, 0.006, 0.16]; });
    var ll = boxes(m.warmGrey, lines); ll.castShadow = false; g.add(ll);
    var rk = boxes(m.white, racks); rk.castShadow = false; g.add(rk);   // look.mat.white, paler than mat.rack; the thin lines throw no shadow
    var name = L.groundText('COLD STORE', 13); name.rotation.y = Math.PI / 2; name.position.set(hall.x0 + 24, -0.04, hall.z0 - 5.5);   // outside the north wall, on the viewer's side, where no pallet can stand before it g.add(name);
    scene.add(g);
    return g;
  }

  /* ---------- the pallets, from the read ---------- */
  function classify(pallets, mode, lot, scope) {
    var affected = {}, uncertain = {};
    if (scope) { (scope.affected || []).forEach(function (id) { affected[id] = 1; }); (scope.uncertain || []).forEach(function (id) { uncertain[id] = 1; }); }
    return pallets.map(function (p) {
      var bin = P.parseBin(p.bin), pos = bin ? P.binPosition(bin.aisle, bin.bay, bin.level) : null;
      var mark = mode === 'journey' ? (p.lot_id === lot ? 'amber' : 'pale') : mode === 'alarm' ? (affected[p.lot_id] ? 'red' : uncertain[p.lot_id] ? 'outline' : 'pale') : 'pale';
      return { p: p, bin: bin, pos: pos, mark: mark, hold: !!HOLD[p.stock_type] };
    });
  }

  function buildPallets(scene, items) {
    var m = L.mat, K = P.cold.pallet, base = P.pallet.base, g = new T.Group();
    var loadH = K.h - base, pale = [], solid = [], bands = [], straps = [], groups = {}, bars = [];
    var drawn = K.along - 0.1;   // drawn 0.7 m wide in a 0.9 m bay: the dark gap between two pallets is what makes each one countable
    items.forEach(function (it) {
      if (!it.pos) return;
      var x = it.pos.x, y = it.pos.y, z = it.pos.z, ly = y + base / 2;
      var load = [x, ly, z, drawn, loadH, K.deep];
      (it.mark === 'amber' || it.mark === 'red' ? solid : pale).push(load);
      bands.push([x, y - K.h / 2 + base / 2, z, drawn - 0.06, base, K.deep - 0.06]);          // the narrow band: the pallet under the load
      if (it.hold) straps.push([x, ly, z, K.along + 0.1, 0.34, K.deep + 0.04]);                  // the dark HOLD band: a belt round the load, as wide as the bay, so that a held block shows unbroken dark lines
      if (it.mark === 'amber' || it.mark === 'red') { var gr = groups[it.bin.aisle] || (groups[it.bin.aisle] = { n: 0, sx: 0, z: z, top: 0, x0: x, x1: x }); gr.n += 1; gr.sx += x; gr.top = Math.max(gr.top, y + K.h / 2); gr.x0 = Math.min(gr.x0, x); gr.x1 = Math.max(gr.x1, x); }
      if (it.mark === 'outline') {                                                                // twelve thin bars along the edges of the load
        var t = 0.08, hx = drawn / 2, hy = loadH / 2, hz = K.deep / 2;
        [-1, 1].forEach(function (a) { [-1, 1].forEach(function (b) {
          bars.push([x, ly + a * hy, z + b * hz, drawn + t, t, t]);
          bars.push([x + a * hx, ly, z + b * hz, t, loadH + t, t]);
          bars.push([x + a * hx, ly + b * hy, z, t, t, K.deep + t]);
        }); });
      }
    });
    var round = T.RoundedBoxGeometry ? new T.RoundedBoxGeometry(1, 1, 1, 2, 0.035) : unitBox;
    g.add(boxes(m.palletPale, pale, round));
    /* concerned pallets are lit like the others, so that a block is an object with faces and a shadow. A variant of the
       shared pallet material in the signal colour of the palette, with a little of its own glow so that a face in the
       shade is still clearly amber or red (look.mat.palletAmber and palletRed are unlit and would give a flat patch). */
    var tone = cold.mode === 'journey' ? L.palette.amber : L.palette.red, signal = m.palletPale.clone();
    signal.name = 'cold signal, lit'; signal.color.setHex(tone).multiplyScalar(0.82); signal.emissive.setHex(tone); signal.emissiveIntensity = 0.34; signal.roughness = 0.75;
    var s = boxes(signal, solid, round); g.add(s);
    g.add(boxes(m.warmGrey, bands));
    if (straps.length) g.add(boxes(m.holdBand, straps));
    if (bars.length) { var b = boxes(m.red, bars); b.castShadow = false; g.add(b); }
    /* drawn: a soft mark on the lane floor beside each bay that holds concerned pallets Only with lane=1: the picture without it is quieter and keeps to the colours of the plan. */
    if (q.get('lane') === '1') {
      var marks = {}, lanes = [];
      items.forEach(function (it) { if (it.pos && (it.mark === 'amber' || it.mark === 'red')) marks[it.bin.aisle + '-' + it.bin.bay] = [it.pos.x, P.aisle(it.bin.aisle).lane]; });
      Object.keys(marks).forEach(function (k) { var c = marks[k], ln = c[1]; lanes.push([c[0], 0.012, (ln.z0 + ln.z1) / 2, P.cold.bayPitch, 0.004, ln.z1 - ln.z0 - 0.3]); });
      if (lanes.length) { var tint = (cold.mode === 'journey' ? m.palletAmber : m.palletRed).clone(); tint.name = 'cold floor mark'; tint.transparent = true; tint.opacity = 0.3; tint.depthWrite = false;   // a variant of the shared signal material: the same colour, see-through
        var lm = boxes(tint, lanes); lm.castShadow = false; lm.receiveShadow = false; g.add(lm); }
    }
    /* one thin line per aisle from the top of its concerned pallets up to the aisle's counter, which floats above them */
    var stems = []; cold.groups = {};
    Object.keys(groups).forEach(function (a) { var gr = groups[a], cx = gr.sx / gr.n, up = 2.2;
      cold.groups[a] = { point: [cx, gr.top + up, gr.z], top: gr.top, x0: gr.x0, x1: gr.x1, z: gr.z };
      stems.push([cx, gr.top + up / 2, gr.z, 0.12, up, 0.12]); });
    if (stems.length) { var sm = boxes(cold.mode === 'journey' ? m.amber : m.red, stems); sm.castShadow = false; g.add(sm); }
    scene.add(g);
    return g;
  }

  /* ---------- what the checker compares with the reads ---------- */
  function countUp(items, mode, lot, trigger, envelope, scope) {
    var per = {}; P.cold.aisles.forEach(function (a) { per[a] = { total: 0, concerned: 0, uncertain: 0, onHold: 0 }; });
    var st = { mode: mode, as_of: envelope.as_of, run: R.defaults.run || null, lot: lot || null, trigger: trigger || null,
      total: items.length, concerned: 0, uncertain: 0, onHold: 0, concernedOnHold: 0, notPlaced: [], perAisle: per, concernedPallets: [], uncertainPallets: [],
      readCount: envelope.data.count, readHeld: envelope.data.held, scopeCounts: scope ? scope.counts : null };
    items.forEach(function (it) {
      var p = it.p, a = it.bin ? it.bin.aisle : p.aisle;
      if (!it.pos) st.notPlaced.push({ pallet_id: p.pallet_id, bin: p.bin });
      if (!per[a]) per[a] = { total: 0, concerned: 0, uncertain: 0, onHold: 0 };
      per[a].total += 1;
      if (it.hold) { st.onHold += 1; per[a].onHold += 1; }
      if (it.mark === 'amber' || it.mark === 'red') { st.concerned += 1; per[a].concerned += 1; if (it.hold) st.concernedOnHold += 1; st.concernedPallets.push({ pallet_id: p.pallet_id, bin: p.bin, lot_id: p.lot_id, stock_type: p.stock_type }); }
      if (it.mark === 'outline') { st.uncertain += 1; per[a].uncertain += 1; st.uncertainPallets.push({ pallet_id: p.pallet_id, bin: p.bin, lot_id: p.lot_id, stock_type: p.stock_type }); }
    });
    return st;
  }

  /* ---------- page elements ---------- */
  function pageElements(st, items, camera, canvas) {
    var tone = st.mode === 'alarm' ? 'red' : 'amber';
    if (st.mode === 'journey') C.headline(st.concerned, (st.concerned === 1 ? 'pallet' : 'pallets') + ' of lot ' + st.lot);
    else if (st.mode === 'alarm') C.headline(st.concerned, (st.concerned === 1 ? 'pallet' : 'pallets') + ' in scope, still here', 'red');
    else C.headline(st.total, 'pallets in the cold store');
    var zeros = q.get('zeros') === '1';                    // judged on the half-size picture: an aisle with none reads faster with no counter at all
    cold.counters = [];
    /* each counter floats right above its own group of concerned pallets, at the top of the thin line that rises from
       them. An aisle with none has no counter (zeros=1: a quiet 0 in front of its letter). */
    P.aisles.forEach(function (a) {
      var n = st.mode === 'plain' ? st.perAisle[a.aisle].total : st.perAisle[a.aisle].concerned, gr = cold.groups[a.aisle];
      if (n === 0 && !zeros) return;
      var c = C.counter({ aisle: a.aisle, count: n, tone: st.mode === 'plain' ? null : tone, point: gr ? gr.point : [cold.letterX + cold.toCamera[0] * 3.9, a.counter.y, a.letter.z + cold.toCamera[1] * 3.9] });
      if (gr) c.el.style.transform = 'translate(-50%, -92%)';   // the counter sits on the end of its line
      if (n === 0) { c.el.style.opacity = '0.72'; c.el.style.boxShadow = 'none'; }
      cold.counters.push(c);
    });
    /* the clock, plainly */
    var clock = el('div', 'cold-clock'); clock.appendChild(el('div', 't', 'Twin clock: ' + C.when(st.as_of)));
    clock.appendChild(el('div', 's', (st.mode === 'alarm' ? 'Alarm ' + st.trigger + ' · ' : '') + C.num(st.total) + ' pallets in the cold store'));
    document.body.appendChild(clock);
    /* the legend: only the marks that this picture uses */
    var lg = el('div', 'cold-legend');
    function row(cls, text) { var r = el('div', 'row'); var i = el('i', cls); if (cls === 'pale') i.style.background = L.css(L.palette.palletPale); r.appendChild(i); r.appendChild(el('span', '', text)); lg.appendChild(r); }
    if (st.mode === 'journey') row('amber', 'Lot ' + st.lot);
    if (st.mode === 'alarm') row('red', 'In scope by the rule, still in store');
    if (st.uncertain) row('outline', 'Uncertain: ' + C.num(st.uncertain) + (st.uncertain === 1 ? ' pallet' : ' pallets'));
    if (st.onHold) row('hold', 'Dark band: on hold in the records (' + C.num(st.onHold) + ')');
    row('pale', 'Not concerned');
    document.body.appendChild(lg);
    var stand = C.standing(); stand.style.maxWidth = 'calc(560 * var(--u))';   // narrow, in the corner: the counters stand along the lower edge
    /* this page's own small line, above the standing one (which speaks of the amber line of the tour) */
    document.body.appendChild(el('div', 'cold-note', 'This picture: pallets, bins, lots and stock types are read from the records; racks, lanes and the light are drawn.'));
    /* one pallet card, drawn like a logistics label: journey only */
    if (st.mode === 'journey' && q.get('card') !== '0') {
      var mine = items.filter(function (it) { return it.mark === 'amber' && it.pos; }).sort(function (a, b) { return b.bin.level - a.bin.level || b.bin.bay - a.bin.bay; })[0];   // top level, far end: the corner of the stack nearest the card
      if (mine) {
        var p = mine.p, K = P.cold.pallet;
        var card = C.card({ kicker: 'Pallet label · ' + p.pallet_id, value: p.bin, sub: 'Lot ' + p.lot_id,
          rows: [['SSCC', p.sscc], ['Packs', C.num(p.packs)], ['Cases', C.num(p.cases)], ['Stock type', p.stock_type], ['Put away', C.when(p.t_put_away)]],
          record: p.source_table + ' / ' + p.source_record_id, side: 'right', anchor: [mine.pos.x - K.along / 2, mine.pos.y + K.h / 2, mine.pos.z - K.deep / 2] });   // its outer top corner: the line does not cross the stack
        card.classList.add('cold-label');
        st.card = { pallet_id: p.pallet_id, bin: p.bin, sscc: p.sscc, lot_id: p.lot_id };
      }
    }
    C.update(camera, canvas);
  }

  /* ---------- the page ---------- */
  function main() {
    var lot = q.get('lot'), trigger = q.get('trigger'), mode = trigger ? 'alarm' : lot ? 'journey' : 'plain', spin = q.get('spin') === '1';
    cold.mode = mode;
    /* The letters of plan.js lie inside the lanes (x = 47.5), where a full rack can stand before them. Here each letter
       lies at the mouth of its lane, in front of the rack ends, and the counter in front of the letter. */
    cold.letterSize = 3.0; cold.letterX = P.cold.rackX1 + 2.7;
    if (!R.defaults.as_of) throw new Error('The address needs the clock: as_of=2026-11-03T15:00 (and run=demo-A).');
    var canvas = document.getElementById('c'), renderer = L.makeRenderer(canvas);
    var scene = new T.Scene(); scene.background = new T.Color(L.background);
    var camera = new T.PerspectiveCamera(27, window.innerWidth / window.innerHeight, 2, 400);
    /* The stop of plan.js looks from the dock, 35 degrees down, along the centre line: a block of pallets then shows
       only its end. Refined here: still from the dock with the aisles running away, but turned 32 degrees to
       the north side and 38 degrees down, so that every block shows its long side as a wall of pallets, four levels high.
       cam=turn,down,distance,targetX,targetZ,lens tries another one (degrees and metres). */
    var CAM = [-32, 38, 58, 33.9, 29.9, 46];   // aimed so that the counter above the far stacks stays clear of the headline
    if (q.get('cam')) q.get('cam').split(',').forEach(function (t, i) { if (t !== '' && !isNaN(+t)) CAM[i] = +t; });
    var az = CAM[0] * Math.PI / 180, dn = CAM[1] * Math.PI / 180;
    cold.stop = { pos: [CAM[3] + CAM[2] * Math.cos(dn) * Math.cos(az), CAM[2] * Math.sin(dn), CAM[4] + CAM[2] * Math.cos(dn) * Math.sin(az)], target: [CAM[3], 0, CAM[4]], fov: CAM[5] };
    var stop = Object.assign({}, P.stops.cold, cold.stop), hz = Math.hypot(Math.cos(az), Math.sin(az));
    cold.toCamera = [Math.cos(az) / hz, Math.sin(az) / hz];   // on the floor, the direction towards the camera
    var hall = P.hall('cold');
    /* the key comes from the north-west, high: the long sides that face the camera are lit, the ends are in soft
       shade, and each block lays its shadow on the floor towards the viewer's left. light=x,y,z tries another one. */
    var from = [-0.3, 0.8, -0.55];
    if (q.get('light')) from = q.get('light').split(',').map(Number);
    L.keyLight(scene, { bounds: { x0: hall.x0 - 4, x1: hall.x1 + 12, z0: hall.z0 - 4, z1: hall.z1 + 4 }, from: from, radius: 5 });
    buildRoom(scene);
    function draw() { renderer.render(scene, camera); window.__info = { triangles: renderer.info.render.triangles, calls: renderer.info.render.calls }; }
    function size() {
      renderer.setSize(window.innerWidth, window.innerHeight, false);
      L.applyStop(camera, stop, window.innerWidth / window.innerHeight); C.update(camera, canvas); draw();
    }
    cold.renderer = renderer; cold.scene = scene; cold.camera = camera; cold.draw = draw;

    var reads = [R.envelope('cold-pallets')];
    if (mode === 'alarm') reads.push(R.get('scope', { trigger: trigger }));
    return Promise.all([Promise.all(reads), L.ready(), L.loadEnvironment(renderer, scene, 'studio')]).then(function (all) {
      var envelope = all[0][0], scope = all[0][1] || null;
      var items = classify(envelope.data.pallets || [], mode, lot, scope);
      cold.items = items; cold.scope = scope;
      buildPallets(scene, items);
      var st = countUp(items, mode, lot, trigger, envelope, scope);
      L.applyStop(camera, stop, window.innerWidth / window.innerHeight);
      pageElements(st, items, camera, canvas);
      st.reads = R.log.slice(); window.__state = cold.state = st;
      L.redrawShadows(renderer); size();
      window.addEventListener('resize', size);
      if (spin) (function loop() { draw(); requestAnimationFrame(loop); })();
      requestAnimationFrame(function () { requestAnimationFrame(function () { C.update(camera, canvas); draw(); window.__ready = true; }); });
    });
  }

  try { main().catch(fail); } catch (e) { fail(e); }
})();
