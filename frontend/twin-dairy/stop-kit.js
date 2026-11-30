/* The new 3D dairy, wave 3, task 3-0 (issue 249): what every eye-level scene shares. Taken out of wave 1's
   stop-pasteuriser.js (task 1C), so that the reception bay, the vat hall and the slicer line are built on the same parts.
   Classic script, sets DAIRY.stopKit. Uses plan.js and look.js and changes neither. Loading it builds nothing.

   NOTHING HERE COMES FROM A RECORD. The kit draws: shapes, the shell of a hall (walls, ceiling, floor, kerbs, lamp
   fittings), lamps, the blurred copy of the hall in the floor, people, name plates and the frame of a machine's own
   screen. The figures on a screen are handed over by the scene, which takes them from the story pack or from a read.

   THE DOORS (K = DAIRY.stopKit; the README section "An eye-level scene" has a short example)
   shapes     K.mesh(geo, material, parent, [x, y, z], [rx, ry, rz], {cast, recv, ao, flat, keep})
              K.box, K.rbox, K.cyl, K.lathe, K.smooth, K.ringAt, K.rod, K.pipe, K.foot, K.actuatedValve
   materials  K.mat (= look.mat), K.PAL, K.PIPE (polished pipe steel), K.AMBER_PIPE (the followed milk's pipe),
              K.variant(lookMaterial, props, tag): a changed copy; never write a colour in a scene
   pictures   K.ctex(w, h, draw(g, w, h), {repeat}), K.plateMat([[text, px, weight]], w, h), K.screen(spec) -> {material, set(spec)}
   the hall   K.hall(root, {hall, lamps, lampY, beams, walls, ceiling, floor, paintFloor}) -> {X0, X1, Z0, Z1, H, LX, LZ, floor, uniforms, lamps, lampY, lampFace}
   shading    K.bake(root, into): merges the still scenery by material and stores the shading per corner point
   light      K.environment(renderer, scene, {intensity, rot}), K.hemi(scene, k), K.spot(scene, [x, y, z], k, {target, angle, pen, shadow})
   floor copy K.floorCopy({renderer, scene, camera, floor, uniforms, hide}) -> {draw(), dispose()}
   people     K.people(scene, [[who, pose, x, z, ry, height]]) -> Promise([objects]); who = a key of K.avatars
              K.rawCoat(objects): the raw side's grey coats (reception, process hall, vat hall); high care stays white
   the rest   K.makeRenderer(canvas), K.dispose(scene), K.num(key, default) (tuning aids of a scene's own page), K.q

   WHERE THE KIT LEAVES look.js, AND WHY (unchanged from wave 1)
   - Materials are look.mat. They are CLONED for three reasons only: (1) shading stored per corner point (vertex colours:
     darker towards the floor and inside things) needs vertexColors on the material; (2) walls, ceiling and floor carry a
     grey shading picture made in code (light falling off towards the ceiling and the corners, the floor tinting the
     lower wall, darkness under machines, seams); (3) screens, name plates and lamp faces carry a picture or glow.
     No new colour is introduced: the pictures are greys and the palette's ink, amber and red.
   - look.keyLight is not used: it is a sun for the model. A closed hall has lamps (spot lights, one with the shadow
     drawn once) and a warm bounce (hemisphere light).
   - The floor shows a blurred, faded copy of the hall: the scene is drawn ONCE from under the floor into a small
     picture, which the floor's material reads blurred. No live mirror, no effects pipeline.
   - The renderer of look.js is used as it is, with two settings changed: exposure 0.76 (look.js: 0.86) and the blurred
     kind of shadow (VSM), because one lamp's shadow must be wide and soft; it is still drawn once.
   - The hall picture is turned a quarter (scene.environmentRotation) so that the steel shows light and dark. */
(function () {
  'use strict';
  const T = window.THREE, D = (window.DAIRY = window.DAIRY || {}), L = D.look, P = D.plan;
  const HERE = (document.currentScript && document.currentScript.src) || document.baseURI;
  const K = (D.stopKit = { q: new URLSearchParams('') });           /* K.q: the tuning aids; set by a scene's own page only */
  const num = (k, d) => { const v = parseFloat(K.q.get(k)); return isFinite(v) ? v : d; };

  /* ================= shapes ================= */
  const mat = L.materials(), PAL = L.palette, PI = Math.PI;
  const V = (x, y, z) => new T.Vector3(x, y, z), UP = V(0, 1, 0);
  /* o: cast / recv false = no shadow given / taken; ao = the mesh's own shading factor; flat = no darkening towards the
     floor; keep = left out of the merge (a picture, glass, the floor) */
  function mesh(geo, m, parent, p, r, o) {
    const x = new T.Mesh(geo, m); if (p) x.position.set(p[0], p[1], p[2]); if (r) x.rotation.set(r[0], r[1], r[2]);
    x.castShadow = !(o && o.cast === false); x.receiveShadow = !(o && o.recv === false);
    if (o) { if (o.ao != null) x.userData.ao = o.ao; if (o.flat) x.userData.flat = true; if (o.keep) x.userData.keep = true; }
    parent.add(x); return x;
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
  const AMBER_PIPE = new T.MeshStandardMaterial({ color: PAL.amber, roughness: 0.42, metalness: 0.2, emissive: new T.Color(PAL.amber), emissiveIntensity: 0.38, name: 'amber pipe' });
  const FONT = '"Segoe UI", system-ui, sans-serif', INK = L.css(PAL.ink), AMBER = L.css(PAL.amber), RED = L.css(PAL.red);

  /* merge everything under `from` by material (and by its shadow flags) into a few meshes; store the shading per corner
     point: darker towards the floor (the light a machine takes from the room under it), times the mesh's own factor */
  const vcCache = new Map();
  function vc(m) { if (!m.isMeshStandardMaterial) return m; if (!vcCache.has(m.uuid)) vcCache.set(m.uuid, variant(m, { vertexColors: true }, 'shaded')); return vcCache.get(m.uuid); }
  function bake(from, into) {
    from.updateMatrixWorld(true);
    const bins = new Map(), kept = [];
    from.traverse((o) => {
      if (!o.isMesh) return;
      if (o.userData.keep) { kept.push(o); return; }
      let g = o.geometry.index ? o.geometry.toNonIndexed() : o.geometry.clone();
      Object.keys(g.attributes).forEach((k) => { if (k !== 'position' && k !== 'normal' && k !== 'uv') g.deleteAttribute(k); });
      g.applyMatrix4(o.matrixWorld);
      const pos = g.attributes.position, n = pos.count, col = new Float32Array(n * 3), k0 = o.userData.ao == null ? 1 : o.userData.ao, flat = !!o.userData.flat;
      for (let i = 0; i < n; i++) { let s = k0; if (!flat) { const t = Math.min(1, Math.max(0, pos.getY(i) / 1.0)); s *= 0.5 + 0.5 * t * t * (3 - 2 * t); } col[i * 3] = col[i * 3 + 1] = col[i * 3 + 2] = s; }
      g.setAttribute('color', new T.BufferAttribute(col, 3));
      const key = o.material.uuid + (o.castShadow ? 'c' : '-') + (o.receiveShadow ? 'r' : '-');
      if (!bins.has(key)) bins.set(key, { m: o.material, cast: o.castShadow, recv: o.receiveShadow, geos: [] });
      bins.get(key).geos.push(g);
    });
    bins.forEach((b) => {
      const g = T.BufferGeometryUtils.mergeGeometries(b.geos, false); b.geos.forEach((x) => x.dispose());
      const x = new T.Mesh(g, vc(b.m)); x.castShadow = b.cast; x.receiveShadow = b.recv; x.matrixAutoUpdate = false; into.add(x);
    });
    kept.forEach((o) => into.attach(o));
  }

  /* ================= pictures made in code ================= */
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
  /* the machine's own screen: the figures the scene hands over, small (plan 4.4: for realism only). Nothing here is a
     sample value. spec = { title, badge: 'PASS' | text | null, tone: 'red' | null,
       left: [label, value], right: [label, value],            the two large figures (left with the amber bar)
       rows: [[label, value, small text], ...],                up to three
       foot: 'Record ...', empty: 'No make lot shown' }        empty: a machine that is not the step's
     Returns { material, set(spec) }: set draws the picture again (a scene's show(step, S) calls it). */
  function screen(spec) {
    const c = document.createElement('canvas'); c.width = 800; c.height = 500;
    const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 16;
    const m = new T.MeshBasicMaterial({ map: t, name: 'screen', toneMapped: false }); m.color.setScalar(0.82);
    function set(s) {
      s = s || {}; const g = c.getContext('2d'), w = c.width, h = c.height;
      g.textAlign = 'left'; g.fillStyle = '#12181d'; g.fillRect(0, 0, w, h); g.fillStyle = '#212c35'; g.fillRect(0, 0, w, 70);
      g.textBaseline = 'middle'; g.fillStyle = '#e9edf0'; g.font = '600 36px ' + FONT; g.fillText(s.title || '', 26, 36);
      if (s.empty) { g.fillStyle = '#8a959d'; g.font = '400 30px ' + FONT; g.fillText(s.empty, 26, 130); t.needsUpdate = true; return; }
      if (s.badge) {
        g.font = '700 28px ' + FONT; const bw = Math.max(146, g.measureText(s.badge).width + 40);
        g.strokeStyle = '#e9edf0'; g.lineWidth = 3; g.strokeRect(w - 26 - bw, 15, bw, 42); g.textAlign = 'center'; g.fillText(s.badge, w - 26 - bw / 2, 37); g.textAlign = 'left';
      }
      if (s.left) { g.fillStyle = s.tone === 'red' ? RED : AMBER; g.fillRect(26, 92, 8, 86);
        g.fillStyle = '#9aa5ad'; g.font = '400 24px ' + FONT; g.fillText(s.left[0], 50, 104); g.fillStyle = '#ffffff'; g.font = '600 50px ' + FONT; g.fillText(s.left[1], 50, 150); }
      if (s.right) { g.textAlign = 'right'; g.fillStyle = '#9aa5ad'; g.font = '400 24px ' + FONT; g.fillText(s.right[0], w - 30, 104); g.fillStyle = '#ffffff'; g.font = '600 50px ' + FONT; g.fillText(s.right[1], w - 30, 150); g.textAlign = 'left'; }
      (s.rows || []).slice(0, 3).forEach((r, i) => { const y = 230 + 60 * i;
        g.fillStyle = '#9aa5ad'; g.font = '400 26px ' + FONT; g.fillText(r[0], 26, y); g.fillStyle = '#ffffff'; g.font = '600 34px ' + FONT; g.fillText(r[1], 300, y); g.fillStyle = '#9aa5ad'; g.font = '400 24px ' + FONT; g.fillText(r[2] || '', 560, y); });
      g.fillStyle = '#212c35'; g.fillRect(0, h - 64, w, 64); g.fillStyle = '#9aa5ad'; g.font = '400 24px ' + FONT; g.fillText(s.foot || '', 26, h - 31);
      t.needsUpdate = true;
    }
    set(spec); return { material: m, set: set };
  }

  /* ================= the shell of a hall =================
     o.hall: an id of plan.hall. o.lamps: [[x, z], ...] and o.lampY: the lamp fittings under the roof. o.beams: [z, ...]:
     a clad column on the west and on the east wall and a roof beam between them at each z. o.walls: which walls stand
     (default all four: 'west', 'east', 'north', 'south'); o.ceiling false = none. o.floor: the look material of the
     zone (default look.mat.floorRaw). o.paintFloor(g, F): the scene's own marks on the floor picture, after the
     kit's (base, mottling, a pool under every lamp, the dark along the standing walls); F = { px(x), pz(z): plan metres
     to picture points, mx, mz: points a metre, size, rect(m, grow): fills under {x, z, w, d}, round(m, r), blur(metres) }.
     Returns { X0, X1, Z0, Z1, H, LX, LZ, floor (its mesh), uniforms (for K.floorCopy), lamps, lampY, lampFace }. */
  function hall(root, o) {
    const HALL = P.hall(o.hall), X0 = HALL.x0, X1 = HALL.x1, Z0 = HALL.z0, Z1 = HALL.z1, HY = o.height || HALL.h, LX = X1 - X0, LZ = Z1 - Z0;
    const LAMPS = o.lamps || [], LAMP_Y = o.lampY == null ? HY - 1.65 : o.lampY, roomFlat = { cast: false, flat: true };
    const stands = (w) => !o.walls || o.walls.indexOf(w) >= 0;
    /* walls: pale panels. The picture holds the shading only: floor bounce low down, falling off towards the ceiling,
       darker towards the corners, a seam every 1.2 m and a small change of tone from panel to panel */
    const wallPic = (len) => ctex(2048, 1024, (g, w, h) => {
      const gr = g.createLinearGradient(0, h, 0, 0);
      [[0, '#8f867b'], [0.022, '#b9b0a3'], [0.07, '#d8d1c6'], [0.16, '#ebe7e0'], [0.34, '#f4f2ee'], [0.5, '#f1f0ee'], [0.7, '#e2e2e1'], [0.88, '#cdcecf'], [1, '#b2b3b5']].forEach((s) => gr.addColorStop(s[0], s[1]));
      g.fillStyle = gr; g.fillRect(0, 0, w, h);
      const n = Math.round(len / 1.2); let seed = 7 + Math.round(len); const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
      for (let i = 0; i < n; i++) { const x = i * w / n, a = (rnd() - 0.5) * 0.05; g.fillStyle = a > 0 ? 'rgba(255,255,255,' + a + ')' : 'rgba(40,36,30,' + (-a) + ')'; g.fillRect(x, 0, w / n, h);
        g.fillStyle = 'rgba(60,58,54,.34)'; g.fillRect(x - 1, 0, 2.2, h); g.fillStyle = 'rgba(255,255,255,.3)'; g.fillRect(x + 1.4, 0, 1.4, h); }
      [0, 1].forEach((side) => { const cg = g.createLinearGradient(side ? w : 0, 0, side ? w - w * 3.2 / len : w * 3.2 / len, 0); cg.addColorStop(0, 'rgba(46,40,34,.36)'); cg.addColorStop(0.4, 'rgba(46,40,34,.12)'); cg.addColorStop(1, 'rgba(46,40,34,0)'); g.fillStyle = cg; g.fillRect(0, 0, w, h); });
    });
    const lit = (pic) => ({ map: pic, roughness: 0.62, emissive: new T.Color(PAL.wall), emissiveMap: pic, emissiveIntensity: num('wallglow', 0.3) });   /* the light the walls give each other, stored in the picture */
    const wallLong = variant(mat.wall, lit(wallPic(LZ)), 'wall ' + Math.round(LZ) + ' m'), wallShort = variant(mat.wall, lit(wallPic(LX)), 'wall ' + Math.round(LX) + ' m');
    if (stands('west')) mesh(new T.PlaneGeometry(LZ, HY).rotateY(PI / 2), wallLong, root, [X0, HY / 2, (Z0 + Z1) / 2], null, roomFlat);
    if (stands('east')) mesh(new T.PlaneGeometry(LZ, HY).rotateY(-PI / 2), wallLong, root, [X1, HY / 2, (Z0 + Z1) / 2], null, roomFlat);
    if (stands('north')) mesh(new T.PlaneGeometry(LX, HY), wallShort, root, [(X0 + X1) / 2, HY / 2, Z0], null, roomFlat);
    if (stands('south')) mesh(new T.PlaneGeometry(LX, HY).rotateY(PI), wallShort, root, [(X0 + X1) / 2, HY / 2, Z1], null, roomFlat);
    /* clad columns on the long walls, the roof beams they carry, the panel ceiling */
    const shade = ctex(8, 512, (g, w, h) => { const gr = g.createLinearGradient(0, h, 0, 0); [[0, '#958c81'], [0.05, '#d3ccc1'], [0.2, '#f0ede8'], [0.5, '#edecea'], [0.8, '#d0d1d2'], [1, '#b2b3b5']].forEach((s) => gr.addColorStop(s[0], s[1])); g.fillStyle = gr; g.fillRect(0, 0, w, h); });
    const colM = variant(mat.wall, lit(shade), 'column');
    (o.beams || []).forEach((z) => {
      if (stands('west')) mesh(rbox(0.34, HY, 0.52, 0.035, 2), colM, root, [X0 + 0.17, HY / 2, z], null, roomFlat);
      if (stands('east')) mesh(rbox(0.34, HY, 0.52, 0.035, 2), colM, root, [X1 - 0.17, HY / 2, z], null, roomFlat);
      mesh(box(LX, 0.62, 0.3), mat.wall, root, [(X0 + X1) / 2, HY - 0.31, z], null, { cast: false, flat: true, ao: 0.9 });
      mesh(box(LX, 0.05, 0.42), mat.wall, root, [(X0 + X1) / 2, HY - 0.645, z], null, { cast: false, flat: true, ao: 0.95 });
    });
    if (o.ceiling !== false) {
    const ceilPic = ctex(1024, 1024, (g, w, h) => { g.fillStyle = '#d6d6d5'; g.fillRect(0, 0, w, h);
      LAMPS.forEach((l) => { const x = (l[0] - X0) / LX * w, y = (l[1] - Z0) / LZ * h, rg = g.createRadialGradient(x, y, 0, x, y, 150); rg.addColorStop(0, 'rgba(255,250,240,.2)'); rg.addColorStop(1, 'rgba(255,250,240,0)'); g.fillStyle = rg; g.fillRect(x - 150, y - 150, 300, 300); });
      const eg = (x0, y0, x1, y1) => { const e = g.createLinearGradient(x0, y0, x1, y1); e.addColorStop(0, 'rgba(30,28,26,.4)'); e.addColorStop(1, 'rgba(30,28,26,0)'); g.fillStyle = e; g.fillRect(0, 0, w, h); };
      eg(0, 0, 90, 0); eg(w, 0, w - 90, 0); eg(0, 0, 0, 90); eg(0, h, 0, h - 90);
      g.fillStyle = 'rgba(40,38,36,.3)'; for (let i = 1; i < 22; i++) g.fillRect(i * w / 22 - 1, 0, 2, h); });
      mesh(new T.PlaneGeometry(LX, LZ).rotateX(PI / 2), variant(mat.wall, { map: ceilPic, emissive: new T.Color(PAL.wall), emissiveMap: ceilPic, emissiveIntensity: 0.55 }, 'ceiling'), root, [(X0 + X1) / 2, HY, (Z0 + Z1) / 2], null, { cast: false, recv: false, flat: true });
    }

    /* the floor. Its picture holds what the light cannot give in real time: the dark along the walls, a soft pool under
       every lamp, and (the scene's own, in paintFloor) the dark under and between the machines, drains, joints */
    const FW = 2048, fxp = (x) => (x - X0) / LX * FW, fzp = (z) => (z - Z0) / LZ * FW, mx = FW / LX, mz = FW / LZ;
    const floorPic = ctex(FW, FW, (g, w, h) => {
      g.fillStyle = '#b6b4b0'; g.fillRect(0, 0, w, h);
      let seed = 4242; const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
      for (let i = 0; i < 420; i++) { const x = rnd() * w, y = rnd() * h, r = 40 + rnd() * 170, rg = g.createRadialGradient(x, y, 0, x, y, r), d = rnd() < 0.5 ? '255,252,246' : '70,62,52'; rg.addColorStop(0, 'rgba(' + d + ',.035)'); rg.addColorStop(1, 'rgba(' + d + ',0)'); g.fillStyle = rg; g.fillRect(x - r, y - r, r * 2, r * 2); }
      LAMPS.forEach((l) => { const x = fxp(l[0]), y = fzp(l[1]), r = 4.6 * mx, rg = g.createRadialGradient(x, y, 0, x, y, r); rg.addColorStop(0, 'rgba(255,250,240,.2)'); rg.addColorStop(0.5, 'rgba(255,250,240,.08)'); rg.addColorStop(1, 'rgba(255,250,240,0)'); g.fillStyle = rg; g.fillRect(x - r, y - r, 2 * r, 2 * r); });
      /* along the standing walls */
      const edge = (x0, y0, x1, y1) => { const e = g.createLinearGradient(x0, y0, x1, y1); e.addColorStop(0, 'rgba(34,28,22,.5)'); e.addColorStop(0.35, 'rgba(34,28,22,.16)'); e.addColorStop(1, 'rgba(34,28,22,0)'); g.fillStyle = e; g.fillRect(0, 0, w, h); };
      if (stands('west')) edge(0, 0, 1.5 * mx, 0); if (stands('east')) edge(w, 0, w - 1.5 * mx, 0); if (stands('north')) edge(0, 0, 0, 1.5 * mz); if (stands('south')) edge(0, h, 0, h - 1.5 * mz);
      if (o.paintFloor) o.paintFloor(g, { px: fxp, pz: fzp, mx: mx, mz: mz, size: FW,
        rect: (m, grow) => g.fillRect(fxp(m.x - m.w / 2 - grow), fzp(m.z - m.d / 2 - grow), (m.w + 2 * grow) * mx, (m.d + 2 * grow) * mz),
        round: (m, r) => { g.beginPath(); g.ellipse(fxp(m.x), fzp(m.z), r * mx, r * mz, 0, 0, 7); g.fill(); },
        blur: (metres) => { g.filter = metres ? 'blur(' + Math.round(metres * mx) + 'px)' : 'none'; } });
      g.filter = 'none';
    });
    const uniforms = { tRefl: { value: null }, uRes: { value: new T.Vector2(1920, 1080) }, uReflK: { value: num('refl', 0.62) } };
    const base = o.floor || mat.floorRaw, floorM = variant(base, { map: floorPic, roughness: 0.46 }, 'floor with the faded copy');
    floorM.onBeforeCompile = (sh) => {
      Object.assign(sh.uniforms, uniforms);
      sh.fragmentShader = 'uniform sampler2D tRefl; uniform vec2 uRes; uniform float uReflK;\n' + sh.fragmentShader.replace('#include <opaque_fragment>',
        ['{ vec2 suv = vec2(gl_FragCoord.x / uRes.x, 1.0 - gl_FragCoord.y / uRes.y), px = 1.0 / uRes;',
          '  float nv = clamp(dot(normalize(vViewPosition), normal), 0.0, 1.0), fr = 0.03 + 0.62 * pow(1.0 - nv, 3.2);',
          '  vec3 rc = textureLod(tRefl, suv, 2.2).rgb * 0.36 + textureLod(tRefl, suv + px * vec2(10.0, 4.0), 3.2).rgb * 0.16 + textureLod(tRefl, suv + px * vec2(-10.0, 4.0), 3.2).rgb * 0.16',
          '    + textureLod(tRefl, suv + px * vec2(0.0, -12.0), 3.4).rgb * 0.16 + textureLod(tRefl, suv + px * vec2(0.0, 14.0), 3.4).rgb * 0.16;',
          '  outgoingLight = outgoingLight * (1.0 - 0.55 * fr * uReflK) + rc * fr * uReflK; }',
          '#include <opaque_fragment>'].join('\n'));
    };
    const floor = mesh(new T.PlaneGeometry(LX, LZ).rotateX(-PI / 2), floorM, root, [(X0 + X1) / 2, 0, (Z0 + Z1) / 2], null, { cast: false, keep: true });
    /* the coved skirting: the floor runs up a low kerb at the foot of every standing wall */
    const kr = 0.05, kerb = { cast: false, flat: true, ao: 0.8 };
    if (stands('west')) mesh(rbox(0.16, 0.22, LZ, kr, 3), base, root, [X0 + 0.08, 0.11, (Z0 + Z1) / 2], null, kerb);
    if (stands('east')) mesh(rbox(0.16, 0.22, LZ, kr, 3), base, root, [X1 - 0.08, 0.11, (Z0 + Z1) / 2], null, kerb);
    if (stands('north')) mesh(rbox(LX, 0.22, 0.16, kr, 3), base, root, [(X0 + X1) / 2, 0.11, Z0 + 0.08], null, kerb);
    if (stands('south')) mesh(rbox(LX, 0.22, 0.16, kr, 3), base, root, [(X0 + X1) / 2, 0.11, Z1 - 0.08], null, kerb);
    /* lamps: flat fittings hung under the roof. The pools on the floor come from the spot lights and the floor picture */
    const lampFace = variant(mat.white, { emissive: new T.Color(PAL.white), emissiveIntensity: num('lamp', 1.25) }, 'lamp face');
    LAMPS.forEach((l) => {
      mesh(rbox(1.5, 0.07, 0.34, 0.02, 1), mat.white, root, [l[0], LAMP_Y + 0.04, l[1]], null, { cast: false, flat: true, ao: 0.8 });
      mesh(new T.PlaneGeometry(1.4, 0.26).rotateX(PI / 2), lampFace, root, [l[0], LAMP_Y, l[1]], null, { cast: false, recv: false, flat: true });
      [-0.6, 0.6].forEach((dx) => mesh(box(0.03, HY - LAMP_Y - 0.08, 0.03), mat.steelDark, root, [l[0] + dx, (HY + LAMP_Y + 0.08) / 2, l[1]], null, { cast: false, flat: true }));
    });
    return { X0: X0, X1: X1, Z0: Z0, Z1: Z1, H: HY, LX: LX, LZ: LZ, floor: floor, uniforms: uniforms, lamps: LAMPS, lampY: LAMP_Y, lampFace: lampFace };
  }

  /* ================= machine parts more than one scene needs ================= */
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

  /* ================= light ================= */
  /* what the steel reflects: look's hall picture, turned so that its bright side is not behind the camera */
  function environment(renderer, scene, o) {
    o = o || {};
    return L.loadEnvironment(renderer, scene, 'hall', { intensity: o.intensity == null ? num('env', 0.55) : o.intensity }).then((e) => { scene.environmentRotation.y = o.rot == null ? num('envrot', 1.57) : o.rot; return e; });
  }
  /* the warm bounce from the floor */
  function hemi(scene, k) { const h = new T.HemisphereLight(0xf1f3f6, 0xe2dbd0, k == null ? num('hemi', 0.42) : k); scene.add(h); return h; }
  /* a lamp as a soft pool: a spot light at `at` (just under a fitting), k = its strength (the key about 5.5, the others
     0.4 to 0.8). o: target [x, y, z] (default straight down), angle, pen, shadow: true on ONE lamp (drawn once) */
  function spot(scene, at, k, o) {
    o = o || {}; const s = new T.SpotLight(0xfff6ec, num('spot', 170) * k, 0, o.angle || 1.02, o.pen == null ? 1 : o.pen, 2), t = o.target || [at[0], 0, at[2]];
    s.position.set(at[0], at[1], at[2]); s.target.position.set(t[0], t[1], t[2]); scene.add(s); scene.add(s.target);
    if (o.shadow) { s.castShadow = true; s.shadow.mapSize.set(num('smap', 1024), num('smap', 1024)); s.shadow.camera.near = 2; s.shadow.camera.far = 22; s.shadow.bias = -0.0008; s.shadow.normalBias = 0.03; s.shadow.radius = num('soft', 12); s.shadow.blurSamples = 16; }
    return s;
  }
  /* the renderer of an eye-level scene: look's, with the lower exposure and the blurred kind of shadow, drawn once */
  function makeRenderer(canvas) {
    const r = L.makeRenderer(canvas, { exposure: num('exp', 0.76) });
    if (K.q.get('vsm') !== '0') r.shadowMap.type = T.VSMShadowMap;
    return r;
  }

  /* the faded copy for the floor: the scene seen from under the floor, drawn once into a small picture (call draw()
     after the camera or the window changed, never per frame). floor, uniforms: from K.hall. hide: things that must not
     show in the copy (the soft dark patches under people). */
  function floorCopy(o) {
    const rt = new T.WebGLRenderTarget(960, 540, { type: T.HalfFloatType, generateMipmaps: true, minFilter: T.LinearMipmapLinearFilter, magFilter: T.LinearFilter });
    o.uniforms.tRefl.value = rt.texture;
    const under = new T.PerspectiveCamera(), dir = new T.Vector3();
    return {
      target: rt,
      draw: function () {
        const r = o.renderer, c = o.camera, w = r.domElement.width, h = r.domElement.height; rt.setSize(Math.max(2, w >> 1), Math.max(2, h >> 1)); o.uniforms.uRes.value.set(w, h);
        c.updateMatrixWorld(); c.getWorldDirection(dir);
        under.copy(c); under.position.y = -c.position.y; under.up.set(0, 1, 0); under.lookAt(c.position.x + dir.x * 10, -(c.position.y + dir.y * 10), c.position.z + dir.z * 10); under.updateMatrixWorld();
        const hidden = [o.floor].concat(o.hide || []); hidden.forEach((x) => { x.visible = false; });
        r.setRenderTarget(rt); r.render(o.scene, under); r.setRenderTarget(null); hidden.forEach((x) => { x.visible = true; });
      },
      dispose: function () { rt.dispose(); }
    };
  }

  /* ================= people: ready-made figures (Microsoft Rocketbox, MIT), as in the old 3D page's dress.js (deleted, #273) =================
     cast = [[who, pose, x, z, ry, height], ...]; who is a key of K.avatars, pose a clip name of models/rocketbox/poses.glb.
     Each gets a white hairnet cap and a soft dark patch on the floor. Returns the objects added (the patches are the
     meshes among them: hand them to K.floorCopy as `hide`). Two people at most in a scene. */
  const avatars = { man: ['Medical_Male_01', ['m152_body_color.jpg', 'm152_head_color.jpg', 'm152_opacity_color.png']], woman: ['Medical_Female_01', ['f152_body_color.jpg', 'f152_head_color.jpg', 'f152_opacity_color.png']] };
  async function people(scene, cast) {
    const BASE = new URL('../models/rocketbox/', HERE).href, gltf = new T.GLTFLoader(), txl = new T.TextureLoader(), AV = avatars;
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

  /* raw-side work clothes (reception, process hall, vat hall): the figures' coats are greyed with the palette's warm grey,
     the caps stay white; high care keeps its whites. folk: what K.people returned */
  function rawCoat(folk, k) {
    const coat = new T.Color(PAL.warmGrey).lerp(new T.Color(PAL.white), k == null ? num('coat', 0) : k);
    (folk || []).forEach((x) => x.traverse((c) => { if (c.isMesh && c.material && c.material.map && /body/.test(c.material.name) && !/opacity/.test(c.material.name)) c.material.color.copy(coat); }));
  }

  /* free what a scene made, when another scene takes its place: every geometry, every material that is not look.mat's own
     (the kit's copies, pictures, people) with its pictures, the lamps' shadows. look.mat and its pictures stay: the
     model uses them. */
  function dispose(scene) {
    const own = new Set(), ownTex = new Set(), seen = new Set();
    Object.keys(mat).forEach((k) => { const m = mat[k]; if (m && m.isMaterial) { own.add(m); Object.keys(m).forEach((p) => { if (m[p] && m[p].isTexture) ownTex.add(m[p]); }); } });
    scene.traverse((o) => {
      if (o.geometry) o.geometry.dispose();
      if (o.isSkinnedMesh && o.skeleton) o.skeleton.dispose();
      if (o.isLight && o.shadow && o.shadow.map) o.shadow.map.dispose();
      (Array.isArray(o.material) ? o.material : o.material ? [o.material] : []).forEach((m) => {
        if (own.has(m) || seen.has(m)) return; seen.add(m);
        Object.keys(m).forEach((p) => { const t = m[p]; if (t && t.isTexture && !ownTex.has(t) && t !== scene.environment) t.dispose(); });
        m.dispose();
      });
    });
    vcCache.clear();
  }

  Object.assign(K, { num: num, mat: mat, PAL: PAL, PIPE: PIPE, AMBER_PIPE: AMBER_PIPE, FONT: FONT, INK: INK, AMBER: AMBER,
    mesh: mesh, box: box, rbox: rbox, cyl: cyl, lathe: lathe, smooth: smooth, ringAt: ringAt, rod: rod, pipe: pipe, foot: foot, actuatedValve: actuatedValve,
    ctex: ctex, variant: variant, plateMat: plateMat, screen: screen, hall: hall, bake: bake,
    environment: environment, hemi: hemi, spot: spot, makeRenderer: makeRenderer, floorCopy: floorCopy, people: people, rawCoat: rawCoat, avatars: avatars, dispose: dispose });
})();
