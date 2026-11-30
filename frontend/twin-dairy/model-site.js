/* The cut-away model of the new dairy (task 1B): the table, the base plate, the ground, the building's shell
   and everything outside. Classic script, adds DAIRY.model.buildSite(kit, scene). Every size and position
   comes from plan.js; what plan.js does not hold (hedges, parked vehicles, the service lane, the cooling
   units) is drawn here and is scenery only. No record is read in this file. */
(function () {
  'use strict';
  var T = window.THREE, D = window.DAIRY, P = D.plan, L = D.look, M = D.model, PI = Math.PI;
  var BT = -0.06;                                  // top of the white board; hall floors are at 0
  var CUT = 1.5, LOW = 1.3, PART = 3.0;            // wall heights of the cut: towards the camera, inner east-west, inner north-south

  M.buildSite = function (k, scene) {
    var m = L.mat, pl = P.site.plate, smooth = M.smooth;
    k.shade = null;

    /* ---------- table, plywood plate, white board (with the two brine basins cut out) ---------- */
    var table = new T.Mesh(new T.PlaneGeometry(2600, 2600).rotateX(-PI / 2), m.table); table.position.y = -6.2; table.receiveShadow = true; table.matrixAutoUpdate = false; table.updateMatrix(); scene.add(table);
    var cx = (pl.x0 + pl.x1) / 2, cz = (pl.z0 + pl.z1) / 2, W = pl.x1 - pl.x0, Dp = pl.z1 - pl.z0;
    k.box(W, 5, Dp, m.woodEdge, cx, -6, cz);
    var pits = ['BRINE-1', 'BRINE-2'].map(function (id) { var b = P.machine(id); return { x0: b.x - b.w / 2, x1: b.x + b.w / 2, z0: b.z - b.d / 2, z1: b.z + b.d / 2 }; });
    function cells(x0, x1, z0, z1, holes, cb) {
      var xs = [x0, x1], zs = [z0, z1];
      holes.forEach(function (h) { xs.push(h.x0, h.x1); zs.push(h.z0, h.z1); });
      var uniq = function (a, lo, hi) { return a.filter(function (v, i) { return v >= lo && v <= hi && a.indexOf(v) === i; }).sort(function (p, q) { return p - q; }); };
      xs = uniq(xs, x0, x1); zs = uniq(zs, z0, z1);
      for (var i = 0; i < xs.length - 1; i++) for (var j = 0; j < zs.length - 1; j++) {
        var mx = (xs[i] + xs[i + 1]) / 2, mz = (zs[j] + zs[j + 1]) / 2;
        if (!holes.some(function (h) { return mx > h.x0 && mx < h.x1 && mz > h.z0 && mz < h.z1; })) cb(xs[i], xs[i + 1], zs[j], zs[j + 1]);
      }
    }
    cells(pl.x0 + 0.7, pl.x1 - 0.7, pl.z0 + 0.7, pl.z1 - 0.7, pits, function (a, b, c, d) { k.box(b - a, 1 + BT, d - c, m.board, (a + b) / 2, -1, (c + d) / 2); });
    function ground(x0, x1, z0, z1, mat, top) { k.box(x1 - x0, top - BT + 0.02, z1 - z0, mat, (x0 + x1) / 2, BT - 0.02, (z0 + z1) / 2, { noCast: true }); }
    function mark(x0, x1, z0, z1, y) { k.box(x1 - x0, 0.02, z1 - z0, m.roadMark, (x0 + x1) / 2, y == null ? -0.005 : y, (z0 + z1) / 2, { noCast: true }); }
    function dashes(pts, y, dash, gap, w) {
      dash = dash || 1.8; gap = gap || 1.6; w = w || 0.24;
      for (var i = 1; i < pts.length; i++) {
        var ax = pts[i - 1][0], az = pts[i - 1][1], dx = pts[i][0] - ax, dz = pts[i][1] - az, len = Math.hypot(dx, dz), ry = Math.atan2(-dz, dx);
        for (var s = 0.4; s + dash <= len; s += dash + gap) k.add(new T.BoxGeometry(dash, 0.02, w), m.roadMark, ax + dx * (s + dash / 2) / len, y, az + dz * (s + dash / 2) / len, { ry: ry, noCast: true });
      }
    }

    /* ---------- the public road, the yards, the lanes ---------- */
    var rd = P.site.road;
    ground(pl.x0 + 0.7, pl.x1 - 0.7, rd.z0, rd.z1, m.road, -0.01);
    for (var x = pl.x0 + 3; x < pl.x1 - 4; x += 7) mark(x, x + 3, 68.38, 68.62, 0);
    mark(pl.x0 + 0.7, pl.x1 - 0.7, rd.z0 + 0.35, rd.z0 + 0.55, 0); mark(pl.x0 + 0.7, pl.x1 - 0.7, rd.z1 - 0.55, rd.z1 - 0.35, 0);
    ground(pl.x0 + 0.7, pl.x1 - 0.7, rd.z1, rd.z1 + 1.6, m.warmGrey, 0.05);       // the far kerb and pavement
    P.yards.forEach(function (y) { ground(y.x0, y.x1, y.z0, y.z1, m.apron, -0.02); });
    P.gates.forEach(function (g) { ground(g.x - g.w / 2, g.x + g.w / 2, 61.5, rd.z0 + 0.1, m.road, -0.012); });
    /* drawn, not in plan.js: a service lane round the west and north sides to the whey tanks, a paved court */
    ground(-80, -72, -54, 20.2, m.apron, -0.02); ground(-80, -4, -54, -46.5, m.apron, -0.02); ground(-24, -4, -46.6, -40.4, m.apron, -0.02);
    ground(-33.6, 13.8, -9.6, 7, m.apron, -0.025); ground(-33.6, -16, 7, 24.8, m.apron, -0.025);
    /* lane lines of the tankers and trailers (plan.paths) and the yard's markings */
    [P.paths.tankerIn[1], P.paths.tankerIn[2], P.paths.tankerOut[1], P.paths.tankerOut[2], P.paths.trailerIn].forEach(function (p) { dashes(p.filter(function (q) { return q[1] <= 62; }).concat([]), 0.012); });
    P.bays.forEach(function (b) { mark(b.lane.x0 - 8, b.lane.x1 + 2, b.lane.z0 - 0.1, b.lane.z0 + 0.1, 0.012); mark(b.lane.x0 - 8, b.lane.x1 + 2, b.lane.z1 - 0.1, b.lane.z1 + 0.1, 0.012); });
    P.dockDoors.forEach(function (d) { mark(61.2, 80, d.z - 2.6, d.z - 2.4, -0.005); mark(61.2, 80, d.z + 2.4, d.z + 2.6, -0.005); });
    for (var hz = 9; hz < 14; hz += 0.9) k.add(new T.BoxGeometry(0.24, 0.02, 4.2), m.roadMark, 62.6 + (hz - 9) * 3.2, -0.005, 11.2, { ry: 0.6, noCast: true });
    /* trailer parking along the south of the trailer yard */
    for (var tp = 0; tp <= 6; tp++) mark(63.9 + tp * 4, 64.1 + tp * 4, 43, 60.5);
    mark(63.9, 88.1, 42.9, 43.1);
    /* visitors' car park */
    var pk = P.parking, pw = (pk.x1 - pk.x0) / pk.places;
    for (var pi = 0; pi <= pk.places; pi++) mark(pk.x0 + pi * pw - 0.08, pk.x0 + pi * pw + 0.08, pk.z0, pk.z0 + 5.4);
    mark(pk.x0, pk.x1, pk.z0 - 0.08, pk.z0 + 0.08);
    /* weighbridge */
    var wb = P.weighbridge;
    k.box(wb.w, 0.14, wb.d, m.steelDark, wb.x, -0.02, wb.z); k.box(0.3, 0.3, wb.d, m.warmGrey, wb.x - wb.w / 2 - 0.15, -0.02, wb.z); k.box(0.3, 0.3, wb.d, m.warmGrey, wb.x + wb.w / 2 + 0.15, -0.02, wb.z);
    for (var wz = -7; wz <= 7; wz += 3.5) k.box(wb.w - 0.3, 0.02, 0.14, m.steel, wb.x, 0.12, wb.z + wz, { noCast: true });
    k.rbox(2.6, 2.7, 3.4, 0.12, m.white, wb.x + 4.4, -0.02, wb.z); k.box(3.0, 0.2, 3.8, m.warmGrey, wb.x + 4.4, 2.68, wb.z); k.box(0.06, 1.0, 2.4, m.dark, wb.x + 3.08, 1.2, wb.z);
    /* gatehouses */
    [[-77.4, 59.6], [70.4, 59.6]].forEach(function (g) { k.rbox(3.2, 2.7, 3.2, 0.12, m.white, g[0], -0.02, g[1]); k.box(3.8, 0.2, 3.8, m.warmGrey, g[0], 2.68, g[1]); k.box(2.2, 1.0, 0.06, m.dark, g[0], 1.2, g[1] + 1.62); });

    /* ---------- hall floors: resin, a little darker towards every wall (stored per corner point) ---------- */
    function floor(h, mat, holes, sides) {
      var pos = [], nor = [], x0, z0, x1, z1;
      for (x0 = h.x0; x0 < h.x1 - 1e-6; x0 += 1) for (z0 = h.z0; z0 < h.z1 - 1e-6; z0 += 1) {
        x1 = Math.min(h.x1, x0 + 1); z1 = Math.min(h.z1, z0 + 1);
        var mx = (x0 + x1) / 2, mz = (z0 + z1) / 2;
        if (holes.some(function (q) { return mx > q.x0 && mx < q.x1 && mz > q.z0 && mz < q.z1; })) continue;
        pos.push(x0, 0, z0, x0, 0, z1, x1, 0, z1, x0, 0, z0, x1, 0, z1, x1, 0, z0); for (var i = 0; i < 6; i++) nor.push(0, 1, 0);
      }
      var g = new T.BufferGeometry(); g.setAttribute('position', new T.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new T.Float32BufferAttribute(nor, 3));
      k.add(g, mat, 0, 0, 0, { noCast: true, shade: function (x, y, z) {
        var d = 1e9;
        if (sides.w) d = Math.min(d, x - h.x0); if (sides.e) d = Math.min(d, h.x1 - x); if (sides.n) d = Math.min(d, z - h.z0); if (sides.s) d = Math.min(d, h.z1 - z);
        holes.forEach(function (q) { d = Math.min(d, Math.hypot(Math.max(q.x0 - x, 0, x - q.x1), Math.max(q.z0 - z, 0, z - q.z1))); });
        return (1 - 0.34 * Math.exp(-Math.max(0, d) / 1.9)) * (h.id === 'cold' ? 0.84 : 1);      // the cold store's floor a little darker, so the pallets stand out
      } });
      if (!holes.length) k.box(h.x1 - h.x0, 0.05, h.z1 - h.z0, mat, (h.x0 + h.x1) / 2, BT, (h.z0 + h.z1) / 2, { noCast: true });
    }
    P.halls.forEach(function (h) {
      var all = { n: 1, e: 1, s: 1, w: 1 };
      floor(h, L.floorFor(h.zone), h.id === 'brine' ? pits : [], h.id === 'reception' ? { n: 1 } : h.id === 'cold' ? { n: 1, s: 1, w: 1 } : h.id === 'dock' ? { n: 1, s: 1, e: 1 } : all);
    });
    /* this page's copy of the brine material, much paler (a pale grey-yellow between the palette's brine and its board):
       at model height the palette's own brine was the one saturated colour beside the amber */
    var paleBrine = m.brine.clone(); paleBrine.name = 'brine, pale (model page)'; paleBrine.color.set(L.palette.brine).lerp(new T.Color(L.palette.board), 0.62);
    /* the basins themselves: tiled sides, pale bottom, the greenish-yellow brine, a steel rim */
    pits.forEach(function (q) {
      var w = q.x1 - q.x0, d = q.z1 - q.z0, mx = (q.x0 + q.x1) / 2, mz = (q.z0 + q.z1) / 2, dark = function (x, y) { return 0.62 + 0.38 * smooth(-0.95, 0, y); };
      k.box(w, 0.04, d, m.floorCheese, mx, -0.99, mz, { noCast: true, shade: function () { return 0.7; } });
      k.box(w, 0.95, 0.12, m.white, mx, -0.95, q.z0 + 0.06, { shade: dark }); k.box(w, 0.95, 0.12, m.white, mx, -0.95, q.z1 - 0.06, { shade: dark });
      k.box(0.12, 0.95, d, m.white, q.x0 + 0.06, -0.95, mz, { shade: dark }); k.box(0.12, 0.95, d, m.white, q.x1 - 0.06, -0.95, mz, { shade: dark });
      k.box(w - 0.24, 0.5, d - 0.24, paleBrine, mx, -0.82, mz, { noCast: true });
      k.box(w + 0.5, 0.16, 0.25, m.steel, mx, 0, q.z0 - 0.125); k.box(w + 0.5, 0.16, 0.25, m.steel, mx, 0, q.z1 + 0.125);
      k.box(0.25, 0.16, d, m.steel, q.x0 - 0.125, 0, mz); k.box(0.25, 0.16, d, m.steel, q.x1 + 0.125, 0, mz);
    });

    /* ---------- walls: white panel, pale brick foot outside, a dark face where the model is cut ---------- */
    function wall(x0, z0, x1, z1, h, o) {
      o = o || {};
      var t = o.t || 0.3, mat = o.mat || m.wall, alongX = z0 === z1, y0 = o.y0 == null ? BT : o.y0;
      var w = alongX ? Math.abs(x1 - x0) + t : t, d = alongX ? t : Math.abs(z1 - z0) + t, mx = (x0 + x1) / 2, mz = (z0 + z1) / 2, split = Math.max(y0, Math.min(h, 2.8));
      /* no flat white wall: darker at the foot, and a tall wall a little darker again towards its top */
      var sh = function (x, y) { return 0.7 + 0.24 * smooth(0, 2.8, y); };
      if (split > y0) k.box(w, split - y0, d, mat, mx, y0, mz, { shade: sh });
      if (h > split) k.box(w, h - split, d, mat, mx, split, mz, { shade: function (x, y) { return 0.94 - 0.1 * smooth(split, h, y); } });
      if (o.cap === 'parapet') k.box(w + 0.24, 0.32, d + 0.24, m.warmGrey, mx, h, mz);
      else if (o.cap === 'under') k.box(w - 0.03, 0.07, d - 0.03, m.cut, mx, h, mz, { noCast: true });   // the cut face of a wall's foot: hidden inside the piece above while that stands
      else if (o.cap !== false) k.box(w + 0.02, 0.07, d + 0.02, m.cut, mx, h, mz, { noCast: true });
      if (o.brick) {
        var off = t / 2 + 0.03, bh = Math.min(1.15, h - 0.2);
        if (alongX) k.box(w + 0.06, bh, 0.08, m.brick, mx, BT, mz + (o.brick === 's' ? off : -off), { uv: [Math.round(w), bh / 0.6], shade: function (x, y) { return 0.8 + 0.2 * smooth(0, 1.1, y); } });
        else k.box(0.08, bh, d + 0.06, m.brick, mx + (o.brick === 'e' ? off : -off), BT, mz, { uv: [Math.round(d), bh / 0.6], shade: function (x, y) { return 0.8 + 0.2 * smooth(0, 1.1, y); } });
      }
    }
    function glassWall(x0, z0, x1, z1, y0, y1, frame) {
      var alongX = z0 === z1, w = alongX ? Math.abs(x1 - x0) : 0.1, d = alongX ? 0.1 : Math.abs(z1 - z0), mx = (x0 + x1) / 2, mz = (z0 + z1) / 2;
      k.box(w, y1 - y0, d, m.glass, mx, y0, mz, { noCast: true });
      if (frame !== false) k.box(alongX ? w + 0.1 : 0.2, 0.14, alongX ? 0.2 : d + 0.1, m.warmGrey, mx, y1, mz);
    }
    var H = {}; P.halls.forEach(function (h) { H[h.id] = h; });
    /* WALLS THAT VANISH. Every outside wall has a foot that always stands (cut low, with the dark cut face)
       and a piece above it, up to the hall's real height and its parapet, that belongs to a wall group
       (model-kit.js: DAIRY.model.cutaway switches a group off when it stands between the camera and the
       floors). up() adds such a piece: from 'low' to 'h', in group 'layer'; ends = how far it runs past its
       two end points (pieces in one line must not overlap, or their faces would flicker). */
    function up(x0, z0, x1, z1, low, h, layer, o) {
      if (!(h > low)) return;
      o = o || {};
      var t = o.t || 0.4, e = o.ends || [t / 2, t / 2], ax = z0 === z1;
      var a = ax ? Math.min(x0, x1) - e[0] + t / 2 : Math.min(z0, z1) - e[0] + t / 2, b = ax ? Math.max(x0, x1) + e[1] - t / 2 : Math.max(z0, z1) + e[1] - t / 2;
      k.layer(layer, function () { wall(ax ? a : x0, ax ? z0 : a, ax ? b : x1, ax ? z1 : b, h, { t: t, y0: low, mat: o.mat, cap: o.top || 'parapet' }); });
    }
    var N = 'wall-north', E = 'wall-east', S = 'wall-south', W = 'wall-west', WF = 'wall-west-far', IN = 'wall-inner', FIRST = [0.2, 0], MID = [0, 0], LAST = [0, 0.2];
    /* north, and the west of the vat hall: the back walls of the opening view */
    wall(-60, -40, 60, -40, CUT, { t: 0.4, cap: 'under', brick: 'n' });
    ['vats', 'press', 'brine', 'ripening'].forEach(function (id, i) { up(H[id].x0, -40, H[id].x1, -40, CUT, H[id].h, N, { ends: i === 0 ? FIRST : i === 3 ? LAST : MID }); });
    wall(-60, -40, -60, -10, CUT, { t: 0.4, cap: 'under', brick: 'w' }); up(-60, -40, -60, -10, CUT, H.vats.h, W, { ends: FIRST });
    /* the west wall of the process hall and the laboratory: its foot is higher (the silo alcoves), and the
       piece above stands only for a camera in the east, so that the silo row stands free in the opening view */
    wall(-60, -10, -60, 25, 3.4, { t: 0.4, cap: 'under', brick: 'w' });
    up(-60, -10, -60, 18, 3.4, H.process.h, WF, { ends: MID }); up(-60, 18, -60, 25, 3.4, H.lab.h, WF, { ends: LAST });
    /* east and south */
    wall(60, -40, 60, 40, CUT, { t: 0.4, cap: 'under', brick: 'e' }); wall(14, 40, 60, 40, CUT, { t: 0.4, cap: 'under', brick: 's' });
    up(60, -40, 60, -10, CUT, H.ripening.h, E, { ends: FIRST }); up(60, -10, 60, 14, CUT, H.carton.h, E, { ends: MID }); up(60, 14, 60, 40, CUT, H.dock.h, E, { ends: LAST });
    up(14, 40, 52, 40, CUT, H.cold.h, S, { ends: FIRST }); up(52, 40, 60, 40, CUT, H.dock.h, S, { ends: LAST });
    /* the three walls on the courtyard */
    wall(-34, -10, 14, -10, CUT, { t: 0.4, cap: 'under', brick: 's' });
    up(-34, -10, -26, -10, CUT, H.vats.h, S, { ends: FIRST }); up(-26, -10, 2, -10, CUT, H.press.h, S, { ends: MID }); up(2, -10, 14, -10, CUT, H.brine.h, S, { ends: LAST });
    wall(-34, -10, -34, 7, CUT, { t: 0.4, cap: 'under', brick: 'e' }); wall(-34, 17, -34, 25, CUT, { t: 0.4, cap: 'under', brick: 'e' });
    up(-34, -10, -34, 7, CUT, H.process.h, E, { ends: FIRST }); up(-34, 17, -34, 18, CUT, H.process.h, E, { ends: MID }); up(-34, 18, -34, 25, CUT, H.lab.h, E, { ends: LAST });
    P.insideWindows.forEach(function (iw) {
      /* the piece of wall that carries the gallery's window onto the process hall: a group of its own, it
         stands in the opening view */
      if (iw.id === 'window-process') {
        wall(iw.x0, 7, iw.x0, 17, CUT, { t: 0.4, cap: 'under', brick: 'e' });
        k.layer('wall-window', function () { wall(iw.x0, 7, iw.x0, 17, iw.y0, { t: 0.4, y0: CUT, cap: false }); glassWall(iw.x0, 7.2, iw.x0, 16.8, iw.y0, iw.y1); wall(iw.x0, 7, iw.x0, 17, iw.y1 + 0.5, { t: 0.4, y0: iw.y1 + 0.14, cap: 'under' }); k.box(0.4, iw.y1 - iw.y0, 0.4, m.wall, iw.x0, iw.y0, 7); k.box(0.4, iw.y1 - iw.y0, 0.4, m.wall, iw.x0, iw.y0, 17); });
        up(iw.x0, 7, iw.x0, 17, iw.y1 + 0.5, H.process.h, E, { ends: MID });
      }
      /* the wall between the changing room and hall A, with the gallery's window: also a group of its own */
      if (iw.id === 'window-highcare') {
        wall(iw.x0, -10, iw.x0, 8, LOW, { cap: 'under', mat: m.panel });
        k.layer('wall-highcare', function () { wall(iw.x0, -10, iw.x0, 8, iw.y0, { y0: LOW, cap: false, mat: m.panel }); glassWall(iw.x0, iw.z0, iw.x0, iw.z1, iw.y0, iw.y1); k.box(0.3, iw.y1 - iw.y0 + 0.14, 2, m.panel, iw.x0, iw.y0, -9); k.box(0.3, iw.y1 - iw.y0 + 0.14, 2, m.panel, iw.x0, iw.y0, 7); k.box(0.32, 0.07, 18.3, m.cut, iw.x0, iw.y1 + 0.14, -1, { noCast: true }); });
      }
      if (iw.id === 'window-lab') {
        wall(-60, 25, iw.x0, 25, 2.5, { cap: 'under', brick: 's' }); wall(iw.x1, 25, -34, 25, 2.5, { cap: 'under', brick: 's' }); wall(iw.x0, 25, iw.x1, 25, iw.y0, { cap: false, brick: 's' }); glassWall(iw.x0, 25, iw.x1, 25, iw.y0, iw.y1);
        up(-60, 25, -34, 25, 2.55, H.lab.h, S, { t: 0.3, ends: [0.15, 0.15] });
      }
    });
    /* the east wing's wall on the courtyard: its foot stays at 3 m, the rest stands only for a camera in the east */
    wall(14, -10, 14, 40, PART, { t: 0.4, cap: 'under', brick: 'w' });
    up(14, -10, 14, 8, PART, H.changing.h, WF, { ends: FIRST }); up(14, 8, 14, 14, PART, H.carton.h, WF, { ends: MID }); up(14, 14, 14, 40, PART, H.cold.h, WF, { ends: LAST });
    /* partitions between halls. Those running north to south stand 3 m high, and drop to the foot when the
       camera looks across them from the east or the west */
    wall(-60, -10, -34, -10, LOW);
    [-26, 2, 20].forEach(function (x) { wall(x, -40, x, -10, LOW, { cap: 'under' }); up(x, -40, x, -10, LOW, PART, IN, { t: 0.3, top: 'cut', ends: [0.15, 0.15] }); });
    wall(14, -10, 60, -10, LOW, { mat: m.panel }); wall(14, 8, 60, 8, LOW, { mat: m.panel }); wall(14, 14, 60, 14, LOW, { mat: m.panel });
    wall(-60, 18, -34, 18, LOW);
    /* glass between the two high-care halls (plan.partitions), strip curtains between the cold store and the dock */
    P.partitions.forEach(function (pt) {
      if (pt.kind === 'glass') { k.box(0.22, 0.35, pt.z1 - pt.z0, m.warmGrey, pt.x0, 0, (pt.z0 + pt.z1) / 2); glassWall(pt.x0, pt.z0, pt.x0, pt.z1, 0.35, 3.2); for (var z = pt.z0; z <= pt.z1; z += 3) k.box(0.16, 3.2, 0.16, m.warmGrey, pt.x0, 0, z); }
      if (pt.kind === 'open') {
        P.aisles.forEach(function (a) { k.box(0.3, 3.5, 1.0, m.panel, pt.x0, 0, a.rack.z0 + 0.6, { shade: M.footShade }); k.box(0.08, 3.0, a.lane.z1 - a.lane.z0 - 0.3, m.glass, pt.x0, 0.25, (a.lane.z0 + a.lane.z1) / 2, { noCast: true }); });
        k.box(0.34, 0.3, pt.z1 - pt.z0, m.warmGrey, pt.x0, 3.4, (pt.z0 + pt.z1) / 2);
      }
    });
    /* hatches: where goods pass a wall */
    P.hatches.forEach(function (ht) {
      var ax = ht.axis !== 'z';
      k.box(ax ? ht.w + 0.3 : 0.5, 1.25, ax ? 0.5 : ht.w + 0.3, m.steel, ht.x, 0.75, ht.z, { shade: null }); k.box(ax ? ht.w : 0.54, 0.95, ax ? 0.54 : ht.w, m.dark, ht.x, 0.9, ht.z, { noCast: true });
    });
    /* doors (plan.doors): a dark steel frame standing 2.1 m (2.7 m for pallets), so that it shows above a
       wall cut low, and a pale leaf with a small window; a wide door for goods is a ribbed roller door */
    P.doors.forEach(function (d) {
      if (d.id === 'door-office') return;                                    // the glazed office has its porch instead
      var ax = d.axis !== 'z', goods = d.kind === 'goods', dh = goods ? 2.7 : 2.1, th = 0.56;
      function piece(len, hgt, thick, mat, off, y, o) { k.box(ax ? len : thick, hgt, ax ? thick : len, mat, d.x + (ax ? off : 0), y, d.z + (ax ? 0 : off), o); }
      piece(0.14, dh + 0.12, th, m.steelDark, -d.w / 2 - 0.07, 0, { shade: null }); piece(0.14, dh + 0.12, th, m.steelDark, d.w / 2 + 0.07, 0, { shade: null }); piece(d.w + 0.28, 0.14, th, m.steelDark, 0, dh, { shade: null });
      piece(d.w, dh, th - 0.12, goods ? m.warmGrey : m.white, 0, 0, { shade: M.footShade });
      if (goods) for (var ry = 0.3; ry < dh; ry += 0.3) piece(d.w, 0.05, th - 0.06, m.steel, 0, ry, { noCast: true, shade: null });
      else piece(0.34, 0.5, th - 0.08, m.dark, d.w / 2 - 0.36, 1.35, { noCast: true, shade: null });
    });
    /* silo alcoves: each silo's outlet and manway stand inside the building, in a steel-lined niche */
    P.machines.filter(function (s) { return s.kind === 'silo'; }).forEach(function (s) {
      var a = s.alcove, d = a.z1 - a.z0;
      k.rbox(a.x1 + 60, a.h, d, 0.08, m.white, (a.x1 - 60) / 2, 0, s.z, { shade: M.footShade });
      k.box(0.06, a.h - 0.5, d - 0.5, m.steelBrushed, a.x1 + 0.03, 0.25, s.z, { shade: M.footShade });
      k.add(new T.CylinderGeometry(0.42, 0.42, 0.1, 20), m.steelDark, a.x1 + 0.08, 1.75, s.z + 0.3, { rz: PI / 2 });
      k.pipe([[a.x1 + 0.1, 0.55, s.z - 0.6], [a.x1 + 0.9, 0.55, s.z - 0.6], [a.x1 + 0.9, 3.05, s.z - 0.6]], 0.12, m.steel, { shade: M.footShade });
      k.rbox(0.3, 0.5, 0.3, 0.05, m.white, a.x1 + 0.5, 0.75, s.z - 0.6);
    });
    /* dock doors: dark shelters outside, the door leaf, the leveller plate */
    P.dockDoors.forEach(function (d) {
      k.box(0.9, 4.0, d.w + 0.9, m.dark, d.x + 0.65, 0.9, d.z); k.box(0.14, d.h, d.w, m.warmGrey, d.x - 0.1, 1.0, d.z, { noCast: true });
      k.box(2.2, 0.08, d.w - 0.5, m.steelDark, d.x - 1.5, 0, d.z, { noCast: true }); k.box(0.45, 1.0, 0.45, m.dark, d.x + 0.4, 0, d.z - d.w / 2 - 0.2); k.box(0.45, 1.0, 0.45, m.dark, d.x + 0.4, 0, d.z + d.w / 2 + 0.2);
    });

    /* ---------- reception canopy: columns, a light roof on a frame, two lanes and their island ---------- */
    var rc = H.reception, ry = rc.h;
    [[-58.6, 25.7], [-35.4, 25.7], [-58.6, 32.5], [-35.4, 32.5], [-58.6, 39.4], [-47, 39.4], [-35.4, 39.4]].forEach(function (c) { k.cyl(0.26, ry, m.steelDark, c[0], 0, c[1], { seg: 12, shade: M.footShade }); k.box(0.9, 0.5, 0.9, m.warmGrey, c[0], 0, c[1]); });
    /* the canopy's roof and its frame belong to the group 'roof': lifted off with the other roofs, so that a
       tanker at a bay is seen whole; the columns, the islands and the lane marks stay */
    k.layer('roof', function () {
    k.box(rc.x1 - rc.x0 + 1.6, 0.22, rc.z1 - rc.z0 + 1.2, m.roof, (rc.x0 + rc.x1) / 2, ry + 0.3, (rc.z0 + rc.z1) / 2 + 0.2, { shade: null }); k.box(rc.x1 - rc.x0 + 1.9, 0.7, 0.16, m.warmGrey, (rc.x0 + rc.x1) / 2, ry - 0.1, rc.z1 + 0.86, { shade: null }); k.box(0.16, 0.7, rc.z1 - rc.z0 + 1.2, m.warmGrey, rc.x0 - 0.88, ry - 0.1, (rc.z0 + rc.z1) / 2 + 0.2, { shade: null }); k.box(0.16, 0.7, rc.z1 - rc.z0 + 1.2, m.warmGrey, rc.x1 + 0.88, ry - 0.1, (rc.z0 + rc.z1) / 2 + 0.2, { shade: null });
    [25.7, 32.5, 39.4].forEach(function (z) { k.box(rc.x1 - rc.x0 + 1.6, 0.45, 0.35, m.warmGrey, (rc.x0 + rc.x1) / 2, ry - 0.15, z); });
    [-60.6, -52.8, -47, -41.2, -33.4].forEach(function (x0) { k.box(0.3, 0.4, rc.z1 - rc.z0 + 1.2, m.warmGrey, x0, ry - 0.1, (rc.z0 + rc.z1) / 2 + 0.2); });
    });
    k.rbox(rc.x1 - rc.x0 - 1.5, 0.22, 1.9, 0.08, m.warmGrey, (rc.x0 + rc.x1) / 2, 0, 32.5); k.rbox(rc.x1 - rc.x0 - 1.5, 0.22, 0.9, 0.08, m.warmGrey, (rc.x0 + rc.x1) / 2, 0, 39.55);
    P.bays.forEach(function (b) { for (var ax = -56; ax <= -38; ax += 9) { k.box(2.4, 0.02, 0.3, m.roadMark, ax, 0.012, b.z, { noCast: true }); k.add(new T.BoxGeometry(1.1, 0.02, 0.3), m.roadMark, ax + 1.25, 0.012, b.z - 0.32, { ry: -0.7, noCast: true }); k.add(new T.BoxGeometry(1.1, 0.02, 0.3), m.roadMark, ax + 1.25, 0.012, b.z + 0.32, { ry: 0.7, noCast: true }); } });

    /* ---------- the glazed office with its wooden fins, and the visitors' galleries ---------- */
    var of = H.office, ow = of.x1 - of.x0, od = of.z1 - of.z0, ox = (of.x0 + of.x1) / 2, oz = (of.z0 + of.z1) / 2;
    k.box(ow - 0.4, 3.35, od - 0.4, m.glassOffice, ox, 0.05, oz, { noCast: true }); k.box(ow + 0.3, 0.4, od + 0.3, m.white, ox, 3.4, oz);
    k.box(ow - 0.4, 3.35, od - 0.4, m.glassOffice, ox, 3.8, oz, { noCast: true }); k.box(ow + 1.4, 0.45, od + 1.4, m.roof, ox, 7.15, oz);
    [-1, 1].forEach(function (s) { k.box(ow + 1.5, 0.3, 0.3, m.warmGrey, ox, 7.6, oz + s * (od / 2 + 0.6)); k.box(0.3, 0.3, od + 1.5, m.warmGrey, ox + s * (ow / 2 + 0.6), 7.6, oz); });
    for (var sl = -7.5; sl <= 7.6; sl += 5) k.rbox(2.6, 0.3, 4.2, 0.08, m.glassOffice, ox + sl, 7.6, oz + 2.2, { noCast: true });
    k.rbox(4.6, 1.3, 2.6, 0.1, m.warmGrey, ox + 4, 7.6, oz - 4); k.rbox(2.4, 0.9, 2.2, 0.1, m.warmGrey, ox - 6, 7.6, oz - 4); k.cyl(0.7, 0.2, m.dark, ox + 4, 8.9, oz - 4, { seg: 16 });
    for (var fx = of.x0 + 0.2; fx <= of.x1 - 0.1; fx += 1.48) { k.box(0.16, 7.1, 0.38, m.wood, fx, 0.05, of.z1 + 0.08); k.box(0.16, 7.1, 0.38, m.wood, fx, 0.05, of.z0 - 0.08); }
    for (var fz = of.z0 + 0.2; fz <= of.z1 - 0.1; fz += 1.48) { k.box(0.38, 7.1, 0.16, m.wood, of.x0 - 0.08, 0.05, fz); k.box(0.38, 7.1, 0.16, m.wood, of.x1 + 0.08, 0.05, fz); }
    k.rbox(7, 3.1, 5, 0.15, m.white, ox - 5, 0.05, oz - 1.5, { noCast: true }); k.rbox(6, 3.0, 4.5, 0.15, m.white, ox + 5.5, 3.85, oz + 1.5, { noCast: true }); k.rbox(3.4, 1.0, 1.2, 0.1, m.wood, ox + 3, 0.05, oz + 4.4, { noCast: true });
    k.box(3.4, 0.25, 2.2, m.white, P.doors[3].x, 3.0, of.z1 + 1.0);                                  // the porch at the office door
    P.galleries.forEach(function (g) {
      var w = g.x1 - g.x0, d = g.z1 - g.z0, gx = (g.x0 + g.x1) / 2, gz = (g.z0 + g.z1) / 2, over = g.id === 'gallery-highcare';
      /* the gallery over the changing room lies on that room's roof: it is part of the group 'roof' (lifted
         off with the roofs, so that the changing room is seen), and needs no column inside the room */
      if (over) { k.layer('roof', function () { k.box(w, 0.2, d, m.glassOffice, gx, g.y, gz, { noCast: true }); k.box(0.2, 0.3, d, m.white, g.x0, g.y - 0.05, gz); k.box(0.2, 0.3, d, m.white, g.x1, g.y - 0.05, gz); glassWall(g.x0, g.z0, g.x0, g.z1, g.y + 0.25, g.y + g.h); glassWall(g.x1, g.z0, g.x1, g.z1, g.y + 0.25, g.y + g.h); }); return; }
      else k.box(w, 0.3, d, m.white, gx, g.y - 0.05, gz);
      if (w >= d) { glassWall(g.x0, g.z0, g.x1, g.z0, g.y + 0.25, g.y + g.h); glassWall(g.x0, g.z1, g.x1, g.z1, g.y + 0.25, g.y + g.h); for (var px = g.x0 + 3; px < g.x1 - 1; px += 6) { k.cyl(0.2, g.y, m.steelDark, px, 0, gz, { seg: 10, shade: M.footShade }); } }
      else { glassWall(g.x0, g.z0, g.x0, g.z1, g.y + 0.25, g.y + g.h); glassWall(g.x1, g.z0, g.x1, g.z1, g.y + 0.25, g.y + g.h); for (var pz = g.z0 + 1.5; pz < g.z1; pz += 6.4) { k.cyl(0.16, g.y, m.steelDark, g.x0 + 0.3, 0, pz, { seg: 10, shade: M.footShade }); k.cyl(0.16, g.y, m.steelDark, g.x1 - 0.3, 0, pz, { seg: 10, shade: M.footShade }); } }
    });

    /* ---------- pipe bridges (plan.pipeBridges) ---------- */
    P.pipeBridges.forEach(function (b) {
      for (var i = 1; i < b.points.length; i++) {
        var a = b.points[i - 1], c = b.points[i], len = Math.hypot(c[0] - a[0], c[1] - a[1]), n = Math.max(1, Math.round(len / 7)), ux = (c[0] - a[0]) / len, uz = (c[1] - a[1]) / len, nx = -uz, nz = ux;
        for (var j = 0; j <= n; j++) { var px = a[0] + (c[0] - a[0]) * j / n, pz = a[1] + (c[1] - a[1]) * j / n; k.cyl(0.16, b.y, m.steelDark, px + nx * b.w / 2, 0, pz + nz * b.w / 2, { seg: 8, shade: M.footShade }); k.cyl(0.16, b.y, m.steelDark, px - nx * b.w / 2, 0, pz - nz * b.w / 2, { seg: 8, shade: M.footShade }); k.bar([px + nx * (b.w / 2 + 0.2), b.y, pz + nz * (b.w / 2 + 0.2)], [px - nx * (b.w / 2 + 0.2), b.y, pz - nz * (b.w / 2 + 0.2)], 0.12, m.steelDark); }
        [-0.42, 0, 0.42].forEach(function (o, q) { k.bar([a[0] + nx * o - ux * 0.2, b.y + 0.3, a[1] + nz * o - uz * 0.2], [c[0] + nx * o + ux * 0.2, b.y + 0.3, c[1] + nz * o + uz * 0.2], q === 1 ? 0.2 : 0.15, m.steel, { seg: 10 }); });
      }
    });

    /* ---------- vehicles (drawn: no read places them) ---------- */
    /* The shapes are in model-kit.js (DAIRY.model.shapes). No still tanker and no still trailer at a bay, on
       the weighbridge or at a dock door: the records decide which vehicles are on the site, and live.js
       draws them with DAIRY.model.tanker() and DAIRY.model.trailer(). What stays is plain scenery: two
       trailers without a cab parked at the east end of the yard's row (the west end is where a trailer
       waits, plan.trailerYard), one tractor unit, and the cars. */
    var Sh = M.shapes, ty = P.trailerYard;
    function car(x, z, ry, mat) { k.group(x, -0.02, z, ry, function () { Sh.car(k, mat); }); }
    [4, 5].forEach(function (i) { k.group(ty.slotX0 + i * ty.slotPitch, -0.02, ty.z, ty.rot, function () { Sh.trailer(k, false); }); });
    k.group(88.5, -0.02, 30, PI / 2, function () { var s = k.shade; k.shade = M.footShade; Sh.cab(k, 0); Sh.wheels(k, [-2.2], 1.05); k.box(3.4, 0.4, 2.0, m.dark, -1.8, 0.75, 0); k.shade = s; });
    [0, 1, 3, 4, 6, 7, 8].forEach(function (i, n) { car(pk.x0 + (i + 0.5) * pw, pk.z0 + 2.6, n % 2 ? PI / 2 : -PI / 2, [m.white, m.warmGrey, m.steelDark, m.wall][n % 4]); });
    car(-8, 30, 0, m.warmGrey);
    /* drawn, not in plan.js: the staff car park south of the cold store, reached from the visitors' gate */
    ground(27, 58.6, 43.5, 61, m.apron, -0.02); ground(11.9, 27.1, 49.6, 55.4, m.apron, -0.02); mark(27.4, 58.2, 43.9, 44.1); mark(27.4, 58.2, 60.4, 60.6);
    for (var sp = 0; sp <= 11; sp++) { mark(27.4 + sp * 2.8 - 0.07, 27.4 + sp * 2.8 + 0.07, 44, 49.2); mark(27.4 + sp * 2.8 - 0.07, 27.4 + sp * 2.8 + 0.07, 55.4, 60.5); }
    var cs = 17; for (var sc = 0; sc < 22; sc++) { cs = (cs * 16807) % 2147483647; if (cs / 2147483647 < 0.3) continue; car(28.8 + (sc % 11) * 2.8, sc < 11 ? 46.7 : 57.9, (cs % 2 ? 1 : -1) * PI / 2, [m.white, m.warmGrey, m.steelDark, m.wall, m.dark][cs % 5]); }

    /* ---------- cooling units beside the cold side, hedges, a few plain model trees ---------- */
    k.shade = M.footShade;
    [[67, -3], [67, 3]].forEach(function (c) { k.box(8.4, 0.3, 3.4, m.warmGrey, c[0], BT, c[1]); k.rbox(8, 2.3, 3, 0.12, m.white, c[0], 0.5, c[1]); for (var f = -2.6; f <= 2.7; f += 2.6) { k.cyl(1.0, 0.16, m.dark, c[0] + f, 2.8, c[1], { seg: 20 }); k.cyl(1.12, 0.22, m.warmGrey, c[0] + f, 2.72, c[1], { seg: 20, open: true }); } [-3.6, 3.6].forEach(function (lx) { k.box(0.25, 0.5, 3, m.steelDark, c[0] + lx, 0, c[1]); }); });
    k.pipe([[62.8, 2.2, 0], [61.4, 2.2, 0], [61.4, 2.2, -8.6], [60.3, 2.2, -8.6]], 0.14, m.steel);
    function hedge(x0, z0, x1, z1) { var w = Math.abs(x1 - x0), d = Math.abs(z1 - z0); k.rbox(Math.max(w, 1.2), 0.7, Math.max(d, 1.2), 0.16, m.warmGrey, (x0 + x1) / 2, BT, (z0 + z1) / 2, { shade: function (x, y) { return 0.74 + 0.26 * smooth(0, 0.9, y); } }); }
    [[-98, -90.5], [-77.5, -34.5], [-23.5, -9], [1, 70.5], [85.5, 94.5]].forEach(function (s) { hedge(s[0], 62.9, s[1], 62.9); });
    hedge(-22, 27, -22, 60.5); hedge(13.2, 41, 13.2, 48.8); hedge(13.2, 56.2, 13.2, 60.5); hedge(26, 41.6, 59.4, 41.6); hedge(-97.5, -54, -97.5, 18); hedge(-95, -56, -84, -56); hedge(-68, -56, 93, -56); hedge(94, -54, 94, 5);
    hedge(-30.5, -6.6, -18, -6.6); hedge(-30.5, -6.6, -30.5, 3.6); hedge(-12, -6.6, 10.5, -6.6); hedge(-12, 3.6, 10.5, 3.6); hedge(-12, -6.6, -12, 3.6); hedge(10.5, -6.6, 10.5, 3.6);
    k.shade = null;

    /* ---------- the roofs (group 'roof': hidden until DAIRY.model.roofs(u) with u below 1) ----------
       Flat roofs inside the parapets of the outside walls. Where a hall is higher than its neighbour, its
       roof carries the piece of wall between the two heights ('skirt': side and the height it starts at).
       Air units on every hall; roof lights only over rooms that are no process room (dock, cartons,
       laboratory): a process room has no window to the outside, not in its roof either. */
    var ROOFS = [
      { id: 'process', skirt: { s: H.lab.h }, units: [[-41, -3], [-41, 9]], stacks: [[-52, 2], [-52, -6], [-52, 10]] },
      { id: 'lab', units: [[-38, 21.5]], lights: [[-52, 21.5], [-46, 21.5]] },
      { id: 'vats', units: [[-50, -17], [-36, -17]], stacks: [[-55, -32.5], [-47.5, -32.5], [-40, -32.5], [-32.5, -32.5]] },
      { id: 'press', skirt: { w: H.vats.h, e: H.brine.h }, units: [[-18, -16], [-6, -16]], stacks: [[-22.5, -36], [-22.5, -31.5]] },
      { id: 'brine', skirt: { s: H.changing.h }, units: [[11, -16]] },
      { id: 'ripening', skirt: { w: H.brine.h, s: H['HALL-A'].h }, units: [[28, -25], [40, -25], [52, -25]], big: true },
      { id: 'changing' },
      { id: 'HALL-A', skirt: { w: H.changing.h }, units: [[28, -1]], duct: [[23, -6], [33, -6]] },
      { id: 'HALL-B', units: [[42, -1], [54, -1]], duct: [[39, -6], [57, -6]] },
      { id: 'carton', skirt: { n: H.changing.h }, lights: [[24, 11], [32, 11], [40, 11], [48, 11]] },
      { id: 'cold', skirt: { n: H.carton.h, e: H.dock.h }, units: [[22, 20], [33, 20], [44, 20]], big: true },
      { id: 'dock', skirt: { n: H.carton.h }, lights: [[56, 20], [56, 27], [56, 34]] }
    ];
    k.layer('roof', function () {
      ROOFS.forEach(function (r) {
        var h = H[r.id], w = h.x1 - h.x0, d = h.z1 - h.z0, cx = (h.x0 + h.x1) / 2, cz = (h.z0 + h.z1) / 2, top = h.h - 0.04, sk = r.skirt || {};
        k.box(w, 0.3, d, m.roof, cx, top - 0.3, cz, { shade: null });
        /* a slightly darker field inside the edge strip, so that a large roof is not one flat white */
        k.box(w - 2.4, 0.02, d - 2.4, m.wall, cx, top, cz, { noCast: true, shade: function () { return 0.93; } });
        [['n', cx, h.z0 + 0.1, w, 0.2], ['s', cx, h.z1 - 0.1, w, 0.2], ['w', h.x0 + 0.1, cz, 0.2, d], ['e', h.x1 - 0.1, cz, 0.2, d]].forEach(function (s) {
          var y0 = sk[s[0]]; if (y0 == null) return;
          k.box(s[3], top - y0, s[4], m.wall, s[1], y0, s[2], { shade: function (x, y) { return 0.94 - 0.08 * smooth(y0, top, y); } });
          k.box(s[3] + 0.14, 0.34, s[4] + 0.14, m.warmGrey, s[1], top - 0.02, s[2], { shade: null });
        });
        (r.units || []).forEach(function (u) {
          var bw = r.big ? 5.2 : 3.4, bd = r.big ? 2.4 : 1.8, bh = r.big ? 1.9 : 1.5;
          k.box(bw + 0.5, 0.18, bd + 0.5, m.warmGrey, u[0], top, u[1], { shade: null }); k.rbox(bw, bh, bd, 0.1, m.white, u[0], top + 0.18, u[1], { shade: function (x, y) { return 0.8 + 0.2 * smooth(top, top + bh, y); } });
          for (var f = -1; f <= 1; f += r.big ? 1 : 2) { k.cyl(bd * 0.36, 0.1, m.dark, u[0] + f * bw * 0.3, top + 0.18 + bh, u[1], { seg: 18, shade: null }); k.cyl(bd * 0.4, 0.14, m.warmGrey, u[0] + f * bw * 0.3, top + 0.14 + bh, u[1], { seg: 18, open: true, shade: null }); }
          k.box(0.5, 0.5, 2.2, m.warmGrey, u[0] - bw * 0.3, top + 0.1, u[1] + bd / 2 + 1.1, { shade: null });      // the duct down into the hall
        });
        (r.stacks || []).forEach(function (s) { k.cyl(0.28, 1.5, m.steel, s[0], top, s[1], { seg: 12, shade: null }); k.cyl(0.42, 0.12, m.steelDark, s[0], top + 1.55, s[1], { seg: 12, shade: null }); k.box(0.9, 0.12, 0.9, m.warmGrey, s[0], top, s[1], { shade: null }); });
        (r.lights || []).forEach(function (q) { k.box(2.9, 0.28, 1.9, m.warmGrey, q[0], top, q[1], { shade: null }); k.rbox(2.6, 0.34, 1.6, 0.14, m.glassOffice, q[0], top + 0.26, q[1], { noCast: true, shade: null }); });
        if (r.duct) { var a = r.duct[0], b = r.duct[1]; k.rbox(b[0] - a[0], 0.6, 0.8, 0.08, m.warmGrey, (a[0] + b[0]) / 2, top + 0.25, a[1], { shade: null }); for (var px = a[0] + 1; px < b[0]; px += 3) k.box(0.2, 0.25, 1.0, m.steelDark, px, top, a[1], { shade: null }); }
      });
    });

    /* ---------- names on the floor and on the plate ---------- */
    /* the names are written to be read from the south: they are one group, which DAIRY.model.cutaway switches
       off while the camera stands in the north (they would read upside down) */
    var names = M.names = new T.Group(); names.name = 'names on the floor'; scene.add(names);
    function label(text, x, z, width, rot, opts) { var t = L.groundText(text.toUpperCase(), width, opts); t.position.set(x, 0.03, z); if (rot) t.rotation.y = rot; t.matrixAutoUpdate = false; t.updateMatrix(); names.add(t); return t; }
    label(H.process.label, -40, 15.2, 10); label(H.lab.label, -48, 21.2, 10); label(H.reception.label, -47, 43.4, 22);
    label(H.vats.label, -52.8, -13.4, 14); label(H.press.label, -12, -13.3, 20); label(H.brine.label, 11, -13.3, 12); label(H.ripening.label, 65.2, -25, 24, PI / 2);
    label(H.changing.label, 15.6, -1, 11, PI / 2); label(H['HALL-A'].label, 28, -8.9, 9); label(H['HALL-B'].label, 54, -8.9, 9); label(H.carton.label, 36.5, 11.25, 7.6);
    label(H.cold.label, 31, 27, 20); label(H.dock.label, 58.3, 30, 10, PI / 2); label(H.office.label, -4, 24.4, 18);
    label('Raw milk silos', -70, 3, 15, PI / 2); label('Tanker yard', -68, 52.5, 14); label('Trailer yard', 77, 39.5, 18); label('Whey', -14, -48.3, 8);
    label(P.site.road.label, -52, 70.8, 26, 0, { color: 'rgba(236,232,224,.95)' });
    P.aisles.forEach(function (a) { var t = L.groundText(a.aisle, a.letter.size, { square: true }); t.position.set(a.letter.x, 0.03, a.letter.z); t.rotation.y = a.letter.rot; t.matrixAutoUpdate = false; t.updateMatrix(); scene.add(t); });
  };
})();
