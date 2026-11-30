/* TRIAL (issue 247): a COPY of stop-pasteuriser.js in which the light of the still scenery is not computed live but
   BAKED in advance in Blender (Cycles). Same hall, same machines, same camera, same record card. What differs:
   - the floor, the ceiling and the four walls carry a light picture (light map) each; every other still thing carries
     its light per corner point (vertex colours, a point at least every 0.5 m). Both come from frontend/twin-dairy/baked/pasteuriser/
     (bake.json, still-vc.bin, six JPG pictures), written by tools/dairy3d_bake.py from the lamps of this hall;
   - what the steel reflects is a picture of THIS hall taken in Blender from the aisle (hall-probe.hdr), not a warehouse photo;
   - no spot lights, no shadow map, no shading pictures drawn in code for the still scenery. One lamp is kept for the person.
   The bake fits the scenery built here for PAST-1. After any change of a shape: tools/dairy3d_bake_export.py, then the bake.
   &export=1 builds the scenery only and offers it to that tool (DAIRY.stopPasteuriserBaked.exportMesh).

   The text below is the original's. Where it speaks of shading pictures, spot lights and the hall photo, read the above.

   The new 3D dairy, task 1C (issue 222): ONE eye-level view in the process hall, the pasteuriser that the record of
   one make lot names. Classic script; its own things hang on DAIRY.stopPasteuriserBaked. Uses plan.js, look.js, cards.js and
   reads.js and changes none of them.

   FROM THE RECORDS: the read `dairy` (GET only), its pasteurisation[] row of the make lot (default M2665-55): which
   skid is in focus (pasteuriser_id), and every figure on the card and on the machine's own screen.
   DRAWN, NOT RECORDED: the hall, every shape and size, the light, the people, the amber line in the feed pipe.

   WHERE THIS FILE LEAVES look.js, AND WHY
   - Materials are look.mat. They are CLONED here for three reasons only: (1) shading stored per corner point (vertex
     colours: darker towards the floor and inside things) needs vertexColors on the material; (2) walls, ceiling and
     floor carry a grey shading picture made in code (light falling off towards the ceiling and the corners, the floor
     tinting the lower wall, darkness under machines, seams); (3) screens, name plates, the plate pack and the lamp
     faces carry a picture or glow. No new colour is introduced: the pictures are greys and the palette's ink and amber.
   - look.keyLight is not used: it is a sun for the model. A closed hall has lamps, so this stop has its own lamps
     (spot lights, one with the shadow drawn once) and a warm bounce (hemisphere light).
   - The floor shows a blurred, faded copy of the hall: the scene is drawn ONCE from under the floor into a small
     picture, which the floor's material reads blurred. No live mirror, no effects pipeline.
   - The renderer of look.js is used as it is, with two settings changed on it here: exposure 0.76 (look.js: 0.86) and the
     blurred kind of shadow (VSM), because one lamp's shadow must be wide and soft; it is still drawn once.
   - The hall picture is turned a quarter (scene.environmentRotation) so that the steel shows light and dark.
   - The corners of the picture are a little darker: a page layer over the canvas (lens=0 removes it).

   ADDRESS: ?run=demo-A   &bare=1 no card, no page text   &spin=1 a frame on every tick   &lot=M2665-55   &as_of=...
   &cam=plan the stop of plan.js moved to the record's skid   &cam=dx,dy,dz,tx,ty,tz,fov a camera relative to that skid
   &people=0. The other parameters (exp, env, key, fill, hemi, soft ...) are tuning aids. */
(function () {
  'use strict';
  const T = window.THREE, D = window.DAIRY, L = D.look, P = D.plan, C = D.cards, R = D.reads;
  const q = new URLSearchParams(location.search), BARE = q.get('bare') === '1', SPIN = q.get('spin') === '1';
  const LOT = q.get('lot') || 'M2665-55', AS_OF = q.get('as_of') || '2026-09-20T23:59';
  const num = (k, d) => { const v = parseFloat(q.get(k)); return isFinite(v) ? v : d; };
  const me = (D.stopPasteuriserBaked = { lot: LOT, asOf: AS_OF, still: [] });
  const EXPORT = q.get('export') === '1', BAKE_DIR = 'baked/pasteuriser/', MAX_EDGE = num('edge', 0.5);
  function fail(e) {
    window.__error = String(e && e.stack || e); console.error(e);
    const d = document.createElement('div'); d.className = 'dairy-error'; d.textContent = String(e && e.message || e); document.body.appendChild(d);
  }

  /* ================= small helpers ================= */
  const mat = L.materials(), PAL = L.palette, PI = Math.PI;
  const V = (x, y, z) => new T.Vector3(x, y, z), UP = V(0, 1, 0);
  const root = new T.Group();                              /* still scenery: merged by material at the end */
  function mesh(geo, m, parent, p, r, o) {
    const x = new T.Mesh(geo, m); if (p) x.position.set(p[0], p[1], p[2]); if (r) x.rotation.set(r[0], r[1], r[2]);
    x.castShadow = !(o && o.cast === false); x.receiveShadow = !(o && o.recv === false);
    if (o) { if (o.keep) x.userData.keep = true; if (o.lm) { x.userData.lm = o.lm; x.userData.albedo = o.albedo || 1; x.userData.keep = true; } }   /* ao and flat of the original are not used: the bake gives the shading */
    (parent || root).add(x); return x;
  }
  const box = (w, h, d) => new T.BoxGeometry(w, h, d);
  const rbox = (w, h, d, r, s) => new T.RoundedBoxGeometry(w, h, d, s || 2, r == null ? 0.012 : r);
  const cyl = (r, h, seg, open) => new T.CylinderGeometry(r, r, h, seg || 20, 1, !!open);
  const lathe = (pts, seg) => new T.LatheGeometry(pts.map((p) => new T.Vector2(Math.max(0.0005, p[0]), p[1])), seg || 40);
  const smooth = (pts, n) => new T.SplineCurve(pts.map((p) => new T.Vector2(p[0], p[1]))).getPoints(n || 28).map((p) => [p.x, p.y]);
  function ringAt(parent, p, axis, r, len, m, seg, o) {
    const x = mesh(cyl(r, len, seg || 16), m, parent, null, null, o); x.position.set(p[0], p[1], p[2]);
    x.quaternion.setFromUnitVectors(UP, V(axis[0], axis[1], axis[2]).normalize()); return x;
  }
  function rod(parent, a, b, r, m, seg, o) {
    const A = V(a[0], a[1], a[2]), d = V(b[0], b[1], b[2]).sub(A), len = d.length();
    const x = mesh(new T.CylinderGeometry(r, r, len, seg || 10, 1, false), m, parent, null, null, o);
    x.position.copy(A).addScaledVector(d, 0.5); x.quaternion.setFromUnitVectors(UP, d.normalize()); return x;
  }
  /* a pipe along corner points, with round bends; o: {bend, seg, unions: length above which a straight gets a union ring, ends: rings at both ends} */
  function pipe(parent, pts, r, m, o) {
    o = o || {}; const P3 = pts.map((p) => V(p[0], p[1], p[2])), bend = o.bend || r * 2.6, rs = o.seg || 12, mo = { ao: o.ao, cast: o.cast };
    const straight = (a, b) => {
      const d = b.clone().sub(a), len = d.length(); if (len < 1e-4) return;
      const x = mesh(new T.CylinderGeometry(r, r, len, rs, 1, true), m, parent, null, null, mo); x.position.copy(a).addScaledVector(d, 0.5); x.quaternion.setFromUnitVectors(UP, d.clone().normalize());
      if (o.unions && len > o.unions) ringAt(parent, [x.position.x, x.position.y, x.position.z], [d.x, d.y, d.z], r * 1.36, 0.03, mat.steel, 14, mo);
    };
    let prev = P3[0].clone();
    for (let i = 1; i < P3.length; i++) {
      const p = P3[i];
      if (i < P3.length - 1) {
        const dIn = p.clone().sub(P3[i - 1]), dOut = P3[i + 1].clone().sub(p), b = Math.min(bend, dIn.length() * 0.45, dOut.length() * 0.45); dIn.normalize(); dOut.normalize();
        const a = p.clone().addScaledVector(dIn, -b), c = p.clone().addScaledVector(dOut, b);
        straight(prev, a); mesh(new T.TubeGeometry(new T.QuadraticBezierCurve3(a, p.clone(), c), 6, r, rs, false), m, parent, null, null, mo); prev = c;
      } else straight(prev, p);
    }
    if (o.ends) [[P3[0], P3[1]], [P3[P3.length - 1], P3[P3.length - 2]]].forEach((e) => ringAt(parent, [e[0].x, e[0].y, e[0].z], [e[1].x - e[0].x, e[1].y - e[0].y, e[1].z - e[0].z], r * 1.42, 0.034, mat.steel, 14, mo));
  }
  function ctex(w, h, draw, o) {
    const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h);
    const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 16;
    if (o && o.repeat) t.wrapS = t.wrapT = T.RepeatWrapping;
    return t;
  }
  const variant = (base, props, tag) => { const m = base.clone(); Object.assign(m, props || {}); m.name = base.name + ' / ' + (tag || 'stop'); return m; };
  /* pipes and small polished parts: shinier than look.mat.steel and with the brushed picture's uneven gloss, so they pick up the room */
  const PIPE = variant(mat.steel, { roughness: 0.5, metalness: 0.92, roughnessMap: mat.steelBrushed.roughnessMap }, 'pipe');
  /* the followed milk's own pipe: the palette's amber, lit like a pipe and glowing a little so it stays amber in shade (drawn, not recorded) */
  const AMBER_PIPE = new T.MeshStandardMaterial({ color: PAL.amber, roughness: 0.42, metalness: 0.2, emissive: new T.Color(PAL.amber), emissiveIntensity: 0.12, name: 'amber pipe' });
  const FONT = '"Segoe UI", system-ui, sans-serif', INK = L.css(PAL.ink), AMBER = L.css(PAL.amber);

  /* merge everything under `from` by material (and by its shadow flags) into a few meshes; store the shading per corner
     point: darker towards the floor (the light a machine takes from the room under it), times the mesh's own factor */
  /* ---- the baked light in the materials ----
     A still material takes ALL its diffuse light from the bake (irradiance, the light arriving on the surface): from its
     light picture (lm) or from its corner points (stored as a square root in a byte, so squared here). The lamps left in
     the scene (for the person) and the diffuse part of the reflection picture are switched off for it, or the light would
     count twice. The reflection is dimmed where the bake says little light arrives (under and inside things). */
  const bakeU = { uBakeK: { value: 1 }, uOccRef: { value: 1 }, uOccMin: { value: num('occmin', 0.05) },
    uBakeTint: { value: new T.Vector3(num('wr', 0.93), 1, num('wb', 1.15)) } };      /* the camera's white balance: pale walls lit by their own bounce turn cream, a camera would correct it */
  const UNBAKED = new Set(), bakedCache = new Map();
  function bakedShader(sh, lm) {
    Object.assign(sh.uniforms, bakeU);
    const E = lm ? 'lightMapIrradiance' : 'bakeE';
    sh.fragmentShader = 'uniform float uBakeK; uniform float uOccRef; uniform float uOccMin; uniform vec3 uBakeTint;\n' + sh.fragmentShader
      .replace('#include <color_fragment>', '')
      .replace('#include <lights_fragment_maps>', ['#include <lights_fragment_maps>', lm ? 'lightMapIrradiance *= uBakeTint;' : 'vec3 bakeE = vColor.rgb * vColor.rgb * uBakeK * uBakeTint;',
        'irradiance = ' + E + '; iblIrradiance = vec3(0.0);', 'radiance *= clamp(dot(' + E + ', vec3(0.3333)) / uOccRef, uOccMin, 1.0);'].join('\n'))
      .replace('#include <lights_fragment_end>', '#include <lights_fragment_end>\nreflectedLight.directDiffuse = vec3(0.0); reflectedLight.directSpecular = vec3(0.0);');
  }
  function bakedMat(m) {                                   /* the corner-point kind; the light-picture kind is set where the six surfaces are made */
    if (EXPORT || !m.isMeshStandardMaterial || UNBAKED.has(m)) return m;
    if (!bakedCache.has(m.uuid)) { const b = variant(m, { vertexColors: true }, 'baked'); b.onBeforeCompile = (sh) => bakedShader(sh, false); b.customProgramCacheKey = () => 'baked-vc'; bakedCache.set(m.uuid, b); }
    return bakedCache.get(m.uuid);
  }
  /* cut every triangle until no side is longer than `max`: the bake stores light per corner point, so a large flat face
     needs points on it. A side is always cut at its middle, so neighbours stay joined. g: not indexed; position, normal, uv */
  function tessellate(g, max) {
    const P = g.attributes.position.array, N = g.attributes.normal.array, U = g.attributes.uv.array, oP = [], oN = [], oU = [], m2 = max * max, stack = [];
    const d2 = (a, b) => (a[0] - b[0]) * (a[0] - b[0]) + (a[1] - b[1]) * (a[1] - b[1]) + (a[2] - b[2]) * (a[2] - b[2]);
    const mid = (a, b) => { const m = new Array(8); for (let i = 0; i < 8; i++) m[i] = (a[i] + b[i]) * 0.5; const l = Math.hypot(m[3], m[4], m[5]) || 1; m[3] /= l; m[4] /= l; m[5] /= l; return m; };
    for (let t = 0; t < P.length / 9; t++) {
      const tri = []; for (let k = 0; k < 3; k++) { const i = t * 3 + k; tri.push([P[i * 3], P[i * 3 + 1], P[i * 3 + 2], N[i * 3], N[i * 3 + 1], N[i * 3 + 2], U[i * 2], U[i * 2 + 1]]); }
      stack.push(tri);
      while (stack.length) {
        const s = stack.pop(), a = s[0], b = s[1], c = s[2], ab = d2(a, b), bc = d2(b, c), ca = d2(c, a), mx = Math.max(ab, bc, ca);
        if (mx <= m2) { for (let k = 0; k < 3; k++) { oP.push(s[k][0], s[k][1], s[k][2]); oN.push(s[k][3], s[k][4], s[k][5]); oU.push(s[k][6], s[k][7]); } continue; }
        if (mx === ab) { const m = mid(a, b); stack.push([a, m, c], [m, b, c]); } else if (mx === bc) { const m = mid(b, c); stack.push([a, b, m], [a, m, c]); } else { const m = mid(c, a); stack.push([a, b, m], [m, b, c]); }
      }
    }
    const o = new T.BufferGeometry(); o.setAttribute('position', new T.Float32BufferAttribute(oP, 3)); o.setAttribute('normal', new T.Float32BufferAttribute(oN, 3)); o.setAttribute('uv', new T.Float32BufferAttribute(oU, 2)); return o;
  }
  /* corners at the same place with the same normal and the same texture coordinates become one point: one baked value each */
  function weld(g) {
    const P = g.attributes.position.array, N = g.attributes.normal.array, U = g.attributes.uv.array, n = P.length / 3, seen = new Map(), idx = new Uint32Array(n), oP = [], oN = [], oU = [], r = Math.round;
    for (let i = 0; i < n; i++) {
      const key = r(P[i * 3] * 5e3) + ',' + r(P[i * 3 + 1] * 5e3) + ',' + r(P[i * 3 + 2] * 5e3) + ',' + r(N[i * 3] * 50) + ',' + r(N[i * 3 + 1] * 50) + ',' + r(N[i * 3 + 2] * 50) + ',' + r(U[i * 2] * 2e3) + ',' + r(U[i * 2 + 1] * 2e3);
      let j = seen.get(key); if (j === undefined) { j = oP.length / 3; seen.set(key, j); oP.push(P[i * 3], P[i * 3 + 1], P[i * 3 + 2]); oN.push(N[i * 3], N[i * 3 + 1], N[i * 3 + 2]); oU.push(U[i * 2], U[i * 2 + 1]); }
      idx[i] = j;
    }
    const o = new T.BufferGeometry(); o.setAttribute('position', new T.Float32BufferAttribute(oP, 3)); o.setAttribute('normal', new T.Float32BufferAttribute(oN, 3)); o.setAttribute('uv', new T.Float32BufferAttribute(oU, 2)); o.setIndex(new T.BufferAttribute(idx, 1)); return o;
  }
  const white = (g) => { const c = new Uint8Array(g.attributes.position.count * 3).fill(255); g.setAttribute('color', new T.BufferAttribute(c, 3, true)); };
  /* merge the still scenery by material into a few meshes. me.still lists, in a fixed order, everything the bake knows:
     kind 'vc' (light per corner point), 'lm' (light picture), 'emit' (a lamp face: it gives light), 'occ' (only in the way) */
  function bake(from, into) {
    from.updateMatrixWorld(true);
    const bins = new Map(), kept = [];
    from.traverse((o) => {
      if (!o.isMesh) return;
      if (o.userData.keep) { kept.push(o); return; }
      let g = o.geometry.index ? o.geometry.toNonIndexed() : o.geometry.clone();
      Object.keys(g.attributes).forEach((k) => { if (k !== 'position' && k !== 'normal' && k !== 'uv') g.deleteAttribute(k); });
      g.applyMatrix4(o.matrixWorld);
      if (!bins.has(o.material.uuid)) bins.set(o.material.uuid, { m: o.material, geos: [] });
      bins.get(o.material.uuid).geos.push(g);
    });
    let n = 0;
    bins.forEach((b) => {
      const all = T.BufferGeometryUtils.mergeGeometries(b.geos, false); b.geos.forEach((x) => x.dispose());
      const emit = UNBAKED.has(b.m), g = emit ? weld(all) : weld(tessellate(all, MAX_EDGE)); all.dispose(); if (!emit) white(g);
      const x = new T.Mesh(g, bakedMat(b.m)); x.castShadow = x.receiveShadow = false; x.matrixAutoUpdate = false; into.add(x);
      me.still.push({ name: 'm' + (n++) + ' ' + b.m.name, kind: emit ? 'emit' : 'vc', mesh: x, mat: b.m });
    });
    kept.forEach((o) => {
      into.attach(o); const m = o.material, lm = o.userData.lm;
      if (lm) { me.still.push({ name: lm, kind: 'lm', mesh: o, mat: m, albedo: o.userData.albedo }); return; }
      if (m.transparent) return;                           /* glass: not in the bake */
      if (!m.isMeshStandardMaterial) { me.still.push({ name: 'k' + (n++) + ' ' + m.name, kind: 'occ', mesh: o, mat: m }); return; }
      o.geometry = o.geometry.index ? o.geometry : weld(o.geometry); white(o.geometry); o.material = bakedMat(m);
      me.still.push({ name: 'k' + (n++) + ' ' + m.name, kind: 'vc', mesh: o, mat: m });
    });
  }
  /* for tools/dairy3d_bake_export.py: one entry of me.still with its points in world metres, as base64 */
  const b64 = (ta) => { const u = new Uint8Array(ta.buffer, ta.byteOffset, ta.byteLength); let s = ''; for (let i = 0; i < u.length; i += 32768) s += String.fromCharCode.apply(null, u.subarray(i, i + 32768)); return btoa(s); };
  me.exportMesh = (i) => {
    const e = me.still[i], g = e.mesh.geometry; e.mesh.updateMatrixWorld(true);
    const pos = g.attributes.position.clone().applyMatrix4(e.mesh.matrixWorld), nor = g.attributes.normal.clone().applyNormalMatrix(new T.Matrix3().getNormalMatrix(e.mesh.matrixWorld));
    const idx = g.index ? new Uint32Array(g.index.array) : Uint32Array.from({ length: pos.count }, (_, k) => k), c = e.mat.color || new T.Color(1, 1, 1);
    return { name: e.name, kind: e.kind, points: pos.count, corners: idx.length, albedo: e.albedo || 1,
      mat: { name: e.mat.name, color: [c.r, c.g, c.b], roughness: e.mat.roughness == null ? 0.6 : e.mat.roughness, metalness: e.mat.metalness || 0 },
      pos: b64(pos.array), nor: b64(nor.array), idx: b64(idx), uv: e.kind === 'lm' ? b64(g.attributes.uv.array) : null };
  };

  /* ================= pictures made in code ================= */
  /* the plate pack of a heat exchanger seen from the side: plate edges and the dark gaskets between them */
  let ribMat = null;
  function ribs() {
    if (ribMat) return ribMat;
    const t = ctex(64, 8, (g) => { const v = [58, 120, 190, 232, 240, 205, 140, 70]; for (let i = 0; i < 64; i++) { const c = v[i % 8]; g.fillStyle = 'rgb(' + c + ',' + c + ',' + c + ')'; g.fillRect(i, 0, 1, 8); } }, { repeat: true });
    return (ribMat = variant(mat.steel, { map: t, roughness: 0.42 }, 'plate pack'));
  }
  function packGeo(len, h, w) { const g = box(len, h, w), uv = g.attributes.uv, k = len / 0.128; for (let i = 0; i < uv.count; i++) uv.setX(i, uv.getX(i) * k); return g; }
  /* an engraved steel plate: lines = [[text, px, weight], ...] */
  function plateMat(lines, w, h) {
    const t = ctex(w, h, (g) => {
      const gr = g.createLinearGradient(0, 0, 0, h); gr.addColorStop(0, '#d9dcde'); gr.addColorStop(1, '#bfc3c6'); g.fillStyle = gr; g.fillRect(0, 0, w, h);
      g.strokeStyle = 'rgba(31,35,40,.55)'; g.lineWidth = Math.max(2, h / 60); g.strokeRect(h * 0.05, h * 0.05, w - h * 0.1, h - h * 0.1);
      g.fillStyle = INK; g.textAlign = 'center'; g.textBaseline = 'middle';
      const total = lines.reduce((s, l) => s + l[1] * 1.25, 0); let y = (h - total) / 2;
      lines.forEach((l) => { g.font = (l[2] || 600) + ' ' + l[1] + 'px ' + FONT; y += l[1] * 0.625; g.fillText(l[0], w / 2, y); y += l[1] * 0.625; });
    });
    return new T.MeshStandardMaterial({ map: t, roughness: 0.42, metalness: 0.55, name: 'name plate' });
  }
  /* the machine's own screen: the figures of the record, small. Nothing here is a sample value. */
  function screenMat(id, rec) {
    const t = ctex(800, 500, (g, w, h) => {
      g.fillStyle = '#12181d'; g.fillRect(0, 0, w, h); g.fillStyle = '#212c35'; g.fillRect(0, 0, w, 70);
      g.textBaseline = 'middle'; g.fillStyle = '#e9edf0'; g.font = '600 36px ' + FONT; g.fillText(id + '   Pasteuriser', 26, 36);
      if (!rec) { g.fillStyle = '#8a959d'; g.font = '400 30px ' + FONT; g.fillText('No make lot shown', 26, 130); return; }
      const res = String(rec.result || '').toUpperCase() === 'PASSED' ? 'PASS' : String(rec.result || '').toUpperCase();
      g.strokeStyle = '#e9edf0'; g.lineWidth = 3; g.strokeRect(w - 172, 15, 146, 42); g.textAlign = 'center'; g.font = '700 28px ' + FONT; g.fillText(res, w - 99, 37); g.textAlign = 'left';
      g.fillStyle = AMBER; g.fillRect(26, 92, 8, 86);
      g.fillStyle = '#9aa5ad'; g.font = '400 24px ' + FONT; g.fillText('MAKE LOT', 50, 104); g.fillStyle = '#ffffff'; g.font = '600 50px ' + FONT; g.fillText(rec.make_lot_id, 50, 150);
      g.textAlign = 'right'; g.fillStyle = '#9aa5ad'; g.font = '400 24px ' + FONT; g.fillText('LITRES', w - 30, 104); g.fillStyle = '#ffffff'; g.font = '600 50px ' + FONT; g.fillText(C.num(rec.litres), w - 30, 150); g.textAlign = 'left';
      const row = (y, label, value, limit) => { g.fillStyle = '#9aa5ad'; g.font = '400 26px ' + FONT; g.fillText(label, 26, y); g.fillStyle = '#ffffff'; g.font = '600 34px ' + FONT; g.fillText(value, 300, y); g.fillStyle = '#9aa5ad'; g.font = '400 24px ' + FONT; g.fillText(limit, 560, y); };
      row(230, 'Temperature', fx1(rec.temp_min_c) + ' to ' + fx1(rec.temp_max_c) + ' °C', 'limit ' + fx1(rec.temp_limit_c) + ' °C');
      row(290, 'Holding time', fx0(rec.hold_s) + ' s', 'limit ' + fx0(rec.hold_limit_s) + ' s');
      row(350, 'Start, end', hhmm(rec.t_start) + ' to ' + hhmm(rec.t_end), String(rec.t_start).slice(0, 10));
      g.fillStyle = '#212c35'; g.fillRect(0, h - 64, w, 64); g.fillStyle = '#9aa5ad'; g.font = '400 24px ' + FONT; g.fillText('Record ' + rec.record_id, 26, h - 31);
    });
    const m = new T.MeshBasicMaterial({ map: t, name: 'screen', toneMapped: false }); m.color.setScalar(0.82); return m;
  }
  const fx1 = (v) => Number(v).toFixed(1), fx0 = (v) => String(Math.round(Number(v) * 10) / 10), hhmm = (t) => String(t || '').slice(11, 16);

  /* ================= the hall ================= */
  const HALL = P.hall('process'), X0 = HALL.x0, X1 = HALL.x1, Z0 = HALL.z0, Z1 = HALL.z1, HY = HALL.h, LX = X1 - X0, LZ = Z1 - Z0;
  const LAMPS = []; [-55.5, -46.5, -38.5].forEach((x) => [14.5, 10, 5.5, 1, -3.5, -8].forEach((z) => LAMPS.push([x, z])));
  const LAMP_Y = 6.55, RACK_X = [-54.5, -52.5], RACK_Y = 3.62, DRAIN_X = -45.3;
  const roomFlat = { cast: false, flat: true };
  let floorMesh = null, floorUniforms = null;

  function buildHall() {
    /* walls: pale panels. The picture holds the panels only (a seam every 1.2 m, a small change of tone from panel to
       panel); the light comes from each wall's own light picture */
    const wallPics = {}, wallPic = (len) => wallPics[len] || (wallPics[len] = ctex(2048, 512, (g, w, h) => {
      g.fillStyle = '#f1efeb'; g.fillRect(0, 0, w, h);
      const n = Math.round(len / 1.2); let seed = 7 + Math.round(len); const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
      for (let i = 0; i < n; i++) { const x = i * w / n, a = (rnd() - 0.5) * 0.05; g.fillStyle = a > 0 ? 'rgba(255,255,255,' + a + ')' : 'rgba(40,36,30,' + (-a) + ')'; g.fillRect(x, 0, w / n, h);
        g.fillStyle = 'rgba(60,58,54,.34)'; g.fillRect(x - 1, 0, 2.2, h); g.fillStyle = 'rgba(255,255,255,.3)'; g.fillRect(x + 1.4, 0, 1.4, h); }
    }));
    const wall = (len, tag) => variant(mat.wall, { map: wallPic(len), roughness: 0.62 }, 'wall ' + tag), room = (lm, albedo) => ({ lm: lm, albedo: albedo });
    mesh(new T.PlaneGeometry(LZ, HY).rotateY(PI / 2), wall(LZ, 'west'), root, [X0, HY / 2, (Z0 + Z1) / 2], null, room('wall-w', 0.86));
    mesh(new T.PlaneGeometry(LZ, HY).rotateY(-PI / 2), wall(LZ, 'east'), root, [X1, HY / 2, (Z0 + Z1) / 2], null, room('wall-e', 0.86));
    mesh(new T.PlaneGeometry(LX, HY), wall(LX, 'north'), root, [(X0 + X1) / 2, HY / 2, Z0], null, room('wall-n', 0.86));
    mesh(new T.PlaneGeometry(LX, HY).rotateY(PI), wall(LX, 'south'), root, [(X0 + X1) / 2, HY / 2, Z1], null, room('wall-s', 0.86));
    /* clad columns on the long walls, the roof beams they carry, the panel ceiling */
    const colM = mat.wall;
    const BEAMS = [13.2, 4.0, -5.2];
    BEAMS.forEach((z) => {
      mesh(box(0.34, HY, 0.52), colM, root, [X0 + 0.17, HY / 2, z]); mesh(box(0.34, HY, 0.52), colM, root, [X1 - 0.17, HY / 2, z]);
      mesh(box(LX, 0.62, 0.3), mat.wall, root, [(X0 + X1) / 2, HY - 0.31, z]);
      mesh(box(LX, 0.05, 0.42), mat.wall, root, [(X0 + X1) / 2, HY - 0.645, z]);
    });
    const ceilPic = ctex(1024, 1024, (g, w, h) => { g.fillStyle = '#ecebe8'; g.fillRect(0, 0, w, h); g.fillStyle = 'rgba(40,38,36,.3)'; for (let i = 1; i < 22; i++) g.fillRect(i * w / 22 - 1, 0, 2, h); });
    mesh(new T.PlaneGeometry(LX, LZ).rotateX(PI / 2), variant(mat.wall, { map: ceilPic }, 'ceiling'), root, [(X0 + X1) / 2, HY, (Z0 + Z1) / 2], null, room('ceiling', 0.84));

    /* the resin floor. Its picture holds the resin only: its uneven tone, the falls towards the drain, the walkway
       lines, the joints. The dark under the machines and the pools under the lamps come from its light picture */
    const FW = 2048, fxp = (x) => (x - X0) / LX * FW, fzp = (z) => (z - Z0) / LZ * FW, mx = FW / LX, mz = FW / LZ;
    const floorPic = ctex(FW, FW, (g, w, h) => {
      g.fillStyle = '#b6b4b0'; g.fillRect(0, 0, w, h);
      let seed = 4242; const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
      for (let i = 0; i < 420; i++) { const x = rnd() * w, y = rnd() * h, r = 40 + rnd() * 170, rg = g.createRadialGradient(x, y, 0, x, y, r), d = rnd() < 0.5 ? '255,252,246' : '70,62,52'; rg.addColorStop(0, 'rgba(' + d + ',.035)'); rg.addColorStop(1, 'rgba(' + d + ',0)'); g.fillStyle = rg; g.fillRect(x - r, y - r, r * 2, r * 2); }
      { const x = fxp(DRAIN_X), r = 3.2 * mx, fg = g.createLinearGradient(x - r, 0, x + r, 0); fg.addColorStop(0, 'rgba(60,54,46,0)'); fg.addColorStop(0.5, 'rgba(60,54,46,.13)'); fg.addColorStop(1, 'rgba(60,54,46,0)'); g.fillStyle = fg; g.fillRect(x - r, fzp(-9), 2 * r, fzp(17) - fzp(-9)); }
      g.fillStyle = 'rgba(238,238,234,.6)'; [DRAIN_X + 0.75, DRAIN_X + 3.0].forEach((x) => g.fillRect(fxp(x) - 0.05 * mx, fzp(-8.5), 0.1 * mx, fzp(16.5) - fzp(-8.5)));
      g.fillStyle = 'rgba(52,46,40,.3)'; [-53.5, -40.5].forEach((x) => g.fillRect(fxp(x) - 1, 0, 2, h)); [-5.2, 4.0, 13.2].forEach((z) => g.fillRect(0, fzp(z) - 1, w, 2));
    });
    floorUniforms = { tRefl: { value: null }, uRes: { value: new T.Vector2(1920, 1080) }, uReflK: { value: num('refl', 0.62) } };
    const floorM = variant(mat.floorRaw, { map: floorPic, roughness: 0.46 }, 'floor with the faded copy');
    floorM.customProgramCacheKey = () => 'baked-floor';
    floorM.onBeforeCompile = (sh) => {
      if (!EXPORT) bakedShader(sh, true);
      Object.assign(sh.uniforms, floorUniforms);
      sh.fragmentShader = 'uniform sampler2D tRefl; uniform vec2 uRes; uniform float uReflK;\n' + sh.fragmentShader.replace('#include <opaque_fragment>',
        ['{ vec2 suv = vec2(gl_FragCoord.x / uRes.x, 1.0 - gl_FragCoord.y / uRes.y), px = 1.0 / uRes;',
          '  float nv = clamp(dot(normalize(vViewPosition), normal), 0.0, 1.0), fr = 0.03 + 0.62 * pow(1.0 - nv, 3.2);',
          '  vec3 rc = textureLod(tRefl, suv, 2.2).rgb * 0.36 + textureLod(tRefl, suv + px * vec2(10.0, 4.0), 3.2).rgb * 0.16 + textureLod(tRefl, suv + px * vec2(-10.0, 4.0), 3.2).rgb * 0.16',
          '    + textureLod(tRefl, suv + px * vec2(0.0, -12.0), 3.4).rgb * 0.16 + textureLod(tRefl, suv + px * vec2(0.0, 14.0), 3.4).rgb * 0.16;',
          '  outgoingLight = outgoingLight * (1.0 - 0.55 * fr * uReflK) + rc * fr * uReflK; }',
          '#include <opaque_fragment>'].join('\n'));
    };
    floorMesh = mesh(new T.PlaneGeometry(LX, LZ).rotateX(-PI / 2), floorM, root, [(X0 + X1) / 2, 0, (Z0 + Z1) / 2], null, room('floor', 0.47));
    /* the coved skirting: the resin runs up a low kerb at the foot of every wall */
    const kerbM = mat.floorRaw, kr = 0.05;
    mesh(box(0.16, 0.22, LZ), kerbM, root, [X0 + 0.08, 0.11, (Z0 + Z1) / 2], null, { cast: false, flat: true, ao: 0.8 });
    mesh(box(0.16, 0.22, LZ), kerbM, root, [X1 - 0.08, 0.11, (Z0 + Z1) / 2], null, { cast: false, flat: true, ao: 0.8 });
    mesh(box(LX, 0.22, 0.16), kerbM, root, [(X0 + X1) / 2, 0.11, Z0 + 0.08], null, { cast: false, flat: true, ao: 0.8 });
    mesh(box(LX, 0.22, 0.16), kerbM, root, [(X0 + X1) / 2, 0.11, Z1 - 0.08], null, { cast: false, flat: true, ao: 0.8 });

    /* the drain: a stainless channel with a slotted grate, along the aisle */
    const slot = ctex(32, 64, (g, w, h) => { g.fillStyle = '#c9cdd0'; g.fillRect(0, 0, w, h); g.fillStyle = '#2a2d30'; g.fillRect(7, 10, w - 14, 20); g.fillRect(7, 42, w - 14, 20); }, { repeat: true });
    slot.repeat.set(1, 25 / 0.3);
    mesh(new T.PlaneGeometry(0.18, 25).rotateX(-PI / 2), variant(mat.steel, { map: slot, roughness: 0.4 }, 'grate'), root, [DRAIN_X, 0.006, 4], null, { cast: false, flat: true, keep: true });
    [-0.11, 0.11].forEach((dx) => mesh(box(0.035, 0.012, 25.1), mat.steel, root, [DRAIN_X + dx, 0.004, 4], null, { cast: false, flat: true }));

    /* lamps: flat fittings hung under the roof. The pools on the floor come from the spot lights and the floor picture */
    const lampFace = variant(mat.white, { emissive: new T.Color(PAL.white), emissiveIntensity: num('lamp', 2.6) }, 'lamp face');
    me.lampFace = lampFace; UNBAKED.add(lampFace);
    LAMPS.forEach((l) => {
      mesh(rbox(1.5, 0.07, 0.34, 0.02, 1), mat.white, root, [l[0], LAMP_Y + 0.04, l[1]], null, { cast: false, flat: true, ao: 0.8 });
      mesh(new T.PlaneGeometry(1.4, 0.26).rotateX(PI / 2), lampFace, root, [l[0], LAMP_Y, l[1]], null, { cast: false, recv: false, flat: true });
      [-0.6, 0.6].forEach((dx) => mesh(box(0.03, HY - LAMP_Y - 0.08, 0.03), mat.steelDark, root, [l[0] + dx, (HY + LAMP_Y + 0.08) / 2, l[1]], null, { cast: false, flat: true }));
    });
    /* a fabric air duct under the roof, over the aisle */
    mesh(cyl(0.38, LZ - 1.2, 28, true), mat.white, root, [-42.5, 7.75, (Z0 + Z1) / 2], [PI / 2, 0, 0], { cast: false, flat: true, ao: 0.86 });
    for (let z = Z0 + 2; z < Z1; z += 3) { mesh(new T.TorusGeometry(0.385, 0.014, 6, 28), mat.steelDark, root, [-42.5, 7.75, z], null, { cast: false, flat: true }); mesh(box(0.03, HY - 8.13, 0.03), mat.steelDark, root, [-42.5, (HY + 8.13) / 2, z], null, { cast: false, flat: true }); }

    /* the pipe rack behind the skids: stainless goal posts, two tiers; pipes to the vats go out through the north wall */
    const SB = mat.steelBrushed, SP = PIPE;
    [16.6, 6.6, -3.0, -9.5].forEach((z) => {
      RACK_X.forEach((x) => { mesh(rbox(0.1, RACK_Y, 0.1, 0.012, 1), SB, root, [x, RACK_Y / 2, z]); mesh(rbox(0.26, 0.016, 0.26, 0.004, 1), SP, root, [x, 0.008, z]); });
      [RACK_Y - 0.05].forEach((y) => mesh(rbox(RACK_X[1] - RACK_X[0] + 0.3, 0.08, 0.08, 0.01, 1), SB, root, [(RACK_X[0] + RACK_X[1]) / 2, y, z]));
    });
    const run = (x, y, r, m, extra) => { mesh(cyl(r, LZ - 0.6, 14, true), m, root, [x, y + r, (Z0 + Z1) / 2 - 0.3 + (extra || 0)], [PI / 2, 0, 0], { flat: true }); };
    run(-54.22, RACK_Y, 0.1, mat.white);                                                                 /* insulated: ice water */
    run(-53.9, RACK_Y, 0.052, SP); run(-53.65, RACK_Y, 0.052, SP); run(-53.4, RACK_Y, 0.052, SP); run(-53.14, RACK_Y, 0.04, SP);
        mesh(box(0.34, 0.012, LZ - 0.8), mat.steel, root, [-52.72, RACK_Y + 0.2, (Z0 + Z1) / 2], null, { flat: true });       /* cable tray: a closed one, a mesh would shimmer */
    [-0.17, 0.17].forEach((dx) => mesh(box(0.012, 0.07, LZ - 0.8), mat.steel, root, [-52.72 + dx, RACK_Y + 0.23, (Z0 + Z1) / 2], null, { flat: true }));
    [-53.9, -53.65, -53.4, -53.14].forEach((x) => ringAt(root, [x, RACK_Y + 0.052, Z0 + 0.04], [0, 0, 1], 0.11, 0.02, SP, 20));   /* collars where pipes pass the wall */

    /* the door to the cheese vats, at the end of the aisle */
    { const dx = -43.0, z = Z0 + 0.03;
      mesh(rbox(1.36, 2.36, 0.06, 0.01, 1), SB, root, [dx, 1.18, z], null, { cast: false });
      mesh(rbox(1.16, 2.2, 0.05, 0.012, 1), L.brushed(1.2, 2.2), root, [dx, 1.14, z + 0.03], null, { cast: false });
      mesh(cyl(0.2, 0.012, 28), mat.dark, root, [dx, 1.62, z + 0.06], [PI / 2, 0, 0], { cast: false }); mesh(new T.TorusGeometry(0.2, 0.018, 8, 28), SP, root, [dx, 1.62, z + 0.062], null, { cast: false });
      mesh(rbox(1.12, 0.3, 0.012, 0.004, 1), SP, root, [dx, 0.2, z + 0.06], null, { cast: false }); mesh(rbox(0.03, 0.34, 0.05, 0.01, 1), SP, root, [dx + 0.46, 1.1, z + 0.08], null, { cast: false }); }

    /* the visitors' gallery looks in through the one inside window, on the east wall (behind this camera) */
    P.insideWindows.filter((w) => w.hall === 'process').forEach((w) => {
      const zc = (w.z0 + w.z1) / 2, yc = (w.y0 + w.y1) / 2, len = Math.abs(w.z1 - w.z0), hh = w.y1 - w.y0, x = w.x0 - 0.02;
      mesh(box(0.02, hh, len), mat.dark, root, [x, yc, zc], null, { cast: false, flat: true, ao: 1 });
      mesh(new T.PlaneGeometry(len, hh).rotateY(-PI / 2), mat.glassOffice, root, [x - 0.02, yc, zc], null, { cast: false, recv: false, flat: true, keep: true });
      [[hh + 0.16, len + 0.16, 0], [hh, 0.07, -len / 2], [hh, 0.07, len / 2], [hh, 0.05, -len / 4], [hh, 0.05, 0], [hh, 0.05, len / 4]].forEach((f, i) => { if (i) mesh(box(0.07, f[0] + 0.14, f[1]), SB, root, [x - 0.03, yc, zc + f[2]], null, { cast: false, flat: true }); });
      [w.y0 - 0.035, w.y1 + 0.035].forEach((y) => mesh(box(0.07, 0.07, len + 0.14), SB, root, [x - 0.03, y, zc], null, { cast: false, flat: true }));
    });
  }

  /* a silo's alcove: the foot of the outdoor silo reached from inside the hall. Never a window. */
  function alcove(n) {
    const m = P.machine('SILO-' + n), a = m.alcove, zc = (a.z0 + a.z1) / 2, dep = a.x1 - X0, wd = a.z1 - a.z0, xm = X0 + dep / 2, SB = mat.steelBrushed, SP = PIPE;
    [a.z0 + 0.04, a.z1 - 0.04].forEach((z) => mesh(rbox(dep, a.h, 0.08, 0.02, 1), mat.white, root, [xm, a.h / 2, z], null, { ao: 0.92 }));
    mesh(rbox(dep, 0.42, wd, 0.02, 1), mat.white, root, [xm, a.h - 0.21, zc], null, { flat: true });
    mesh(new T.PlaneGeometry(wd - 0.16, a.h - 0.42).rotateY(PI / 2), mat.dark, root, [X0 + 0.01, (a.h - 0.42) / 2, zc], null, { cast: false, flat: true });
    mesh(new T.CylinderGeometry(2, 2, a.h - 0.44, 28, 1, true, PI / 2 - 0.66, 1.32), L.brushed(2.6, 2.4), root, [X0 - 1.65, (a.h - 0.44) / 2, zc], null, { cast: false, flat: true, ao: 0.62 });
    [a.z0 + 0.105, a.z1 - 0.105].forEach((z) => mesh(rbox(0.05, a.h - 0.42, 0.05, 0.008, 1), SB, root, [a.x1 - 0.01, (a.h - 0.42) / 2, z])); mesh(rbox(0.05, 0.05, wd - 0.1, 0.008, 1), SB, root, [a.x1 - 0.01, a.h - 0.44, zc]);
    /* the manhole door with its hand wheel, the outlet with a valve, a sample cock, a gauge */
    mesh(cyl(0.27, 0.06, 28), SP, root, [X0 + 0.38, 1.3, zc], [0, 0, PI / 2], { ao: 0.85 }); mesh(new T.TorusGeometry(0.29, 0.022, 8, 28), SB, root, [X0 + 0.4, 1.3, zc], [0, PI / 2, 0], { ao: 0.85 });
    mesh(new T.TorusGeometry(0.11, 0.014, 8, 20), SP, root, [X0 + 0.5, 1.3, zc], [0, PI / 2, 0]); rod(root, [X0 + 0.4, 1.3, zc], [X0 + 0.5, 1.3, zc], 0.016, SP, 8);
    mesh(cyl(0.05, 0.03, 16), mat.white, root, [X0 + 0.36, 2.0, zc - 0.5], [0, 0, PI / 2]);
    const pz = zc + 0.62, top = RACK_Y + 0.052 + 0.115 + (n % 2) * 0.0;
    pipe(root, [[X0 + 0.3, 0.46, pz], [a.x1 + 0.4, 0.46, pz], [a.x1 + 0.4, top, pz], [-53.65, top, pz], [-53.65, RACK_Y + 0.07, pz]], 0.05, SP, { unions: 1.6, bend: 0.14 });
    mesh(cyl(0.085, 0.05, 18), SP, root, [X0 + 0.95, 0.46, pz], [0, 0, PI / 2]); rod(root, [X0 + 0.95, 0.5, pz], [X0 + 0.95, 0.74, pz], 0.012, SP, 8); mesh(rbox(0.03, 0.03, 0.2, 0.008, 1), mat.dark, root, [X0 + 0.95, 0.75, pz + 0.06]);
    mesh(new T.PlaneGeometry(0.62, 0.17).rotateY(PI / 2), plateMat([['SILO-' + n, 92, 700]], 512, 140), root, [a.x1 + 0.004, a.h - 0.2, zc], null, { cast: false, keep: true });
  }

  /* ================= the machines ================= */
  function foot(g, x, z, h) {
    mesh(cyl(0.055, 0.018, 16), mat.steel, g, [x, 0.009, z]); mesh(cyl(0.016, h, 8), mat.steel, g, [x, h / 2, z]); mesh(cyl(0.03, 0.026, 6), mat.steel, g, [x, h - 0.03, z]);
  }
  /* a valve with its air actuator and control head standing on (x, y, z) */
  function actuatedValve(g, x, y, z, r, two) {
    const SP = PIPE;
    mesh(new T.SphereGeometry(r, 18, 12), SP, g, [x, y, z]); if (two) mesh(new T.SphereGeometry(r, 18, 12), SP, g, [x, y - r * 2.5, z]);
    mesh(cyl(r * 0.42, r * 1.5, 12), SP, g, [x, y + r * 1.6, z]); mesh(cyl(r * 1.05, r * 4, 22), mat.steelBrushed, g, [x, y + r * 4.3, z]);
    mesh(cyl(r * 1.1, 0.012, 22), SP, g, [x, y + r * 2.34, z]); mesh(cyl(r * 0.9, r * 1.7, 20), mat.dark, g, [x, y + r * 7.1, z]); mesh(new T.SphereGeometry(r * 0.9, 20, 8, 0, PI * 2, 0, PI / 2), mat.dark, g, [x, y + r * 7.95, z]).scale.y = 0.5;
  }

  /* a pasteuriser skid, modelled with its flow along its own +x (plan.js: rot). Its front (+z) looks onto the aisle.
     South end: balance tank, feed pump, the flow-divert valve; middle: the plate heat exchanger in three sections;
     behind: the holding tube, five passes, most of it under an insulated hood; north end: the control cabinet. */
  function skid(m, rec, hero) {
    const g = new T.Group(); g.position.set(m.x, 0, m.z); g.rotation.y = m.rot; root.add(g);
    const SB = mat.steelBrushed, SP = PIPE, SD = mat.steelDark, R = 0.038, PM = hero ? AMBER_PIPE : SP, PR = hero ? 0.044 : R;
    /* base frame on adjustable feet */
    [-1.6, 1.6].forEach((z) => mesh(rbox(5.8, 0.08, 0.08, 0.022, 2), SB, g, [0, 0.24, z])); [-2.86, -1.45, 0, 1.45, 2.86].forEach((x) => mesh(rbox(0.08, 0.078, 3.14, 0.022, 2), SB, g, [x, 0.24, 0]));
    [-2.8, -0.95, 0.95, 2.8].forEach((x) => [-1.6, 1.6].forEach((z) => foot(g, x, z, 0.2)));

    /* balance tank */
    const tx = -2.15, tz = 0.62, tr = 0.5, ty0 = 0.86, ty1 = 1.95;
    mesh(lathe([[0.05, 0.6], [0.075, 0.64], [tr - 0.03, ty0 - 0.03], [tr, ty0], [tr, ty1], [tr + 0.014, ty1 + 0.008], [tr + 0.014, ty1 + 0.03], [tr - 0.02, ty1 + 0.036]], 48), L.brushed(3.1, 1.1), g, [tx, 0, tz]);
    { const lid = []; for (let i = 0; i <= 7; i++) { const a = i / 7 * PI / 2; lid.push([(tr - 0.02) * Math.cos(a), ty1 + 0.036 + 0.085 * Math.sin(a)]); } mesh(lathe(lid, 48), SP, g, [tx, 0, tz]); }
    [ty0 + 0.03, ty1 - 0.07].forEach((y) => mesh(new T.TorusGeometry(tr + 0.003, 0.011, 8, 48), SP, g, [tx, y, tz], [PI / 2, 0, 0]));
    [0.5, 2.6, 4.7].forEach((a) => { const c = Math.cos(a), s = Math.sin(a); rod(g, [tx + c * 0.47, 0.02, tz + s * 0.47], [tx + c * 0.47, ty0 + 0.12, tz + s * 0.47], 0.028, SB, 10); mesh(cyl(0.055, 0.018, 16), SP, g, [tx + c * 0.47, 0.009, tz + s * 0.47]); });
    mesh(cyl(0.05, 0.14, 16), SP, g, [tx + 0.15, ty1 + 0.14, tz + 0.13]); mesh(cyl(0.07, 0.03, 16), SP, g, [tx + 0.15, ty1 + 0.2, tz + 0.13]);
    mesh(cyl(0.026, 0.2, 10), SP, g, [tx - 0.2, ty1 + 0.2, tz + 0.26]); mesh(rbox(0.09, 0.1, 0.09, 0.02, 1), mat.white, g, [tx - 0.2, ty1 + 0.34, tz + 0.26]);
    mesh(new T.TorusGeometry(0.07, 0.01, 6, 14, PI), SP, g, [tx + 0.05, ty1 + 0.12, tz - 0.22], [0, 0.5, 0]);
    pipe(g, [[tx, 0.61, tz], [tx, 0.5, tz], [-1.52, 0.5, tz]], PR, PM, { bend: 0.08 });
    /* feed pump */
    mesh(rbox(1.0, 0.02, 0.5, 0.004, 1), SB, g, [-1.25, 0.29, tz]); mesh(box(0.36, 0.1, 0.24), SB, g, [-1.12, 0.35, tz]);
    mesh(cyl(0.17, 0.09, 28), SP, g, [-1.47, 0.5, tz], [0, 0, PI / 2]); mesh(cyl(0.075, 0.05, 18), SP, g, [-1.535, 0.5, tz], [0, 0, PI / 2]); mesh(cyl(0.1, 0.07, 20), SB, g, [-1.4, 0.5, tz], [0, 0, PI / 2]);
    mesh(cyl(0.135, 0.5, 28), SB, g, [-1.12, 0.5, tz], [0, 0, PI / 2]); mesh(new T.SphereGeometry(0.135, 24, 10, 0, PI * 2, 0, PI / 2), SB, g, [-0.87, 0.5, tz], [0, 0, -PI / 2]).scale.y = 0.45;

    /* plate heat exchanger */
    const zc = 0.9, xh = -0.55, xf = 1.35, xe = 2.05, py0 = 0.5, py1 = 1.7, Y_LO = 0.8, Y_HI = 1.48;
    [xh, xf].forEach((x) => mesh(rbox(0.07, 1.46, 0.82, 0.014, 2), SB, g, [x, 1.13, zc])); [0.15, 0.82].forEach((x) => mesh(rbox(0.07, 1.32, 0.72, 0.012, 1), SB, g, [x, 1.12, zc]));
    [zc - 0.3, zc + 0.3].forEach((z) => { mesh(box(0.07, 0.42, 0.1), SB, g, [xh, 0.21, z]); mesh(rbox(0.16, 0.014, 0.18, 0.004, 1), SP, g, [xh, 0.007, z]); });
    mesh(rbox(0.07, 1.95, 0.14, 0.012, 1), SB, g, [xe, 0.975, zc]); mesh(rbox(0.2, 0.014, 0.24, 0.004, 1), SP, g, [xe, 0.007, zc]);
    mesh(rbox(xe - xh + 0.18, 0.1, 0.08, 0.014, 1), SB, g, [(xh + xe) / 2, 1.91, zc]); mesh(rbox(xe - xh + 0.1, 0.05, 0.06, 0.01, 1), SB, g, [(xh + xe) / 2, 0.42, zc]);
    [[xh + 0.035, 0.115], [0.185, 0.785], [0.855, xf - 0.035]].forEach((s) => mesh(packGeo(s[1] - s[0], py1 - py0, 0.62), ribs(), g, [(s[0] + s[1]) / 2, (py0 + py1) / 2, zc]));
    [zc - 0.37, zc + 0.37].forEach((z) => [0.6, 0.97, 1.34, 1.68].forEach((y) => {
      rod(g, [xh - 0.11, y, z], [xf + 0.34, y, z], 0.014, SP, 8);
      if (hero) [xh - 0.052, xf + 0.052].forEach((x) => { mesh(cyl(0.031, 0.03, 6), SP, g, [x + (x < 0 ? -0.004 : 0.004), y, z], [0, 0, PI / 2]); mesh(cyl(0.04, 0.006, 14), SP, g, [x < 0 ? xh - 0.038 : xf + 0.038, y, z], [0, 0, PI / 2]); });
    }));
    [Y_LO, Y_HI].forEach((y) => [0.72, 1.08].forEach((z) => { ringAt(g, [xh - 0.05, y, z], [1, 0, 0], 0.062, 0.035, SP, 18); if (hero) for (let i = 0; i < 6; i++) { const a = i / 6 * PI * 2; mesh(cyl(0.008, 0.012, 6), SP, g, [xh - 0.072, y + Math.sin(a) * 0.05, z + Math.cos(a) * 0.05], [0, 0, PI / 2]); } }));
    [0.15, 0.82].forEach((x, i) => {                                                                       /* service connections on the frames between the sections: hot water, ice water */
      [0.72, 1.5].forEach((y) => { ringAt(g, [x, y, zc + 0.37], [0, 0, 1], 0.058, 0.03, SP, 18); pipe(g, [[x, y, zc + 0.36], [x, y, zc + 0.56], [x, 0.36, zc + 0.56], [x, 0.36, -1.3 + i * 0.2]], R, SP, { bend: 0.09 }); });
    });
    pipe(g, [[-1.47, 0.62, 0.72], [-1.47, Y_LO, 0.72], [xh - 0.04, Y_LO, 0.72]], PR, PM, { bend: 0.09 });                                   /* pump to the first section */
    pipe(g, [[xh - 0.04, Y_HI, 1.08], [-1.52, Y_HI, 1.08], [-1.52, RACK_Y + 0.3, 1.08], [-1.52, RACK_Y + 0.3, -3.4], [-1.52, RACK_Y + 0.11, -3.4]], PR, PM, { unions: 1.4, bend: 0.11 });     /* pasteurised milk out, up to the rack and on to the vats */
    pipe(g, [[xh - 0.04, Y_LO, 1.08], [-0.75, Y_LO, 1.08], [-0.75, 0.36, 1.08], [-0.75, 0.36, -0.5]], R, SP, { bend: 0.09 });

    /* holding tube: five passes on a rack under an insulated canopy (top, back and ends). The front is open: the tube shows */
    const hz = -1.05, HR = 0.046, rows = [0, 1, 2, 3, 4].map((i) => 1.22 + 0.25 * i), hx0 = -2.2, hx1 = 2.2, canopy = L.brushed(4.9, 1.4);
    rows.forEach((y, i) => {
      rod(g, [hx0, y, hz], [hx1, y, hz], HR, PM, 14);
      if (i < 4) mesh(new T.TorusGeometry(0.125, HR, 12, 14, PI), PM, g, [i % 2 === 0 ? hx0 : hx1, y + 0.125, hz], [0, 0, i % 2 === 0 ? PI / 2 : -PI / 2]);
      [-1.4, 0.2, 1.8].forEach((x) => ringAt(g, [x, y, hz], [1, 0, 0], HR * 1.4, 0.034, SP, 16));
    });
    [-1.4, 0.2, 1.8].forEach((x) => mesh(rbox(0.06, 1.42, 0.014, 0.004, 1), SB, g, [x, 1.72, hz - 0.055], null, { ao: 0.8 }));
    mesh(rbox(4.98, 1.46, 0.06, 0.02, 1), canopy, g, [0, 1.72, hz - 0.24], null, { ao: 0.62 });
    mesh(rbox(5.06, 0.26, 0.66, 0.045, 3), canopy, g, [0, 2.53, hz + 0.02]);
    [-2.49, 2.49].forEach((x) => mesh(rbox(0.06, 1.46, 0.52, 0.02, 1), SB, g, [x, 1.72, hz - 0.01], null, { ao: 0.85 }));
    [-1.6, -0.55, 0.5, 1.55].forEach((x) => { mesh(box(0.035, 1.4, 0.008), SB, g, [x, 1.72, hz - 0.208], null, { ao: 0.7 }); if (hero) for (let k = 0; k < 4; k++) mesh(cyl(0.009, 0.006, 8), SP, g, [x, 2.46 + (k % 2) * 0.14, hz + 0.352 ], [PI / 2, 0, 0]); });
    [-2.3, 0, 2.3].forEach((x) => mesh(rbox(0.07, 0.74, 0.07, 0.01, 1), SB, g, [x, 0.64, hz - 0.24], null, { ao: 0.85 }));
    [-1.7, 1.7].forEach((x) => { mesh(rbox(0.012, 0.09, 0.07, 0.003, 1), SP, g, [x, 2.7, hz]); mesh(new T.TorusGeometry(0.028, 0.008, 6, 14), SP, g, [x, 2.74, hz], [0, PI / 2, 0]); });
    /* the hot-water set under the hood */
    mesh(rbox(0.9, 0.62, 0.42, 0.03, 1), SB, g, [1.55, 0.62, hz], null, { ao: 0.72 }); mesh(cyl(0.19, 0.62, 22), SB, g, [0.55, 0.62, hz], null, { ao: 0.72 }); mesh(new T.SphereGeometry(0.19, 22, 8, 0, PI * 2, 0, PI / 2), SB, g, [0.55, 0.93, hz], null, { ao: 0.72 }).scale.y = 0.5;
    pipe(g, [[0.82, 1.3, zc - 0.36], [0.82, 1.3, -0.45], [2.66, 1.3, -0.45], [2.66, rows[0], hz], [hx1, rows[0], hz]], PR, PM, { bend: 0.1 });   /* from the heating section into the holding tube */
    /* out of the holding tube, past the temperature sensor, into the flow-divert valve */
    const vx = -2.66, vz = -0.34, vy = 1.3;
    pipe(g, [[hx0, rows[4], hz], [vx, rows[4], hz], [vx, rows[4], -0.72], [vx, vy, -0.72], [vx, vy, vz - 0.05]], PR, PM, { bend: 0.1 });
    rod(g, [vx, 1.9, -0.72], [vx - 0.12, 1.9, -0.72], 0.016, SP, 8); mesh(cyl(0.05, 0.085, 18), mat.white, g, [vx - 0.16, 1.9, -0.72], [0, 0, PI / 2]); mesh(cyl(0.052, 0.012, 18), mat.dark, g, [vx - 0.205, 1.9, -0.72], [0, 0, PI / 2]);
    actuatedValve(g, vx, vy, vz, 0.075, true);
    pipe(g, [[vx + 0.05, vy, vz], [-0.95, vy, vz], [-0.95, vy, 0.72], [-0.95, Y_HI, 0.72], [xh - 0.04, Y_HI, 0.72]], PR, PM, { bend: 0.1 });            /* forward flow: back to the heat exchanger to give its heat away */
    pipe(g, [[vx, vy - 0.19, vz + 0.05], [vx, vy - 0.19, 0.02], [vx, 2.2, 0.02], [tx - 0.17, 2.2, tz - 0.14], [tx - 0.17, ty1 + 0.08, tz - 0.14]], R, SP, { bend: 0.1 });   /* divert: back to the balance tank */
    mesh(cyl(0.05, 0.05, 16), SP, g, [tx - 0.17, ty1 + 0.075, tz - 0.14]);
    /* feed from the rack down into the balance tank; the thin amber line beside it marks the followed milk (drawn) */
    const fxp = tx + 0.15, fzp = tz + 0.13;
    pipe(g, [[fxp, RACK_Y + 0.11, -3.65], [fxp, RACK_Y + 0.3, -3.65], [fxp, RACK_Y + 0.3, fzp], [fxp, ty1 + 0.2, fzp]], PR, PM, { unions: 1.4, bend: 0.11 });
    if (hero) {                                              /* two small plates an expert looks for */
      mesh(new T.PlaneGeometry(0.62, 0.155), plateMat([['HOLDING TUBE', 104, 700]], 1024, 256), g, [0.55, 2.53, hz + 0.3565], null, { cast: false, keep: true });
      rod(g, [vx, 1.85, vz], [vx - 0.14, 1.98, vz + 0.1], 0.008, SP, 6); mesh(rbox(0.46, 0.13, 0.008, 0.003, 1), SP, g, [vx - 0.36, 2.02, vz + 0.1]);
      mesh(new T.PlaneGeometry(0.44, 0.11), plateMat([['FLOW-DIVERT VALVE', 86, 700]], 1024, 256), g, [vx - 0.36, 2.02, vz + 0.1055], null, { cast: false, keep: true });
    }

    /* control cabinet with the machine's own screen, turned towards the aisle */
    const c = new T.Group(); c.position.set(2.5, 0, 1.52); c.rotation.y = -0.62; g.add(c);
    mesh(rbox(0.14, 1.0, 0.14, 0.016, 1), SB, c, [0, 0.5, -0.02]); mesh(cyl(0.17, 0.018, 24), SP, c, [0, 0.009, -0.02]);
    mesh(rbox(0.8, 1.0, 0.28, 0.05, 4), L.brushed(1.2, 1.2), c, [0, 1.5, 0]); mesh(rbox(0.73, 0.93, 0.02, 0.012, 1), SB, c, [0, 1.5, 0.142]);
    mesh(rbox(0.86, 0.03, 0.34, 0.01, 1), SB, c, [0, 2.01, 0.01]);
    mesh(rbox(0.56, 0.37, 0.014, 0.008, 1), mat.dark, c, [0, 1.66, 0.155]);
    mesh(new T.PlaneGeometry(0.512, 0.32), screenMat(m.id, rec), c, [0, 1.66, 0.1635], null, { cast: false, recv: false, keep: true });
    [-0.22, -0.1, 0.02].forEach((x, i) => { mesh(cyl(0.024, 0.012, 16), SP, c, [x, 1.33, 0.155], [PI / 2, 0, 0]); mesh(cyl(0.017, 0.02, 14), i === 1 ? mat.white : mat.dark, c, [x, 1.33, 0.165], [PI / 2, 0, 0]); });
    mesh(cyl(0.045, 0.01, 18), mat.warmGrey, c, [0.24, 1.33, 0.155], [PI / 2, 0, 0]); mesh(cyl(0.03, 0.035, 16), mat.dark, c, [0.24, 1.33, 0.175], [PI / 2, 0, 0]);
    mesh(rbox(0.022, 0.15, 0.03, 0.008, 1), SP, c, [0.325, 1.6, 0.165]);
    mesh(new T.PlaneGeometry(0.3, 0.075), plateMat([[m.id, 96, 700]], 512, 128), c, [0, 1.905, 0.1535], null, { cast: false, keep: true });
    /* name plates: on the hood, facing the aisle; on the head of the heat exchanger */
    mesh(rbox(0.84, 0.215, 0.008, 0.003, 1), SP, g, [-0.7, 2.53, hz + 0.351]);
    mesh(new T.PlaneGeometry(0.82, 0.195), plateMat([[m.id + '  ·  PASTEURISER', 76, 700]], 1024, 244), g, [-0.7, 2.53, hz + 0.3565], null, { cast: false, keep: true });
    if (hero) {
      mesh(new T.PlaneGeometry(0.36, 0.2).rotateY(-PI / 2), plateMat([[m.id, 110, 700], ['Plate heat exchanger', 44, 600], ['Record id ' + m.id, 38, 500]], 720, 400), g, [xh - 0.0365, 1.15, zc], null, { cast: false, keep: true });
      [[-0.16, 0.085], [0.16, 0.085], [-0.16, -0.085], [0.16, -0.085]].forEach((p) => mesh(cyl(0.007, 0.006, 8), SP, g, [xh - 0.037, 1.15 + p[1], zc + p[0]], [0, 0, PI / 2]));
    }
    return g;
  }

  /* a separator: a heavy base, the drive housing, the polished bowl hood with its clamp ring, the motor at the side */
  function separator(m, past) {
    const g = new T.Group(); g.position.set(m.x, 0, m.z); root.add(g);
    const SB = mat.steelBrushed, SP = PIPE;
    [[-0.5, -0.38], [0.5, -0.38], [-0.5, 0.38], [0.5, 0.38]].forEach((p) => mesh(cyl(0.075, 0.12, 16), mat.dark, g, [p[0], 0.06, p[1]]));
    mesh(rbox(1.26, 0.3, 1.02, 0.035, 3), L.brushed(1.3, 1.0), g, [0, 0.27, 0]);
    mesh(cyl(0.47, 0.44, 40), L.brushed(2.9, 0.5), g, [0, 0.64, 0]);
    mesh(lathe(smooth([[0.47, 0.86], [0.56, 0.875], [0.585, 0.95], [0.585, 1.1], [0.555, 1.2], [0.44, 1.4], [0.31, 1.55], [0.21, 1.62], [0.17, 1.66], [0.165, 1.8], [0.11, 1.835], [0.0, 1.84]], 40), 56), SP, g, [0, 0, 0]);
    mesh(new T.TorusGeometry(0.575, 0.024, 10, 56), SB, g, [0, 0.885, 0], [PI / 2, 0, 0]);
    for (let i = 0; i < 12; i++) { const a = i / 12 * PI * 2 + 0.2; mesh(cyl(0.016, 0.03, 6), SP, g, [Math.cos(a) * 0.6, 0.885, Math.sin(a) * 0.6], [0, -a, PI / 2]); }
    [-0.3, 0, 0.3].forEach((x) => mesh(rbox(0.2, 0.012, 0.008, 0.003, 1), mat.dark, g, [x, 0.3, 0.512]));      /* the drive is inside the base: only its air slots show */
    mesh(cyl(0.095, 0.14, 20), SP, g, [0, 1.9, 0]); ringAt(g, [0, 1.84, 0], [0, 1, 0], 0.13, 0.03, SP, 20);
    mesh(cyl(0.012, 0.1, 8), SP, g, [0.1, 1.98, 0.1]); mesh(cyl(0.05, 0.028, 20), mat.white, g, [0.1, 2.05, 0.1], [0, 0.7, PI / 2]);
    /* milk in from the heat exchanger and back to it, over a post */
    const dz = past.z - m.z, px = past.x + 0.55 - m.x;
    pipe(g, [[0, 1.95, 0], [0, 2.34, 0], [px, 2.34, 0], [px, 2.34, dz - 0.15], [px, 1.76, dz - 0.15]], 0.038, SP, { unions: 1.5, bend: 0.11 });
    pipe(g, [[0, 1.9, 0.12], [0, 2.16, 0.16], [px + 0.16, 2.16, 0.16], [px + 0.16, 2.16, dz - 0.82], [px + 0.16, 1.76, dz - 0.82]], 0.038, SP, { unions: 1.5, bend: 0.11 });
    return g;
  }

  /* the cleaning station: four insulated tanks, a pump, a heater, the valve row, its cabinet */
  function cip(m) {
    const g = new T.Group(); g.position.set(m.x, 0, m.z); root.add(g);
    const SB = mat.steelBrushed, SP = PIPE, tank = L.brushed(4.9, 2.2), r = 0.78;
    [-3, -1, 1, 3].forEach((x, i) => {
      mesh(lathe([[0.06, 0.5], [0.09, 0.54], [r - 0.04, 0.78], [r, 0.82], [r, 2.86]].concat((() => { const d = []; for (let k = 1; k <= 7; k++) { const a = k / 7 * PI / 2; d.push([r * Math.cos(a), 2.86 + 0.3 * Math.sin(a)]); } return d; })()), 44), tank, g, [x, 0, 0.3]);
      [0.9, 1.85, 2.8].forEach((y) => mesh(new T.TorusGeometry(r + 0.002, 0.012, 6, 44), SP, g, [x, y, 0.3], [PI / 2, 0, 0]));
      [0.4, 2.5, 4.6].forEach((a) => { rod(g, [x + Math.cos(a) * 0.72, 0.02, 0.3 + Math.sin(a) * 0.72], [x + Math.cos(a) * 0.72, 0.95, 0.3 + Math.sin(a) * 0.72], 0.035, SB, 10); mesh(cyl(0.07, 0.018, 16), SP, g, [x + Math.cos(a) * 0.72, 0.009, 0.3 + Math.sin(a) * 0.72]); });
      mesh(cyl(0.22, 0.07, 24), SP, g, [x, 3.18, 0.3]); mesh(cyl(0.03, 0.3, 10), SP, g, [x + 0.4, 3.2, 0.3]);
      pipe(g, [[x, 0.52, 0.3], [x, 0.42, 0.3], [x, 0.42, -0.85]], 0.04, SP, { bend: 0.09 }); actuatedValve(g, x, 0.42, -0.6, 0.06, false);
      pipe(g, [[x + 0.3, 3.1, 0.1], [x + 0.3, 3.3, -0.3], [x + 0.3, 3.3, -0.95], [x + 0.3, 0.72, -0.95]], 0.032, SP, { bend: 0.09 });
      mesh(new T.PlaneGeometry(0.44, 0.14), plateMat([[['LYE', 'ACID', 'WATER', 'RECOVERED'][i], 84, 700]], 512, 160), g, [x, 1.9, 0.3 - r - 0.004], [0, PI, 0], { cast: false, keep: true });
    });
    rod(g, [-3.6, 0.42, -0.85], [3.4, 0.42, -0.85], 0.045, SP, 12); rod(g, [-3.4, 0.72, -0.95], [3.6, 0.72, -0.95], 0.04, SP, 12);
    mesh(cyl(0.16, 0.09, 24), SP, g, [-3.72, 0.42, -0.85], [0, 0, PI / 2]); mesh(cyl(0.13, 0.46, 24), SB, g, [-3.72, 0.42, -0.5], [PI / 2, 0, 0]); mesh(rbox(0.4, 0.2, 0.7, 0.02, 1), SB, g, [-3.72, 0.16, -0.6]);
    mesh(cyl(0.12, 2.2, 22), mat.white, g, [0.4, 1.12, -1.0], [0, 0, PI / 2]); [-0.74, 1.54].forEach((x) => { ringAt(g, [x, 1.12, -1.0], [1, 0, 0], 0.13, 0.03, SP, 22); mesh(rbox(0.06, 1.0, 0.06, 0.01, 1), SB, g, [x, 0.5, -1.0]); });
    mesh(rbox(0.12, 0.9, 0.12, 0.014, 1), SB, g, [3.75, 0.45, -0.9]); mesh(rbox(0.7, 0.9, 0.26, 0.026, 2), SB, g, [3.75, 1.35, -0.9]); mesh(rbox(0.4, 0.26, 0.012, 0.006, 1), mat.dark, g, [3.75, 1.5, -1.034]);
    mesh(new T.PlaneGeometry(0.3, 0.075), plateMat([[m.id, 96, 700]], 512, 128), g, [3.75, 1.72, -1.035], [0, PI, 0], { cast: false, keep: true });
    return g;
  }

  /* what stands about in a hall in use, in steel, white and dark grey only (drawn, not recorded) */
  function extras(hm) {
    const SB = mat.steelBrushed, SP = PIPE;
    /* a sample trolley: bottles in a white crate, a clipboard */
    { const g = new T.Group(); g.position.set(hm.x + num('tx', 3.2), 0, hm.z + num('tz', -0.9)); g.rotation.y = 0.35; root.add(g);
      mesh(rbox(0.9, 0.03, 0.52, 0.012, 1), SB, g, [0, 0.88, 0]); mesh(rbox(0.84, 0.02, 0.46, 0.008, 1), SB, g, [0, 0.3, 0]);
      [[-0.41, -0.22], [0.41, -0.22], [-0.41, 0.22], [0.41, 0.22]].forEach((p) => { rod(g, [p[0], 0.1, p[1]], [p[0], 0.88, p[1]], 0.016, SP, 8); mesh(cyl(0.045, 0.03, 14), mat.dark, g, [p[0], 0.045, p[1]], [0, 0, PI / 2]); });
      rod(g, [-0.47, 0.98, -0.22], [-0.47, 0.98, 0.22], 0.014, SP, 8); [-0.22, 0.22].forEach((z) => rod(g, [-0.41, 0.88, z], [-0.47, 0.98, z], 0.014, SP, 8));
      mesh(rbox(0.44, 0.16, 0.32, 0.02, 2), mat.white, g, [0.16, 0.975, 0.02]);
      for (let i = 0; i < 6; i++) { const x = 0.03 + (i % 3) * 0.13, z = -0.05 + Math.floor(i / 3) * 0.14; mesh(cyl(0.035, 0.2, 12), mat.white, g, [x, 1.02, z]); mesh(cyl(0.022, 0.03, 10), mat.dark, g, [x, 1.135, z]); }
      mesh(rbox(0.23, 0.012, 0.32, 0.004, 1), mat.white, g, [-0.24, 0.9, 0.02], [0, 0.2, 0]); mesh(rbox(0.3, 0.2, 0.38, 0.02, 1), mat.white, g, [0, 0.42, 0]); }
    /* a wash-down hose on its reel */
    { const g = new T.Group(); g.position.set(hm.x + num('rx', -0.6), 0, hm.z + num('rz', 3.4)); g.rotation.y = PI / 2; root.add(g);
      mesh(rbox(0.3, 0.02, 0.3, 0.005, 1), SP, g, [0, 0.01, 0]); mesh(rbox(0.07, 1.3, 0.07, 0.012, 1), SB, g, [0, 0.65, 0]);
      [-0.03, -0.21].forEach((z) => mesh(cyl(0.32, 0.025, 28), SB, g, [0, 1.22, z + 0.12], [PI / 2, 0, 0]));
      for (let i = 0; i < 5; i++) mesh(new T.TorusGeometry(0.21 + (i % 2) * 0.035, 0.022, 8, 28), mat.white, g, [0, 1.22, 0.07 - i * 0.032]);
      rod(g, [0.22, 1.2, 0], [0.22, 0.5, 0], 0.022, mat.white, 8); mesh(cyl(0.026, 0.16, 10), SP, g, [0.22, 0.42, 0]); }
    /* a wall sign in dark grey */
    { const t = ctex(1024, 256, (g, w, h) => { g.fillStyle = L.css(PAL.darkGrey); g.fillRect(0, 0, w, h); g.fillStyle = L.css(PAL.white); g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = '700 96px ' + FONT; g.fillText('PROCESS HALL', w / 2, 96); g.font = '500 54px ' + FONT; g.fillText('Raw side  ·  hairnet and coat', w / 2, 190); });
      mesh(new T.PlaneGeometry(2.4, 0.6).rotateY(PI / 2), new T.MeshStandardMaterial({ map: t, roughness: 0.6, name: 'wall sign' }), root, [X0 + 0.012, num('sy', 5.7), hm.z + num('sz', -7.5)], null, { cast: false, keep: true }); }
  }

  /* ================= people: ready-made figures (Microsoft Rocketbox, MIT), as in the old 3D page's dress.js (deleted, #273) ================= */
  async function people(scene, cast) {
    const BASE = new URL('../models/rocketbox/', document.baseURI).href, gltf = new T.GLTFLoader(), txl = new T.TextureLoader();
    const AV = { man: ['Medical_Male_01', ['m152_body_color.jpg', 'm152_head_color.jpg', 'm152_opacity_color.png']], woman: ['Medical_Female_01', ['f152_body_color.jpg', 'f152_head_color.jpg', 'f152_opacity_color.png']] };
    const load = (u) => new Promise((ok, no) => gltf.load(BASE + u, ok, undefined, no));
    const map = (n) => new Promise((ok, no) => txl.load(BASE + n, (t) => { t.colorSpace = T.SRGBColorSpace; t.anisotropy = 4; ok(t); }, undefined, no));
    const who = Array.from(new Set(cast.map((c) => c[0])));
    const files = await Promise.all(who.map((k) => load(AV[k][0] + '.glb')).concat([load('poses.glb')])), maps = await Promise.all(who.map((k) => Promise.all(AV[k][1].map(map))));
    const src = {}, clips = {}; files[files.length - 1].animations.forEach((c) => { clips[c.name] = c; });
    who.forEach((k, i) => { const o = files[i].scene, made = new Map();
      o.traverse((c) => { if (!c.isMesh) return; const n = c.material.name, op = /opacity/.test(n);
        if (!made.has(n)) made.set(n, new T.MeshStandardMaterial({ name: n, map: op ? maps[i][2] : /head/.test(n) ? maps[i][1] : maps[i][0], roughness: op ? 0.6 : 0.8, metalness: 0, alphaTest: op ? 0.45 : 0, side: op ? T.DoubleSide : T.FrontSide }));
        c.material = made.get(n); c.castShadow = true; c.receiveShadow = true; });
      src[k] = o; });
    const b3 = new T.Box3(), v = new T.Vector3(), out = [];
    cast.forEach(([k, pose, x, z, ry, h]) => {
      const a = T.SkeletonUtils.clone(src[k]), g = new T.Group(); g.add(a); scene.add(g);
      a.updateMatrixWorld(true); b3.setFromObject(a); const s = h / (b3.max.y - b3.min.y);
      let hips = null, head = null; const skins = [];
      a.traverse((c) => { if (c.isBone && c.name === 'Bip01_Pelvis') hips = c; if (c.isBone && c.name === 'Bip01_Head') head = c; if (c.isSkinnedMesh) skins.push(c); });
      if (head) {                                              /* a white hairnet cap shaped on the model's own head */
        const hb = new T.Box3(); let inv = null;
        skins.forEach((sm) => { const bi = sm.skeleton.bones.indexOf(head), ps = sm.geometry.attributes.position, si = sm.geometry.attributes.skinIndex, sw = sm.geometry.attributes.skinWeight; if (bi < 0) return; inv = inv || sm.skeleton.boneInverses[bi];
          for (let i = 0; i < ps.count; i++) { let w = 0; for (let c = 0; c < 4; c++) if (si.getComponent(i, c) === bi) w += sw.getComponent(i, c); if (w > 0.6) hb.expandByPoint(v.fromBufferAttribute(ps, i).applyMatrix4(sm.bindMatrix)); } });
        if (inv && !hb.isEmpty()) { const cx = (hb.min.x + hb.max.x) / 2, cz = (hb.min.z + hb.max.z) / 2, cy = hb.min.y + (hb.max.y - hb.min.y) * 0.53;
          const cap = new T.Mesh(new T.SphereGeometry(1, 24, 14, 0, PI * 2, 0, PI * 0.6), mat.white); cap.castShadow = true;
          const rest = new T.Matrix4().compose(new T.Vector3(cx, cy, cz - (hb.max.z - hb.min.z) * 0.06), new T.Quaternion().setFromEuler(new T.Euler(-0.5, 0, 0)), new T.Vector3((hb.max.x - hb.min.x) * 0.57, (hb.max.y - cy) * 1.1, (hb.max.z - hb.min.z) * 0.58));
          cap.matrixAutoUpdate = false; cap.matrix.copy(inv).multiply(rest); head.add(cap); }
      }
      g.scale.setScalar(s); g.position.set(x, 0, z); g.rotation.y = ry;
      const mx = new T.AnimationMixer(a); if (clips[pose]) { mx.clipAction(clips[pose]).play(); mx.setTime(0); }
      g.updateMatrixWorld(true); if (hips) { hips.getWorldPosition(v); g.position.x += x - v.x; g.position.z += z - v.z; g.updateMatrixWorld(true); }
      skins.forEach((sm) => { sm.skeleton.update(); sm.computeBoundingSphere(); sm.boundingSphere.radius *= 1.35; });
      const blot = L.contactShadow(0.42, 0.42, 0.8); blot.position.set(x, 0.012, z); scene.add(blot); out.push(g, blot);
    });
    return out;
  }

  /* ================= the page ================= */
  async function main() {
    const canvas = document.getElementById('c'), renderer = L.makeRenderer(canvas, { exposure: num('exp', 0.76), shadows: false });      /* no shadow map: the shadows are in the bake */
    const scene = new T.Scene(); scene.background = new T.Color(L.background);
    const camera = new T.PerspectiveCamera(38, innerWidth / innerHeight, 0.3, 200);
    Object.assign(me, { renderer: renderer, scene: scene, camera: camera });

    /* the record decides which skid is in focus */
    const data = await R.get('dairy', { as_of: AS_OF, days: 2 });
    const rec = (data.pasteurisation || []).filter((p) => p.make_lot_id === LOT)[0];
    if (!rec) throw new Error('The read "dairy" at ' + AS_OF + ' holds no pasteurisation record of make lot ' + LOT + '.');
    const hm = P.machine(rec.pasteuriser_id);
    if (!hm || hm.kind !== 'pasteuriser') throw new Error('The record names pasteuriser ' + rec.pasteuriser_id + ', which plan.js does not hold.');
    me.record = rec; me.machine = hm.id;

    buildHall();
    [1, 2, 3, 4, 5, 6].forEach(alcove);
    [1, 2, 3].forEach((n) => { const m = P.machine('PAST-' + n); skid(m, m.id === hm.id ? rec : null, m.id === hm.id); separator(P.machine('SEP-' + n), m); });
    cip(P.machine('CIP-1'));
    extras(hm);
    const still = new T.Group(); scene.add(still); bake(root, still);
    if (EXPORT) { me.probe = [hm.x + 3.4, 1.55, hm.z + 0.6]; window.__info = { still: me.still.length }; window.__ready = true; return; }   /* the scenery only, for tools/dairy3d_bake_export.py */
    if (hm.id !== 'PAST-1') throw new Error('The baked light was made for PAST-1; the record names ' + hm.id + '.');

    /* the bake: light per corner point, the six light pictures, the picture of the hall for the reflections */
    const info = await fetch(BAKE_DIR + 'bake.json').then((r) => { if (!r.ok) throw new Error('No bake found (' + BAKE_DIR + 'bake.json). Run tools/dairy3d_bake_export.py, then tools/dairy3d_bake.py in Blender.'); return r.json(); });
    const bin = new Uint8Array(await fetch(BAKE_DIR + info.vc.file).then((r) => r.arrayBuffer())), K = num('k', 0.78) * info.scale * PI;
    const stale = () => new Error('The bake does not fit the scenery any more (a shape changed). Run tools/dairy3d_bake_export.py, then the bake.');
    const vcs = me.still.filter((e) => e.kind === 'vc'); if (vcs.length !== info.vc.meshes.length) throw stale();
    vcs.forEach((e, i) => { const b = info.vc.meshes[i], g = e.mesh.geometry; if (b.name !== e.name || b.points !== g.attributes.position.count) throw stale();
      g.setAttribute('color', new T.BufferAttribute(bin.subarray(b.offset, b.offset + b.points * 3), 3, true)); });
    bakeU.uBakeK.value = K; bakeU.uOccRef.value = K * info.ref / (info.scale * PI) * PI * num('occ', 0.9);
    const txl = new T.TextureLoader();
    const lightPictures = Promise.all(me.still.filter((e) => e.kind === 'lm').map((e) => new Promise((ok, no) => txl.load(BAKE_DIR + info.lm[e.name].file, (t) => {
      t.colorSpace = T.SRGBColorSpace; t.anisotropy = 4; e.mesh.material.lightMap = t; e.mesh.material.lightMapIntensity = K; e.mesh.material.needsUpdate = true; ok(); }, undefined, () => no(new Error('Light picture not loaded: ' + info.lm[e.name].file))))));
    const probe = new Promise((ok, no) => new T.HDRLoader().load(BAKE_DIR + info.probe.file, (hdr) => {
      hdr.mapping = T.EquirectangularReflectionMapping; const pm = new T.PMREMGenerator(renderer); scene.environment = pm.fromEquirectangular(hdr).texture; hdr.dispose(); pm.dispose();
      scene.environmentIntensity = num('k', 0.78) * num('env', 1.0); if (q.get('envbg') === '1') { hdr.mapping = T.EquirectangularReflectionMapping; scene.background = scene.environment; still.visible = false; } ok(); }, undefined, () => no(new Error('Picture of the hall not loaded: ' + info.probe.file))));
    me.bake = info;

    /* the camera: the stop of plan.js looks at stop.focus; the same relative place at the record's skid. Then refined
       here for the picture (nearer, a little more from the south, so that the row of skids runs away to the north) */
    const S = P.stops.pasteuriser, f0 = P.machine(S.focus), dx = hm.x - f0.x, dz = hm.z - f0.z;
    let stop = { pos: [S.pos[0] + dx, S.pos[1], S.pos[2] + dz], target: [S.target[0] + dx, S.target[1], S.target[2] + dz], fov: S.fov, near: 0.3, far: 200 };
    if (q.get('cam') !== 'plan') {
      const c = (q.get('cam') || '').split(',').map(Number), d = c.length >= 6 && c.every(isFinite) ? c : [7.9, 1.5, 3.5, -0.4, 1.55, -1.0, 40];
      stop = { pos: [hm.x + d[0], d[1], hm.z + d[2]], target: [hm.x + d[3], d[4], hm.z + d[5]], fov: d[6] || 40, near: 0.3, far: 200 };
    }
    me.stop = stop;

    /* light: the still scenery has its own (baked). One lamp above the aisle is kept for the person, who also takes the
       light of the hall's picture; the still materials ignore both */
    const lamp = new T.SpotLight(0xfff6ec, num('spot', 60), 0, 1.0, 1, 2); lamp.position.set(-46.5, LAMP_Y - 0.05, 1); lamp.target.position.set(hm.x + 2.3, 1, hm.z - 3.1); scene.add(lamp); scene.add(lamp.target);
    me.lights = [lamp];

    /* one person (drawn, not recorded): an operator by the screen. The models' own pale work clothes are kept */
    const castList = q.get('people') === '0' ? [] : [['man', 'm_idle_look_around_01', hm.x + num('px', 2.3), hm.z + num('pz', -3.1), num('pr', -0.9), 1.8]];      /* a second figure further back was tried: from this camera the machines hide it */
    const [, , , folk] = await Promise.all([L.ready(), lightPictures, probe,
      castList.length ? people(scene, castList).catch((e) => { console.warn('people not shown: ' + (e && e.message || e)); return []; }) : Promise.resolve([])]);
    scene.environmentRotation.y = num('envrot', 0);          /* the picture of the hall is taken with the page's own axes */

    /* the faded copy for the floor: the scene seen from under the floor, drawn once (and again when the window changes) */
    const rt = new T.WebGLRenderTarget(960, 540, { type: T.HalfFloatType, generateMipmaps: true, minFilter: T.LinearMipmapLinearFilter, magFilter: T.LinearFilter });
    floorUniforms.tRefl.value = rt.texture;
    const under = new T.PerspectiveCamera();
    function drawCopy() {
      const w = canvas.width, h = canvas.height; rt.setSize(Math.max(2, w >> 1), Math.max(2, h >> 1)); floorUniforms.uRes.value.set(w, h);
      under.copy(camera); under.position.y = -camera.position.y; under.up.set(0, 1, 0); under.lookAt(stop.target[0], -stop.target[1], stop.target[2]); under.updateMatrixWorld();
      const hidden = [floorMesh].concat(folk.filter((o) => o.isMesh)); hidden.forEach((o) => { o.visible = false; });
      renderer.setRenderTarget(rt); renderer.render(scene, under); renderer.setRenderTarget(null); hidden.forEach((o) => { o.visible = true; });
    }

    /* the card: every figure from the record */
    const state = { machine: hm.id, pasteuriser_id: rec.pasteuriser_id, make_lot_id: rec.make_lot_id, litres: rec.litres, temp_min_c: rec.temp_min_c, temp_max_c: rec.temp_max_c, temp_limit_c: rec.temp_limit_c,
      hold_s: rec.hold_s, hold_limit_s: rec.hold_limit_s, result: rec.result, t_start: rec.t_start, t_end: rec.t_end, t_recorded: rec.t_recorded, record_id: rec.record_id,
      source: 'records', read: R.log[R.log.length - 1], reads: R.count, drawn: ['hall', 'machines', 'light (baked in Blender)', 'people', 'amber line in the feed pipe'] };
    window.__state = state;
    if (!BARE) {
      C.card({ kicker: 'Pasteuriser · ' + rec.pasteuriser_id, value: C.num(rec.litres), unit: 'L', pass: rec.result === 'passed' ? true : rec.result === 'failed' ? false : 'awaited',
        sub: 'Make lot ' + rec.make_lot_id,
        rows: [['Lowest to highest', fx1(rec.temp_min_c) + ' to ' + fx1(rec.temp_max_c) + ' °C  ·  limit ' + fx1(rec.temp_limit_c) + ' °C'],
          ['Holding time', fx0(rec.hold_s) + ' s  ·  limit ' + fx0(rec.hold_limit_s) + ' s'], ['Start', C.when(rec.t_start)], ['End', C.when(rec.t_end)]],
        record: rec.record_id, time: rec.t_recorded, source: 'records', side: q.get('side') === 'right' ? 'right' : 'left', anchor: [hm.x - 1.0, 1.72, hm.z + num('az', 1.0)] });
      /* the leader line in dark grey, so that it is not taken for the amber pipe */
      document.querySelectorAll('svg.dairy-anchor line').forEach((e) => { e.style.stroke = INK; }); document.querySelectorAll('svg.dairy-anchor circle').forEach((e) => { e.style.fill = INK; });
      C.standing();
    }

    /* the lens: the corners of the picture a little darker. A page layer over the canvas, not an effects pass */
    if (q.get('lens') !== '0') { const v = document.createElement('div'); v.style.cssText = 'position:fixed;inset:0;pointer-events:none;background:radial-gradient(ellipse 75% 75% at 50% 46%, rgba(20,16,12,0) 55%, rgba(20,16,12,' + num('vig', 0.2) + ') 100%)'; canvas.after(v); }
    function draw() { renderer.render(scene, camera); window.__info = { triangles: renderer.info.render.triangles, calls: renderer.info.render.calls }; }
    function size() {
      renderer.setSize(innerWidth, innerHeight, false); L.applyStop(camera, stop, innerWidth / innerHeight);
      drawCopy(); if (!BARE) C.update(camera, canvas); draw();
    }
    size(); addEventListener('resize', size);
    if (SPIN) (function loop() { draw(); requestAnimationFrame(loop); })();
    requestAnimationFrame(() => requestAnimationFrame(() => { draw(); window.__ready = true; }));
  }

  main().catch(fail);
})();
