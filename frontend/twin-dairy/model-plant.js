/* The cut-away model of the new dairy (task 1B): every machine of plan.js at model detail.
   Classic script, adds DAIRY.model.buildPlant(kit). Positions, sizes and ids come from plan.js; the shapes
   are drawn. Nothing here reads a record: what the records drive (silo levels, lit marks, pallets) is made
   in model.js on top of these still pieces. */
(function () {
  'use strict';
  var T = window.THREE, D = window.DAIRY, P = D.plan, L = D.look, M = D.model, PI = Math.PI;

  M.buildPlant = function (k) {
    var m = L.mat, S = m.steelBrushed, st = m.steel, sd = m.steelDark, wh = m.white, dk = m.dark;
    var of = function (kind) { return P.machines.filter(function (x) { return x.kind === kind; }); };
    var seed = 5, rnd = function () { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
    k.shade = M.footShade;
    function hcyl(r, len, mat, x, y, z, axis, o) { o = Object.assign({}, o || {}); if (axis === 'x') o.rz = PI / 2; else o.rx = PI / 2; return k.add(new T.CylinderGeometry(r, r, len, o.seg || 14, 1, !!o.open), mat, x, y, z, o); }
    /* a table or a belt on four legs: top at height h */
    function table(x, z, w, d, h, top) { k.box(w, 0.1, d, top, x, h - 0.1, z); k.box(w - 0.06, 0.16, d - 0.06, sd, x, h - 0.26, z); [-1, 1].forEach(function (a) { [-1, 1].forEach(function (b) { k.box(0.09, h - 0.26, 0.09, sd, x + a * (w / 2 - 0.1), 0, z + b * (d / 2 - 0.1)); }); }); }

    /* ================= raw milk silos, catwalk and stair tower ================= */
    var SI = P.silo, shell = SI.capacityLitres / 1000 / (PI * Math.pow(SI.diameter / 2, 2));      // 200,000 L in a 4 m shell = 15.9 m
    var gauge = M.gauge = { theta: 64 * PI / 180, arc: 26 * PI / 180, y0: SI.base, h: shell, r: SI.diameter / 2 + 0.045 };
    of('silo').forEach(function (s) {
      var r = s.w / 2, y1 = SI.base + shell;
      k.cyl(r * 1.04, SI.base, sd, s.x, 0, s.z, { seg: 40 });
      k.cyl(r, shell, S, s.x, SI.base, s.z, { seg: 48, open: true, uv: [3, 4], shade: function (x, y) { return 0.86 + 0.14 * M.smooth(0, 6, y); } });
      k.cyl(r, s.h - y1 - 0.25, S, s.x, y1, s.z, { seg: 48, r2: 0.75, uv: [8, 1] });
      k.cyl(0.75, 0.25, sd, s.x, s.h - 0.25, s.z, { seg: 20 }); k.cyl(0.2, 0.7, st, s.x + 0.9, s.h - 0.7, s.z + 0.6, { seg: 10 });
      for (var y = SI.base + 2.65; y < y1 - 0.4; y += 2.65) k.cyl(r + 0.03, 0.1, st, s.x, y, s.z, { seg: 48, open: true });
      /* the level gauge: a dark strip on the side towards the picture; the white level is drawn from the read */
      k.add(new T.CylinderGeometry(gauge.r - 0.02, gauge.r - 0.02, shell, 8, 1, true, gauge.theta - gauge.arc / 2 - 0.05, gauge.arc + 0.1), dk, s.x, SI.base + shell / 2, s.z, { noCast: true, shade: null });
      k.pipe([[-66 + 0.42, 6.8, s.z], [s.x - r + 0.1, 6.8, s.z]], 0.14, st);
    });
    var cw = P.catwalk;
    k.box(cw.w, 0.14, cw.z1 - cw.z0, sd, cw.x, cw.y - 0.14, (cw.z0 + cw.z1) / 2);
    [-1, 1].forEach(function (a) { k.box(0.1, 0.1, cw.z1 - cw.z0, sd, cw.x + a * cw.w / 2, cw.y + 1.05, (cw.z0 + cw.z1) / 2); k.box(0.07, 0.07, cw.z1 - cw.z0, sd, cw.x + a * cw.w / 2, cw.y + 0.5, (cw.z0 + cw.z1) / 2); for (var z = cw.z0; z <= cw.z1 + 0.01; z += 2.23) k.box(0.09, 1.1, 0.09, sd, cw.x + a * cw.w / 2, cw.y, z); });
    var stw = cw.stair, flights = 6, rise = cw.y / flights, run = stw.d - 1.0, tilt = Math.atan2(rise, run);
    [-1, 1].forEach(function (a) { [-1, 1].forEach(function (b) { k.box(0.2, cw.y + 1.1, 0.2, sd, stw.x + a * stw.w / 2, 0, stw.z + b * stw.d / 2); }); });
    for (var f = 0; f < flights; f++) {
      var up = f % 2 === 0;
      k.add(new T.BoxGeometry(0.7, 0.14, Math.hypot(rise, run)), sd, stw.x + (up ? -0.4 : 0.4), rise * (f + 0.5), stw.z, { rx: up ? tilt : -tilt });
      k.box(stw.w, 0.12, 0.6, sd, stw.x, rise * (f + 1) - 0.12, stw.z + (up ? -1 : 1) * (stw.d / 2 - 0.3));
      k.box(stw.w + 0.2, 0.1, 0.1, sd, stw.x, rise * (f + 1) + 1.0, stw.z + stw.d / 2); k.box(stw.w + 0.2, 0.1, 0.1, sd, stw.x, rise * (f + 1) + 1.0, stw.z - stw.d / 2);
    }
    k.box(cw.w, 0.14, stw.z - stw.d / 2 - cw.z1, sd, cw.x, cw.y - 0.14, (cw.z1 + stw.z - stw.d / 2) / 2);

    /* ================= reception: one intake skid per bay ================= */
    of('intake').forEach(function (s) {
      k.group(s.x, 0, s.z, s.rot, function () {
        k.box(s.w, 0.14, s.d, sd, 0, 0.1, 0);
        k.tank(0.34, 1.75, -1.35, 0, { base: 0.3, seg: 16 }); hcyl(0.2, 0.7, wh, -0.45, 0.6, 0, 'x'); k.rbox(0.36, 0.5, 0.4, 0.05, S, 0.05, 0.3, 0);
        hcyl(0.17, 0.75, S, 0.75, 0.62, 0, 'x'); k.rbox(0.32, 0.36, 0.32, 0.05, wh, 1.3, 0.95, 0); k.rbox(0.4, 1.25, 0.42, 0.05, wh, 1.75, 0.2, 0.2); k.box(0.3, 0.25, 0.03, dk, 1.75, 1.05, 0.42, { noCast: true });
        k.pipe([[-1.0, 0.62, 0], [1.6, 0.62, 0]], 0.09, st); k.add(new T.TorusGeometry(0.5, 0.1, 6, 18), dk, 0.4, 0.22, 0.95, { rx: PI / 2 });
      });
    });
    k.pipe([[-49, 0.62, 25.8], [-57, 0.62, 25.6], [-57, 6.8, 25.4]], 0.11, st);
    k.pipe([[-49, 0.62, 32.5], [-58.2, 0.62, 32.5], [-58.2, 5.9, 32.5], [-58.2, 5.9, 26.2], [-57.3, 6.8, 25.4]], 0.11, st);

    /* ================= process hall: pasteuriser skids, separators, cleaning station, pipes ================= */
    of('pasteuriser').forEach(function (p) {
      k.group(p.x, 0, p.z, p.rot, function () {
        k.box(p.d, 0.16, p.w, sd, 0, 0.12, 0); [-2.6, 0, 2.6].forEach(function (lx) { [-1.5, 1.5].forEach(function (lz) { k.box(0.2, 0.12, 0.2, sd, lx, 0, lz); }); });
        k.tank(0.62, 2.25, -2.25, -0.95, { base: 0.6, legs: 3, seg: 20 });                                  // balance tank
        hcyl(0.2, 0.75, wh, -1.2, 0.62, -1.05, 'x'); k.rbox(0.4, 0.45, 0.42, 0.05, S, -0.75, 0.34, -1.05);    // feed pump
        k.box(0.16, 2.0, 1.15, sd, -0.25, 0.28, -0.95); k.box(0.16, 2.0, 1.15, sd, 2.0, 0.28, -0.95);         // plate heat exchanger: frame plates
        k.box(2.09, 1.45, 0.86, S, 0.875, 0.72, -0.95, { uv: [16, 1] });                                     //   the pack of plates
        [[0.5, -0.5], [0.5, 0.5], [2.35, -0.5], [2.35, 0.5]].forEach(function (b) { k.bar([-0.4, b[0], -0.95 + b[1]], [2.15, b[0], -0.95 + b[1]], 0.05, st); });
        [0.75, 1.95].forEach(function (y) { hcyl(0.11, 0.3, st, -0.45, y, -0.65, 'x'); hcyl(0.11, 0.3, st, -0.45, y, -1.25, 'x'); });
        k.rbox(3.7, 0.42, 1.3, 0.12, wh, 0.45, 1.86, 0.95); k.box(3.7, 1.35, 0.06, wh, 0.45, 0.5, 1.58);       // the hood over the holding tube
        for (var i = 0; i < 4; i++) [0.62, 1.1].forEach(function (lz) { k.bar([-1.25, 0.56 + i * 0.31, lz], [2.15, 0.56 + i * 0.31, lz], 0.11, st, { seg: 10 }); });
        k.box(0.14, 1.4, 0.85, st, -1.3, 0.42, 0.86); k.box(0.14, 1.4, 0.85, st, 2.2, 0.42, 0.86);
        k.rbox(0.55, 1.9, 1.0, 0.06, wh, 2.66, 0.28, -1.1); k.box(0.04, 0.5, 0.62, dk, 2.37, 1.42, -1.1, { noCast: true, shade: null });   // control panel
        k.cyl(0.16, 0.55, sd, 2.6, 1.55, 0.25, { seg: 10 }); k.cyl(0.1, 0.5, st, 2.6, 1.05, 0.25, { seg: 8 });                               // divert valve
        k.pipe([[-1.63, 0.62, -0.95], [-1.55, 0.62, -1.05]], 0.08, st); k.pipe([[-0.45, 1.95, -0.65], [-0.75, 1.95, -0.65], [-0.75, 1.95, 0.62], [-1.25, 1.95, 0.62]], 0.08, st);
        k.pipe([[2.15, 0.56, 1.1], [2.6, 0.56, 1.1], [2.6, 1.05, 0.25]], 0.08, st); k.pipe([[2.6, 2.1, 0.25], [2.6, 3.4, 0.25], [2.6, 3.4, 4.8]], 0.1, st);
      });
      k.pipe([[-57.5, 3.05, p.z + 2.25], [p.x - 0.95, 3.05, p.z + 2.25], [p.x - 0.95, 2.25, p.z + 2.25]], 0.11, st);
    });
    k.pipe([[-57.5, 3.05, -9.2], [-57.5, 3.05, 17]], 0.15, st, { seg: 10 }); for (var hz = -8; hz <= 16; hz += 4.8) k.box(0.14, 3.0, 0.14, sd, -57.9, 0, hz);
    of('separator').forEach(function (s) {
      var r = s.w / 2 * 0.78;
      k.cyl(r * 1.05, 0.5, sd, s.x, 0, s.z, { seg: 20 }); k.cyl(r, 0.8, S, s.x, 0.5, s.z, { seg: 24, uv: [3, 1] }); k.cyl(r, 0.5, S, s.x, 1.3, s.z, { seg: 24, r2: 0.22 }); k.cyl(0.13, 0.35, st, s.x, 1.78, s.z, { seg: 10 });
      hcyl(0.3, 0.9, wh, s.x + r + 0.35, 0.55, s.z, 'x'); k.box(1.0, 0.2, 0.7, sd, s.x + r + 0.3, 0, s.z);
      k.pipe([[s.x, 2.1, s.z], [s.x, 3.4, s.z], [s.x + 1.3, 3.4, s.z]], 0.09, st);
    });
    k.pipe([[-45.2, 3.4, 14.2], [-45.2, 3.4, -9.4], [-45.2, 4.95, -11.2], [-45.2, 4.95, -27]], 0.14, st, { seg: 10 }); [10, 2, -6].forEach(function (z) { k.box(0.14, 3.3, 0.14, sd, -44.9, 0, z + 1.2); });
    var cip = P.machine('CIP-1');
    k.box(cip.w, 0.14, cip.d, sd, cip.x, 0.1, cip.z);
    for (var ci = 0; ci < cip.tanks; ci++) k.tank(0.82, cip.h, cip.x - 3 + ci * 1.9, cip.z + 0.3, { base: 0.7, legs: 3, seg: 22 });
    k.pipe([[cip.x - 3.6, 0.6, cip.z - 0.95], [cip.x + 2.9, 0.6, cip.z - 0.95]], 0.1, st); hcyl(0.22, 0.75, wh, cip.x + 3.3, 0.62, cip.z - 0.8, 'x'); k.rbox(0.5, 1.8, 0.9, 0.06, wh, cip.x + 3.6, 0.24, cip.z + 0.55); k.box(0.04, 0.45, 0.5, dk, cip.x + 3.33, 1.4, cip.z + 0.55, { noCast: true, shade: null });
    /* the valve cluster on the north wall, where the pasteurised milk is sent to a vat and the cleaning
       circuits are switched: rows of pipes on a frame, a white valve head on every crossing (drawn) */
    k.box(5.4, 0.12, 1.3, sd, -39, 0.06, -8.7); [-41.6, -39, -36.4].forEach(function (x) { k.box(0.1, 2.2, 0.1, sd, x, 0.1, -9.25); k.box(0.1, 2.2, 0.1, sd, x, 0.1, -8.15); });
    [0.7, 1.25, 1.8].forEach(function (y) { k.bar([-41.7, y, -8.7], [-36.3, y, -8.7], 0.085, st, { seg: 10 }); });
    for (var vx = -41.2; vx <= -36.7; vx += 0.75) { k.bar([vx, 0.6, -8.7], [vx, 1.9, -8.7], 0.06, st); k.cyl(0.13, 0.34, wh, vx, 1.9, -8.7, { seg: 10 }); }
    k.pipe([[-41.7, 1.8, -8.7], [-42.4, 1.8, -8.7], [-42.4, 3.4, -8.7], [-45.2, 3.4, -8.7]], 0.09, st);
    /* laboratory: benches, cabinets */
    k.box(18, 0.86, 0.75, wh, -49.5, 0, 18.7); k.box(18.1, 0.06, 0.8, st, -49.5, 0.86, 18.7); k.box(0.75, 0.86, 4.2, wh, -59.3, 0, 21.4); k.box(0.8, 0.06, 4.2, st, -59.3, 0.86, 21.4);
    [-57, -54.2, -51.5, -47.6, -44.4, -42].forEach(function (x, i) { k.rbox(0.9 + (i % 2) * 0.5, 0.45 + (i % 3) * 0.18, 0.5, 0.05, i % 2 ? wh : m.warmGrey, x, 0.92, 18.7); });
    k.rbox(1.6, 2.1, 0.8, 0.06, wh, -38.6, 0, 18.75); k.rbox(1.2, 1.9, 0.8, 0.06, S, -36.6, 0, 18.75); k.rbox(4.6, 0.9, 1.2, 0.05, wh, -38, 0, 22.2); k.box(4.7, 0.06, 1.25, st, -38, 0.9, 22.2);

    /* ================= cheese vats: eight enclosed horizontal vats, the shared walkway ================= */
    var V = P.vat, vr = V.diameter / 2, vy = 0.9 + vr, shellLen = V.length - 0.7;
    of('vat').forEach(function (v) {
      k.group(v.x, 0, v.z, v.rot, function () {
        /* an enclosed HORIZONTAL cylinder: a long shell with plate seams, shallow dished ends, two saddles */
        k.add(new T.CylinderGeometry(vr, vr, shellLen, 40, 1, true), S, 0, vy, 0, { rz: PI / 2, uv: [7, 3] });
        k.dome(vr, 0.35, S, shellLen / 2, vy, 0, { rz: -PI / 2, seg: 40 }); k.dome(vr, 0.35, S, -shellLen / 2, vy, 0, { rz: PI / 2, seg: 40 });
        [-1.6, -0.8, 0, 0.8, 1.6].forEach(function (lx) { k.add(new T.CylinderGeometry(vr + 0.035, vr + 0.035, 0.11, 40, 1, true), st, lx, vy, 0, { rz: PI / 2 }); });
        [-1.4, 1.4].forEach(function (lx) { k.box(0.34, 1.55, 2.5, sd, lx, 0, 0); k.box(0.6, 0.12, 2.9, sd, lx, 0, 0); });
        k.box(shellLen - 0.6, 0.07, 0.5, sd, 0, vy + vr - 0.02, 0);                                                                    // the service strip along the top
        k.cyl(0.2, 0.14, st, 0.7, vy + vr - 0.03, 0, { seg: 12 }); k.cyl(0.16, 0.3, st, -0.9, vy + vr - 0.05, 0, { seg: 10 });
        /* the manhole is in the end that faces the walkway, at the walkway's height */
        k.add(new T.CylinderGeometry(0.56, 0.56, 0.1, 24), sd, V.length / 2 - 0.02, vy + 0.25, 0, { rz: PI / 2 }); k.add(new T.CylinderGeometry(0.46, 0.46, 0.1, 24), st, V.length / 2 + 0.03, vy + 0.25, 0, { rz: PI / 2 });
        hcyl(0.24, 0.6, sd, -V.length / 2 - 0.3, vy, 0, 'x'); k.rbox(0.4, 0.6, 0.6, 0.06, sd, -V.length / 2 - 0.1, vy - 0.75, 0);       // agitator drive
        k.rbox(0.28, 1.0, 0.8, 0.05, wh, V.length / 2 + 0.25, vy + 0.15, 1.15); k.box(0.04, 0.4, 0.5, dk, V.length / 2 + 0.41, vy + 0.55, 1.15, { noCast: true, shade: null });
        k.box(1.85, 0.14, 2.2, sd, V.length / 2 + 0.9, P.vatWalkway.y - 0.14, 0);                                                     // the step from the walkway to the vat
        k.cyl(0.14, 0.95, st, 1.5, 0, 0, { seg: 10 }); k.pipe([[0.7, 4.95, 0], [0.7, vy + vr + 0.05, 0]], 0.09, st);
      });
      k.pipe([[v.x, 4.95, -27], [v.x, 4.95, v.z + (v.row === 'north' ? 0.7 : -0.7)]], 0.09, st);
    });
    k.pipe([[-56, 4.95, -27], [-31.5, 4.95, -27]], 0.14, st, { seg: 10 });
    var vw = P.vatWalkway, vwz = (vw.z0 + vw.z1) / 2;
    k.box(vw.x1 - vw.x0, 0.14, vw.z1 - vw.z0, sd, (vw.x0 + vw.x1) / 2, vw.y - 0.14, vwz);
    for (var wx = vw.x0 + 0.5; wx <= vw.x1; wx += 3.55) { k.box(0.14, vw.y - 0.14, 0.14, sd, wx, 0, vw.z0 + 0.15); k.box(0.14, vw.y - 0.14, 0.14, sd, wx, 0, vw.z1 - 0.15); k.box(0.09, 1.05, 0.09, sd, wx, vw.y, vw.z0 + 0.05); k.box(0.09, 1.05, 0.09, sd, wx, vw.y, vw.z1 - 0.05); k.box(0.12, 2.3, 0.12, sd, wx, vw.y, vwz, { noCast: true }); }
    k.box(vw.x1 - vw.x0, 0.1, 0.1, sd, (vw.x0 + vw.x1) / 2, vw.y + 1.05, vw.z0 + 0.05); k.box(vw.x1 - vw.x0, 0.1, 0.1, sd, (vw.x0 + vw.x1) / 2, vw.y + 1.05, vw.z1 - 0.05);
    for (var stp = 0; stp < 8; stp++) k.box(0.36, 0.1, vw.stair.d, sd, vw.x1 + 0.18 + stp * 0.34, vw.y - 0.2 - stp * 0.31, vwz);
    k.pipe([[-55, 3.2, -38.6], [-24.2, 3.2, -38.6], [-24.2, 3.2, -36], [-23.9, 3.2, -36]], 0.12, st); of('vat').filter(function (v) { return v.row === 'north'; }).forEach(function (v) { k.pipe([[v.x, 1.6, -35.6], [v.x, 3.2, -36.4], [v.x, 3.2, -38.6]], 0.09, st); });

    /* ================= draining and pressing ================= */
    of('buffer').forEach(function (b) { k.tank(b.w / 2, b.h - 0.5, b.x, b.z, { base: 1.1, legs: 4, ring: 1.55, seg: 32 }); k.cyl(0.3, 0.75, wh, b.x, b.h - 0.75, b.z, { seg: 14 }); });
    of('drain').forEach(function (c) {
      var r = c.w / 2;
      k.rbox(1.6, 1.25, 1.6, 0.08, S, c.x, 0, c.z); k.cyl(r, c.h - 2.0, S, c.x, 1.25, c.z, { seg: 22, uv: [3, 5], open: true }); k.cyl(r + 0.03, 1.5, sd, c.x, 1.5, c.z, { seg: 22, open: true });
      k.cyl(r, 0.6, S, c.x, c.h - 0.75, c.z, { seg: 22, r2: 0.2 }); k.cyl(r + 0.03, 0.09, st, c.x, 4.6, c.z, { seg: 22, open: true });
      k.pipe([[c.x, 7.75, c.z], [c.x, c.h - 0.2, c.z]], 0.09, st);
    });
    k.pipe([[-22.5, 6.3, -33.7], [-22.5, 7.75, -33.9], [-22.5, 7.75, -35.5], [-6, 7.75, -35.5]], 0.13, st, { seg: 10 });
    k.box(15.6, 0.14, 1.1, sd, -12, 3.5, -33.9); k.box(15.6, 0.14, 1.0, sd, -12, 3.5, -37.1); k.box(15.6, 0.1, 0.1, sd, -12, 4.7, -33.4);
    for (var dx = -19.6; dx <= -4.3; dx += 2.55) { k.box(0.14, 3.5, 0.14, sd, dx, 0, -33.5); k.box(0.14, 3.5, 0.14, sd, dx, 0, -37.5); k.box(0.09, 1.1, 0.09, sd, dx, 3.64, -33.4); }
    for (var ls = 0; ls < 10; ls++) k.box(0.9, 0.1, 0.34, sd, -3.8 + 0.0, 3.4 - ls * 0.36, -33.2 + ls * 0.3);
    k.pipe([[-18.6, 0.8, -37], [-14, 0.8, -37], [-14, 6.8, -38.6], [-14, 6.8, -40]], 0.13, st, { seg: 10 });
    /* conveyors: the filling line under the columns and the mould loop (plan.mouldLoop), moulds on them */
    function conveyor(pts, w, y, load) {
      for (var i = 1; i < pts.length; i++) {
        var a = pts[i - 1], b = pts[i], len = Math.hypot(b[0] - a[0], b[1] - a[1]), ry = Math.atan2(-(b[1] - a[1]), b[0] - a[0]), cx = (a[0] + b[0]) / 2, cz = (a[1] + b[1]) / 2;
        k.add(new T.BoxGeometry(len + w, 0.1, w), m.belt, cx, y - 0.05, cz, { ry: ry }); k.add(new T.BoxGeometry(len + w, 0.2, w + 0.12), sd, cx, y - 0.2, cz, { ry: ry });
        for (var s = 0.6; s < len; s += 2.4) { var px = a[0] + (b[0] - a[0]) * s / len, pz = a[1] + (b[1] - a[1]) * s / len; k.box(0.12, y - 0.3, w * 0.8, sd, px, 0, pz, { ry: ry }); }
        if (load) for (var q = 0.7; q < len - 0.3; q += 1.35) k.add(new T.RoundedBoxGeometry(0.85, 0.3, 0.6, 1, 0.06), load, a[0] + (b[0] - a[0]) * q / len, y + 0.15, a[1] + (b[1] - a[1]) * q / len, { ry: ry });
      }
    }
    var ml = P.mouldLoop;
    conveyor([[-4.6, -34.1], [-21, -34.1], [-21, -31.5]], ml.w, ml.y, wh); conveyor(ml.points, ml.w, ml.y, wh); conveyor(ml.outfeed.concat([[3.5, -27]]), ml.w, ml.y, m.cheese);
    of('press').forEach(function (q) {
      [-1, 1].forEach(function (a) { [-1, 1].forEach(function (b) { k.box(0.28, q.h - 0.7, 0.28, S, q.x + a * (q.w / 2 - 0.2), 0, q.z + b * (q.d / 2 - 0.2)); }); });
      k.rbox(q.w, 0.75, q.d, 0.1, S, q.x, q.h - 0.75, q.z, { uv: [3, 1] });
      for (var i = 0; i < 5; i++) { k.cyl(0.15, 1.15, st, q.x - 1.4 + i * 0.7, 1.5, q.z, { seg: 10 }); k.box(0.6, 0.1, 0.95, sd, q.x - 1.4 + i * 0.7, 1.42, q.z); }
      k.rbox(0.3, 0.9, 0.7, 0.05, wh, q.x + q.w / 2 + 0.05, 1.0, q.z + q.d / 2 - 0.2);
    });
    var mwm = P.machine('MOULD-WASH-1');
    k.box(mwm.w - 0.4, 0.55, mwm.d - 0.3, sd, mwm.x, 0, mwm.z); k.rbox(mwm.w, mwm.h - 0.55, mwm.d, 0.14, S, mwm.x, 0.55, mwm.z, { uv: [4, 1] });
    [-1, 1].forEach(function (a) { k.box(0.06, 0.55, 1.25, dk, mwm.x + a * mwm.w / 2, 0.75, mwm.z, { noCast: true, shade: null }); }); k.cyl(0.26, 1.3, st, mwm.x + 1.2, mwm.h - 0.05, mwm.z, { seg: 12 }); k.box(1.6, 0.6, 0.05, dk, mwm.x - 0.6, 1.35, mwm.z + mwm.d / 2, { noCast: true, shade: null });

    /* ================= brine hall: cages of cheese in the basins, the hoist ================= */
    of('brine').forEach(function (b, bi) {
      for (var z = b.z - b.d / 2 + 1.35; z < b.z + b.d / 2 - 1; z += 2.05) [-1.45, 1.45].forEach(function (dx) {
        if (rnd() < (bi ? 0.38 : 0.12)) return;
        k.box(2.6, 0.07, 0.07, sd, b.x + dx, -0.3, z - 0.82, { noCast: true }); k.box(2.6, 0.07, 0.07, sd, b.x + dx, -0.3, z + 0.82, { noCast: true }); k.box(0.07, 0.07, 1.7, sd, b.x + dx - 1.3, -0.3, z, { noCast: true }); k.box(0.07, 0.07, 1.7, sd, b.x + dx + 1.3, -0.3, z, { noCast: true });
        for (var i = 0; i < 4; i++) for (var j = 0; j < 3; j++) k.box(0.52, 0.14, 0.42, m.cheese, b.x + dx - 0.9 + i * 0.6, -0.4, z - 0.5 + j * 0.5, { noCast: true, shade: null });
      });
    });
    var bh = P.brineHoist;
    bh.rails.forEach(function (r) { k.box(0.3, 0.4, r.z1 - r.z0, sd, r.x, bh.y - 0.2, (r.z0 + r.z1) / 2); for (var z = r.z0 + 0.3; z <= r.z1; z += (r.z1 - r.z0 - 0.6) / 3) k.box(0.28, bh.y - 0.2, 0.28, sd, r.x, 0, z); });
    k.box(bh.beam.x1 - bh.beam.x0 + 0.5, 0.5, 0.5, m.warmGrey, (bh.beam.x0 + bh.beam.x1) / 2, bh.y + 0.2, bh.beam.z); k.rbox(1.3, 0.55, 1.0, 0.08, wh, 15, bh.y - 0.4, bh.beam.z);
    [[-1.2, -0.75], [1.2, -0.75], [-1.2, 0.75], [1.2, 0.75]].forEach(function (c) { k.bar([15 + c[0] * 0.3, bh.y - 0.4, bh.beam.z + c[1] * 0.3], [15 + c[0], 2.9, bh.beam.z + c[1]], 0.045, sd); k.box(0.08, 1.5, 0.08, sd, 15 + c[0], 1.4, bh.beam.z + c[1]); });
    k.box(2.6, 0.08, 1.7, sd, 15, 1.4, bh.beam.z); k.box(2.6, 0.08, 0.08, sd, 15, 2.85, bh.beam.z - 0.75); k.box(2.6, 0.08, 0.08, sd, 15, 2.85, bh.beam.z + 0.75);
    for (var hl = 0; hl < 3; hl++) for (var hi = 0; hi < 4; hi++) for (var hj = 0; hj < 3; hj++) k.box(0.52, 0.14, 0.42, m.cheese, 15 - 0.9 + hi * 0.6, 1.5 + hl * 0.42, bh.beam.z - 0.5 + hj * 0.5);

    /* ================= ripening store: the steel of eight double rows of high racks ================= */
    var R = P.ripening;
    of('riperack').forEach(function (r) {
      var len = R.z1 - R.z0;
      for (var i = 0; i <= 12; i++) [-1.3, 0, 1.3].forEach(function (dx) { k.box(0.12, r.h, 0.12, sd, r.x + dx, 0, R.z0 + len * i / 12); });
      for (var l = 0; l < R.levels; l++) [-1.3, 0, 1.3].forEach(function (dx) { k.box(0.1, 0.12, len, sd, r.x + dx, R.levelBase + R.levelPitch * l - 0.14, (R.z0 + R.z1) / 2, { noCast: true }); });
      for (var j = 0; j <= 4; j++) k.box(R.rowWidth + 0.12, 0.12, 0.12, sd, r.x, r.h - 0.12, R.z0 + len * j / 4);
    });
    /* in the south headland: two pallets of bagged blocks in crates, waiting at the block hatches (drawn) */
    P.hatches.filter(function (ht) { return ht.id.indexOf('hatch-blocks') === 0; }).forEach(function (ht) {
      [-0.75, 0.75].forEach(function (dx) { k.box(1.2, 0.15, 0.8, m.plasticPallet, ht.x + dx, 0, -12.6); k.rbox(1.12, 1.1, 0.74, 0.05, m.crate, ht.x + dx, 0.15, -12.6); k.box(1.0, 0.06, 0.62, m.cheese, ht.x + dx, 1.25, -12.6, { noCast: true, shade: null }); });
    });

    /* ================= high care: the changing room and five lines ================= */
    var bn = P.changing.bench;
    k.box(bn.w, bn.h, bn.d, wh, bn.x, 0, bn.z); k.box(bn.w, 0.05, bn.d + 0.1, st, bn.x, bn.h, bn.z);
    /* north of the bench, the street side: the door from the courtyard (plan.doors), lockers, a shoe rack.
       South of it, the clean side: the hand-wash trough, the boot washer, clean coats, the door into hall A. */
    k.box(1.5, 0.02, 1.6, dk, 15.0, 0.004, P.door('door-changing-in').z, { noCast: true, shade: null });                              // the mat at the door from the courtyard
    [0.9, 2.6, 4.3].forEach(function (z) { k.cyl(0.05, 0.3, st, 14.5, 0.9, z, { seg: 8 }); });                                                // taps over the hand-wash trough
    k.rbox(4.4, 1.9, 0.6, 0.05, wh, 17.1, 0, -9.45); k.rbox(0.6, 1.9, 4.6, 0.05, wh, 19.5, 0, -5.4); k.box(0.5, 0.45, 2.2, wh, 14.65, 0, -8.2);
    k.rbox(0.55, 0.9, 2.6, 0.05, S, 14.65, 0, 2.6); k.box(0.1, 0.5, 2.6, st, 14.42, 0.95, 2.6, { noCast: true }); k.rbox(1.0, 1.1, 1.6, 0.06, S, 17.2, 0, 5.6); k.rbox(0.6, 1.9, 2.2, 0.05, wh, 19.5, 0, 6.6);
    Object.keys(P.lines).forEach(function (id) {
      var ln = P.lines[id];
      k.box(0.26, 0.012, ln.z1 - ln.z0 - 1, sd, ln.x + 1.75, 0.004, (ln.z0 + ln.z1) / 2, { noCast: true, shade: null });       // the floor drain along the line
      k.box(1.2, 0.15, 0.8, m.plasticPallet, ln.x - 1.9, 0, -7.2); k.rbox(1.1, 0.75, 0.72, 0.05, m.crate, ln.x - 1.9, 0.15, -7.2);
      ln.parts.forEach(function (p) {
        var x = p.x, z = p.z;
        if (p.kind === 'infeed') { table(x, z, p.w, p.d, p.h, S); k.rbox(0.9, 0.22, 0.5, 0.04, m.cheese, x, p.h, z - 0.3); k.rbox(0.9, 0.22, 0.5, 0.04, m.cheese, x, p.h, z + 0.32); }
        else if (p.kind === 'slicer') {
          k.rbox(p.w * 0.8, 0.85, p.d, 0.08, S, x, 0.12, z, { uv: [2, 1] }); [-1, 1].forEach(function (a) { [-1, 1].forEach(function (b) { k.box(0.16, 0.12, 0.16, sd, x + a * 0.7, 0, z + b * 1.2); }); });
          k.rbox(p.w, 1.12, p.d * 0.64, 0.18, wh, x, 0.97, z - 0.3); k.box(p.w + 0.03, 0.46, p.d * 0.4, dk, x, 1.3, z - 0.3, { noCast: true, shade: null });
          k.add(new T.BoxGeometry(0.75, 0.08, 1.2), S, x, 1.25, z + 1.15, { rx: 0.35 }); k.rbox(0.12, 0.6, 0.5, 0.03, dk, x + p.w / 2 + 0.22, 1.3, z + 0.9); k.box(0.08, 1.3, 0.08, sd, x + p.w / 2 + 0.22, 0, z + 0.9);
        } else if (p.kind === 'grater') {
          k.rbox(p.w * 0.82, 1.0, p.d * 0.85, 0.08, S, x, 0.12, z, { uv: [2, 1] }); k.cyl(0.36, 0.95, S, x, 1.12, z - 0.35, { r2: 0.98, seg: 22 }); k.cyl(1.0, 0.08, st, x, 2.04, z - 0.35, { seg: 22, open: true });
          hcyl(0.3, 0.8, wh, x + 0.95, 0.75, z + 0.7, 'x'); k.add(new T.BoxGeometry(0.7, 0.08, 1.1), S, x, 1.0, z + 1.35, { rx: 0.3 }); k.rbox(0.12, 0.6, 0.5, 0.03, dk, x + p.w / 2 + 0.22, 1.3, z + 0.9); k.box(0.08, 1.3, 0.08, sd, x + p.w / 2 + 0.22, 0, z + 0.9);
        } else if (p.kind === 'belt' || p.kind === 'outfeed') table(x, z, p.w, p.d, p.h, m.belt);
        else if (p.kind === 'packer') {
          k.rbox(p.w, 1.0, p.d, 0.08, S, x, 0.12, z, { uv: [1, 4] }); k.rbox(p.w - 0.1, 0.78, 1.5, 0.14, wh, x, 1.12, z - 1.55); k.rbox(p.w - 0.1, 0.8, 1.3, 0.14, wh, x, 1.12, z + 0.55);
          hcyl(0.4, 1.15, wh, x, 2.35, z + 0.55, 'x', { seg: 18 }); k.box(0.1, 0.5, 0.1, sd, x - 0.62, 1.9, z + 0.55); k.box(0.1, 0.5, 0.1, sd, x + 0.62, 1.9, z + 0.55);
          hcyl(0.44, 1.15, m.wall, x, 0.62, z - p.d / 2 - 0.55, 'x', { seg: 18 }); k.box(0.1, 0.62, 0.1, sd, x - 0.66, 0, z - p.d / 2 - 0.55); k.box(0.1, 0.62, 0.1, sd, x + 0.66, 0, z - p.d / 2 - 0.55);
          for (var q = 0; q < 4; q++) [-0.38, 0, 0.38].forEach(function (dx) { k.box(0.26, 0.05, 0.18, m.cheese, x + dx, 1.12, z + 1.5 + q * 0.34, { noCast: true, shade: null }); });
          k.rbox(0.12, 0.6, 0.5, 0.03, dk, x + p.w / 2 + 0.2, 1.35, z - 0.5); k.box(0.08, 1.35, 0.08, sd, x + p.w / 2 + 0.2, 0, z - 0.5);
        } else if (p.kind === 'check') {
          table(x, z, p.w * 0.8, p.d, 0.95, m.belt); k.rbox(p.w + 0.1, 0.78, 0.5, 0.08, wh, x, 0.84, z - 0.4); k.box(p.w * 0.6, 0.3, 0.52, dk, x, 0.96, z - 0.4, { noCast: true, shade: null });
          k.rbox(0.1, 0.34, 0.4, 0.03, dk, x + 0.62, 1.2, z + 0.5); k.box(0.07, 1.2, 0.07, sd, x + 0.62, 0, z + 0.5); k.rbox(0.5, 0.6, 0.5, 0.04, S, x - 0.85, 0, z + 0.45);
        }
      });
    });

    /* ================= cartons and pallets (outside high care: cartons and wood stay here) ================= */
    of('casepacker').forEach(function (c, i) {
      k.rbox(c.w - 0.3, 1.35, c.d - 0.2, 0.1, wh, c.x, 0.12, c.z); k.box(c.w - 0.5, 0.12, c.d - 0.4, sd, c.x, 0, c.z); k.add(new T.BoxGeometry(0.9, 0.5, 1.3), m.carton, c.x - 0.55, 1.75, c.z - 0.1, { rz: 0.0, rx: 0.25 });
      k.box(0.5, 0.4, 0.04, dk, c.x + 0.5, 1.0, c.z - c.d / 2 + 0.08, { noCast: true, shade: null }); table(c.x, c.z + 1.25, 0.7, 0.5, 0.8, m.belt);
      var pm = P.machine('PAL-' + c.id.slice(5)), n = 1 + (i * 2 + 1) % 4;
      k.box(1.2, 0.15, 0.8, m.woodPallet, pm.x, 0, pm.z); k.box(1.14, 0.3 * n, 0.76, m.carton, pm.x, 0.15, pm.z);
    });
    [[15.6, 9.4, 1.5], [15.6, 10.8, 1.1], [17.2, 9.4, 0.7]].forEach(function (c) { k.box(1.2, 0.15, 0.8, m.woodPallet, c[0], 0, c[1]); k.box(1.16, c[2], 0.78, m.carton, c[0], 0.15, c[1]); });
    [[15.6, 12.7, 1.5], [17.2, 12.7, 0.9], [58.6, 9.3, 1.2]].forEach(function (c) { k.box(1.2, c[2], 0.8, m.woodPallet, c[0], 0, c[1]); });
    k.cyl(0.95, 0.12, sd, 57.6, 0, 12.2, { seg: 20 }); k.box(0.3, 2.5, 0.3, wh, 58.8, 0, 12.2); k.box(0.2, 0.5, 0.6, sd, 58.55, 1.1, 12.2);

    /* ================= cold store: the racks as pale shelves; the pallets come from the read ================= */
    var C = P.cold;
    /* one low pale plinth per rack row, and an upright frame of the rack every eight bays (between two
       pallets), pale: enough to say 'a rack of this height stands here' where the records put no pallet.
       No beams along the rows: tried in wave 2, a full rack grid hid the aisle letters, the hall's name and
       the pallets, and thin rack steel crawls in motion at this size.
       The pallets stand at the height of their recorded level (drawn from the records as solid blocks). */
    P.aisles.forEach(function (a) {
      var r = a.rack, zc = (r.z0 + r.z1) / 2, len = r.x1 - r.x0, b;
      k.box(len + 0.6, 0.14, C.rackDepth + 0.3, m.rack, (r.x0 + r.x1) / 2, 0, zc, { shade: null });
      for (b = 0; b <= C.bays; b += 8) {
        var fx = C.bay1X + C.bayPitch / 2 - C.bayPitch * b;
        [-0.55, 0.55].forEach(function (dz) { k.box(0.16, C.rackHeight - 0.14, 0.16, m.rack, fx, 0.14, zc + dz, { shade: M.footShade }); });
        k.box(0.16, 0.16, 1.26, m.rack, fx, C.rackHeight - 0.16, zc, { shade: null });
      }
    });
    /* a reach truck in the middle lanes (drawn), dock furniture */
    k.group(43.2, 0, 27, 0, function () { var v = P.vehicles.reachTruck; k.rbox(1.5, 1.05, v.width, 0.12, m.warmGrey, -0.3, 0.12, 0); k.box(0.22, 3.0, 1.0, sd, 0.65, 0.1, 0); k.box(1.1, 0.07, 0.14, sd, 1.3, 0.25, -0.3); k.box(1.1, 0.07, 0.14, sd, 1.3, 0.25, 0.3); k.box(1.1, 0.06, 1.2, sd, -0.4, v.height - 0.1, 0); [-0.9, 0.2].forEach(function (lx) { [-0.55, 0.55].forEach(function (lz) { k.box(0.07, 1.1, 0.07, sd, lx, 1.15, lz); }); }); });
    k.rbox(2.6, 2.4, 2.2, 0.08, wh, 53.6, 0, 38.6); k.box(0.05, 0.9, 1.5, dk, 54.92, 1.1, 38.6, { noCast: true, shade: null });
    [[53.2, 15.3, 1.3], [54.6, 15.3, 0.8]].forEach(function (c) { k.box(1.2, c[2], 0.8, m.woodPallet, c[0], 0, c[1]); });
    P.dockDoors.forEach(function (d) { k.box(5.6, 0.012, 0.14, m.roadMark, 56.4, 0.006, d.z - 1.6, { noCast: true, shade: null }); k.box(5.6, 0.012, 0.14, m.roadMark, 56.4, 0.006, d.z + 1.6, { noCast: true, shade: null }); });

    /* ================= outside: whey tanks ================= */
    /* tight against the north wall of the press hall: the whey pipe comes straight through the wall between
       the two tanks; on the lane side a pump and the coupling where the whey tanker fills */
    of('wheytank').forEach(function (w) {
      var side = w.x < w.pipe.x ? 1 : -1;
      k.tank(w.w / 2, w.h, w.x, w.z, { base: 0.6, cone: true, capH: 1.0, ring: 2.35, seg: 36 });
      k.pipe([[w.pipe.x, w.pipe.y, w.z], [w.x + side * 1.95, w.pipe.y, w.z]], 0.12, st);
      k.pipe([[w.x + side * 1.2, 0.5, w.z - 1.7], [w.pipe.x, 0.5, w.z - 2.3]], 0.1, st);
    });
    var wy = P.machine('WHEY-1');
    k.pipe([[wy.pipe.x, wy.pipe.y, wy.pipe.z], [wy.pipe.x, wy.pipe.y, wy.z]], 0.13, st, { seg: 10 });
    k.box(1.5, 0.14, 0.9, sd, wy.pipe.x, 0, wy.z - 2.5); hcyl(0.2, 0.7, wh, wy.pipe.x, 0.5, wy.z - 2.5, 'x'); k.rbox(0.4, 1.3, 0.3, 0.05, wh, wy.pipe.x + 0.9, 0, wy.z - 2.6);

    /* where a soft dark patch goes under a machine (drawn once in model.js) */
    var blots = [];
    P.machines.forEach(function (q) { if (['bay', 'brine', 'dockdoor', 'line', 'riperack', 'palletiser'].indexOf(q.kind) >= 0) return; blots.push([q.x, q.z, q.w + 1.3, q.d + 1.3, q.kind === 'silo' || q.kind === 'wheytank' || q.kind === 'buffer' ? 0.9 : 0.7]); });
    Object.keys(P.lines).forEach(function (id) { var ln = P.lines[id]; blots.push([ln.x, (ln.z0 + ln.z1) / 2, 3.2, ln.z1 - ln.z0 + 1, 0.55]); });
    of('riperack').forEach(function (r) { blots.push([r.x, r.z, r.w + 1.6, r.d + 1.6, 0.8]); });
    P.aisles.forEach(function (a) { blots.push([(a.rack.x0 + a.rack.x1) / 2, (a.rack.z0 + a.rack.z1) / 2, a.rack.x1 - a.rack.x0 + 1.2, 2.6, 0.55]); });
    blots.push([(vw.x0 + vw.x1) / 2, vwz, vw.x1 - vw.x0 + 1, 3.6, 0.6], [-12, -35.5, 17, 5, 0.5], [-11, -27, 22, 2.6, 0.45], [-11, -17, 22, 2.6, 0.45], [-4, 14, 26.5, 16.5, 0.75]);
    /* a second, tighter patch under the vats and the slicing lines: the darkest contact of the plant */
    of('vat').forEach(function (v) { blots.push([v.x, v.z, v.w + 0.4, v.d + 0.2, 1]); blots.push([v.x, v.z, v.w - 0.6, v.d - 0.6, 1]); });
    Object.keys(P.lines).forEach(function (id) { var ln = P.lines[id]; blots.push([ln.x, (ln.z0 + ln.z1) / 2, 2.5, ln.z1 - ln.z0 + 0.3, 1]); blots.push([ln.x, (ln.z0 + ln.z1) / 2, 1.9, ln.z1 - ln.z0 - 0.2, 1]); });
    M.blots = blots;
    k.shade = null;
  };
})();
