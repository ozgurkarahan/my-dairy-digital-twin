/* The new 3D dairy, wave 3, task 3C (issue 252): the eye-level scene `slicer`: a slicing and packing line in high
   care, seen from its infeed end along the line to the wall hatch. Classic script; registers with DAIRY.stops and
   hangs its own things on DAIRY.stopSlicer. Uses plan.js, look.js, cards.js, reads.js, stop-kit.js and stops.js and
   changes none. Loading it builds nothing: DAIRY.stops calls make(env) when the journey reaches the step.

   FROM THE RECORDS: which slicer is in focus (env.machine: the slicer_id of the pack run at step 9, the alarm's
   equipment at A1 and A2; its line and hall from plan.js) and every figure on the machine's own screen and on the
   cleaning sheet beside it. Inside the live page they come from the journey's story pack:
     step 9   S.pack (lot, line, run times, rate, packs), S.sheet.last_deep_clean_before_swab, S.swab
     step A1  S.alarm (sample, report, site, zone, times, the lot on the line then)
     step A2  S.scope.windows[0] (from, cutoff = the swab, to, running, from_basis) and S.scope.counts
   On this scene's own page the same shapes are filled from the reads `dairy`, `clean-sheets`, `lab` and, for A1 and
   A2, `alarms` and `scope` (GET only). The scene works out nothing: the window is drawn as the rule returned it; the
   only sums are where a time stands on the bar and whether a recorded time lies before the time shown.
   WHERE THE SWAB MARK SITS: at the swab's recorded site (`site`: blade, infeed belt, outfeed chute) on the slicer.

   DRAWN, NOT RECORDED: the hall and everything in it, every shape and size, the light, the person, the blocks on the
   infeed, the portions on the belt and the packs on the way to the hatch, and their movement. The other two lines of
   the hall stand empty and still: this scene reads nothing about them.
   MOVEMENT: only at step 9 and only while the pack run is running at the time shown (t_start <= time < t_end). The
   journey shows step 9 at the run's END (S.pack.t_end), so there the belts stand still with the last blocks, portions
   and packs of the lot on them. On the own page `&as_of=2026-11-01T12:00` shows the run in the middle: the belts move
   and the screen shows the read's own `packs_so_far` with its basis.
   COLOUR: the product on the line is amber at step 9 (the followed lot) and plain cheese colour at A1 and A2 (which
   lot is on the line on 3 November is not in the story). The swab mark is white with a dark ring while the result is
   awaited and red from A1 on. Nothing else is coloured.

   WHAT THE KIT DID NOT HAVE (built here, the kit is unchanged): a screen with a time bar (lineScreen below, in the
   kit screen's style), a sheet of paper as a picture (sheetPic), a shape pushed out of an outline (prism, for the
   slicer's hood), a belt conveyor (conv), and high-care clothing: the entry `chef` is added to K.avatars at run time
   (Rocketbox Chef_Female_01 in whites, files already in models/rocketbox/).

   OWN PAGE: stop-slicer.html?run=demo-A   &step=9 | A1 | A2   &lot=L263053A   &as_of=...   &bare=1   &spin=1
   &cam=dx,dy,dz,tx,ty,tz,fov a camera relative to the slicer   &cam=plan the stop of plan.js   &people=0   &lens=0. */
(function () {
  'use strict';
  const T = window.THREE, D = window.DAIRY, L = D.look, P = D.plan, C = D.cards, R = D.reads, K = D.stopKit;
  if (!K || !D.stops) { console.warn('stop-slicer.js: stop-kit.js and stops.js must be loaded first'); return; }
  const { mesh, box, rbox, cyl, rod, ctex, variant, plateMat, foot, num, mat, PAL, PIPE, AMBER_PIPE, FONT } = K;
  const PI = Math.PI, me = (D.stopSlicer = {});
  if (!K.avatars.chef) K.avatars.chef = ['Chef_Female_01', ['f110_body_color.jpg', 'f110_head_color_a.jpg']];   /* high-care whites */
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const hm = (t) => String(t || '').slice(11, 16);
  const dm = (t) => { const m = /^\d{4}-(\d{2})-(\d{2})/.exec(String(t || '')); return m ? (+m[2]) + ' ' + MON[+m[1] - 1] : ''; };
  const at = (t) => dm(t) + ', ' + hm(t);                   /* the journey's own wording of a time */
  const INK = L.css(PAL.ink), AMBER = L.css(PAL.amber), RED = L.css(PAL.red);
  let root = null;

  /* ================= small builders the kit does not have ================= */
  const grp = (parent, x, y, z, ry) => { const g = new T.Group(); g.position.set(x || 0, y || 0, z || 0); if (ry) g.rotation.y = ry; parent.add(g); return g; };
  /* a shape pushed out sideways: pts = [[z, y], ...] the outline seen from the west, width along x, centred on x = 0 */
  function prism(pts, width, bevel) {
    const s = new T.Shape(); pts.forEach((p, i) => (i ? s.lineTo(p[0], p[1]) : s.moveTo(p[0], p[1])));
    const b = bevel || 0, g = new T.ExtrudeGeometry(s, { depth: width - 2 * b, bevelEnabled: b > 0, bevelThickness: b, bevelSize: b, bevelSegments: 2, steps: 1, curveSegments: 4 });
    g.translate(0, 0, -(width - 2 * b) / 2); g.rotateY(-PI / 2); return g;
  }
  /* a flat outline facing west (-x): pts = [[z, y], ...] */
  function flatWest(pts) { const s = new T.Shape(); pts.forEach((p, i) => (i ? s.lineTo(p[0], p[1]) : s.moveTo(p[0], p[1]))); const g = new T.ShapeGeometry(s); g.rotateY(-PI / 2); return g; }
  /* a belt conveyor from (z0, y0) to (z1, y1), belt top at y: frames, end rollers, legs with feet */
  function conv(g, x, z0, y0, z1, y1, w, o) {
    o = o || {}; const len = Math.hypot(z1 - z0, y1 - y0), a = -Math.asin((y1 - y0) / len);
    const c = new T.Group(); c.position.set(x, (y0 + y1) / 2, (z0 + z1) / 2); c.rotation.x = a; g.add(c);
    mesh(box(w, 0.02, len), mat.belt, c, [0, -0.01, 0], null, { ao: 0.95 });
    [-1, 1].forEach((s) => mesh(rbox(0.03, 0.11, len + 0.06, 0.008, 1), mat.steelBrushed, c, [s * (w / 2 + 0.017), -0.04, 0]));
    [-len / 2, len / 2].forEach((z) => mesh(cyl(0.045, w, 14), PIPE, c, [0, -0.055, z], [0, 0, PI / 2]));
    if (o.drive) { mesh(cyl(0.075, 0.26, 16), mat.steelBrushed, c, [-(w / 2 + 0.17), -0.07, len / 2 - 0.08], [0, 0, PI / 2]); mesh(rbox(0.12, 0.14, 0.14, 0.02, 1), mat.steelBrushed, c, [-(w / 2 + 0.06), -0.07, len / 2 - 0.08]); }
    (o.legs || [0.12, 0.88]).forEach((u) => {
      const z = z0 + (z1 - z0) * u, y = y0 + (y1 - y0) * u - 0.1;
      [-1, 1].forEach((s) => { mesh(rbox(0.045, y - 0.02, 0.045, 0.008, 1), mat.steelBrushed, g, [x + s * (w / 2 + 0.017), (y + 0.02) / 2, z]); if (o.hero) mesh(cyl(0.05, 0.016, 14), PIPE, g, [x + s * (w / 2 + 0.017), 0.008, z]); });
      mesh(rbox(w + 0.03, 0.04, 0.04, 0.008, 1), mat.steelBrushed, g, [x, 0.28, z]);
    });
    return c;
  }

  /* ================= pictures made in code: the machine's own screen with a time bar, the cleaning sheet ================= */
  /* the kit screen's look (K.screen), wider, and with one more part: spec.bar = { u: where the middle mark stands (0..1),
     marks: [[label, value, small], x3], open: true = the window is still open at its end } */
  function lineScreen() {
    const c = document.createElement('canvas'); c.width = 1000; c.height = 625;
    const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 16;
    const m = new T.MeshBasicMaterial({ map: t, name: 'line screen', toneMapped: false }); m.color.setScalar(0.84);
    function set(s) {
      s = s || {}; const g = c.getContext('2d'), w = c.width, h = c.height, tone = s.tone === 'red' ? RED : AMBER;
      g.textAlign = 'left'; g.fillStyle = '#12181d'; g.fillRect(0, 0, w, h); g.fillStyle = s.tone === 'red' ? '#3a1d1b' : '#212c35'; g.fillRect(0, 0, w, 86);
      g.textBaseline = 'middle'; g.fillStyle = '#e9edf0'; g.font = '600 44px ' + FONT; g.fillText(s.title || '', 30, 44);
      if (s.empty) { g.fillStyle = '#8a959d'; g.font = '400 36px ' + FONT; g.fillText(s.empty, 30, 160); t.needsUpdate = true; return; }
      if (s.badge) { g.font = '700 34px ' + FONT; const bw = Math.max(170, g.measureText(s.badge).width + 48);
        if (s.tone === 'red') { g.fillStyle = RED; g.fillRect(w - 30 - bw, 18, bw, 52); g.fillStyle = '#ffffff'; } else { g.strokeStyle = '#e9edf0'; g.lineWidth = 3; g.strokeRect(w - 30 - bw, 18, bw, 52); }
        g.textAlign = 'center'; g.fillText(s.badge, w - 30 - bw / 2, 45); g.textAlign = 'left'; }
      if (s.left) { g.fillStyle = tone; g.fillRect(30, 112, 11, 108); g.fillStyle = '#9aa5ad'; g.font = '400 30px ' + FONT; g.fillText(s.left[0], 62, 128); g.fillStyle = '#ffffff'; g.font = '600 64px ' + FONT; g.fillText(s.left[1], 60, 186); }
      if (s.right) { g.textAlign = 'right'; g.fillStyle = '#9aa5ad'; g.font = '400 30px ' + FONT; g.fillText(s.right[0], w - 34, 128); g.fillStyle = '#ffffff'; g.font = '600 64px ' + FONT; g.fillText(s.right[1], w - 34, 186); g.textAlign = 'left'; }
      (s.rows || []).slice(0, 4).forEach((r, i) => { const y = 280 + 66 * i;
        g.fillStyle = '#9aa5ad'; g.font = '400 30px ' + FONT; g.fillText(r[0], 30, y); g.fillStyle = r[3] === 'red' ? '#ff8a80' : '#ffffff'; g.font = '600 38px ' + FONT; g.fillText(r[1], 360, y); g.fillStyle = '#9aa5ad'; g.font = '400 27px ' + FONT; g.fillText(r[2] || '', 690, y); });
      if (s.bar) {
        const x0 = 70, x1 = w - 70, y = 372, xm = x0 + (x1 - x0) * Math.min(1, Math.max(0, s.bar.u)), xs = [x0, xm, x1], al = ['left', 'center', 'right'];
        g.fillStyle = '#2b3640'; g.fillRect(30, y - 9, w - 60, 18);
        g.fillStyle = RED; g.fillRect(x0, y - 16, x1 - x0, 32);
        if (s.bar.open) { for (let i = 0; i < 3; i++) g.fillRect(x1 + 8 + i * 13, y - 16, 7, 32); }
        s.bar.marks.forEach((mk, i) => { const x = xs[i];
          g.fillStyle = '#ffffff'; g.fillRect(x - 3, y - 40, 6, 80); if (i === 1) { g.beginPath(); g.arc(x, y, 17, 0, 7); g.fill(); g.fillStyle = RED; g.beginPath(); g.arc(x, y, 9, 0, 7); g.fill(); }
          g.textAlign = al[i]; const tx = i === 0 ? x - 30 : i === 2 ? x + 30 : x;
          g.fillStyle = '#9aa5ad'; g.font = '400 30px ' + FONT; g.fillText(mk[0], tx, y - 68);
          g.fillStyle = '#ffffff'; g.font = '600 40px ' + FONT; g.fillText(mk[1], tx, y + 76);
          g.fillStyle = '#9aa5ad'; g.font = '400 27px ' + FONT; g.fillText(mk[2] || '', tx, y + 122); });
        g.textAlign = 'left';
      }
      g.fillStyle = '#212c35'; g.fillRect(0, h - 70, w, 70); g.fillStyle = '#9aa5ad'; g.font = '400 28px ' + FONT; g.fillText(s.foot || '', 30, h - 34);
      t.needsUpdate = true;
    }
    set({ title: '' }); return { material: m, set: set };
  }
  /* the cleaning sheet: a white sheet in a holder. spec = { machine, rows: [[label, value, small]], verified: [text, 'ok' | 'no'],
     swab: [title, line 1, line 2, tone 'red' | null], foot } */
  function sheetPic() {
    const c = document.createElement('canvas'); c.width = 700; c.height = 980;
    const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 16;
    const m = new T.MeshBasicMaterial({ map: t, name: 'cleaning sheet', toneMapped: false }); m.color.setScalar(0.8);
    function set(s) {
      s = s || {}; const g = c.getContext('2d'), w = c.width, h = c.height;
      g.fillStyle = '#f6f4ef'; g.fillRect(0, 0, w, h); g.fillStyle = INK; g.fillRect(0, 0, w, 120);
      g.textAlign = 'left'; g.textBaseline = 'middle'; g.fillStyle = '#ffffff'; g.font = '700 50px ' + FONT; g.fillText('CLEANING SHEET', 34, 46); g.font = '500 32px ' + FONT; g.fillText(s.machine || '', 34, 94);
      let y = 172;
      (s.rows || []).forEach((r) => { g.fillStyle = '#6b727a'; g.font = '400 29px ' + FONT; g.fillText(r[0], 34, y); g.fillStyle = INK; g.font = '600 38px ' + FONT; g.fillText(r[1], 34, y + 44);
        if (r[2]) { g.fillStyle = '#6b727a'; g.font = '400 27px ' + FONT; g.fillText(r[2], 34, y + 84); y += 34; } y += 104; });
      if (s.verified) { g.strokeStyle = INK; g.lineWidth = 4; g.strokeRect(34, y - 16, w - 68, 84); g.fillStyle = INK; g.font = '700 36px ' + FONT; g.fillText(s.verified[0], 54, y + 27);
        if (s.verified[1] === 'ok') { g.lineWidth = 8; g.beginPath(); g.moveTo(w - 112, y + 26); g.lineTo(w - 94, y + 46); g.lineTo(w - 62, y + 6); g.stroke(); } y += 118; }
      if (s.swab) { const red = s.swab[3] === 'red', y0 = h - 300;
        g.fillStyle = red ? RED : '#e7e3da'; g.fillRect(34, y0, w - 68, 200); g.fillStyle = red ? '#ffffff' : '#6b727a'; g.font = '400 29px ' + FONT; g.fillText(s.swab[0], 54, y0 + 38);
        g.fillStyle = red ? '#ffffff' : INK; g.font = '700 40px ' + FONT; g.fillText(s.swab[1], 54, y0 + 96); g.font = '500 32px ' + FONT; g.fillText(s.swab[2] || '', 54, y0 + 152); }
      g.fillStyle = '#6b727a'; g.font = '400 26px ' + FONT; g.fillText(s.foot || '', 34, h - 50);
      t.needsUpdate = true;
    }
    set({}); return { material: m, set: set };
  }

  /* ================= the hall ================= */
  const LAMP_Y = 4.72, DUCT_Y = 5.02;
  function buildHall(HALL, lines, hero) {
    const X0 = HALL.x0, X1 = HALL.x1, Z0 = HALL.z0, Z1 = HALL.z1, HY = HALL.h, xs = lines.map((l) => l.x);
    const lampX = []; for (let x = X0 + 3; x < X1; x += 6) lampX.push(x);
    const LAMPS = []; lampX.forEach((x) => [-7, -1, 5].forEach((z) => LAMPS.push([x, z])));
    const DRAIN_X = hero.x - 1.9, parts = (l) => [{ x: l.x, z: -4.05, w: 1.3, d: 2.9 }, { x: l.x, z: -6.5, w: 0.7, d: 1.9 }, { x: l.x, z: -0.9, w: 0.62, d: 3.4 }, { x: l.x, z: 2.25, w: 0.95, d: 5.6 }, { x: l.x, z: 6.4, w: 0.55, d: 3.2 }];
    const H = K.hall(root, { hall: HALL.id, lamps: LAMPS, lampY: LAMP_Y, beams: [-4, 2], floor: mat.floorHighcare,
      paintFloor: (g, F) => {
        const w = F.size, fx = F.px, fz = F.pz, mx = F.mx;
        /* the resin floor falls towards a drain channel beside every line */
        lines.forEach((l) => { const x = fx(l.x - 1.9), r = 2.6 * mx, fg = g.createLinearGradient(x - r, 0, x + r, 0); fg.addColorStop(0, 'rgba(60,62,64,0)'); fg.addColorStop(0.5, 'rgba(60,62,64,.12)'); fg.addColorStop(1, 'rgba(60,62,64,0)'); g.fillStyle = fg; g.fillRect(x - r, fz(-9.4), 2 * r, fz(7.4) - fz(-9.4)); });
        F.blur(0.5); g.fillStyle = 'rgba(26,26,28,.7)'; lines.forEach((l) => parts(l).forEach((m) => F.rect(m, 0.35)));
        F.blur(0.14); g.fillStyle = 'rgba(22,22,24,.7)'; lines.forEach((l) => parts(l).forEach((m) => F.rect(m, 0.0)));
        F.blur(0);
        g.fillStyle = 'rgba(52,54,56,.26)'; [-4, 2].forEach((z) => g.fillRect(0, fz(z) - 1, w, 2)); xs.forEach((x) => g.fillRect(fx(x + 3) - 1, 0, 2, w));   /* joints in the resin */
      } });
    /* the drain channels: stainless, slotted, one beside every line */
    const slot = ctex(32, 64, (g, w, h) => { g.fillStyle = '#c9cdd0'; g.fillRect(0, 0, w, h); g.fillStyle = '#2a2d30'; g.fillRect(7, 10, w - 14, 20); g.fillRect(7, 42, w - 14, 20); }, { repeat: true });
    slot.repeat.set(1, 16.6 / 0.3); const grate = variant(mat.steel, { map: slot, roughness: 0.4 }, 'grate');
    lines.forEach((l) => { const x = l.x - 1.9; mesh(new T.PlaneGeometry(0.18, 16.6).rotateX(-PI / 2), grate, root, [x, 0.006, -1], null, { cast: false, flat: true, keep: true });
      [-0.11, 0.11].forEach((dx) => mesh(box(0.035, 0.012, 16.7), mat.steel, root, [x + dx, 0.004, -1], null, { cast: false, flat: true })); });
    /* air: a fabric duct beside every line (over the aisle, not over open product), two coolers high on the east wall (a chilled room) */
    xs.map((x) => x + 1.5).forEach((x) => { mesh(cyl(0.27, Z1 - Z0 - 1.4, 24, true), mat.white, root, [x, DUCT_Y, (Z0 + Z1) / 2], [PI / 2, 0, 0], { cast: false, flat: true, ao: 0.8 });
      for (let z = Z0 + 2; z < Z1; z += 3) { mesh(new T.TorusGeometry(0.275, 0.012, 6, 24), mat.steelDark, root, [x, DUCT_Y, z], null, { cast: false, flat: true }); mesh(box(0.025, HY - DUCT_Y - 0.27, 0.025), mat.steelDark, root, [x, (HY + DUCT_Y + 0.27) / 2, z], null, { cast: false, flat: true }); } });
    [-5.5, 3.5].forEach((z) => { const x = X1 - 0.5;
      mesh(rbox(0.9, 0.62, 2.6, 0.04, 2), mat.white, root, [x, 4.5, z], null, { cast: false, flat: true, ao: 0.9 });
      [-0.85, 0, 0.85].forEach((dz) => { mesh(cyl(0.26, 0.02, 24), mat.dark, root, [x - 0.455, 4.5, z + dz], [0, 0, PI / 2], { cast: false, flat: true }); mesh(new T.TorusGeometry(0.27, 0.018, 6, 24), mat.steel, root, [x - 0.46, 4.5, z + dz], [0, PI / 2, 0], { cast: false, flat: true }); });
      [-1.1, 1.1].forEach((dz) => mesh(box(0.03, HY - 4.81, 0.03), mat.steelDark, root, [x, (HY + 4.81) / 2, z + dz], null, { cast: false, flat: true })); });
    /* the south wall: one hatch per line to the carton and pallet room (cartons and wood stay on the other side) */
    lines.forEach((l) => {
      const x = l.x, z = Z1 - 0.03, SB = mat.steelBrushed;
      mesh(rbox(1.36, 0.82, 0.07, 0.012, 1), SB, root, [x, 1.2, z], null, { cast: false });
      mesh(box(1.14, 0.6, 0.02), mat.dark, root, [x, 1.2, z - 0.035], null, { cast: false, flat: true, ao: 1 });
      for (let i = 0; i < 7; i++) mesh(box(0.15, 0.4, 0.006), mat.white, root, [x - 0.495 + i * 0.165, 1.3, z - 0.05], null, { cast: false, flat: true, ao: 0.82 + (i % 2) * 0.1 });   /* the strip curtain over the belt */
      mesh(rbox(1.5, 0.06, 0.16, 0.01, 1), SB, root, [x, 1.66, z - 0.05], null, { cast: false });
      mesh(new T.PlaneGeometry(1.3, 0.36).rotateY(PI), plateMat([['PACKS OUT  ·  ' + l.line, 96, 700], ['to cartons and pallets', 58, 500]], 1024, 284), root, [x - 1.5, 1.3, z + 0.012], null, { cast: false, keep: true });
      [0.35, 0.95].forEach((y) => mesh(rbox(4.2, 0.09, 0.04, 0.012, 1), SB, root, [x + 3, y, Z1 - 0.05], null, { cast: false, ao: 0.9 }));              /* bump rails on the wall */
    });
    /* a hand-wash trough on the south wall between two lines */
    { const x = hero.x + 3, z = Z1 - 0.26, SB = mat.steelBrushed;
      mesh(rbox(1.5, 0.24, 0.42, 0.03, 2), SB, root, [x, 0.92, z]); mesh(rbox(1.5, 0.5, 0.02, 0.006, 1), SB, root, [x, 1.3, Z1 - 0.03], null, { cast: false });
      [-0.45, 0, 0.45].forEach((dx) => { rod(root, [x + dx, 1.3, Z1 - 0.05], [x + dx, 1.3, z + 0.02], 0.014, PIPE, 8); rod(root, [x + dx, 1.3, z + 0.02], [x + dx, 1.2, z - 0.02], 0.014, PIPE, 8); });
      mesh(rbox(0.06, 0.8, 0.06, 0.01, 1), SB, root, [x, 0.4, z]); mesh(rbox(0.16, 0.26, 0.12, 0.02, 1), mat.white, root, [x + 0.95, 1.36, Z1 - 0.09], null, { cast: false }); }
    /* the wall sign, in dark grey: on the east wall, in view over the far lines */
    { const t = ctex(1280, 320, (g, w, h) => { g.fillStyle = L.css(PAL.darkGrey); g.fillRect(0, 0, w, h); g.fillStyle = L.css(PAL.white); g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = '700 112px ' + FONT; g.fillText('HIGH CARE  ·  ' + HALL.id.replace('-', ' '), w / 2, 116); g.font = '500 58px ' + FONT; g.fillText('Whites and hairnet  ·  no wood, no cartons', w / 2, 236); });
      mesh(new T.PlaneGeometry(4.4, 1.1).rotateY(-PI / 2), new T.MeshStandardMaterial({ map: t, roughness: 0.6, name: 'wall sign' }), root, [X1 - 0.012, 3.5, num('sz', 4.9)], null, { cast: false, keep: true }); }
    return H;
  }

  /* ================= one line: infeed, slicer, portion belt with the interleaver, pack machine, checks, the belt to the hatch =================
     local frame: x = 0 on the line's centre, flow towards +z (south), the west side (-x) is the side this camera sees.
     hero = the record's line: rounded edges, doors, bolts, name plates, glass, the screen and the sheet. */
  const yBelt = (z) => 0.95 + Math.min(1, Math.max(0, (z + 2.6) / 3.35)) * 0.35;      /* the portion belt rises over the forming station */
  function line(Ln, cutter, hero, made) {
    const g = grp(root, Ln.x, 0, 0), SB = mat.steelBrushed, SP = PIPE, isGrater = cutter.indexOf('GR') === 0;
    /* ---- infeed: a belt with the blocks, bags off at the table beside it ---- */
    conv(g, 0, -7.5, 0.95, -5.52, 0.95, 0.62, { hero: hero, drive: hero, legs: [0.1, 0.72] });
    [-1, 1].forEach((s) => mesh(rbox(0.012, 0.09, 1.9, 0.003, 1), SP, g, [s * 0.335, 1.0, -6.5]));                    /* side guides */
    /* ---- the slicer ---- */
    if (hero) [[-0.55, -5.35], [0.55, -5.35], [-0.55, -4.05], [0.55, -4.05], [-0.55, -2.75], [0.55, -2.75]].forEach((p) => foot(g, p[0], p[1], 0.16));
    mesh(rbox(1.3, 0.78, 2.9, 0.035, 3), L.brushed(2.9, 0.8), g, [0, 0.54, -4.05]);
    mesh(prism([[-5.48, 0.92], [-5.48, 1.96], [-5.3, 2.08], [-4.75, 2.08], [-3.06, 1.6], [-3.06, 0.92]], 1.24, 0.022), SB, g, [0, 0, 0]);
    mesh(rbox(0.74, 0.3, 0.03, 0.01, 1), mat.dark, g, [0, 1.11, -5.5], null, { ao: 1 });                              /* where the blocks go in */
    mesh(rbox(0.82, 0.045, 0.06, 0.01, 1), SP, g, [0, 1.29, -5.52]);
    /* the window in the hood: the blocks lie on a sloping bed and slide down to the blade */
    const win = [[-4.86, 1.12], [-4.86, 1.92], [-4.72, 1.96], [-3.3, 1.56], [-3.3, 1.12]];
    mesh(flatWest(win), hero ? mat.dark : mat.steelDark, g, [-0.6225, 0, 0], null, { cast: false, flat: true, ao: 1 });
    if (hero) { mesh(flatWest(win), mat.glassOffice, g, [-0.632, 0, 0], null, { cast: false, recv: false, keep: true });
      win.forEach((p, i) => { const q = win[(i + 1) % win.length]; rod(g, [-0.63, p[1], p[0]], [-0.63, q[1], q[0]], 0.013, SP, 6, { cast: false }); });
      [-4.5, -3.7].forEach((z) => mesh(rbox(0.03, 0.05, 0.12, 0.008, 1), SP, g, [-0.635, 1.99 - (z + 4.72) * 0.284 * (z > -4.72 ? 1 : 0), z]));      /* hinges */
      mesh(rbox(0.025, 0.03, 0.5, 0.008, 1), SP, g, [-0.655, 1.2, -4.1]);
      mesh(cyl(0.018, 0.2, 8), SP, g, [-0.45, 2.18, -5.2]); [0, 1, 2].forEach((i) => mesh(cyl(0.035, 0.07, 14), i === 1 ? mat.dark : mat.white, g, [-0.45, 2.31 + i * 0.072, -5.2]));   /* the signal column: white and dark, no colour */
      [-5.25, -4.8].forEach((z) => mesh(new T.TorusGeometry(0.035, 0.009, 6, 14), SP, g, [0.3, 2.11, z], [0, PI / 2, 0]));
      for (let i = 0; i < 9; i++) { const z = -4.6 + i * 0.185; mesh(cyl(0.008, 0.008, 6), SP, g, [-0.6245, 2.02 - (z + 4.75) * 0.284, z], [0, 0, PI / 2]); }                                              /* the hood's handle */
      [-5.0, -4.05, -3.1].forEach((z) => { mesh(rbox(0.012, 0.56, 0.86, 0.004, 1), SB, g, [-0.655, 0.53, z], null, { ao: 0.94 }); mesh(rbox(0.02, 0.03, 0.16, 0.006, 1), SP, g, [-0.668, 0.7, z + 0.3]); });
      mesh(new T.PlaneGeometry(0.52, 0.2).rotateY(-PI / 2), plateMat([[cutter, 120, 700], [isGrater ? 'GRATER' : 'SLICER', 60, 600], ['Line ' + Ln.line, 50, 500]], 720, 277), g, [-0.6245, 1.5, -5.17], null, { cast: false, keep: true });
      [[-0.22, 0.07], [0.22, 0.07], [-0.22, -0.07], [0.22, -0.07]].forEach((p) => mesh(cyl(0.007, 0.006, 8), SP, g, [-0.626, 1.5 + p[1] * 1.2, -5.17 + p[0] * 1.1], [0, 0, PI / 2]));
    }
    /* the slicing head: the blade turns inside this round housing, behind a guard door with a small window */
    const BY = 1.36, BZ = -2.84;
    mesh(cyl(0.7, 0.44, 48), L.brushed(4.4, 0.5), g, [0, BY, BZ], [PI / 2, 0, 0]);
    [-3.06, -2.62].forEach((z) => mesh(new T.TorusGeometry(0.7, 0.022, 8, 48), SP, g, [0, BY, z]));
    mesh(cyl(0.63, 0.03, 40), SP, g, [0, BY, -2.612], [PI / 2, 0, 0]); mesh(cyl(0.2, 0.012, 28), mat.dark, g, [-0.18, BY + 0.2, -2.594], [PI / 2, 0, 0]);
    mesh(new T.TorusGeometry(0.2, 0.016, 8, 28), SP, g, [-0.18, BY + 0.2, -2.59]);
    mesh(cyl(0.19, 0.3, 24), SB, g, [0.2, BY + 0.1, -2.5], [PI / 2, 0, 0]);                                           /* the blade's drive */
    if (hero) for (let i = 0; i < 10; i++) { const a = PI * 0.55 + i / 9 * PI * 0.9; mesh(cyl(0.016, 0.05, 6), SP, g, [Math.cos(a) * 0.715, BY + Math.sin(a) * 0.715, BZ], [0, 0, a - PI / 2]); }
    /* a stainless dropper from the ceiling brings power and air: no cable on the floor */
    mesh(cyl(0.045, 5.5 - 2.08, 12), SB, g, [0.32, (5.5 + 2.08) / 2, -5.0], null, { flat: true }); mesh(cyl(0.09, 0.03, 16), SP, g, [0.32, 2.095, -5.0]);
    /* ---- the portion belt: out from under the blade, under the interleaver, up and over the forming station ---- */
    conv(g, 0, -2.62, 0.95, 0.75, 1.3, 0.56, { hero: hero, drive: hero, legs: [0.2, 0.5] });
    if (hero) { mesh(box(0.66, 0.42, 0.62), mat.glass, g, [0, 1.19, -2.28], null, { cast: false, recv: false, keep: true });                       /* the clear guard over the fresh slices */
      [[-0.33, -2.59], [0.33, -2.59], [-0.33, -1.97], [0.33, -1.97]].forEach((p) => mesh(rbox(0.022, 0.44, 0.022, 0.005, 1), SP, g, [p[0], 1.19, p[1]]));
      [-0.33, 0.33].forEach((x) => mesh(rbox(0.022, 0.022, 0.64, 0.005, 1), SP, g, [x, 1.4, -2.28])); mesh(rbox(0.68, 0.022, 0.022, 0.005, 1), SP, g, [0, 1.4, -1.97]); }
    /* the interleaver: a roll of paper over the belt */
    [-1, 1].forEach((s) => mesh(rbox(0.03, 0.62, 0.3, 0.008, 1), SB, g, [s * 0.345, 1.36, -1.62]));
    mesh(cyl(0.15, 0.56, 24), mat.white, g, [0, 1.56, -1.62], [0, 0, PI / 2]); mesh(cyl(0.03, 0.72, 10), SP, g, [0, 1.56, -1.62], [0, 0, PI / 2]);
    mesh(box(0.5, 0.004, 0.36), mat.white, g, [0, 1.25, -1.5], [1.1, 0, 0], { cast: false });
    /* ---- the pack machine (a thermoformer): film in from a reel below, formed, filled, sealed under the top film, cut ---- */
    if (hero) [-0.3, 1.1, 2.5, 3.9, 4.9].forEach((z) => [-0.38, 0.38].forEach((x) => foot(g, x, z, 0.16)));
    mesh(rbox(0.92, 0.7, 5.6, 0.035, 3), L.brushed(5.6, 0.8), g, [0, 0.5, 2.25]);
    [-1, 1].forEach((s) => mesh(rbox(0.07, 0.1, 5.7, 0.015, 1), SB, g, [s * 0.44, 0.9, 2.25]));
    mesh(box(0.8, 0.012, 5.3), made.film, g, [0, 0.905, 2.2], null, { cast: false, ao: 1 });
    mesh(cyl(0.27, 0.7, 28), mat.white, g, [0, 0.5, -0.82], [0, 0, PI / 2]); mesh(cyl(0.04, 0.9, 10), SP, g, [0, 0.5, -0.82], [0, 0, PI / 2]);
    [-1, 1].forEach((s) => mesh(rbox(0.035, 0.12, 0.5, 0.01, 1), SB, g, [s * 0.43, 0.5, -0.62]));
    mesh(rbox(0.98, 0.17, 0.8, 0.03, 2), SB, g, [0, 1.0, 0.05]);                                                       /* forming: the heater over the film */
    mesh(rbox(0.5, 0.012, 0.4, 0.004, 1), SP, g, [0, 1.13, 0.9], [0.62, 0, 0]);                                         /* the chute into the pockets */
    [-1, 1].forEach((s) => mesh(rbox(0.06, 1.14, 0.06, 0.012, 1), SB, g, [s * 0.52, 1.46, 2.78]));                      /* the top film on its mast */
    mesh(cyl(0.24, 0.74, 28), mat.white, g, [0, 1.84, 2.78], [0, 0, PI / 2]); mesh(cyl(0.035, 1.1, 10), SP, g, [0, 1.84, 2.78], [0, 0, PI / 2]);
    mesh(box(0.74, 0.004, 0.66), mat.white, g, [0, 1.3, 2.93], [-1.22, 0, 0], { cast: false });
    mesh(rbox(1.0, 0.5, 1.0, 0.045, 3), L.brushed(1.0, 1.0), g, [0, 1.17, 3.45]);                                       /* sealing */
    mesh(rbox(0.98, 0.34, 0.56, 0.035, 2), SB, g, [0, 1.09, 4.3]);                                                      /* cutting */
    if (hero) { [0.3, 1.25, 2.2, 3.15, 4.1, 4.85].forEach((z) => { mesh(rbox(0.012, 0.52, 0.84, 0.004, 1), SB, g, [-0.465, 0.5, z], null, { ao: 0.94 }); mesh(rbox(0.02, 0.03, 0.14, 0.006, 1), SP, g, [-0.478, 0.66, z + 0.28]); });
      mesh(box(0.86, 0.3, 0.5), mat.glass, g, [0, 1.07, 4.86], null, { cast: false, recv: false, keep: true });
      mesh(new T.PlaneGeometry(0.6, 0.12).rotateY(-PI / 2), plateMat([['PACK MACHINE  ·  ' + Ln.line, 70, 700]], 1024, 205), g, [-0.5005, 1.24, 3.45], null, { cast: false, keep: true }); }
    /* its own panel on a swivel arm (dark: this scene shows no figure of the pack machine) */
    rod(g, [0.4, 1.42, 3.2], [0.4, 1.8, 3.2], 0.022, SP, 8); rod(g, [0.4, 1.8, 3.2], [0.64, 1.8, 2.92], 0.022, SP, 8);
    { const p = grp(g, 0.66, 1.62, 2.9, PI + 0.5); mesh(rbox(0.5, 0.36, 0.07, 0.02, 2), SB, p, [0, 0, 0]); mesh(rbox(0.44, 0.28, 0.01, 0.006, 1), mat.dark, p, [0, 0.01, 0.036]); }
    mesh(cyl(0.045, 5.5 - 1.42, 12), SB, g, [0.3, (5.5 + 1.42) / 2, 3.55], null, { flat: true });
    /* ---- the checks and the way out: metal detector, check weigher, the belt through the wall hatch ---- */
    conv(g, 0, 4.72, 0.95, 7.97, 0.95, 0.42, { hero: hero, drive: false, legs: [0.1, 0.5, 0.9] });
    mesh(rbox(0.92, 0.2, 0.4, 0.03, 2), mat.white, g, [0, 1.33, 5.55]); mesh(rbox(0.92, 0.2, 0.4, 0.03, 2), mat.white, g, [0, 0.79, 5.55]);
    [-1, 1].forEach((s) => { mesh(rbox(0.18, 0.74, 0.4, 0.03, 2), mat.white, g, [s * 0.37, 1.06, 5.55]); mesh(rbox(0.07, 0.7, 0.07, 0.012, 1), SB, g, [s * 0.37, 0.35, 5.55]); });
    mesh(rbox(0.26, 0.2, 0.05, 0.012, 1), mat.dark, g, [-0.2, 1.33, 5.335]);
    mesh(rbox(0.07, 1.36, 0.07, 0.012, 1), SB, g, [0.4, 0.68, 6.95]); { const p = grp(g, 0.42, 1.48, 6.93, PI + 0.6); mesh(rbox(0.34, 0.26, 0.07, 0.02, 2), SB, p, [0, 0, 0]); mesh(rbox(0.28, 0.19, 0.01, 0.006, 1), mat.dark, p, [0, 0, 0.036]); }
    mesh(rbox(0.4, 0.5, 0.42, 0.03, 2), SB, g, [0.5, 0.31, 6.2]);                                                      /* the reject bin */
    if (hero) { mesh(box(0.5, 0.3, 0.74), mat.glass, g, [0, 1.11, 6.5], null, { cast: false, recv: false, keep: true });
      mesh(new T.PlaneGeometry(0.34, 0.3).rotateY(-PI / 2), plateMat([['METAL', 150, 700], ['DETECTOR', 120, 700]], 720, 635), g, [-0.4615, 1.06, 5.55], null, { cast: false, keep: true });
      mesh(rbox(0.012, 0.2, 0.62, 0.004, 1), SB, g, [-0.262, 0.8, 6.5]);
      mesh(new T.PlaneGeometry(0.58, 0.16).rotateY(-PI / 2), plateMat([['CHECK WEIGHER', 96, 700]], 1024, 282), g, [-0.269, 0.8, 6.5], null, { cast: false, keep: true }); }   /* the check weigher's wind shield */
    return g;
  }

  /* what stands about in a high-care hall in use: steel, white and pale plastic only; no wood, no cartons (drawn, not recorded) */
  function extras(hx, hz) {
    const SB = mat.steelBrushed, SP = PIPE;
    /* the bags-off table on the far side of the infeed, with a bin for the bags */
    { const g = grp(root, hx + 1.12, 0, hz - 2.75);
      mesh(rbox(0.9, 0.03, 1.5, 0.012, 1), SB, g, [0, 0.9, 0]); mesh(rbox(0.84, 0.02, 1.44, 0.008, 1), SB, g, [0, 0.25, 0]);
      [[-0.4, -0.7], [0.4, -0.7], [-0.4, 0.7], [0.4, 0.7]].forEach((p) => { mesh(rbox(0.045, 0.88, 0.045, 0.008, 1), SB, g, [p[0], 0.45, p[1]]); mesh(cyl(0.05, 0.016, 14), SP, g, [p[0], 0.008, p[1]]); });
      mesh(rbox(0.6, 0.2, 0.4, 0.02, 2), mat.crate, g, [0.08, 1.02, 0.45]); mesh(rbox(0.6, 0.2, 0.4, 0.02, 2), mat.crate, g, [0.08, 0.37, -0.3]);
      mesh(cyl(0.26, 0.72, 24), mat.white, g, [0.95, 0.36, 0.2]); mesh(new T.TorusGeometry(0.262, 0.014, 6, 24), SP, g, [0.95, 0.72, 0.2], [PI / 2, 0, 0]); }
    /* a plastic pallet with empty crates, near the camera */
    { const g = grp(root, hx + num('px', -2.75), 0, hz + num('pz', 0.2), 0.12), PPL = mat.plasticPallet;
      mesh(rbox(0.8, 0.045, 1.2, 0.012, 1), PPL, g, [0, 0.145, 0]); mesh(rbox(0.8, 0.02, 1.2, 0.008, 1), PPL, g, [0, 0.01, 0]);
      [-0.33, 0, 0.33].forEach((x) => [-0.52, 0, 0.52].forEach((z) => mesh(rbox(0.13, 0.1, 0.15, 0.012, 1), PPL, g, [x, 0.07, z])));
      const slots = ctex(256, 128, (g2, w, h) => { g2.fillStyle = '#ffffff'; g2.fillRect(0, 0, w, h); g2.fillStyle = '#8d8f8e'; for (let r = 0; r < 5; r++) for (let i = 0; i < 16; i++) { g2.fillRect(20 + i * 13.8, 24 + r * 17, 6, 10); } g2.fillStyle = '#c4c5c3'; g2.fillRect(0, 0, w, 10); g2.fillRect(0, h - 8, w, 8); });
      const crateM = variant(mat.crate, { map: slots }, 'crate with slots');
      const crate = (x, y, z, r) => { const c = grp(g, x, y, z, r); mesh(rbox(0.4, 0.21, 0.6, 0.022, 2), crateM, c, [0, 0.105, 0]); mesh(box(0.34, 0.012, 0.54), mat.warmGrey, c, [0, 0.212, 0], null, { cast: false, ao: 0.55 });
        [-0.2, 0.2].forEach((dx) => mesh(rbox(0.012, 0.035, 0.16, 0.004, 1), mat.warmGrey, c, [dx * 1.005, 0.15, 0], null, { cast: false, ao: 0.6 })); };
      [0, 1, 2, 3].forEach((i) => { crate(-0.2, 0.168 + i * 0.212, -0.3, 0); crate(0.2, 0.168 + i * 0.212, -0.3, 0); if (i < 3) crate(-0.2, 0.168 + i * 0.212, 0.3, 0); if (i < 2) crate(0.2, 0.168 + i * 0.212, 0.3, i ? 0.06 : 0); }); }
  }

  /* ================= the figures: what each step puts on the screen and on the sheet ================= */
  const modeOf = (step) => { const id = step && step.id ? String(step.id) : '9'; return id === 'A1' ? 'alarm' : id === 'A2' ? 'window' : 'run'; };
  function read(step, S) {
    const mode = modeOf(step), p = S.pack || {}, sw = S.swab || {}, dc = (S.sheet || {}).last_deep_clean_before_swab || null, a = S.alarm || null, w = S.scope && S.scope.windows ? S.scope.windows[0] : null;
    const Tm = (step && typeof step.at === 'function' ? step.at(S) : null) || S.at || p.t_end;
    const known = !!(dc && dc.verified && (!dc.verification_known_at || dc.verification_known_at <= Tm));            /* the journey's own test */
    const running = mode === 'run' && !!p.t_start && p.t_start <= Tm && !(p.t_end && p.t_end <= Tm);
    return { mode: mode, T: Tm, p: p, sw: sw, dc: dc, a: a, w: w, known: known, running: running, counts: S.scope ? S.scope.counts : null, trigger: S.scope ? S.scope.trigger : null };
  }
  function screenSpec(id, lineId, f) {
    const title = id + '   Slicer  ·  line ' + lineId, p = f.p, sw = f.sw, dc = f.dc;
    if (f.mode === 'alarm' && f.a) { const a = f.a;
      return { title: title, tone: 'red', badge: 'ALARM', left: ['SWAB ' + a.sample_id, 'Listeria detected'], right: ['SITE', a.site],
        rows: [['Swab taken', at(a.t_swab_taken), 'zone ' + a.zone + ': product contact'], ['Result recorded', at(a.t_recorded), 'the laboratory’s result has arrived', 'red'], ['Lot on the line then', a.lot_id, '']],
        foot: 'Record ' + a.report_id + '  ·  ' + at(a.t_recorded) }; }
    if (f.mode === 'window' && f.w) { const w = f.w, n = f.counts || {}, t0 = Date.parse(w.from), t1 = Date.parse(w.to), tc = Date.parse(w.cutoff);
      return { title: title, tone: 'red', badge: 'SCOPE BY THE RULE', left: ['THE RULE’S WINDOW  ·  ' + w.machine, n.affected + ' lots affected'], right: ['UNCERTAIN', String(n.uncertain)],
        bar: { u: (tc - t0) / (t1 - t0), open: !!w.running, marks: [['From', at(w.from), 'last verified deep clean'], ['Swab', at(w.cutoff), ''], ['To', at(w.to), w.running ? 'still running' : '']] },
        foot: 'Scope ' + f.trigger + '  ·  calculated by the rule  ·  the page decides no lot' }; }
    if (!p.lot_id || p.slicer_id !== id) return { title: title, empty: 'No pack run shown' };
    const ended = !!(p.t_end && p.t_end <= f.T), sofar = p.packs_so_far && p.packs == null ? p.packs_so_far : null;
    return { title: title, badge: f.running ? 'RUNNING' : ended ? 'RUN ENDED' : '', left: ['LOT', p.lot_id], right: sofar ? ['PACKS SO FAR, ' + String(sofar.basis || '').toUpperCase(), C.num(sofar.qty)] : ['PACKS', C.num(p.packs)],
      rows: [['Run', at(p.t_start) + ' to ' + (ended ? hm(p.t_end) : '…'), C.num(p.rate_per_h) + ' an hour'],
        ['Last deep clean', dc ? at(dc.t_end) : '', dc ? (f.known ? 'verified' : 'not verified by this time') : ''],
        ['Swab ' + (sw.sample_id || ''), sw.site ? sw.site + ', taken ' + hm(sw.t_taken) : '', sw.sample_id ? 'result awaited' : '']],
      foot: 'Record ' + p.lot_id + '  ·  ' + at(f.T) };
  }
  function sheetSpec(id, f) {
    const dc = f.dc, sw = f.sw, a = f.a, red = f.mode !== 'run' && !!a;
    if (!dc) return { machine: 'Slicer ' + id, rows: [['Last deep clean', 'no record shown']] };
    const swabs = (dc.check_swabs || []).map((s) => s.sample_id + ' ' + s.site).join(', ');
    return { machine: 'Slicer ' + id + '  ·  as known ' + at(f.T),
      rows: [['Last deep clean', at(dc.t_start) + ' to ' + (dm(dc.t_end) === dm(dc.t_start) ? hm(dc.t_end) : at(dc.t_end)), null],
        ['Steps signed', (dc.steps_signed != null ? dc.steps_signed : '') + (dc.signed_by ? ', by ' + dc.signed_by : ''), null],
        ['Check swabs after the clean', String((dc.check_swabs || []).length) + (f.known ? ', none detected' : ', results awaited'), swabs.length > 46 ? swabs.slice(0, 44) + '…' : swabs]],
      verified: f.known ? ['VERIFIED' + (dc.verification_known_at ? ', known ' + at(dc.verification_known_at) : ''), 'ok'] : ['NOT VERIFIED BY THIS TIME', 'no'],
      swab: red ? ['Swab ' + a.sample_id + ', ' + a.site + ', taken ' + at(a.t_swab_taken), 'LISTERIA DETECTED', 'Result recorded ' + at(a.t_recorded), 'red']
        : ['Swab during the run, ' + (sw.site || ''), (sw.sample_id || '') + '  ·  taken ' + hm(sw.t_taken), sw.t_sent && sw.t_sent <= f.T ? 'Sample sent ' + hm(sw.t_sent) + ', result awaited' : 'Result awaited', null],
      foot: 'Record ' + dc.clean_id };
  }
  function figuresOf(id, lineId, f) {
    const p = f.p, sw = f.sw, dc = f.dc, a = f.a, w = f.w, o = { step: f.mode === 'run' ? '9' : f.mode === 'alarm' ? 'A1' : 'A2', machine: id, line_id: lineId, time_shown: f.T, moving: f.running };
    if (f.mode === 'run') Object.assign(o, { lot_id: p.lot_id, packs: p.packs, packs_so_far: p.packs == null && p.packs_so_far ? p.packs_so_far.qty : null, rate_per_h: p.rate_per_h, t_start: p.t_start, t_end: p.t_end,
      deep_clean: dc ? { clean_id: dc.clean_id, t_start: dc.t_start, t_end: dc.t_end, steps_signed: dc.steps_signed, verified_shown: f.known, check_swabs: (dc.check_swabs || []).map((s) => s.sample_id) } : null,
      swab: { sample_id: sw.sample_id, site: sw.site, t_taken: sw.t_taken, state: 'result awaited', mark: 'neutral' } });
    if (f.mode === 'alarm' && a) Object.assign(o, { alarm: { sample_id: a.sample_id, report_id: a.report_id, equipment: a.equipment, site: a.site, zone: a.zone, t_swab_taken: a.t_swab_taken, t_recorded: a.t_recorded, lot_id: a.lot_id }, swab: { sample_id: a.sample_id, site: a.site, state: 'detected', mark: 'red' } });
    if (f.mode === 'window' && w) Object.assign(o, { window: { machine: w.machine, from: w.from, cutoff: w.cutoff, to: w.to, running: w.running, from_basis: w.from_basis, from_clean_id: w.from_clean_id }, counts: f.counts, trigger: f.trigger, swab: { sample_id: a ? a.sample_id : null, site: a ? a.site : null, state: 'detected', mark: 'red' } });
    return o;
  }

  /* ================= the scene ================= */
  async function make(env) {
    const renderer = env.renderer, q = env.q, hm0 = P.machine(env.machine);
    if (!hm0 || (hm0.kind !== 'slicer' && hm0.kind !== 'grater')) throw new Error('The record names slicer ' + env.machine + ', which plan.js does not hold.');
    const lineId = hm0.line, Ln = P.lines[lineId], HALL = P.hall(Ln.hall), hx = hm0.x, hz = hm0.z;
    const lines = Object.keys(P.lines).map((k) => P.lines[k]).filter((l) => l.hall === Ln.hall);
    const scene = new T.Scene(); scene.background = new T.Color(L.background);
    const camera = new T.PerspectiveCamera(40, innerWidth / innerHeight, 0.3, 200);
    root = new T.Group();
    const H = buildHall(HALL, lines, Ln);
    /* the film in the pack machine: a pale web with its pockets */
    const filmPic = ctex(256, 128, (g, w, h) => { g.fillStyle = '#e6e7e6'; g.fillRect(0, 0, w, h); g.fillStyle = '#c9cccd'; for (let i = 0; i < 4; i++) { g.beginPath(); g.roundRect(8 + i * 62, 14, 52, 100, 10); g.fill(); } g.fillStyle = '#d9dbdb'; for (let i = 0; i < 4; i++) { g.beginPath(); g.roundRect(13 + i * 62, 20, 42, 88, 8); g.fill(); } }, { repeat: true });
    filmPic.repeat.set(1, 5.3 / 0.24); const made = { film: variant(mat.white, { map: filmPic, roughness: 0.35 }, 'film') };
    lines.forEach((l) => line(l, l.cutter, l.line === lineId, made));
    extras(hx, hz);

    /* the machine's own screen and the cleaning sheet beside it: on the slicer's rear face, over the infeed, where the blocks are loaded */
    const screen = lineScreen(), sheet = sheetPic(), SB = mat.steelBrushed;
    { const p = grp(root, hx - 0.27, 1.68, hz - 1.535, PI);
      mesh(rbox(0.72, 0.48, 0.07, 0.02, 2), SB, p, [0, 0, 0]); mesh(rbox(0.68, 0.44, 0.012, 0.008, 1), mat.dark, p, [0, 0, 0.036]);
      mesh(new T.PlaneGeometry(0.648, 0.405), screen.material, p, [0, 0, 0.0435], null, { cast: false, recv: false, keep: true });
      const s = grp(root, hx + 0.365, 1.64, hz - 1.512, PI);
      mesh(rbox(0.45, 0.63, 0.025, 0.008, 1), SB, s, [0, 0, 0]); mesh(new T.PlaneGeometry(0.42, 0.588), sheet.material, s, [0, 0, 0.0135], null, { cast: false, recv: false, keep: true });
      mesh(rbox(0.18, 0.045, 0.03, 0.008, 1), PIPE, s, [0, 0.3, 0.012]);
      mesh(cyl(0.045, 0.012, 18), mat.warmGrey, root, [hx - 0.52, 1.36, hz - 1.5], [PI / 2, 0, 0]); mesh(cyl(0.03, 0.04, 16), mat.dark, root, [hx - 0.52, 1.36, hz - 1.52], [PI / 2, 0, 0]); }

    const still = new T.Group(); scene.add(still); K.bake(root, still); root = null;

    /* ---- the product on the line (drawn): blocks on the infeed and on the bed behind the window, portions, packs. Not baked: it changes colour and moves ---- */
    const cheeseM = mat.cheese, amberM = AMBER_PIPE, dummy = new T.Object3D(), INC = Math.asin(0.35 / Math.hypot(3.35, 0.35));
    const sets = [];
    function inst(geo, items, z0, z1, speed, yOf, tilt) {
      const im = new T.InstancedMesh(geo, cheeseM, items.length); im.castShadow = false; im.receiveShadow = true; im.frustumCulled = false; im.position.set(hx, 0, 0); scene.add(im);
      const s = { im: im, items: items, z0: z0, z1: z1, speed: speed, yOf: yOf, tilt: tilt || 0, off: 0 }; sets.push(s); place(s); return s;
    }
    function place(s) {
      const span = s.z1 - s.z0;
      s.items.forEach((it, i) => { const z = s.z0 + (((it[1] - s.z0 + s.off) % span) + span) % span; dummy.position.set(it[0], s.yOf(z), z); dummy.rotation.set(-s.tilt, 0, 0); dummy.updateMatrix(); s.im.setMatrixAt(i, dummy.matrix); });
      s.im.instanceMatrix.needsUpdate = true;
    }
    const lanes4 = [-0.195, -0.065, 0.065, 0.195], logs = [], portions = [], pockets = [], packs = [];
    for (let r = 0; r < 3; r++) lanes4.forEach((x) => logs.push([x, -7.2 + r * 0.62]));
    for (let z = -2.5; z < 0.7; z += 0.26) lanes4.forEach((x) => portions.push([x, z]));
    for (let z = 1.08; z < 2.8; z += 0.24) lanes4.forEach((x) => pockets.push([x * 1.0, z]));
    for (let z = 4.8; z < 7.95; z += 0.34) [-0.09, 0.09].forEach((x) => packs.push([x, z]));
    inst(rbox(0.105, 0.095, 0.5, 0.012, 1), logs, -7.48, -5.62, 0.045, () => 0.95 + 0.0475);
    inst(box(0.1, 0.028, 0.115), portions, -2.52, 0.6, 0.22, (z) => yBelt(z) + 0.016, INC);
    inst(box(0.1, 0.028, 0.115), pockets, 1.0, 2.92, 0.06, () => 0.927);
    inst(rbox(0.15, 0.024, 0.21, 0.008, 1), packs, 4.74, 8.0, 0.22, () => 0.963);
    const bed = new T.Group(); scene.add(bed);                      /* nothing is drawn behind the hood's window: flat blocks there read as stickers */
    function colour(m) { sets.forEach((s) => { s.im.material = m; }); bed.children.forEach((b) => { b.material = m; }); }

    /* ---- the swab's mark, at its recorded site on the slicer: a small tag and a ring. White and dark while awaited, red from the alarm on ---- */
    const SITES = { 'blade': [[-0.708, 1.36, -2.84], [-1, 0.25, -0.35]], 'infeed belt': [[-0.36, 1.03, -6.3], [-1, 0.5, -0.3]], 'outfeed chute': [[-0.36, 1.04, -2.3], [-1, 0.6, -0.2]] };
    const tag = new T.Group(); tag.visible = false; scene.add(tag);
    const tagDisc = new T.Mesh(cyl(0.085, 0.014, 28), mat.white), tagRim = new T.Mesh(new T.TorusGeometry(0.088, 0.013, 8, 28), mat.dark), tagPin = new T.Mesh(cyl(0.008, 0.24, 6), mat.dark), tagHalo = new T.Mesh(new T.TorusGeometry(0.17, 0.014, 8, 36), mat.red);
    [tagDisc, tagRim, tagPin, tagHalo].forEach((x) => { x.castShadow = false; x.receiveShadow = false; tag.add(x); });
    function setTag(site, red) {
      const s = SITES[String(site || '').toLowerCase()] || SITES.blade, at0 = new T.Vector3(hx + s[0][0], s[0][1], s[0][2]), n = new T.Vector3(s[1][0], s[1][1], s[1][2]).normalize(), tip = at0.clone().addScaledVector(n, 0.24);
      const face = new T.Vector3().fromArray(stop.pos).sub(tip).normalize(), qf = new T.Quaternion().setFromUnitVectors(new T.Vector3(0, 0, 1), face);
      tagPin.position.copy(at0).addScaledVector(n, 0.12); tagPin.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), n);
      tagDisc.position.copy(tip); tagDisc.quaternion.copy(qf).multiply(new T.Quaternion().setFromEuler(new T.Euler(PI / 2, 0, 0)));
      tagRim.position.copy(tip); tagRim.quaternion.copy(qf); tagHalo.position.copy(tip); tagHalo.quaternion.copy(qf);
      tagDisc.material = red ? mat.red : mat.white; tagRim.material = red ? mat.red : mat.dark; tagPin.material = red ? mat.red : mat.dark; tagHalo.visible = !!red; tag.visible = true;
      me.swabAt = tip.toArray();
    }

    /* the camera: from the infeed end, on the west side, along the line to the hatch. cam=plan: the stop of plan.js */
    const PS = P.stopFor(hm0.id) || P.stops.slicer, f0 = P.machine(PS.focus) || hm0, dx = hx - f0.x, dz = hz - f0.z;
    let stop = { pos: [PS.pos[0] + dx, PS.pos[1], PS.pos[2] + dz], target: [PS.target[0] + dx, PS.target[1], PS.target[2] + dz], fov: PS.fov, near: 0.3, far: 200 };
    if (q.get('cam') !== 'plan') {
      const c = (q.get('cam') || '').split(',').map(Number), d = c.length >= 6 && c.every(isFinite) ? c : [-3.9, 2.0, -4.8, 0.13, 1.62, 1.65, 42];
      stop = { pos: [hx + d[0], d[1], hz + d[2]], target: [hx + d[3], d[4], hz + d[5]], fov: d[6] || 40, near: 0.3, far: 200 };
    }

    /* light: the hall picture for the steel, a bounce from the floor, lamps as soft pools; one lamp draws the shadow, once.
       A packing hall is lit evenly: the fills are stronger than in the process hall */
    K.hemi(scene, num('hemi', 0.44));                                        /* picture pass: a little less fill, so the machines stand on the floor as in the other halls */
    const lampAt = (x, z, k, o) => K.spot(scene, [x, LAMP_Y - 0.05, z], k, o), OTH = num('oth', 0.82);
    me.lights = [lampAt(hx + 3, -1, num('key', 5.0), { shadow: true, target: [hx + 0.2, 0.6, hz - 0.6], angle: 0.9, pen: 0.9 }),
      lampAt(hx - 3, -7, num('fill', 1.5)), lampAt(hx - 3, -1, 0.9 * OTH), lampAt(hx - 3, 5, 0.8 * OTH), lampAt(hx + 3, 5, 0.8 * OTH), lampAt(hx + 3, -7, 0.7 * OTH), lampAt(hx + 9, -1, 0.7 * OTH), lampAt(hx + 9, 5, 0.6 * OTH)];

    /* one person (drawn, not recorded): a line operator in high-care whites and cap, loading at the infeed */
    const castList = q.get('people') === '0' ? [] : [['chef', 'f_idle_neutral_01', hx + num('ox', 0.72), hz + num('oz', -2.15), num('or', -PI / 2 + 0.25), 1.68]];
    const [, environment, folk] = await Promise.all([L.ready(), K.environment(renderer, scene),
      castList.length ? K.people(scene, castList).catch((e) => { console.warn('people not shown: ' + (e && e.message || e)); return []; }) : Promise.resolve([])]);
    const copy = K.floorCopy({ renderer: renderer, scene: scene, camera: camera, floor: H.floor, uniforms: H.uniforms, hide: folk.filter((o) => o.isMesh) });

    let shown = null, moving = false;
    Object.assign(me, { machine: hm0.id, line: lineId, scene: scene, camera: camera, stop: stop, environment: environment, sets: sets });
    return { scene: scene, camera: camera, stop: stop,
      anchor: [hx - 0.25, 2.02, hz + 1.1],                                    /* where the card's line ends: the slicing head */
      show: function (step, S) {
        if (!S) { shown = null; screen.set({ title: hm0.id + '   Slicer  ·  line ' + lineId, empty: 'No pack run shown' }); sheet.set({ machine: 'Slicer ' + hm0.id }); tag.visible = false; if (D.stops.redraw) D.stops.redraw(); return; }
        const f = read(step, S), red = f.mode !== 'run';
        screen.set(screenSpec(hm0.id, lineId, f)); sheet.set(sheetSpec(hm0.id, f));
        setTag(red && f.a ? f.a.site : f.sw.site, red);
        colour(f.mode === 'run' && f.p.slicer_id === hm0.id ? amberM : cheeseM);
        moving = f.running; if (!moving) { sets.forEach((s) => { s.off = 0; place(s); }); }
        shown = figuresOf(hm0.id, lineId, f); shown.screen = screenSpec(hm0.id, lineId, f); shown.sheet = sheetSpec(hm0.id, f);
        if (D.stops.redraw) D.stops.redraw();
      },
      frame: function (dt) { if (!moving || !dt) return false; sets.forEach((s) => { s.off += s.speed * dt; place(s); }); return true; },   /* the belts, only while the run is running */
      figures: function () { return shown; },
      resize: function () { copy.draw(); },
      dispose: function () { copy.dispose(); } };
  }

  /* ================= this scene's own page: the reads fill the same shapes as the story pack ================= */
  async function alone(q) {
    const LOT = q.get('lot') || 'L263053A', id = String(q.get('step') || '9').toUpperCase(), stepId = id === 'A1' || id === 'A2' ? id : '9';
    const T9 = q.get('as_of') || '2026-11-01T14:00';
    const dairy = await R.get('dairy', { as_of: T9, days: 2 });
    const run = (dairy.pack_runs || []).filter((p) => p.lot_id === LOT)[0];
    if (!run) throw new Error('The read "dairy" at ' + T9 + ' holds no pack run of lot ' + LOT + '.');
    const S = { lot: LOT, pack: Object.assign({}, run, { make_lots_scanned: run.make_lots || [] }) };
    let Tm = T9, alarmRow = null;
    if (stepId !== '9') {
      const TA = q.get('alarm_as_of') || '2026-11-03T15:00', rows = await R.get('alarms', { as_of: TA });
      alarmRow = (rows || []).filter((r) => r.classification === 'alarm' && r.equipment === run.slicer_id).sort((a, b) => (a.t_recorded < b.t_recorded ? 1 : -1))[0];
      if (!alarmRow) throw new Error('The read "alarms" at ' + TA + ' holds no alarm on ' + run.slicer_id + '.');
      const ev = alarmRow.evidence || {}, de = ev.detail || {};
      S.alarm = { equipment: alarmRow.equipment, sample_id: alarmRow.sample_id, report_id: alarmRow.report_id, lot_id: alarmRow.lot_id, t_recorded: alarmRow.t_recorded, t_swab_taken: ev.t_event, site: de.site, zone: alarmRow.zone, result_text: de.result_text };
      Tm = alarmRow.t_recorded;
      if (stepId === 'A2') { const sc = await R.get('scope', { as_of: Tm, trigger: alarmRow.sample_id }); S.scope = { as_of: Tm, trigger: typeof sc.trigger === 'string' ? sc.trigger : alarmRow.sample_id, windows: sc.windows, counts: sc.counts }; Tm = S.scope.as_of; }
    }
    const [sheets, lab] = await Promise.all([R.get('clean-sheets', { as_of: Tm }), R.get('lab', { as_of: Tm, days: 3 })]);
    /* the swab: the first one taken on this machine for this lot during the run (the alarm's own sample at A1 and A2) */
    const mine = (lab.samples || []).filter((s) => s.equipment_id === run.slicer_id && s.lot_id === LOT).sort((a, b) => (a.t_taken < b.t_taken ? -1 : 1));
    const sw = (alarmRow && mine.filter((s) => s.sample_id === alarmRow.sample_id)[0]) || mine[0];
    if (!sw) throw new Error('The read "lab" at ' + Tm + ' holds no swab on ' + run.slicer_id + ' for lot ' + LOT + '.');
    S.swab = sw;
    /* the sheet: the machine's last deep clean ended before the swab was taken */
    const mc = (sheets.machines || []).filter((m) => m.equipment === run.slicer_id)[0];
    const deep = ((mc && mc.cleans) || []).filter((c) => c.clean_type === 'deep' && c.t_end <= sw.t_taken).sort((a, b) => (a.t_end < b.t_end ? 1 : -1))[0];
    if (!deep) throw new Error('The read "clean-sheets" at ' + Tm + ' holds no deep clean of ' + run.slicer_id + ' before the swab.');
    S.sheet = { machine: run.slicer_id, last_deep_clean_before_swab: { clean_id: deep.clean_id, t_start: deep.t_start, t_end: deep.t_end, signed_by: deep.signed_by, steps_signed: (deep.steps || []).filter((x) => x.done).length,
      verified: !!(deep.verification && deep.verification.verified), verification_known_at: deep.verification ? deep.verification.known_at : null,
      check_swabs: (deep.check_swabs || []).map((c) => ({ sample_id: c.sample_id, site: c.site, result: c.result })) } };
    S.at = Tm;
    const step = { id: stepId, at: () => Tm }, p = S.pack, dc = S.sheet.last_deep_clean_before_swab, known = dc.verified && (!dc.verification_known_at || dc.verification_known_at <= Tm), side = q.get('side') === 'left' ? 'left' : 'right';
    let card;                                                  /* the journey's own cards for these steps, word for word */
    if (stepId === 'A1') { const a = S.alarm; card = { tone: 'red', kicker: 'Alarm · slicer ' + a.equipment + ' · swab ' + a.sample_id, value: 'Listeria detected', pass: false, sub: 'On the ' + a.site + ', zone ' + a.zone + ': product contact',
      rows: [['Swab taken', at(a.t_swab_taken)], ['Result recorded', at(a.t_recorded)], ['Lot on the line then', a.lot_id]], record: a.report_id, time: a.t_recorded, side: side }; }
    else if (stepId === 'A2') { const w = S.scope.windows[0], n = S.scope.counts; card = { tone: 'red', source: 'calculated', kicker: 'Scope by the rule · ' + w.machine, value: String(n.affected), unit: 'lots affected', sub: n.uncertain + ' uncertain, ' + n.clear + ' clear. The page decides no lot.',
      rows: [['From', at(w.from) + ', last verified deep clean'], ['Swab', at(w.cutoff)], ['To', at(w.to) + (w.running ? ', still running' : '')]], record: S.scope.trigger, time: S.scope.as_of, side: side }; }
    else { const sofar = p.packs == null && p.packs_so_far ? p.packs_so_far : null;
      card = { kicker: 'Line ' + p.line_id + ' · slicer ' + p.slicer_id + ' · lot ' + p.lot_id, value: C.num(sofar ? sofar.qty : p.packs), unit: sofar ? 'packs so far' : 'packs', source: sofar ? 'calculated' : 'records',
        sub: 'Cut from ' + p.make_lots_scanned.map((x) => x.make_lot_id).join(', ') + ((p.stops || []).length ? '' : '; no stop recorded'),
        rows: [['Run', at(p.t_start) + ' to ' + (p.t_end ? hm(p.t_end) : '…') + ', ' + C.num(p.rate_per_h) + ' an hour'], ['Last deep clean', at(dc.t_end) + (known ? ', verified' : ', not verified by this time')],
          ['Swab ' + sw.sample_id + ', ' + sw.site, 'taken ' + hm(sw.t_taken) + ', result awaited']], record: p.lot_id, time: Tm, side: side }; }
    Object.assign(me, { lot: LOT, step: stepId, asOf: Tm, S: S });
    return { machine: stepId === '9' ? run.slicer_id : S.alarm.equipment, step: step, S: S, card: card,
      state: { step: stepId, machine: run.slicer_id, time_shown: Tm, pack_run: run, deep_clean: deep ? { clean_id: deep.clean_id, t_start: deep.t_start, t_end: deep.t_end, verification: deep.verification, steps: (deep.steps || []).length } : null,
        swab: sw, alarm: alarmRow, scope: S.scope || null, source: 'records', reads: R.count, log: R.log.slice(),
        drawn: ['hall', 'machines', 'light', 'person', 'blocks, portions and packs on the line', 'belt movement'] } };
  }

  D.stops.register('slicer', { make: make, alone: alone });
})();
