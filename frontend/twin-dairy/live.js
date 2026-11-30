/* The live 3D dairy (wave 2, task 2G, issue 228): everything in the model that the records drive.
   Classic script, sets DAIRY.live. Uses plan.js, look.js and model-kit.js as they are; draws only what `state`
   (data.js) holds at state.as_of. Doors: init(ctx), apply(state) -> drawn, frame(dt, state), pick(x, y), mark(set).

   FROM THE RECORDS (through `state`, redrawn after every clock step, never per frame):
     reception   one tanker for every row of state.reception.at_bay, at the row's recorded bay. Tankers on the road
                 are not on the site and are not drawn.
     silos       the level of each silo: level_litres (calculated by the server) against the ASSUMED capacity of plan.js
     pasteurisers, vats   a lit mark on those whose state is running / making
     lines       three looks from the line's state: running (lit, with movement), stopped (a dark frame and a pause
                 sign: never red, never amber), idle (nothing)
     ripening    as many pallet places filled as the tonnes give (state.ripening.kg, calculated by the server)
     cold store  every pallet of state.cold.pallets in its recorded bin; a dark band on those whose stock_type is a hold
     dock        one trailer for every row of state.dock.loading
   DRAWN, NOT RECORDED (also listed in drawn.drawn_not_recorded):
     - the dock door of a trailer: the records name none. Doors are given in the order of t_load_start, lowest free
       door first, worked out over the trucks of the read so that a truck keeps its door while it loads;
     - which tanker stands at the bay when the records hold more than one open unloading for the same bay: the one
       that arrived first; all the others wait in the tanker yard (the three places of plan.js, then the places
       worked out in waitingPlace() below);
     - all movement: the dashes along a running line, the pieces on its belts, the thin line through the plant
       with its moving dashes (the same at all times: it shows the direction of the product, not a batch);
     - which ripening places are filled (row by row from the west); the shapes of every mark.
   COLOUR: marks are the white and the dark grey of the palette. Amber only through mark(set) (the followed batch).
   Red only for the alarm: a frame and a lamp on the alarm's machine (state.alarm), and the pallets of a scope that is
   GIVEN through scope(set) (the journey's alarm steps hand over the rule's answer); no scope is worked out here.
   (wave 4) alarm.js hands over the answer of the reads scope and notice: red pallets with a thin red mast and cap above
   the racks per bin column, a red outline on the pallets of an uncertain lot, a red frame on the machines of an affected
   window and a thin red outline on those of an uncertain one; drawn.scope_pallets, scope_bins, scope_machines count them.

   Play equals a jump: nothing counted or placed here depends on anything but `state` (and, for the dock doors,
   on the trucks of the same read, DAIRY.data.rec). frame() only moves the drawn dashes and pieces. */
(function () {
  'use strict';
  var T = window.THREE, D = (window.DAIRY = window.DAIRY || {}), P = D.plan, L = D.look, M = D.model, PI = Math.PI;
  var live = (D.live = {});
  var st = { ctx: null, group: null, state: null, drawn: null, marks: null, t: 0, castKey: null,
    tankers: {}, trailers: {}, run: [], halted: [], flowAmber: [], pal: { pale: [], signal: [] }, scope: null };

  /* colours: only the palette's */
  var COL = null, ONE = new T.Color(1, 1, 1);
  function colours() {
    var p = L.palette, c = function (n) { return new T.Color(n); };
    COL = { white: c(p.white), dark: c(p.darkGrey), amber: c(p.amber), red: c(p.red), cheese: c(p.cheese), grey: c(p.warmGrey), tint: c(p.amberTint) };
  }

  /* ---------- one InstancedMesh per kind of mark, refilled at every step ---------- */
  var o3 = new T.Object3D();
  function Batch(name, geo, mat, cap, cast) {
    var im = this.mesh = new T.InstancedMesh(geo, mat, cap);
    im.name = name; im.count = 0; im.visible = false; im.frustumCulled = false; im.castShadow = !!cast; im.receiveShadow = !!cast && !mat.isMeshBasicMaterial;
    im.setColorAt(0, ONE); this.cap = cap; this.n = 0; this.tags = [];
    st.group.add(im);
  }
  Batch.prototype.begin = function () { this.n = 0; this.tags.length = 0; };
  Batch.prototype.put = function (x, y, z, sx, sy, sz, ry, col, tag) {
    if (this.n >= this.cap) return -1;
    o3.position.set(x, y, z); o3.scale.set(sx, sy, sz); o3.rotation.set(0, ry || 0, 0); o3.updateMatrix();
    this.mesh.setMatrixAt(this.n, o3.matrix); this.mesh.setColorAt(this.n, col || ONE); this.tags[this.n] = tag;
    return this.n++;
  };
  Batch.prototype.end = function () {
    var im = this.mesh; im.count = this.n; im.visible = this.n > 0; im.instanceMatrix.needsUpdate = true;
    if (im.instanceColor) im.instanceColor.needsUpdate = true; im.boundingSphere = null; im.boundingBox = null;
  };
  var B = {};

  /* a box standing on y0; a flat outline on the floor round a machine */
  function bar(x, z, w, d, y0, h, col, ry) { return B.box.put(x, y0 + h / 2, z, w, h, d, ry, col); }
  function outline(x, z, w, d, t, col) {
    bar(x, z - d / 2, w + t, t, 0.02, 0.08, col); bar(x, z + d / 2, w + t, t, 0.02, 0.08, col);
    bar(x - w / 2, z, t, d - t, 0.02, 0.08, col); bar(x + w / 2, z, t, d - t, 0.02, 0.08, col);
  }

  /* a soft pool of light on the floor under a running machine (the white of the palette) */
  function poolMaterial() {
    var c = document.createElement('canvas'); c.width = c.height = 64; var g = c.getContext('2d'), img = g.createImageData(64, 64), sm = M.smooth, w = new T.Color(L.palette.white);
    for (var y = 0; y < 64; y++) for (var x = 0; x < 64; x++) { var u = Math.min(x, 63 - x) / 63, v = Math.min(y, 63 - y) / 63, a = sm(0, 0.22, u) * sm(0, 0.22, v), i = (y * 64 + x) * 4; img.data[i] = img.data[i + 1] = img.data[i + 2] = 255; img.data[i + 3] = Math.round(255 * a); }
    g.putImageData(img, 0, 0);
    var tex = new T.CanvasTexture(c); tex.colorSpace = T.SRGBColorSpace;
    return new T.MeshBasicMaterial({ color: w, map: tex, transparent: true, opacity: 0.9, depthWrite: false, toneMapped: false, polygonOffset: true, polygonOffsetFactor: -3, polygonOffsetUnits: -3, name: 'pool of light under a running machine' });
  }

  /* ---------- the thin line through the plant (drawn; the route of wave 1's line) ---------- */
  function rounded(points, y, R) {
    var pts = points.map(function (p) { return new T.Vector3(p[0], y, p[1]); }), path = new T.CurvePath(), prev = pts[0];
    for (var i = 1; i < pts.length; i++) {
      var a = pts[i];
      if (i < pts.length - 1) {
        var r = Math.min(R, a.distanceTo(prev) / 2.2, a.distanceTo(pts[i + 1]) / 2.2), inn = a.clone().sub(prev).normalize(), out = pts[i + 1].clone().sub(a).normalize(), p1 = a.clone().addScaledVector(inn, -r), p2 = a.clone().addScaledVector(out, r);
        path.add(new T.LineCurve3(prev, p1)); path.add(new T.QuadraticBezierCurve3(p1, a, p2)); prev = p2;
      } else path.add(new T.LineCurve3(prev, a));
    }
    return path;
  }
  var FLOW_Y = 0.3;
  function sampled(points, stations) {       // a path sampled every half metre, with the stretch of each station along it
    var path = rounded(points, FLOW_Y, 1.4), len = path.getLength(), n = Math.ceil(len / 0.5), pts = path.getSpacedPoints(n);
    var cum = [0], total = 0, i;
    for (i = 1; i < points.length; i++) { total += Math.hypot(points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1]); cum.push(total); }
    var stretch = {};
    (stations || []).forEach(function (s) { stretch[s[0]] = [cum[s[1]] / total * len, cum[s[2]] / total * len]; });
    return { path: path, len: len, pts: pts, n: n, stretch: stretch };
  }
  function flowAt(f, s, out) {
    var u = Math.max(0, Math.min(f.n - 0.001, s / f.len * f.n)), i = Math.floor(u), k = u - i, a = f.pts[i], b = f.pts[i + 1];
    out.x = a.x + (b.x - a.x) * k; out.z = a.z + (b.z - a.z) * k; out.ry = Math.atan2(-(b.z - a.z), b.x - a.x);
    return out;
  }
  function buildFlow() {
    var s3 = P.machine('SILO-3'), p2 = P.machine('PAST-2'), ln = P.lines['LN-3'], dd = P.dockDoor(2), F = P.aisle('F'), lz = (F.lane.z0 + F.lane.z1) / 2;
    var head = P.paths.tankerIn[1], h = head.length;
    var main = head.concat([[-47, 27.3], [-57, 27.3], [-57, s3.z], [-53.2, s3.z], [-53.2, p2.z], [-44, p2.z], [-44, -16.5], [-24.9, -16.5], [-24.9, -29.5], [19, -29.5], [19, -11.55],
      [48, -11.55], [48, -8.7], [ln.x + 1.4, -8.7], [ln.x + 1.4, 11.2], [55.4, 11.2], [55.4, dd.z], [dd.trailer.x - 1.5, dd.z]]);
    var spur = [[55.4, 14.6], [55.4, lz], [36, lz]];
    /* station, first corner, last corner (corners of `main`): which stretch turns amber when a followed thing is drawn there */
    st.flow = sampled(main, [['reception', 0, h + 1], ['silos', h + 1, h + 3], ['pasteurisers', h + 3, h + 5], ['vats', h + 5, h + 7], ['lines', h + 12, h + 14], ['dock', h + 14, h + 17]]);
    st.spur = sampled(spur, [['cold', 0, 2]]);
    var g = new T.Group(); g.name = 'the thin line of the product (drawn)';
    [[st.flow, 420], [st.spur, 60]].forEach(function (f) { var tube = new T.Mesh(new T.TubeGeometry(f[0].path, f[1], 0.09, 5, false), L.mat.steelDark); tube.castShadow = false; tube.receiveShadow = false; tube.matrixAutoUpdate = false; g.add(tube); });
    /* the same line in amber, one piece per station's stretch: shown only while a followed thing is drawn at that station (drawn) */
    st.flowAmberTubes = [];
    [st.flow, st.spur].forEach(function (f) {
      Object.keys(f.stretch).forEach(function (name) {
        var a = Math.max(0, Math.floor(f.stretch[name][0] / f.len * f.n)), b = Math.min(f.n, Math.ceil(f.stretch[name][1] / f.len * f.n)); if (b - a < 2) return;
        var curve = new T.CatmullRomCurve3(f.pts.slice(a, b + 1), false, 'catmullrom', 0.01);
        var tube = new T.Mesh(new T.TubeGeometry(curve, (b - a) * 2, 0.13, 6, false), L.mat.amber);
        tube.name = 'the followed batch on the thin line: ' + name; tube.castShadow = false; tube.receiveShadow = false; tube.matrixAutoUpdate = false; tube.visible = false;
        g.add(tube); st.flowAmberTubes.push({ f: f, name: name, mesh: tube });
      });
    });
    st.group.add(g); st.flowLine = g;
  }

  /* ---------- init ---------- */
  live.init = function (ctx) {
    st.ctx = ctx; colours();
    var m = L.mat, g = st.group = new T.Group(); g.name = 'from the records (live.js)'; ctx.scene.add(g);
    var signal = st.signal = new T.MeshBasicMaterial({ color: 0xffffff, toneMapped: false, name: 'mark (each one coloured from the palette: white, dark grey, amber, red)' });
    var piece = new T.MeshStandardMaterial({ color: 0xffffff, roughness: 0.7, name: 'piece on a belt (coloured from the palette)' });
    var box = new T.BoxGeometry(1, 1, 1), G = M.gauge, cp = P.cold.pallet, rp = P.ripening.pallet, U = T.BufferGeometryUtils, i;

    /* marks */
    var plane = new T.PlaneGeometry(1, 1); plane.rotateX(-PI / 2);
    B.pool = new Batch('pools of light under running machines', plane, poolMaterial(), 24); B.pool.mesh.renderOrder = 0.6;
    B.box = new Batch('marks: outlines, pause signs, amber stripes', box, signal, 400);
    B.ball = new Batch('marks: lamps on masts', new T.SphereGeometry(1, 20, 14), signal, 24);
    var jacket = new T.CylinderGeometry(P.vat.diameter / 2 + 0.07, P.vat.diameter / 2 + 0.07, 3.1, 36, 1, true); jacket.rotateX(PI / 2);      // a vat lies along z
    B.ring = new Batch('marks: the lit jacket of a making vat', jacket, signal, 8);
    /* silos: the level on the gauge strip, a ring at the level all round, and the light amber skin of a followed silo lot */
    var fill = new T.CylinderGeometry(G.r + 0.01, G.r + 0.01, 1, 40, 1, true); fill.translate(0, 0.5, 0);      // the milk: a white column round the shell, up to the level
    B.fill = new Batch('silo levels: the white column', fill, piece, 8);
    B.level = new Batch('silo levels: the dark line at the top of the milk', new T.CylinderGeometry(P.silo.diameter / 2 + 0.12, P.silo.diameter / 2 + 0.12, 1, 40, 1, true), signal, 8);
    var skin = new T.CylinderGeometry(P.silo.diameter / 2 + 0.02, P.silo.diameter / 2 + 0.02, G.h, 40, 1, true, G.theta + G.arc / 2 + 0.08, 2 * PI - G.arc - 0.16); skin.translate(0, G.h / 2, 0);
    B.skin = new Batch('silos holding the followed milk', skin, m.amberTint, 8);
    /* goods */
    var pg = new T.BoxGeometry(cp.along - 0.06, cp.h - 0.04, cp.deep - 0.08);
    B.pale = new Batch('cold store pallets', pg, m.palletPale, 960, true);
    /* a followed or in-scope pallet: narrower than its bin, so that neighbours stand apart, and each face its own shade of
       the one colour (top full, long faces a little darker, end faces darker), so that a block of them reads as pallets */
    var tg = new T.BoxGeometry(cp.along - 0.24, cp.h - 0.04, cp.deep - 0.08), shade = [0.74, 0.74, 1, 0.6, 0.88, 0.88], tc = [];
    for (i = 0; i < 24; i++) { var sh = shade[Math.floor(i / 4)]; tc.push(sh, sh, sh); }
    tg.setAttribute('color', new T.Float32BufferAttribute(tc, 3));
    var shaded = new T.MeshBasicMaterial({ color: 0xffffff, vertexColors: true, toneMapped: false, name: 'followed or in-scope pallet (amber or red from the palette, a shade per face)' });
    B.tone = new Batch('cold store pallets: followed (amber) or in scope (red)', tg, shaded, 960, true);
    var band = U.mergeGeometries([new T.BoxGeometry(cp.along - 0.02, 0.34, cp.deep - 0.04), new T.BoxGeometry(0.3, cp.h, cp.deep - 0.04)], false);
    B.hold = new Batch('hold bands', band, m.holdBand, 960);
    /* (wave 4) a pallet of an uncertain lot: a red outline round its block (twelve thin edges); the pallet stays pale */
    var ew = cp.along - 0.1, eh = cp.h - 0.02, ed = cp.deep - 0.04, et = 0.07, edges = [];
    [-1, 1].forEach(function (a) { [-1, 1].forEach(function (c) {
      edges.push(new T.BoxGeometry(ew + et, et, et).translate(0, a * eh / 2, c * ed / 2));      // along x
      edges.push(new T.BoxGeometry(et, et, ed + et).translate(a * ew / 2, c * eh / 2, 0));      // along z
      edges.push(new T.BoxGeometry(et, eh + et, et).translate(a * ew / 2, 0, c * ed / 2));      // up
    }); });
    B.edge = new Batch('cold store pallets of an uncertain lot: red outline', U.mergeGeometries(edges, false), signal, 960);
    /* (wave 4) above every bin column holding an in-scope pallet: a thin red mast above the racks and a flat red cap on
       it, so the columns read at once from above (plan, section 6). DRAWN: the marker is not a record */
    B.mark = new Batch('red markers above in-scope pallets (drawn)', box, signal, 600);
    B.ripe = new Batch('ripening pallets', new T.BoxGeometry(rp.w - 0.05, rp.h - 0.08, rp.d - 0.06), m.cheese, P.ripening.places, true);
    var col = new T.Color(), seed = 3, b;
    for (i = 0; i < P.ripening.places; i++) {                    // every place once: the step only changes how many are shown
      b = P.ripeningPosition(i); seed = (seed * 16807) % 2147483647; var v = 0.84 + 0.16 * (seed / 2147483647);
      B.ripe.put(b.x, b.y, b.z, 1, 1, 1, 0, col.setRGB(v, v, v));
    }
    B.ripe.end(); B.ripe.mesh.count = 0; B.ripe.mesh.visible = false;
    /* drawn movement */
    B.dash = new Batch('moving dashes (drawn)', box, signal, 260);
    B.piece = new Batch('pieces on the belts (drawn)', box, piece, 80);
    buildFlow();

    /* what a click can hit when nothing is lit: the still machines' places from plan.js (never drawn) */
    st.proxies = [];
    P.machines.forEach(function (pm) {
      var kind = { silo: 'silo', pasteuriser: 'pasteuriser', vat: 'vat', line: 'line', slicer: 'line', grater: 'line' }[pm.kind]; if (!kind) return;
      var geo = pm.kind === 'silo' ? new T.CylinderGeometry(pm.w / 2 + 0.1, pm.w / 2 + 0.1, pm.h, 16) : new T.BoxGeometry(pm.w + (pm.kind === 'line' ? 0.6 : 0), Math.max(pm.h, pm.kind === 'line' ? 2.0 : 0.5), pm.d);
      var mesh = new T.Mesh(geo, signal); mesh.position.set(pm.x, Math.max(pm.h, pm.kind === 'line' ? 2.0 : 0.5) / 2, pm.z); mesh.updateMatrixWorld(true);
      mesh.userData.pick = { kind: kind, id: pm.kind === 'slicer' || pm.kind === 'grater' ? pm.line : pm.id };
      st.proxies.push(mesh);
    });
    st.ray = new T.Raycaster();
  };

  /* ---------- helpers on the records ---------- */
  function has(map, key) { return !!(map && key != null && map[key]); }
  function setOf(list) { var o = {}, n = 0; (list || []).forEach(function (k) { if (k != null) { o[k] = true; n += 1; } }); return n ? o : null; }
  function minuteOf(s) { var v = s ? Date.parse(String(s).slice(0, 16) + 'Z') : NaN; return isNaN(v) ? null : v / 60000; }
  function isHold(p) { return !!(p.stock_type && p.stock_type !== 'unrestricted'); }
  /* the colour of a pallet: null = pale. Amber = followed (mark). Red = in scope by the rule: wave 4 fills st.scope
     (pallet ids); nothing here works out a scope. */
  function tone(p) {
    var mk = st.marks, sc = st.scope;
    if (mk && (has(mk.pallets, p.pallet_id) || has(mk.lots, p.lot_id))) return 'amber';
    if (sc && (has(sc.pallets, p.pallet_id) || has(sc.lots, p.lot_id))) return has(sc.uncertain, p.lot_id) ? 'red-outline' : 'red';
    return null;
  }

  /* the dock door of every truck loading at the state's time. DRAWN: the records name no door. Every truck of
     the read that has started loading, in the order of t_load_start, takes the lowest door that is free at its
     start, so a truck keeps its door while it loads and the same clock time always gives the same doors. */
  function doorsFor(state) {
    var T0 = minuteOf(state.as_of), loading = state.dock.loading || [], want = {}, out = {}, all = loading;
    loading.forEach(function (t) { want[t.truck_id] = true; });
    var rec = D.data && D.data.rec;
    if (rec && rec.moves && rec.moves.trucks && rec.as_of === state.records_as_of) all = rec.moves.trucks;
    var rows = all.filter(function (t) { var s = minuteOf(t.t_load_start); return s != null && s <= T0; }).map(function (t) {
      var planned = (t.planned || []).indexOf('t_depart') >= 0, e = planned ? null : minuteOf(t.t_depart);
      return { id: t.truck_id, s: minuteOf(t.t_load_start), e: e == null ? Infinity : e };
    }).sort(function (a, b) { return a.s - b.s || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0); });
    var freeAt = []; for (var d = 0; d < P.dockDoors.length; d++) freeAt.push(-Infinity);
    rows.forEach(function (r) {
      for (var k = 0; k < freeAt.length; k++) if (freeAt[k] <= r.s) { freeAt[k] = r.e; if (want[r.id]) out[r.id] = k + 1; return; }
    });
    return out;
  }

  /* where waiting tanker number i stands (DRAWN). 0 to 2: the places of plan.js. Then, with the same spacing: the place
     south of the third one, a row in the open east part of the yard (clear of the weighbridge, its cabin, the gatehouse
     and the lanes into the bays), and two places on the yard's west edge. Null beyond those ten. */
  function waitingPlace(i) {
    var q0 = P.queuePosition(0), q1 = P.queuePosition(1), q2 = P.queuePosition(2);
    if (i < 3 || !q0 || !q1 || !q2) return P.queuePosition(i);
    var dx = Math.abs(q2.x - q0.x), dz = Math.abs(q1.z - q0.z), rot = q0.rot;      // 3.9 m between rows, 19 m between places in a row
    if (i === 3) return { x: q2.x, z: q0.z + dz, rot: rot, place: i };
    if (i < 8) return { x: -73.5 + dx * (i - 4), z: 51, rot: rot, place: i };
    if (i < 10) return { x: q0.x - dx, z: q0.z + dz * (i - 8), rot: rot, place: i };
    return null;
  }

  function vehicles(pool, make, needed, kind) {      // keep the groups of the vehicles still there, add the new, take away the gone
    Object.keys(pool).forEach(function (id) { if (!needed[id]) { st.group.remove(pool[id]); delete pool[id]; } });
    Object.keys(needed).forEach(function (id) {
      var n = needed[id], g = pool[id];
      if (!g) { g = pool[id] = make(); g.userData.pick = { kind: kind, id: id }; st.group.add(g); }
      g.userData.row = n.row; g.position.set(n.at.x, 0, n.at.z); g.rotation.y = n.at.rot || 0; g.updateMatrixWorld(true);
    });
  }
  function amberVehicle(at, tankLength, offset, y, width) {    // amber on a followed vehicle: its top and an outline on the ground
    var c = Math.cos(at.rot || 0), s = Math.sin(at.rot || 0), turned = Math.abs(s) > 0.5;
    B.box.put(at.x + c * offset, y, at.z - s * offset, tankLength, 0.12, width, at.rot || 0, COL.amber);
    outline(at.x, at.z, turned ? 4.4 : 18.4, turned ? 18.4 : 4.4, 0.4, COL.amber);
  }

  /* ---------- after every clock step ---------- */
  function build(state) {
    var mk = st.marks, drawn = {}, seen = { past: [], vats: [], run: [], stopped: [], idle: [] }, amber = { pallets: 0, lines: [], vats: [], pasteurisers: [], silos: [], tankers: [], trucks: [] };
    Object.keys(B).forEach(function (k) { if (k !== 'ripe') B[k].begin(); });
    st.flowAmber = [];
    (st.flowAmberTubes || []).forEach(function (t) { t.mesh.visible = false; });
    var follow = function (f, name) {
      if (!f.stretch[name]) return;
      st.flowAmber.push([f, f.stretch[name][0], f.stretch[name][1]]);
      (st.flowAmberTubes || []).forEach(function (t) { if (t.f === f && t.name === name) t.mesh.visible = true; });
    };

    /* reception: every tanker on the site (arrived, unloading not ended): the first to arrive at each recorded bay stands
       under the canopy, all the others wait in the yard */
    var rows = (state.reception && state.reception.at_bay) || [], atBay = {}, need = {}, tankers = [], waiting = 0, notDrawn = 0;
    rows.forEach(function (r) {
      var at = null, place = 'bay', slot = null;
      if (!atBay[r.bay] && P.bayPosition(r.bay)) { at = P.bayPosition(r.bay); atBay[r.bay] = r.run_id; }
      else { at = waitingPlace(waiting); place = 'waiting'; slot = waiting; if (at) waiting += 1; }
      if (!at) { notDrawn += 1; return; }
      need[r.run_id] = { row: r, at: at }; tankers.push({ run_id: r.run_id, bay: r.bay, place: place, waiting_place: slot });
      if (mk && has(mk.tanker_runs, r.run_id)) { amberVehicle(at, 10.2, -2.9, 3.74, 1.5); amber.tankers.push(r.run_id); follow(st.flow, 'reception'); }
    });
    vehicles(st.tankers, M.tanker, need, 'tanker');

    /* silos: the level against the assumed capacity */
    var G = M.gauge, cap = (state.silos && state.silos.capacity_litres_assumed) || P.silo.capacityLitres, levels = {};
    ((state.silos && state.silos.rows) || []).forEach(function (s) {
      var pm = P.machine(s.silo_id), litres = +s.level_litres || 0; if (!pm) return;
      var marked = mk && has(mk.silo_lots, s.silo_lot_id);
      if (litres > 0) {
        var h = Math.max(0.25, Math.min(1, litres / cap) * G.h);
        B.fill.put(pm.x, G.y0, pm.z, 1, h, 1, 0, marked ? COL.tint : COL.white, s.silo_id);
        B.level.put(pm.x, G.y0 + h - 0.2, pm.z, 1, 0.4, 1, 0, marked ? COL.amber : COL.dark);
        levels[s.silo_id] = litres;
      }
      if (marked) { B.skin.put(pm.x, G.y0, pm.z, 1, 1, 1, 0, ONE); amber.silos.push(s.silo_id); follow(st.flow, 'silos'); }
    });

    /* pasteurisers: a pool of light, an outline and the lamp on a mast on the running ones */
    (state.pasteurisers || []).forEach(function (e) {
      var pm = P.machine(e.pasteuriser_id); if (!pm) return;
      if (e.state !== 'running') {      // not running, but its last recorded run was a followed make lot: a still amber frame (no lamp, no pool of light)
        if (mk && e.last && has(mk.make_lots, e.last.make_lot_id)) { outline(pm.x, pm.z, pm.w + 1.2, pm.d + 1.2, 0.5, COL.amber); amber.pasteurisers.push(e.pasteuriser_id); follow(st.flow, 'pasteurisers'); }
        return;
      }
      var a = mk && e.row && has(mk.make_lots, e.row.make_lot_id), c = a ? COL.amber : COL.white;
      B.pool.put(pm.x, 0.03, pm.z, pm.w + 3.4, 1, pm.d + 3.4, 0, ONE);
      outline(pm.x, pm.z, pm.w + 1.2, pm.d + 1.2, 0.5, c);
      bar(pm.x - 1.1, pm.z - 2.66, 0.16, 0.16, 0, 6.4, COL.dark); B.ball.put(pm.x - 1.1, 7.0, pm.z - 2.66, 0.95, 0.95, 0.95, 0, c);      // the lamp on a mast: seen over the hall's machines
      seen.past.push(e.pasteuriser_id); if (a) { amber.pasteurisers.push(e.pasteuriser_id); follow(st.flow, 'pasteurisers'); }
    });
    /* vats: a pool of light, a lit jacket round the body and the lamp on a mast on the making ones */
    (state.vats || []).forEach(function (e) {
      var pm = P.machine(e.vat_id); if (!pm) return;
      if (e.state !== 'making') {       // empty, but its last recorded make was a followed make lot: a still amber frame
        if (mk && e.last && has(mk.make_lots, e.last.make_lot_id)) { outline(pm.x, pm.z, pm.w + 1.0, pm.d + 1.0, 0.5, COL.amber); amber.vats.push(e.vat_id); follow(st.flow, 'vats'); }
        return;
      }
      var a = mk && e.row && has(mk.make_lots, e.row.make_lot_id), c = a ? COL.amber : COL.white, y = 0.9 + P.vat.diameter / 2;
      B.pool.put(pm.x, 0.03, pm.z, pm.w + 3.0, 1, pm.d + 2.6, 0, ONE);
      B.ring.put(pm.x, y, pm.z, 1, 1, 1, 0, c);
      bar(pm.x + 2.3, pm.z, 0.16, 0.16, 0, 6.4, COL.dark); B.ball.put(pm.x + 2.3, 7.0, pm.z, 0.95, 0.95, 0.95, 0, c);
      if (a) outline(pm.x, pm.z, pm.w + 1.0, pm.d + 1.0, 0.5, c);
      seen.vats.push(e.vat_id); if (a) { amber.vats.push(e.vat_id); follow(st.flow, 'vats'); }
    });
    /* lines: running, stopped or idle */
    st.run = []; st.halted = [];
    var lineStates = {};
    (state.lines || []).forEach(function (e) {
      var ln = P.lines[e.line_id]; if (!ln) return;
      var a = mk && e.row && has(mk.lots, e.row.lot_id), cz = (ln.z0 + ln.z1) / 2 + 0.2, w = 3.3, d = ln.z1 - ln.z0 + 0.2;
      lineStates[e.line_id] = e.state;
      if (e.state === 'running') {
        B.pool.put(ln.x, 0.03, cz, w + 2.2, 1, d + 2.0, 0, ONE);
        bar(ln.x, cz - d / 2, w + 0.34, 0.34, 0.02, 0.08, a ? COL.amber : COL.white); bar(ln.x, cz + d / 2, w + 0.34, 0.34, 0.02, 0.08, a ? COL.amber : COL.white);
        /* a quiet grey track along both sides (the dashes of frame() run on it) and a lit lamp over the cutter */
        [-1, 1].forEach(function (side) { bar(ln.x + side * w / 2, cz, 0.46, d, 0.02, 0.05, COL.grey); });
        var cutR = P.machine(ln.cutter) || { z: -4 };
        /* (wave 4) on the alarm's machine the red lamp stands instead (beside it, so that nothing covers the machine from above) */
        if (!(state.alarm && state.alarm.equipment === ln.cutter)) { bar(ln.x, cutR.z, 0.16, 0.16, 0, 6.4, COL.dark); B.ball.put(ln.x, 7.0, cutR.z, 0.95, 0.95, 0.95, 0, a ? COL.amber : COL.white); }
        st.run.push({ ln: ln, cz: cz, w: w, d: d, amber: a }); seen.run.push(e.line_id);
      } else if (e.state === 'stopped') {
        outline(ln.x, cz, w, d, 0.6, a ? COL.amber : COL.dark);
        /* the pause sign over the cutter: a dark board with two pale bars, read from the south and from the north */
        var cut = P.machine(ln.cutter) || { z: -4 };
        bar(ln.x, cut.z, 0.2, 0.2, 0, 5.2, COL.dark); bar(ln.x, cut.z, 4.2, 0.2, 5.0, 4.2, COL.dark);
        bar(ln.x - 0.8, cut.z, 0.75, 0.3, 5.85, 2.5, COL.white); bar(ln.x + 0.8, cut.z, 0.75, 0.3, 5.85, 2.5, COL.white);
        st.halted.push({ ln: ln }); seen.stopped.push(e.line_id);
      } else {
        seen.idle.push(e.line_id);
        /* an idle line whose last recorded run was a followed lot: a still amber frame (no lamp, no movement: it is not running) */
        if (mk && !e.row && e.last && has(mk.lots, e.last.lot_id)) { a = true; outline(ln.x, cz, w, d, 0.6, COL.amber); }
      }
      if (a) { amber.lines.push(e.line_id); if (e.line_id === 'LN-3') follow(st.flow, 'lines'); }   // the thin line runs past line 3 only
    });
    /* the alarm's machine (state.alarm, the newest detection recorded by the clock): a red frame on the floor round it and
       a red lamp over it. The same record as the red panel; nothing here decides a scope. */
    var am = state.alarm && state.alarm.equipment ? P.machine(state.alarm.equipment) : null, framed = [], outlined = [];
    function redFrame(m) {                       // a raised frame (0.3 m), so that a running line's pool of light does not show through it
      var aw = m.w + 1.6, ad = m.d + 1.6;
      bar(m.x, m.z - ad / 2, aw + 0.7, 0.7, 0.02, 0.3, COL.red); bar(m.x, m.z + ad / 2, aw + 0.7, 0.7, 0.02, 0.3, COL.red);
      bar(m.x - aw / 2, m.z, 0.7, ad - 0.7, 0.02, 0.3, COL.red); bar(m.x + aw / 2, m.z, 0.7, ad - 0.7, 0.02, 0.3, COL.red);
    }
    /* (wave 4) the machines of a GIVEN scope (alarm.js hands over the windows' machines of the read scope): the same red
       frame as the alarm's machine on those with an affected window, a thin red outline on those with an uncertain one */
    var sc0 = st.scope;
    if (sc0) {
      (sc0.machineList || []).forEach(function (id) { var m = P.machine(id); if (!m || (am && m === am) || framed.indexOf(id) >= 0) return; redFrame(m); framed.push(id); });
      (sc0.machineUncertainList || []).forEach(function (id) { var m = P.machine(id); if (!m || (am && m === am) || framed.indexOf(id) >= 0 || outlined.indexOf(id) >= 0) return; outline(m.x, m.z, m.w + 2.4, m.d + 2.4, 0.3, COL.red); outlined.push(id); });
    }
    if (am) {
      redFrame(am); framed.unshift(state.alarm.equipment);
      /* the red lamp on its mast just north of the machine (a running line's white lamp is not drawn there): seen from the
         south and from above it stands clear of the machine; above the pause sign when that line is stopped */
      var amStopped = (state.lines || []).some(function (e) { var l = P.lines[e.line_id]; return l && l.cutter === state.alarm.equipment && e.state === 'stopped'; }), ay = amStopped ? 10.8 : 6.2;
      var lz = am.z - am.d / 2 - 1.3;
      bar(am.x, lz, 0.2, 0.2, 0, ay - 0.6, COL.dark); B.ball.put(am.x, ay, lz, 1.1, 1.1, 1.1, 0, COL.red);
    }

    /* ripening: the places filled follow from the tonnes */
    var kg = state.ripening && state.ripening.kg, nRip = kg == null ? 0 : P.ripeningPalletsFor(kg);
    B.ripe.mesh.count = nRip; B.ripe.mesh.visible = nRip > 0;

    /* cold store: every pallet in its recorded bin */
    var bins = [], noBin = 0, key = [nRip], scopeBins = [], scopeOutline = [], columns = {};
    st.pal.pale = []; st.pal.signal = [];
    ((state.cold && state.cold.pallets) || []).forEach(function (p) {
      var b = P.binPosition(p.aisle, p.bay, p.level) || (function (x) { return x ? P.binPosition(x.aisle, x.bay, x.level) : null; })(P.parseBin(p.bin));
      if (!b) { noBin += 1; return; }
      var t = tone(p);
      if (t === 'red-outline') { B.pale.put(b.x, b.y, b.z, 1, 1, 1, 0, ONE); st.pal.pale.push(p); B.edge.put(b.x, b.y, b.z, 1, 1, 1, 0, COL.red); scopeOutline.push(b.bin); }
      else if (t) {
        B.tone.put(b.x, b.y, b.z, 1, 1, 1, 0, COL[t]); st.pal.signal.push(p);
        if (t === 'amber') amber.pallets += 1;
        else { scopeBins.push(b.bin); columns[b.x + '|' + b.z] = b; }
      }
      else { B.pale.put(b.x, b.y, b.z, 1, 1, 1, 0, ONE); st.pal.pale.push(p); }
      if (isHold(p)) B.hold.put(b.x, b.y, b.z, 1, 1, 1, 0, ONE);
      bins.push(b.bin); key.push(b.bin);
    });
    if (amber.pallets) follow(st.spur, 'cold');
    /* the red markers: one thin mast and one flat cap above the racks per bin column with an in-scope pallet (drawn) */
    var MAST = { y0: P.cold.rackHeight, top: P.cold.rackHeight + 2.6 }, cpl = P.cold.pallet, nCol = 0;
    Object.keys(columns).forEach(function (k) {
      var b = columns[k];
      B.mark.put(b.x, (MAST.y0 + MAST.top) / 2, b.z, 0.09, MAST.top - MAST.y0, 0.09, 0, COL.red);
      B.mark.put(b.x, MAST.top + 0.05, b.z, cpl.along - 0.08, 0.1, cpl.deep - 0.1, 0, COL.red);
      nCol += 1;
    });

    /* dock: one trailer per truck loading */
    var doors = doorsFor(state), needT = {}, trailers = [], trailersNotDrawn = 0;
    ((state.dock && state.dock.loading) || []).forEach(function (t) {
      var n = doors[t.truck_id], dd = n ? P.dockDoor(n) : null;
      if (!dd) { trailersNotDrawn += 1; return; }
      needT[t.truck_id] = { row: t, at: dd.trailer }; trailers.push({ truck_id: t.truck_id, door: n });
      if (mk && has(mk.trucks, t.truck_id)) { amberVehicle(dd.trailer, 13.5, -1.45, 4.07, 2.5); amber.trucks.push(t.truck_id); follow(st.flow, 'dock'); }
    });
    vehicles(st.trailers, M.trailer, needT, 'truck');

    Object.keys(B).forEach(function (k) { if (k !== 'ripe' && k !== 'dash' && k !== 'piece') B[k].end(); });
    move();
    /* the drawn-once shadow: only when something that casts changed (pallets, ripening pallets) */
    key = key.join('|');
    if (key !== st.castKey) { st.castKey = key; L.redrawShadows(st.ctx.renderer); }

    /* what is really in the scene now (counted from the meshes, not copied from state.counts) */
    drawn.as_of = state.as_of;
    drawn.tankers_at_bay = Object.keys(st.tankers).length; drawn.tankers_on_road = 0;      // every tanker group in the scene; those on the road are out on the map, by design
    drawn.tankers_unloading = tankers.filter(function (t) { return t.place === 'bay'; }).length; drawn.tankers_waiting = waiting;
    drawn.silos_holding = B.fill.mesh.count;
    drawn.pasteurisers_running = seen.past.length; drawn.vats_making = B.ring.mesh.count;      // one lamp put per running pasteuriser, one lit jacket per making vat
    drawn.lines_running = st.run.length; drawn.lines_stopped = st.halted.length; drawn.lines_idle = seen.idle.length;
    drawn.pallets = B.pale.mesh.count + B.tone.mesh.count; drawn.pallets_held = B.hold.mesh.count;
    drawn.trucks_loading = Object.keys(st.trailers).length;
    drawn.pallet_bins = bins; drawn.pallets_without_bin = noBin;
    drawn.tankers = tankers; drawn.tankers_not_drawn = notDrawn;
    drawn.trailers = trailers; drawn.trailers_not_drawn = trailersNotDrawn;
    drawn.silo_levels = levels; drawn.ripening_places = B.ripe.mesh.count;
    drawn.pasteurisers = seen.past; drawn.vats = seen.vats; drawn.lines = lineStates;
    drawn.marked = mk ? amber : null;
    /* (wave 4) red in the scene: what a GIVEN scope names (alarm.js hands over the reads' answer), counted from what was put */
    drawn.scope_pallets = scopeBins.length; drawn.scope_bins = scopeBins.slice().sort();
    drawn.scope_outlined = scopeOutline.length; drawn.scope_outline_bins = scopeOutline.slice().sort();
    drawn.scope_markers = nCol;
    drawn.scope_machines = framed; drawn.scope_machines_outline = outlined;
    drawn.drawn_not_recorded = [
      'dock doors: the records name no door; trailers take doors in the order their loading started',
      'which tanker stands at the bay and which wait: the first to arrive at each recorded bay stands there, all the others wait in the tanker yard',
      'tankers on the road are not on the site and are not drawn here',
      'movement on running lines: the dashes along the line and the pieces on its belts',
      'the thin line through the plant and its moving dashes: the direction of the product, the same at all times',
      'which ripening places are filled: ' + B.ripe.mesh.count + ' of ' + P.ripening.places + ', worked out from the calculated tonnes, filled row by row from the west',
      'silo capacity: assumed (' + cap + ' litres); the level itself is calculated by the server',
      'the shape of every mark: pools of light, outlines, the lamp on a mast (running), the lit jacket of a vat, the pause sign on a mast (stopped), the white column and dark line of a silo level',
      'the red marks of the alarm: the frames round machines, the outlines, the masts and caps above the racks (the lots, pallets and machines they mark are the reads’)'
    ];
    return drawn;
  }
  live.apply = function (state) {
    st.state = state;
    st.drawn = build(state);
    if (st.ctx.redraw) st.ctx.redraw();
    return st.drawn;
  };

  /* ---------- drawn movement ---------- */
  var fp = { x: 0, z: 0, ry: 0 };
  function isAmber(f, s) { for (var i = 0; i < st.flowAmber.length; i++) { var a = st.flowAmber[i]; if (a[0] === f && s >= a[1] && s <= a[2]) return true; } return false; }
  function pieces(ln, shift, col) {
    /* on the two open belts of a line: sliced cheese after the cutter, packs after the pack machine */
    var len = 15.4, gap = 0.85;
    for (var k = 0; k * gap < len; k++) {
      var z = -7.4 + ((k * gap + shift) % len);
      if (z > -2.45 && z < -0.75) B.piece.put(ln.x, 1.0, z, 0.46, 0.1, 0.34, 0, col || COL.cheese);
      else if (z > 5.2 && z < 7.95) B.piece.put(ln.x, 1.01, z, 0.42, 0.12, 0.3, 0, col || COL.white);
    }
  }
  function move() {
    var t = st.t, i, s, a;
    B.dash.begin(); B.piece.begin();
    [st.flow, st.spur].forEach(function (f) {
      var gap = 7, n = Math.floor(f.len / gap);
      for (i = 0; i < n; i++) { s = (i * gap + t * 3.5) % (n * gap); if (s > f.len) continue; flowAt(f, s, fp); a = isAmber(f, s); B.dash.put(fp.x, FLOW_Y, fp.z, a ? 1.6 : 1.3, a ? 0.3 : 0.22, a ? 0.5 : 0.36, fp.ry, a ? COL.amber : COL.white); }
    });
    st.run.forEach(function (r) {
      var gap = 1.7, z0 = r.cz - r.d / 2, n = Math.floor(r.d / gap), c = r.amber ? COL.amber : COL.white;
      for (i = 0; i < n; i++) { s = (i * gap + t * 1.3) % (n * gap); [-1, 1].forEach(function (side) { B.dash.put(r.ln.x + side * r.w / 2, 0.06, z0 + 0.45 + s * (r.d - 0.9) / (n * gap), 0.34, 0.08, 0.85, 0, c); }); }
      pieces(r.ln, t * 0.55, null);
    });
    st.halted.forEach(function (r) { pieces(r.ln, 0, null); });
    B.dash.end(); B.piece.end();
  }
  live.frame = function (dt) {
    if (!st.state || !(dt > 0)) return false;
    st.t += dt; move();
    return true;
  };

  /* ---------- amber on the followed things; null clears. The set is kept and applied again at every step ---------- */
  live.mark = function (set) {
    var m = null;
    if (set) {
      m = { lots: setOf(set.lots), make_lots: setOf(set.make_lots), silo_lots: setOf(set.silo_lots), tanker_runs: setOf(set.tanker_runs), pallets: setOf(set.pallets), trucks: setOf(set.trucks) };
      if (!Object.keys(m).some(function (k) { return m[k]; })) m = null;
    }
    st.marks = m;
    if (st.state) {
      var d = build(st.state), old = st.drawn;
      if (old) { Object.keys(old).forEach(function (k) { delete old[k]; }); Object.assign(old, d); } else st.drawn = d;   // the page keeps the same object as __state.drawn
      if (st.ctx.redraw) st.ctx.redraw();
    }
    return st.drawn ? st.drawn.marked : null;
  };
  live.marks = function () { return st.marks; };
  /* red on the pallets in scope: live.scope({ pallets: [ids], lots: [ids] } | null). The set is GIVEN (the journey hands
     over the rule's answer from its story pack); nothing here works out a scope. Kept and applied again at every step. */
  /* (wave 4) the set may also carry uncertain: [lot ids] (their pallets get a red outline, not red), machines: [ids] (a red
     frame, as the alarm's machine) and machines_uncertain: [ids] (a thin red outline). The same set again draws nothing new;
     opts.later: keep the set and draw it at the next apply (alarm.js hands it over just before the clock step is drawn). */
  live.scope = function (set, opts) {
    var sc = set ? { pallets: setOf(set.pallets), lots: setOf(set.lots), uncertain: setOf(set.uncertain),
      machineList: (set.machines || []).slice(), machineUncertainList: (set.machines_uncertain || []).slice() } : null;
    if (sc && !sc.pallets && !sc.lots && !sc.machineList.length && !sc.machineUncertainList.length) sc = null;
    var sig = JSON.stringify(sc);
    if (sig === st.scopeSig) return !!sc;
    st.scopeSig = sig; st.scope = sc;
    if (st.state && !(opts && opts.later)) {
      var d = build(st.state), old = st.drawn;
      if (old) { Object.keys(old).forEach(function (k) { delete old[k]; }); Object.assign(old, d); } else st.drawn = d;
      if (st.ctx.redraw) st.ctx.redraw();
    }
    return !!sc;
  };

  /* (wave 3, the journey's dock step) the records of ANOTHER read time, drawn without moving the page's clock:
     live.preview(state) draws a state of the same shape (tour-cold.js hands over the cold store and the dock of a
     replayed minute, each from the read at that minute) and returns what is then in the scene; live.preview(null)
     draws the page's own state again. The page's state and its `drawn` (window.__state.drawn) are never changed by
     it; the next clock step, mark() or scope() draws the page's own state. Nothing calls it outside the journey. */
  live.preview = function (state) {
    if (!st.state) return null;
    var d = build(state || st.state);
    if (st.ctx.redraw) st.ctx.redraw();
    return d;
  };

  /* ---------- what is under a point of the picture (x, y from -1 to 1) ---------- */
  function owner(o) { while (o && !(o.userData && o.userData.pick)) o = o.parent; return o; }
  function entry(list, key, id) { for (var i = 0; i < (list || []).length; i++) if (list[i][key] === id) return list[i]; return null; }
  live.pick = function (x, y) {
    if (!st.ctx || !st.state) return null;
    var s = st.state, cam = st.ctx.camera, ray = st.ray; cam.updateMatrixWorld();
    ray.setFromCamera(new T.Vector2(x, y), cam);
    var targets = st.proxies.concat([B.pale.mesh, B.tone.mesh]);
    Object.keys(st.tankers).forEach(function (k) { targets.push(st.tankers[k]); }); Object.keys(st.trailers).forEach(function (k) { targets.push(st.trailers[k]); });
    var hits = ray.intersectObjects(targets, true);
    for (var i = 0; i < hits.length; i++) {
      var h = hits[i], o = h.object;
      if (o === B.pale.mesh || o === B.tone.mesh) {
        var p = (o === B.pale.mesh ? st.pal.pale : st.pal.signal)[h.instanceId];
        if (p) return { kind: 'pallet', id: p.pallet_id, row: p, point: h.point.toArray() };
        continue;
      }
      var g = owner(o); if (!g) continue;
      var k = g.userData.pick, e, row = null;
      if (k.kind === 'tanker' || k.kind === 'truck') return { kind: k.kind, id: k.id, row: g.userData.row || null, point: h.point.toArray() };
      if (k.kind === 'silo') { row = entry(s.silos && s.silos.rows, 'silo_id', k.id); return { kind: 'silo', id: k.id, row: row, point: h.point.toArray() }; }
      e = k.kind === 'pasteuriser' ? entry(s.pasteurisers, 'pasteuriser_id', k.id) : k.kind === 'vat' ? entry(s.vats, 'vat_id', k.id) : entry(s.lines, 'line_id', k.id);
      return { kind: k.kind, id: k.id, row: e ? (e.row || null) : null, last: e ? (e.last || null) : null, state: e ? e.state : null, entry: e, point: h.point.toArray() };
    }
    return null;
  };

  live.st = st; live.batches = B;      // for checks
})();
