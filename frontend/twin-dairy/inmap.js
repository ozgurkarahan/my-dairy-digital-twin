/* The plant model in the map (task M2, issues 262 and 263): the 3D page's in-map view. Classic script, sets DAIRY.inmap.
   Loaded after labels.js and before page.js (README, "The plant model in the map"). With `inmap=1` in the address:
     - the camera is an orthographic camera (no perspective) looking down from the south at EL degrees, north up like the
       map, so the base plate (plan.site.plate) is a plain rectangle on screen at any size;
     - DAIRY.inmap.set(rect), rect = { x, y, w, h } in CSS pixels of the page's view: afterwards the plate's bounding box,
       as this camera sees it (its top, and its wooden side in the south), stands exactly on rect.
       Only the camera changes: the canvas stays the window's size, so a rectangle far larger than the window (zoomed deep
       into the plant) or partly outside it stays sharp;
     - the page's background and the table under and around the plate are not drawn (the renderer clears to alpha 0), so
       the twin's map shows around the plate; the plate's own ground is a little lighter and cooler (GROUND below);
     - the page elements are put away (inmap.css); orbit, wheel and click are off (the twin's map owns the mouse). A click
       on the model is handed over by the twin: pickAt, cardOf (issue 281, at the end of this file).
   Messages from the parent (same origin): { type: 'dairy-inmap', rect, follow } -> set(rect); follow (a lot id or null)
   calls DAIRY.follow.lot(id) / .clear() when it changes. Answer once the first picture is drawn:
   { src: 'twin-3d', type: 'dairy-inmap-ready', aspect } (aspect = the plate's width / height on screen).
   Alone: `&rect=x,y,w,h` does the same as one message; without a rectangle the plate is fitted into the window with a
   margin (and fitted again when the window changes). `&ground=0` keeps the page's own ground colours.
   Checks: window.__inmap = { rect, aspect, el, plate: [[x, y] top left, top right, bottom right, bottom left], ready }.
   DRAWN, not recorded: this file draws nothing from a record; it only places the camera. */
(function () {
  'use strict';
  var T = window.THREE, D = (window.DAIRY = window.DAIRY || {}), P = D.plan, L = D.look;
  var q = new URLSearchParams(window.location.search);
  var inmap = (D.inmap = { on: q.get('inmap') === '1' });
  if (!inmap.on || !T || !P || !L) { inmap.on = false; return; }
  document.body.classList.add('dairy-inmap');

  /* ---------- named settings ---------- */
  /* degrees above the ground the camera looks down from. The mock-up's 68 degrees had perspective to give depth; without
     it 68 reads almost as a plan (pictures inmap-frame-el*.png), 60 shows the sides of walls, silos and vats and keeps the
     plate's proportions near the mock-up's (aspect 1.62 here, about 1.66 there) */
  var EL = 60;
  if (isFinite(+q.get('el')) && +q.get('el') >= 30 && +q.get('el') <= 90) EL = +q.get('el');   // &el= a tuning aid for pictures only: the twin's rectangle assumes EL
  var MARGIN = 0.05;                             // alone, without a rectangle: the share of the window left free on each side
  /* the plate's box as drawn (model-site.js): the wooden slab of plan.site.plate from y = -6 to -1; the board on it is set
     in by 0.7 m, so seen from the south the slab's top north edge is the plate's highest point on screen, its foot in the
     south the lowest (nothing on the plate rises above that line: the roofs are lifted off) */
  var BOTTOM = -6, TOP = -1;
  /* the plate's own ground for the map: the warm beige board and the yards a little lighter and cooler, so the plant
     sits on the twin's cool blue and white page (look.js palette: board 0xdcd7ce, apron 0xc2bdb5). Set on look.js's
     shared materials before the model is built (the model copies them when it is merged), in this page only. */
  var GROUND = { board: 0xe7e6e2, apron: 0xcfcdc8 };
  if (q.get('ground') !== '0') { L.mat.board.color.set(GROUND.board); L.mat.apron.color.set(GROUND.apron); }

  /* ---------- the camera: from the south, north up, no perspective ---------- */
  var e = EL * Math.PI / 180, DIST = 1200;
  var cam = (inmap.camera = new T.OrthographicCamera(-1, 1, 1, -1, 1, 3000));
  cam.position.set(0, DIST * Math.sin(e), DIST * Math.cos(e)); cam.up.set(0, 1, 0); cam.lookAt(0, 0, 0); cam.updateMatrixWorld(true);
  /* the plate's box (8 corners) in the camera's own coordinates: its extent across (u) and up the screen (v) */
  var pl = P.site.plate, CORNERS = [];
  [pl.x0, pl.x1].forEach(function (x) { [BOTTOM, TOP].forEach(function (y) { [pl.z0, pl.z1].forEach(function (z) { CORNERS.push(new T.Vector3(x, y, z)); }); }); });
  var U0 = Infinity, U1 = -Infinity, V0 = Infinity, V1 = -Infinity;
  CORNERS.forEach(function (p) { var c = p.clone().applyMatrix4(cam.matrixWorldInverse); U0 = Math.min(U0, c.x); U1 = Math.max(U1, c.x); V0 = Math.min(V0, c.y); V1 = Math.max(V1, c.y); });
  var aspect = inmap.aspect = (U1 - U0) / (V1 - V0);
  inmap.el = EL;

  /* ---------- the rectangle ---------- */
  var rect = null, ctx = null, hooks = null, drawn = false, pendingFollow, followed = null;
  function parse(r) {
    if (typeof r === 'string') { var a = r.split(',').map(Number); r = { x: a[0], y: a[1], w: a[2], h: a[3] }; }
    if (!r || ![r.x, r.y, r.w, r.h].every(function (v) { return typeof v === 'number' && isFinite(v); }) || !(r.w > 0) || !(r.h > 0)) return null;
    return { x: r.x, y: r.y, w: r.w, h: r.h };
  }
  function fitted(W, H) {                        // the plate in the window with a margin, its own aspect, centred
    var aw = W * (1 - 2 * MARGIN), ah = H * (1 - 2 * MARGIN), w = Math.min(aw, ah * aspect), h = w / aspect;
    return { x: (W - w) / 2, y: (H - h) / 2, w: w, h: h };
  }
  function apply() {
    var W = Math.max(2, window.innerWidth), H = Math.max(2, window.innerHeight), r = rect || fitted(W, H);
    var sx = r.w / (U1 - U0), sy = r.h / (V1 - V0);      // pixels a metre, across and up (equal when the rectangle keeps the aspect)
    cam.left = U0 - r.x / sx; cam.right = cam.left + W / sx;
    cam.top = V1 + r.y / sy; cam.bottom = cam.top - H / sy;
    cam.updateProjectionMatrix();
    publish(r, W, H);
    if (hooks) hooks.changed();                  // page.js: cutaway, cards.update(camera, canvas) (the labels follow), one frame
  }
  function publish(r, W, H) {                    // the plate's corners on screen, worked out through the camera (for the checks)
    var x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    CORNERS.forEach(function (p) { var v = p.clone().project(cam), x = (v.x + 1) / 2 * W, y = (1 - v.y) / 2 * H; x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); });
    var k = function (n) { return Math.round(n * 100) / 100; };
    window.__inmap = { rect: { x: k(r.x), y: k(r.y), w: k(r.w), h: k(r.h) }, fitted: !rect, aspect: aspect, el: EL,
      plate: [[k(x0), k(y0)], [k(x1), k(y0)], [k(x1), k(y1)], [k(x0), k(y1)]], ready: drawn };
  }
  inmap.set = function (r) { var p = parse(r); if (!p) return false; rect = p; apply(); return true; };
  inmap.fit = function () { rect = null; apply(); };
  inmap.resize = function () { apply(); };

  /* ---------- Follow handed over by the twin ---------- */
  function follow(id) {
    id = id || null;
    if (!drawn) { pendingFollow = id; return; }  // Follow reads the records: after the first picture
    if (id === followed) return;
    followed = id;
    var F = D.follow; if (!F) return;
    try { if (id) F.lot(id).catch(function (err) { console.error(err); }); else F.clear(); } catch (err) { console.error(err); }
  }
  inmap.follow = follow;

  window.addEventListener('message', function (ev) {
    var m = ev.data;
    if (!m || m.type !== 'dairy-inmap' || ev.origin !== window.location.origin || ev.source !== window.parent) return;
    if (m.rect) inmap.set(m.rect);
    if (Object.prototype.hasOwnProperty.call(m, 'follow')) follow(m.follow);
  });

  /* ---------- doors for page.js ---------- */
  /* before the renderer is made: a context with alpha, so that what is not drawn is see-through (look.js makes its
     renderer on the canvas's existing context) */
  inmap.context = function (canvas) {
    return canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: true, depth: true, stencil: false, powerPreference: 'high-performance' });
  };
  /* after the scene is built: no background, the table under and around the plate not drawn, the first rectangle */
  inmap.init = function (c, h) {
    ctx = c; hooks = h;
    ctx.scene.background = null; ctx.renderer.setClearColor(0x000000, 0);
    ctx.scene.children.forEach(function (o) { if (o.isMesh && o.material === L.mat.table) o.visible = false; });
    if (ctx.controls) ctx.controls.enabled = false;
    apply();
  };
  /* after the first picture: the answer to the parent, and a Follow that came in before */
  inmap.drawn = function () {
    drawn = true; if (window.__inmap) window.__inmap.ready = true;
    if (window.parent !== window) window.parent.postMessage({ src: 'twin-3d', type: 'dairy-inmap-ready', aspect: aspect }, window.location.origin);
    if (pendingFollow !== undefined) { var f = pendingFollow; pendingFollow = undefined; follow(f); }
  };

  /* ---------- a click handed over by the twin (issue 281) ----------
     The twin's map owns the mouse; on a click over the model it asks, synchronously (same origin):
       DAIRY.inmap.pickAt(x, y, rect) -> { ready: false } before the first picture; { blocked: true, label } on a label
         that names no thing (a station's total, the alarm's labels); { hit: false } on the empty ground; else
         { hit: true, kind, id, card, lots, make_lot, words, as_of }. x, y in CSS px of this page's view; rect (optional)
         is the twin's newest rectangle, set first so the camera is the one on screen. A label that names a thing
         (a vat, line, silo, pasteuriser, or a bay's tanker) answers for that thing.
       DAIRY.inmap.cardOf(kind, id) -> the same answer for a thing already picked, looked up again in the state at the
         clock, or { hit: false, gone: true } when it is no longer there (a truck left, a pallet shipped, a tanker away).
     card = DAIRY.panels.cardFor(pick): the full-screen 3D's own record card as plain words.
     lots = the pack lots the records give for it: a pallet its lot; a line its running (else last) pack run's lot; a
     truck its recorded lots, most packs first (recorded at departure); a vat or pasteuriser the pack lots whose pack run
     names its make lot. words = the honest line when there is none. Nothing is guessed and nothing is drawn here. */
  var SIX = 'about six weeks';
  var WORDS = {
    make: 'No pack lot yet: the records trace forward from a pack lot, and a make lot is packed ' + SIX + ' after it is made.',
    milk: 'Raw milk: the records trace forward from a pack lot, made from this milk ' + SIX + ' later.',
    line: 'No pack run recorded on this line by the time shown.',
    truck: 'The lots on a truck are recorded at its departure.' };
  function now() { return (D.data && D.data.state) || null; }
  function entry(list, key, id) { for (var i = 0; i < (list || []).length; i++) if (list[i][key] === id) return list[i]; return null; }
  function lotId(x) { return typeof x === 'string' ? x : x && (x.lot_id || x.make_lot_id); }
  /* a pick as live.pick makes it, from the state at the clock; null when the thing is not there */
  function pickOf(kind, id, s) {
    var r;
    if (kind === 'pallet') { r = entry(s.cold && s.cold.pallets, 'pallet_id', id); return r ? { kind: kind, id: id, row: r } : null; }
    if (kind === 'tanker') { r = entry(s.reception && s.reception.at_bay, 'run_id', id); return r ? { kind: kind, id: id, row: r } : null; }
    if (kind === 'truck') { r = entry(s.dock && s.dock.loading, 'truck_id', id); return r ? { kind: kind, id: id, row: r } : null; }
    if (kind === 'silo') { r = entry(s.silos && s.silos.rows, 'silo_id', id); return r ? { kind: kind, id: id, row: r } : null; }
    var e = kind === 'pasteuriser' ? entry(s.pasteurisers, 'pasteuriser_id', id) : kind === 'vat' ? entry(s.vats, 'vat_id', id)
      : kind === 'line' ? (entry(s.lines, 'line_id', id) || entry(s.lines, 'machine_id', id)) : null;
    return e ? { kind: kind, id: id, row: e.row || null, last: e.last || null, state: e.state, entry: e } : null;
  }
  function lotsOf(p, s) {
    var row = p.row || {}, out = [], m = null, rec = (D.data && D.data.rec) || {}, k = p.kind;
    if (k === 'pallet') {
      if (row.lot_id) out.push({ lot: row.lot_id, pallets: ((s.cold && s.cold.pallets) || []).filter(function (x) { return x.lot_id === row.lot_id; }).length });
    } else if (k === 'truck') {
      (row.lots || []).forEach(function (x) { var id = lotId(x); if (id) out.push({ lot: id, packs: x && x.packs != null ? x.packs : null }); });
      out.sort(function (a, b) { return (b.packs || 0) - (a.packs || 0) || (a.lot < b.lot ? -1 : 1); });
    } else if (k === 'line') {
      var o = p.row && p.row.lot_id ? p.row : p.last && p.last.lot_id ? p.last : null;
      if (o) out.push({ lot: o.lot_id, running: o === p.row });
    } else if (k === 'vat' || k === 'pasteuriser') {
      m = (p.row && p.row.make_lot_id) || (p.last && p.last.make_lot_id) || null;
      if (m) ((rec.dairy && rec.dairy.pack_runs) || []).forEach(function (r) {
        var t = D.data.minute(r.t_start);
        if (!r.lot_id || t == null || t > s.minute || out.some(function (y) { return y.lot === r.lot_id; })) return;
        if ((r.make_lots || []).some(function (x) { return lotId(x) === m; })) out.push({ lot: r.lot_id });
      });
    }
    var words = out.length ? '' : (k === 'vat' || k === 'pasteuriser') ? (m ? WORDS.make : '') : (k === 'silo' || k === 'tanker') ? WORDS.milk
      : k === 'line' ? WORDS.line : k === 'truck' ? WORDS.truck : '';
    return { lots: out, make_lot: m, words: words };
  }
  function answer(p, s) {
    var card = D.panels && D.panels.cardFor ? D.panels.cardFor(p) : null;
    if (!card) return { hit: false, gone: true, as_of: s.as_of };
    var l = lotsOf(p, s);
    return { hit: true, kind: p.kind, id: p.id, card: card, lots: l.lots, make_lot: l.make_lot, words: l.words, as_of: s.as_of };
  }
  function within(r, x, y) { return x >= r.x && x <= r.x + r.w && y >= r.y && y <= r.y + r.h; }
  /* the label under a point: the alarm's first (they win), then the figures on the things */
  function labelAt(x, y, s) {
    var A = D.alarm && D.alarm.rects ? D.alarm.rects() : [], i;
    for (i = 0; i < A.length; i++) if (within(A[i], x, y)) return { id: 'alarm:' + A[i].id, kind: null };
    var B = D.labels && D.labels.rects ? D.labels.rects() : [];
    for (i = 0; i < B.length; i++) {
      if (!within(B[i], x, y)) continue;
      var id = B[i].id, f = (D.labels.figures || {})[id] || {};
      if (/^BAY-/.test(id)) return { id: id, kind: f.run_id ? 'tanker' : null, thing: f.run_id };
      var kind = entry(s.vats, 'vat_id', id) ? 'vat' : entry(s.lines, 'line_id', id) ? 'line' : entry(s.silos && s.silos.rows, 'silo_id', id) ? 'silo'
        : entry(s.pasteurisers, 'pasteuriser_id', id) ? 'pasteuriser' : null;
      return { id: id, kind: kind, thing: id };
    }
    return null;
  }
  inmap.pickAt = function (x, y, r) {
    var s = now(), lv = D.live;
    if (!drawn || !s || !ctx || !lv || !lv.pick) return { ready: false };
    if (r) inmap.set(r);
    var lab = labelAt(x, y, s);
    if (lab) { var lp = lab.kind ? pickOf(lab.kind, lab.thing, s) : null; return lp ? answer(lp, s) : { blocked: true, label: lab.id }; }
    var b = ctx.canvas.getBoundingClientRect(), p = null;
    try { p = lv.pick((x - b.left) / b.width * 2 - 1, -((y - b.top) / b.height) * 2 + 1); } catch (e) { console.error(e); }
    return p ? answer(p, s) : { hit: false };
  };
  inmap.cardOf = function (kind, id) {
    var s = now();
    if (!drawn || !s) return { ready: false };
    var p = pickOf(kind, id, s);
    return p ? answer(p, s) : { hit: false, gone: true, as_of: s.as_of };
  };
  /* for the checks only: up to n points (CSS px of this view) where pickAt answers a thing of that kind, with its id */
  inmap.spots = function (kind, n) {
    var lv = D.live, st = lv && lv.st, out = [], seen = {}, box = new T.Box3(), v = new T.Vector3(), m = new T.Matrix4();
    if (!drawn || !st || !ctx) return out;
    var W = window.innerWidth, H = window.innerHeight, cands = [];
    function top(b) { var cx = (b.min.x + b.max.x) / 2, cz = (b.min.z + b.max.z) / 2, dx = (b.max.x - b.min.x) * 0.3, dz = (b.max.z - b.min.z) * 0.3;
      return [[cx, b.max.y, cz], [cx - dx, b.max.y, cz], [cx + dx, b.max.y, cz], [cx, b.max.y, cz - dz], [cx, b.max.y, cz + dz]]; }   // the middle of its top, then four points across it (a label may lie over the middle)
    if (kind === 'pallet') [['pale', st.pal.pale], ['tone', st.pal.signal]].forEach(function (a) {
      var mesh = lv.batches[a[0]] && lv.batches[a[0]].mesh; if (!mesh) return;
      if (!mesh.geometry.boundingBox) mesh.geometry.computeBoundingBox();
      a[1].forEach(function (p, i) { mesh.getMatrixAt(i, m); v.setFromMatrixPosition(m); cands.push({ id: p.pallet_id, at: [[v.x, v.y + mesh.geometry.boundingBox.max.y * 0.8, v.z]] }); });
    });
    else if (kind === 'tanker' || kind === 'truck') { var pool = kind === 'tanker' ? st.tankers : st.trailers; Object.keys(pool).forEach(function (id) { cands.push({ id: id, at: top(box.setFromObject(pool[id])) }); }); }
    else st.proxies.forEach(function (o) { if (o.userData.pick.kind === kind) cands.push({ id: o.userData.pick.id, at: top(box.setFromObject(o)) }); });
    for (var i = 0; i < cands.length && out.length < (n || 1); i++) {
      for (var j = 0; j < cands[i].at.length; j++) {
        var c = cands[i].at[j]; v.set(c[0], c[1], c[2]).project(cam);
        var x = Math.round((v.x + 1) / 2 * W), y = Math.round((1 - v.y) / 2 * H);
        if (x < 4 || y < 4 || x > W - 4 || y > H - 4 || seen[cands[i].id]) continue;
        var a = inmap.pickAt(x, y);
        if (a.hit && a.kind === kind && String(a.id) === String(cands[i].id)) { seen[a.id] = 1; out.push({ id: a.id, x: x, y: y }); }
      }
    }
    return out;
  };

  rect = parse(q.get('rect'));
  apply();
})();
