/* The new 3D dairy: the eye-level scene `pasteuriser` in the process hall (wave 1, task 1C, issue 222; rebuilt on the
   kit and registered in wave 3, task 3-0, issue 249). Classic script; registers with DAIRY.stops and hangs its own
   things on DAIRY.stopPasteuriser. Uses plan.js, look.js, cards.js, reads.js, stop-kit.js and stops.js and changes none.
   Loading it builds nothing: DAIRY.stops calls make(env) when the journey reaches the step.

   FROM THE RECORDS: which skid is in focus (env.machine, the pasteuriser_id of the make lot's pasteurisation row) and
   every figure on the machine's own screen. Inside the live page they come from the journey's story pack (S.past of
   make lot S.make.make_lot_id); on this scene's own page from the read `dairy` (GET only), its pasteurisation[] row of
   the make lot (default M2665-55), which also fills the card there.
   DRAWN, NOT RECORDED: the hall, every shape and size, the light, the person, the amber line in the feed pipe.

   The shell of the hall, the lamps, the faded copy in the floor, the person and the screen's frame are the kit's
   (stop-kit.js, where it also says where and why the look of look.js is left). This file holds what only this hall
   has: the drain, the air duct, the pipe rack, the door, the gallery window, the silo alcoves, the three skids with
   their separators, the cleaning station, a trolley, a hose reel, a wall sign.

   OWN PAGE: stop-pasteuriser.html?run=demo-A   &bare=1 no card, no page text   &spin=1 a frame on every tick
   &lot=M2665-55   &as_of=...   &cam=plan the stop of plan.js moved to the record's skid
   &cam=dx,dy,dz,tx,ty,tz,fov a camera relative to that skid   &people=0   &lens=0. The other parameters (exp, env, key,
   fill, hemi, soft ...) are tuning aids; none of them is read inside the live page. */
(function () {
  'use strict';
  const T = window.THREE, D = window.DAIRY, L = D.look, P = D.plan, C = D.cards, R = D.reads, K = D.stopKit;
  if (!K || !D.stops) { console.warn('stop-pasteuriser.js: stop-kit.js and stops.js must be loaded first'); return; }
  const { mesh, box, rbox, cyl, lathe, smooth, ringAt, rod, pipe, ctex, variant, plateMat, foot, actuatedValve, num, mat, PAL, PIPE, AMBER_PIPE, FONT } = K;
  const PI = Math.PI, me = (D.stopPasteuriser = {});
  let root = null, heroScreen = null;                      /* the still scenery of the scene being built; the screen of the record's skid */
  const fx1 = (v) => Number(v).toFixed(1), fx0 = (v) => String(Math.round(Number(v) * 10) / 10), hhmm = (t) => String(t || '').slice(11, 16);

  /* the plate pack of a heat exchanger seen from the side: plate edges and the dark gaskets between them */
  let ribMat = null;
  function ribs() {
    if (ribMat) return ribMat;
    const t = ctex(64, 8, (g) => { const v = [58, 120, 190, 232, 240, 205, 140, 70]; for (let i = 0; i < 64; i++) { const c = v[i % 8]; g.fillStyle = 'rgb(' + c + ',' + c + ',' + c + ')'; g.fillRect(i, 0, 1, 8); } }, { repeat: true });
    return (ribMat = variant(mat.steel, { map: t, roughness: 0.42 }, 'plate pack'));
  }
  function packGeo(len, h, w) { const g = box(len, h, w), uv = g.attributes.uv, k = len / 0.128; for (let i = 0; i < uv.count; i++) uv.setX(i, uv.getX(i) * k); return g; }

  /* ================= the hall ================= */
  const HALL = P.hall('process'), X0 = HALL.x0, X1 = HALL.x1, Z0 = HALL.z0, Z1 = HALL.z1, HY = HALL.h, LX = X1 - X0, LZ = Z1 - Z0;
  const LAMPS = []; [-55.5, -46.5, -38.5].forEach((x) => [14.5, 10, 5.5, 1, -3.5, -8].forEach((z) => LAMPS.push([x, z])));
  const LAMP_Y = 6.55, RACK_X = [-54.5, -52.5], RACK_Y = 3.62, DRAIN_X = -45.3;

  function buildHall() {
    const H = K.hall(root, { hall: 'process', lamps: LAMPS, lampY: LAMP_Y, beams: [13.2, 4.0, -5.2], floor: mat.floorRaw,
      /* this hall's own marks on the floor picture: the falls towards the drain, the dark under and between the machines, the walkway, the joints */
      paintFloor: (g, F) => {
        const w = F.size, h = F.size, fxp = F.px, fzp = F.pz, mx = F.mx;
        { const x = fxp(DRAIN_X), r = 3.2 * mx, fg = g.createLinearGradient(x - r, 0, x + r, 0); fg.addColorStop(0, 'rgba(60,54,46,0)'); fg.addColorStop(0.5, 'rgba(60,54,46,.13)'); fg.addColorStop(1, 'rgba(60,54,46,0)'); g.fillStyle = fg; g.fillRect(x - r, fzp(-9), 2 * r, fzp(17) - fzp(-9)); }
        const pasts = ['PAST-1', 'PAST-2', 'PAST-3'].map(P.machine), seps = ['SEP-1', 'SEP-2', 'SEP-3'].map(P.machine), cipM = P.machine('CIP-1');
        const alc = [1, 2, 3, 4, 5, 6].map((n) => { const a = P.machine('SILO-' + n).alcove; return { x: (X0 + a.x1) / 2, z: (a.z0 + a.z1) / 2, w: a.x1 - X0, d: a.z1 - a.z0 }; });
        F.blur(0.55); g.fillStyle = 'rgba(30,24,18,.62)';                                                     /* a wide soft dark, then a tighter one */
        pasts.forEach((m) => F.rect(m, 0.45)); F.rect(cipM, 0.4); seps.forEach((m) => F.round(m, 1.3)); alc.forEach((m) => F.rect(m, 0.3));
        g.fillRect(fxp(RACK_X[0] - 0.4), fzp(Z0), (RACK_X[1] - RACK_X[0] + 0.8) * mx, w);                      /* under the pipe rack */
        F.blur(0.16); g.fillStyle = 'rgba(26,20,14,.72)';
        pasts.forEach((m) => F.rect(m, 0.02)); F.rect(cipM, 0); seps.forEach((m) => F.round(m, 0.85)); alc.forEach((m) => F.rect(m, 0.02));
        F.blur(0);
        g.fillStyle = 'rgba(238,238,234,.6)'; [DRAIN_X + 0.75, DRAIN_X + 3.0].forEach((x) => g.fillRect(fxp(x) - 0.05 * mx, fzp(-8.5), 0.1 * mx, fzp(16.5) - fzp(-8.5)));   /* the walkway along the aisle: two pale grey lines */
        g.fillStyle = 'rgba(52,46,40,.3)'; [-53.5, -40.5].forEach((x) => g.fillRect(fxp(x) - 1, 0, 2, h)); [-5.2, 4.0, 13.2].forEach((z) => g.fillRect(0, fzp(z) - 1, w, 2));   /* joints sawn into the slab */
      } });

    /* the drain: a stainless channel with a slotted grate, along the aisle */
    const slot = ctex(32, 64, (g, w, h) => { g.fillStyle = '#c9cdd0'; g.fillRect(0, 0, w, h); g.fillStyle = '#2a2d30'; g.fillRect(7, 10, w - 14, 20); g.fillRect(7, 42, w - 14, 20); }, { repeat: true });
    slot.repeat.set(1, 25 / 0.3);
    mesh(new T.PlaneGeometry(0.18, 25).rotateX(-PI / 2), variant(mat.steel, { map: slot, roughness: 0.4 }, 'grate'), root, [DRAIN_X, 0.006, 4], null, { cast: false, flat: true, keep: true });
    [-0.11, 0.11].forEach((dx) => mesh(box(0.035, 0.012, 25.1), mat.steel, root, [DRAIN_X + dx, 0.004, 4], null, { cast: false, flat: true }));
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
    return H;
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

  /* ================= the machines (foot and actuatedValve are the kit's) ================= */
  /* a pasteuriser skid, modelled with its flow along its own +x (plan.js: rot). Its front (+z) looks onto the aisle.
     South end: balance tank, feed pump, the flow-divert valve; middle: the plate heat exchanger in three sections;
     behind: the holding tube, five passes, most of it under an insulated hood; north end: the control cabinet. */
  function skid(m, hero) {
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
    const scr = K.screen({ title: m.id + '   Pasteuriser', empty: 'No make lot shown' }); if (hero) heroScreen = scr;
    mesh(new T.PlaneGeometry(0.512, 0.32), scr.material, c, [0, 1.66, 0.1635], null, { cast: false, recv: false, keep: true });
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

  /* ================= the scene ================= */
  /* what the machine's own screen shows: the pasteurisation row of the make lot, if this skid is the record's */
  function screenSpec(id, rec, lot) {
    if (!rec || rec.pasteuriser_id !== id) return { title: id + '   Pasteuriser', empty: 'No make lot shown' };
    const res = String(rec.result || '').toUpperCase() === 'PASSED' ? 'PASS' : String(rec.result || '').toUpperCase();
    return { title: id + '   Pasteuriser', badge: res, left: ['MAKE LOT', lot], right: ['LITRES', C.num(rec.litres)],
      rows: [['Temperature', fx1(rec.temp_min_c) + ' to ' + fx1(rec.temp_max_c) + ' °C', 'limit ' + fx1(rec.temp_limit_c) + ' °C'],
        ['Holding time', fx0(rec.hold_s) + ' s', 'limit ' + fx0(rec.hold_limit_s) + ' s'],
        ['Start, end', hhmm(rec.t_start) + ' to ' + hhmm(rec.t_end), String(rec.t_start).slice(0, 10)]], foot: 'Record ' + rec.record_id };
  }

  async function make(env) {
    const renderer = env.renderer, q = env.q, hm = P.machine(env.machine);
    if (!hm || hm.kind !== 'pasteuriser') throw new Error('The record names pasteuriser ' + env.machine + ', which plan.js does not hold.');
    const scene = new T.Scene(); scene.background = new T.Color(L.background);
    const camera = new T.PerspectiveCamera(38, innerWidth / innerHeight, 0.3, 200);
    root = new T.Group(); heroScreen = null;
    const H = buildHall();
    [1, 2, 3, 4, 5, 6].forEach(alcove);
    [1, 2, 3].forEach((n) => { const m = P.machine('PAST-' + n); skid(m, m.id === hm.id); separator(P.machine('SEP-' + n), m); });
    cip(P.machine('CIP-1'));
    extras(hm);
    const still = new T.Group(); scene.add(still); K.bake(root, still); root = null;
    const screen = heroScreen; let shown = null;

    /* the camera: the stop of plan.js looks at stop.focus; the same relative place at the record's skid. Then refined
       here for the picture (nearer, a little more from the south, so that the row of skids runs away to the north) */
    const S = P.stops.pasteuriser, f0 = P.machine(S.focus), dx = hm.x - f0.x, dz = hm.z - f0.z;
    let stop = { pos: [S.pos[0] + dx, S.pos[1], S.pos[2] + dz], target: [S.target[0] + dx, S.target[1], S.target[2] + dz], fov: S.fov, near: 0.3, far: 200 };
    if (q.get('cam') !== 'plan') {
      const c = (q.get('cam') || '').split(',').map(Number), d = c.length >= 6 && c.every(isFinite) ? c : [7.9, 1.5, 3.5, -0.4, 1.55, -1.0, 40];
      stop = { pos: [hm.x + d[0], d[1], hm.z + d[2]], target: [hm.x + d[3], d[4], hm.z + d[5]], fov: d[6] || 40, near: 0.3, far: 200 };
    }

    /* light: the hall picture for the steel, a warm bounce from the floor, lamps as soft pools; one lamp draws the shadow, once */
    K.hemi(scene);
    const lampAt = (x, z, k, o) => K.spot(scene, [x, LAMP_Y - 0.05, z], k, o);
    const OTH = num('oth', 0.8);
    const nearLamp = (z) => LAMPS.map((l) => l[1]).sort((a, b) => Math.abs(a - z) - Math.abs(b - z))[0];
    /* the key: the lamp behind and to the south of the skid, turned onto it, so that the shadows fall across the aisle towards the camera */
    me.lights = [lampAt(-55.5, nearLamp(hm.z + 4.5), num('key', 5.5), { shadow: true, target: [hm.x + 0.6, 0.6, hm.z + 0.3], angle: 0.82, pen: 0.9 }),
      lampAt(-46.5, nearLamp(hm.z), num('fill', 0.6)), lampAt(-38.5, nearLamp(hm.z + 4.5), 0.5 * OTH), lampAt(-46.5, nearLamp(hm.z - 9), 0.8 * OTH), lampAt(-46.5, nearLamp(hm.z - 18), 0.7 * OTH), lampAt(-55.5, nearLamp(hm.z - 9), 0.7 * OTH)];

    /* one person (drawn, not recorded): an operator by the screen. The models' own pale work clothes are kept */
    const castList = q.get('people') === '0' ? [] : [['man', 'm_idle_look_around_01', hm.x + num('px', 2.3), hm.z + num('pz', -3.1), num('pr', -0.9), 1.8]];      /* a second figure further back was tried: from this camera the machines hide it */
    const [, environment, folk] = await Promise.all([L.ready(), K.environment(renderer, scene),
      castList.length ? K.people(scene, castList).catch((e) => { console.warn('people not shown: ' + (e && e.message || e)); return []; }) : Promise.resolve([])]);
    K.rawCoat(folk);                                                          /* raw side: the grey coats, as at reception (picture pass) */

    /* the faded copy for the floor: drawn once, and again when the window changes */
    const copy = K.floorCopy({ renderer: renderer, scene: scene, camera: camera, floor: H.floor, uniforms: H.uniforms, hide: folk.filter((o) => o.isMesh) });

    Object.assign(me, { machine: hm.id, scene: scene, camera: camera, stop: stop, environment: environment, lampFace: H.lampFace });
    return { scene: scene, camera: camera, stop: stop,
      anchor: [hm.x - 1.0, 1.72, hm.z + num('az', 1.0)],                       /* where the card's line ends: the plate heat exchanger */
      show: function (step, S) {                                               /* one step only: 6, the pasteurisation of the make lot */
        const rec = S && S.past ? S.past : null, lot = S && S.make ? S.make.make_lot_id : '';
        shown = rec && rec.pasteuriser_id === hm.id ? { machine: hm.id, make_lot_id: lot, litres: rec.litres, temp_min_c: rec.temp_min_c, temp_max_c: rec.temp_max_c, temp_limit_c: rec.temp_limit_c,
          hold_s: rec.hold_s, hold_limit_s: rec.hold_limit_s, result: rec.result, t_start: rec.t_start, t_end: rec.t_end, record_id: rec.record_id } : null;
        if (screen) screen.set(screenSpec(hm.id, rec, lot));
        if (D.stops.redraw) D.stops.redraw();
      },
      frame: function () { return false; },                                    /* nothing moves here */
      figures: function () { return shown; },
      resize: function () { copy.draw(); },
      dispose: function () { copy.dispose(); } };
  }

  /* this scene's own page: the read decides the skid and fills the screen and the card */
  async function alone(q) {
    const LOT = q.get('lot') || 'M2665-55', AS_OF = q.get('as_of') || '2026-09-20T23:59';
    const data = await R.get('dairy', { as_of: AS_OF, days: 2 });
    const rec = (data.pasteurisation || []).filter((p) => p.make_lot_id === LOT)[0];
    if (!rec) throw new Error('The read "dairy" at ' + AS_OF + ' holds no pasteurisation record of make lot ' + LOT + '.');
    Object.assign(me, { lot: LOT, asOf: AS_OF, record: rec });
    return { machine: rec.pasteuriser_id, step: null, S: { past: rec, make: { make_lot_id: rec.make_lot_id } },
      state: { machine: rec.pasteuriser_id, pasteuriser_id: rec.pasteuriser_id, make_lot_id: rec.make_lot_id, litres: rec.litres, temp_min_c: rec.temp_min_c, temp_max_c: rec.temp_max_c, temp_limit_c: rec.temp_limit_c,
        hold_s: rec.hold_s, hold_limit_s: rec.hold_limit_s, result: rec.result, t_start: rec.t_start, t_end: rec.t_end, t_recorded: rec.t_recorded, record_id: rec.record_id,
        source: 'records', read: R.log[R.log.length - 1], reads: R.count, drawn: ['hall', 'machines', 'light', 'people', 'amber line in the feed pipe'] },
      card: { kicker: 'Pasteuriser · ' + rec.pasteuriser_id, value: C.num(rec.litres), unit: 'L', pass: rec.result === 'passed' ? true : rec.result === 'failed' ? false : 'awaited',
        sub: 'Make lot ' + rec.make_lot_id,
        rows: [['Lowest to highest', fx1(rec.temp_min_c) + ' to ' + fx1(rec.temp_max_c) + ' °C  ·  limit ' + fx1(rec.temp_limit_c) + ' °C'],
          ['Holding time', fx0(rec.hold_s) + ' s  ·  limit ' + fx0(rec.hold_limit_s) + ' s'], ['Start', C.when(rec.t_start)], ['End', C.when(rec.t_end)]],
        record: rec.record_id, time: rec.t_recorded, source: 'records', side: q.get('side') === 'right' ? 'right' : 'left' } };
  }

  D.stops.register('pasteuriser', { make: make, alone: alone });
})();
