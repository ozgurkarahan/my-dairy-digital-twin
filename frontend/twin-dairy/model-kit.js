/* The cut-away model of the new dairy (task 1B, issue 221): the small building kit.
   Classic script, sets DAIRY.model.Kit. Needs THREE and DAIRY.look.

   Still scenery is collected per material and merged at the end (one mesh per material and shadow flag),
   so a whole plant costs a few dozen draw calls. Every piece also gets a colour per corner point: the
   darkening in corners and at the foot of things is stored there (plan 4.2). For that the kit uses a COPY
   of each material of look.js with vertexColors switched on; the shared materials themselves stay untouched
   and no colour is written here. */
(function () {
  'use strict';
  var T = window.THREE, D = (window.DAIRY = window.DAIRY || {}), M = (D.model = D.model || {});
  var PI = Math.PI;

  function smooth(a, b, v) { var t = Math.min(1, Math.max(0, (v - a) / (b - a))); return t * t * (3 - 2 * t); }
  /* the foot of anything standing on a floor is darker: the stored corner shading of machines */
  function footShade(x, y) { return 0.66 + 0.34 * smooth(0, 1.5, y); }

  function Kit() {
    this.buckets = new Map(); this.stack = [new T.Matrix4()]; this.shade = null; this.copies = COPIES; this.triangles = 0;
    this.tag = null; this.groups = {};
  }
  var COPIES = new Map();                  // one copy per look material, shared by every kit (the plant, each vehicle)
  Kit.prototype.vc = function (mat) {      // the copy of a look material that reads the stored shading
    var c = this.copies.get(mat);
    if (!c) { c = mat.clone(); c.name = mat.name + ' (corner shading)'; c.vertexColors = true; this.copies.set(mat, c); }
    return c;
  };
  /* everything added inside fn goes into the group 'name' instead of the one merged plant: a group can be
     switched off, or lifted, as a whole (wall groups, the roofs). One mesh per material in each group, so
     keep the number of groups small. */
  Kit.prototype.layer = function (name, fn) {
    var was = this.tag; this.tag = name;
    try { fn(); } finally { this.tag = was; }
  };
  /* add one geometry: position (x, y, z) in the current group, o = { rx, ry, rz, noCast, shade, uv: [ru, rv] } */
  Kit.prototype.add = function (geo, mat, x, y, z, o) {
    o = o || {};
    var g = geo.index ? geo.toNonIndexed() : geo;
    var e = new T.Euler(o.rx || 0, o.ry || 0, o.rz || 0, 'YXZ');
    var local = new T.Matrix4().compose(new T.Vector3(x || 0, y || 0, z || 0), new T.Quaternion().setFromEuler(e), new T.Vector3(o.sx || 1, o.sy || 1, o.sz || 1));
    g.applyMatrix4(new T.Matrix4().multiplyMatrices(this.stack[this.stack.length - 1], local));
    if (o.uv && g.attributes.uv) { var uv = g.attributes.uv; for (var i = 0; i < uv.count; i++) uv.setXY(i, uv.getX(i) * o.uv[0], uv.getY(i) * o.uv[1]); }
    if (!g.attributes.uv) g.setAttribute('uv', new T.BufferAttribute(new Float32Array(g.attributes.position.count * 2), 2));
    var p = g.attributes.position, col = new Float32Array(p.count * 3), fn = o.shade === undefined ? this.shade : o.shade;
    for (var j = 0; j < p.count; j++) { var f = fn ? fn(p.getX(j), p.getY(j), p.getZ(j)) : 1; col[j * 3] = col[j * 3 + 1] = col[j * 3 + 2] = f; }
    g.setAttribute('color', new T.BufferAttribute(col, 3));
    Object.keys(g.attributes).forEach(function (k) { if (['position', 'normal', 'uv', 'color'].indexOf(k) < 0) g.deleteAttribute(k); });
    g.morphAttributes = {};
    var key = (this.tag || '') + '|' + mat.uuid + (o.noCast ? '|n' : '|c'), b = this.buckets.get(key);
    if (!b) { b = { mat: mat, cast: !o.noCast, geos: [], tag: this.tag }; this.buckets.set(key, b); }
    b.geos.push(g); this.triangles += p.count / 3;
    return g;
  };
  /* everything added inside fn is placed at (x, y, z) and turned by ry */
  Kit.prototype.group = function (x, y, z, ry, fn) {
    var m = new T.Matrix4().compose(new T.Vector3(x, y, z), new T.Quaternion().setFromEuler(new T.Euler(0, ry || 0, 0)), new T.Vector3(1, 1, 1));
    this.stack.push(new T.Matrix4().multiplyMatrices(this.stack[this.stack.length - 1], m));
    try { fn(); } finally { this.stack.pop(); }
  };
  /* y is always the BOTTOM of the piece */
  Kit.prototype.box = function (w, h, d, mat, x, y, z, o) { return this.add(new T.BoxGeometry(w, h, d), mat, x, y + h / 2, z, o); };
  Kit.prototype.rbox = function (w, h, d, r, mat, x, y, z, o) { return this.add(new T.RoundedBoxGeometry(w, h, d, (o && o.seg) || 2, Math.min(r, w / 2.01, h / 2.01, d / 2.01)), mat, x, y + h / 2, z, o); };
  Kit.prototype.cyl = function (r, h, mat, x, y, z, o) {
    o = o || {};
    return this.add(new T.CylinderGeometry(o.r2 == null ? r : o.r2, r, h, o.seg || 20, 1, !!o.open), mat, x, y + h / 2, z, o);
  };
  /* a round bar or pipe from a to b ([x, y, z] each) */
  Kit.prototype.bar = function (a, b, r, mat, o) {
    o = o || {};
    var va = new T.Vector3(a[0], a[1], a[2]), vb = new T.Vector3(b[0], b[1], b[2]), len = va.distanceTo(vb);
    if (len < 1e-4) return null;
    var g = new T.CylinderGeometry(r, r, len, o.seg || 8, 1, true);
    g.applyQuaternion(new T.Quaternion().setFromUnitVectors(new T.Vector3(0, 1, 0), vb.clone().sub(va).normalize()));
    return this.add(g, mat, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2, { noCast: o.noCast, shade: o.shade });
  };
  /* a pipe through several points, with a ball at each bend */
  Kit.prototype.pipe = function (pts, r, mat, o) {
    for (var i = 1; i < pts.length; i++) { this.bar(pts[i - 1], pts[i], r, mat, o); if (i < pts.length - 1) this.add(new T.SphereGeometry(r * 1.02, 8, 6), mat, pts[i][0], pts[i][1], pts[i][2], o); }
  };
  /* a rounded cap for a tank: lying dome of radius r and height hh on top of y */
  Kit.prototype.dome = function (r, hh, mat, x, y, z, o) {
    o = Object.assign({}, o || {}); o.sy = hh / r;
    return this.add(new T.SphereGeometry(r, (o.seg || 24), 6, 0, PI * 2, 0, PI / 2), mat, x, y, z, o);
  };
  /* a standing steel tank: skirt or legs, shell with plate seams, cap. o = { legs, cone, capH, ring, mat } */
  Kit.prototype.tank = function (r, h, x, z, o) {
    o = o || {};
    var L = D.look, m = L.mat, k = this, base = o.base == null ? 0.5 : o.base, capH = o.capH == null ? r * 0.3 : o.capH, shell = h - base - capH, seg = o.seg || 28;
    var body = o.mat || m.steelBrushed, uv = [Math.max(1, Math.round(2 * PI * r / 1.6)), Math.max(1, Math.round(shell / 1.6))];
    if (o.legs) { for (var i = 0; i < o.legs; i++) { var a = PI / 4 + i * 2 * PI / o.legs; k.cyl(0.09, base + 0.25, m.steelDark, x + Math.cos(a) * r * 0.8, 0, z + Math.sin(a) * r * 0.8, { seg: 8 }); } k.dome(r, r * 0.25, body, x, base, z, { seg: seg, rx: PI }); }
    else k.cyl(r * 1.03, base, m.steelDark, x, 0, z, { seg: seg });
    k.cyl(r, shell, body, x, base, z, { seg: seg, uv: uv, open: true });
    if (o.cone) k.cyl(r, capH, body, x, base + shell, z, { seg: seg, r2: r * 0.32, uv: [uv[0], 1] }); else k.dome(r, capH, body, x, base + shell, z, { seg: seg });
    var step = o.ring || 0; for (var y = base + step; step && y < base + shell - 0.5; y += step) k.cyl(r + 0.035, 0.09, m.steel, x, y, z, { seg: seg, open: true });
    k.cyl(r * 0.22, 0.3, m.steelDark, x, h - (o.cone ? 0.02 : capH * 0.12), z, { seg: 12 });
  };

  /* merge everything into one mesh per material and shadow flag */
  Kit.prototype.build = function (parent) {
    var self = this, made = [];
    this.buckets.forEach(function (b) {
      var geo = T.BufferGeometryUtils.mergeGeometries(b.geos, false);
      if (!geo) throw new Error('model-kit: could not merge the pieces of material ' + b.mat.name);
      b.geos.forEach(function (g) { g.dispose(); });
      var mesh = new T.Mesh(geo, self.vc(b.mat)); mesh.name = 'still ' + b.mat.name + (b.cast ? '' : ' (no shadow)');
      mesh.castShadow = b.cast && !b.mat.transparent; mesh.receiveShadow = !b.mat.isMeshBasicMaterial;
      if (b.mat.transparent) mesh.renderOrder = 3;
      mesh.matrixAutoUpdate = false; mesh.userData.cast = mesh.castShadow; made.push(mesh);
      if (b.tag) {
        var g = self.groups[b.tag];
        if (!g) { g = self.groups[b.tag] = new T.Group(); g.name = b.tag; parent.add(g); }
        g.add(mesh);
      } else parent.add(mesh);
    });
    this.buckets.clear();
    if (Object.keys(this.groups).length) { M.layers = this.groups; resetLayers(); }
    return made;
  };

  /* ================= walls that vanish, roofs that lift =================
     The walls of the model are cut low all round; the piece above the cut belongs to a wall group. A group
     is switched off as a whole when it stands between the camera and the hall floors, and on again when the
     camera has moved round: no fading. 'dir' is where the camera stands, seen from the centre of the
     building (a unit vector on the ground, x east and z south). A group is off while n . dir is above
     'off' (n = the way the wall faces); the group 'wall-inner' (partitions running north to south) is off
     while the camera stands clearly east or west. 'on' = the state before the first call: the cut-away of
     wave 1's opening view (north and west walls standing, east and south off). */
  var RULES = [
    { id: 'wall-north', n: [0, -1], off: 0.1, on: true },
    { id: 'wall-east', n: [1, 0], off: 0.1, on: false },
    { id: 'wall-south', n: [0, 1], off: 0.1, on: false },
    { id: 'wall-west', n: [-1, 0], off: 0.1, on: true },
    { id: 'wall-west-far', n: [-1, 0], off: -0.5, on: false },   // behind the silos and beside the courtyard: stands only for a camera in the east
    { id: 'wall-window', n: [1, 0], off: 0.5, on: true },        // the wall with the gallery's window onto the process hall
    { id: 'wall-highcare', n: [-1, 0], off: 0.5, on: true },     // the wall with the gallery's window onto hall A
    { id: 'wall-inner', across: true, off: 0.5, on: true }
  ];
  var HYST = 0.04, ROOF_LIFT = 150, wallState = {}, forced = false, roofU = 1, namesOn = true;
  function showWalls() {
    var changed = false;
    if (M.names && M.names.visible !== namesOn) { M.names.visible = namesOn; changed = true; }
    RULES.forEach(function (r) { var g = M.layers && M.layers[r.id], v = forced || wallState[r.id]; if (g && g.visible !== v) { g.visible = v; changed = true; } });
    return changed;
  }
  function resetLayers() {
    RULES.forEach(function (r) { wallState[r.id] = r.on; });
    forced = false; roofU = 1; namesOn = true; showWalls();
    var roof = M.layers.roof; if (roof) { roof.visible = false; roof.traverse(function (o) { if (o.isMesh) o.castShadow = false; }); }
  }
  /* call after every camera move. Returns true when a wall group was switched: the caller then redraws the
     drawn-once shadow (DAIRY.look.redrawShadows(renderer)) and the picture. */
  M.cutaway = function (camera) {
    if (!M.layers) return false;
    var x = camera.position.x, z = camera.position.z, len = Math.hypot(x, z);
    if (len < 45) return showWalls();                 // straight above or inside the building: keep the walls as they are
    x /= len; z /= len;
    /* the names on the floor read from the south: off while the camera stands in the north */
    if (namesOn && z < -0.15 - HYST) namesOn = false; else if (!namesOn && z > -0.15 + HYST) namesOn = true;
    RULES.forEach(function (r) {
      var v = r.across ? Math.abs(x) : r.n[0] * x + r.n[1] * z;
      if (wallState[r.id] && v > r.off + HYST) wallState[r.id] = false;
      else if (!wallState[r.id] && v < r.off - HYST) wallState[r.id] = true;
    });
    return showWalls();
  };
  /* the roofs: u = 0 on (the closed building: every wall stands and the roofs cast their shadow),
     u = 1 lifted off and gone (the cut-away, the state after building). In between they rise straight up,
     150 m at the end, and cast no shadow; from u = 0.5 the walls follow cutaway() again. No transparency.
     Returns true when the drawn-once shadow must be redrawn (walls switched, or the roofs began or stopped
     to cast): for the move 'the roofs lift off', call roofs(u) every frame and redraw the shadow when told. */
  M.roofs = function (u) {
    if (!M.layers) return false;
    u = Math.min(1, Math.max(0, +u || 0)); roofU = u;
    var roof = M.layers.roof, changed = false, cast = u === 0;
    if (roof) {
      roof.visible = u < 1; roof.position.y = ROOF_LIFT * u * u; roof.updateMatrixWorld(true);
      roof.traverse(function (o) { if (o.isMesh && o.userData.cast && o.castShadow !== cast) { o.castShadow = cast; changed = true; } });
    }
    forced = u < 0.5;
    return showWalls() || changed;
  };
  M.roofs.at = function () { return roofU; };
  M.wallRules = RULES;

  /* ================= vehicles at model detail =================
     Shapes drawn into a kit at its current place: length along +x, the cab at the +x end, the ground at
     y = 0, the middle of the whole vehicle at x = 0. */
  var shapes = M.shapes = {};
  shapes.wheels = function (k, xs, half) { var m = D.look.mat; xs.forEach(function (wx) { [-half, half].forEach(function (wz) { k.add(new T.CylinderGeometry(0.52, 0.52, 0.38, 16), m.dark, wx, 0.52, wz, { rx: PI / 2 }); }); }); };
  shapes.cab = function (k, x) {
    var m = D.look.mat;
    k.rbox(2.35, 2.75, 2.5, 0.3, m.white, x, 0.75, 0); k.box(0.08, 1.0, 2.1, m.dark, x + 1.16, 2.2, 0, { noCast: true }); k.box(1.0, 0.8, 2.54, m.dark, x + 0.45, 2.3, 0, { noCast: true });
    k.box(2.3, 0.55, 2.4, m.dark, x, 0.35, 0); k.box(0.2, 0.4, 2.5, m.warmGrey, x + 1.15, 0.4, 0); k.rbox(1.4, 0.35, 2.2, 0.1, m.white, x - 0.3, 3.5, 0); shapes.wheels(k, [x + 0.3], 1.05);
  };
  shapes.tanker = function (k) {
    var m = D.look.mat, s = k.shade; k.shade = footShade;
    k.add(new T.CylinderGeometry(1.15, 1.15, 10.2, 28, 1, true), m.steel, -2.9, 2.4, 0, { rz: PI / 2 });
    k.dome(1.15, 0.45, m.steel, 2.2, 2.4, 0, { rz: -PI / 2 }); k.dome(1.15, 0.45, m.steel, -8.0, 2.4, 0, { rz: PI / 2 });
    [-6.4, -2.9, 0.6].forEach(function (bx) { k.add(new T.CylinderGeometry(1.18, 1.18, 0.12, 28, 1, true), m.steel, bx, 2.4, 0, { rz: PI / 2 }); k.cyl(0.32, 0.18, m.steelDark, bx, 3.52, 0, { seg: 12 }); });
    k.box(9.4, 0.06, 0.5, m.steelDark, -2.9, 3.5, 0.5); k.box(11.4, 0.35, 2.1, m.dark, -2.6, 0.9, 0); k.box(0.2, 0.9, 0.2, m.steelDark, 0.8, 0, 0.9); k.box(0.2, 0.9, 0.2, m.steelDark, 0.8, 0, -0.9);
    k.rbox(1.2, 0.7, 2.3, 0.08, m.steel, -7.7, 0.55, 0); shapes.wheels(k, [-5.0, -6.3, -7.6, 4.3], 1.05); shapes.cab(k, 7.05);
    k.shade = s;
  };
  shapes.trailer = function (k, withCab) {       // a refrigerated box trailer; without the cab it stands on its legs
    var m = D.look.mat, s = k.shade; k.shade = footShade;
    k.rbox(13.6, 2.75, 2.6, 0.1, m.white, -1.45, 1.25, 0); k.box(13.2, 0.3, 2.3, m.dark, -1.45, 0.98, 0); k.rbox(0.55, 1.9, 2.1, 0.1, m.warmGrey, 5.6, 1.9, 0);
    k.box(0.06, 2.6, 2.5, m.warmGrey, -8.27, 1.3, 0, { noCast: true });
    for (var rx = -7.5; rx < 5; rx += 1.36) k.box(0.06, 2.6, 2.64, m.wall, rx, 1.32, 0, { noCast: true });
    shapes.wheels(k, [-5.2, -6.5, -7.8], 1.08);
    if (withCab !== false) { shapes.cab(k, 7.05); shapes.wheels(k, [4.4], 1.05); } else { k.box(0.18, 1.0, 0.18, m.steelDark, 3.2, 0, 0.9); k.box(0.18, 1.0, 0.18, m.steelDark, 3.2, 0, -0.9); }
    k.shade = s;
  };
  shapes.car = function (k, mat) {
    var m = D.look.mat, s = k.shade; k.shade = footShade;
    k.rbox(4.3, 0.75, 1.8, 0.28, mat, 0, 0.3, 0); k.rbox(2.3, 0.62, 1.6, 0.25, m.dark, -0.25, 0.98, 0);
    [-1.35, 1.35].forEach(function (wx) { [-0.82, 0.82].forEach(function (wz) { k.add(new T.CylinderGeometry(0.33, 0.33, 0.24, 12), m.dark, wx, 0.33, wz, { rx: PI / 2 }); }); });
    k.shade = s;
  };
  /* a vehicle the records place: a new group each time (the shapes and materials are shared: do not change
     a material, clone it first). It casts no shadow into the drawn-once map and carries its own soft one. */
  var made = {};
  function vehicle(name, draw, halfLength, halfWidth, centreX) {
    var proto = made[name];
    if (!proto) { var k = new Kit(); proto = made[name] = new T.Group(); draw(k); k.build(proto); }
    var g = new T.Group(); g.name = name;
    proto.children.forEach(function (c) { var mesh = new T.Mesh(c.geometry, c.material); mesh.name = c.name; mesh.castShadow = false; mesh.receiveShadow = true; mesh.renderOrder = c.renderOrder; g.add(mesh); });
    var sh = D.look.contactShadow(halfLength, halfWidth); sh.name = 'soft shadow'; sh.position.x = centreX || 0; g.add(sh);
    return g;
  }
  M.tanker = function () { return vehicle('tanker', shapes.tanker, 8.6, 1.9); };
  /* opts.cab === false: the trailer alone, on its legs (the origin stays where it is with the cab on) */
  M.trailer = function (opts) { var cab = !(opts && opts.cab === false); return vehicle(cab ? 'trailer' : 'trailer without cab', function (k) { shapes.trailer(k, cab); }, cab ? 8.6 : 7.4, 1.9, cab ? 0 : -1.2); };

  M.Kit = Kit; M.smooth = smooth; M.footShade = footShade;
})();
