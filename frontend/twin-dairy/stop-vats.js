/* The new 3D dairy: the eye-level scene `vats`, the vat hall of the cheese wing (wave 3, task 3B, issue 251).
   Classic script; registers with DAIRY.stops and hangs its own things on DAIRY.stopVats. Uses plan.js, look.js,
   cards.js, reads.js, stop-kit.js and stops.js and changes none. Loading it builds nothing: DAIRY.stops calls
   make(env) when the journey reaches step 7.

   FROM THE RECORDS: which vat is in focus (env.machine, the vat_id of the make lot's make order) and every figure on
   that vat's own screen: make lot, litres of milk in, kilograms of cheese out, start and end. Inside the live page
   they come from the journey's story pack (S.make); on this scene's own page from the read `dairy` (GET only), its
   make_orders[] row of the make lot (default M2665-55), which also fills the card there. The kilograms are shown
   only if the make has ended at the time shown (the step's time, or the read time on the own page).
   DRAWN, NOT RECORDED: the hall and everything in it: the shape and size of the vats (enclosed horizontal vats,
   placed by plan.js), the walkway, the pipes, the drains, the light, the two people, and the amber line: the milk
   pipe from the process hall to the vat in focus is drawn amber to mark the followed batch. The records hold no pipe
   route. The plate "25,000 L" on the vat is the nominal size of plan.js, not a record.

   The shell of the hall, the lamps, the faded copy in the floor, the people and the screen's frame are the kit's.
   This file holds what only this hall has: eight vats on legs with drive, manways and fittings, the walkway between
   the rows with a spur to every vat and its stair, the pipe racks under the roof, the curd and whey headers under
   the walkway, drain channels in a tiled floor, two doors, air ducts, a hose reel, a trolley, a wall sign.

   OWN PAGE: stop-vats.html?run=demo-A   &bare=1 no card, no page text   &spin=1 a frame on every tick
   &lot=M2665-55   &as_of=...   &vat=VAT-2 the scene around another vat (its screen then shows no make lot)
   &cam=dx,dy,dz,tx,ty,tz,fov a camera relative to the vat in focus   &cam=plan the stop of plan.js   &people=0
   &lens=0. The other parameters (key, fill, oth, wet ...) are tuning aids; none of them is read inside the live page. */
(function () {
  'use strict';
  const T = window.THREE, D = window.DAIRY, L = D.look, P = D.plan, C = D.cards, R = D.reads, K = D.stopKit;
  if (!K || !D.stops) { console.warn('stop-vats.js: stop-kit.js and stops.js must be loaded first'); return; }
  const { mesh, box, rbox, cyl, lathe, ringAt, rod, pipe, ctex, variant, plateMat, actuatedValve, num, mat, PAL, PIPE, AMBER_PIPE, FONT } = K;
  const PI = Math.PI, UP = new T.Vector3(0, 1, 0), me = (D.stopVats = {});
  let root = null, heroScreen = null;                      /* the still scenery of the scene being built; the screen of the record's vat */
  const hhmm = (t) => String(t || '').slice(11, 16), t16 = (t) => String(t || '').slice(0, 16);

  /* ================= the hall ================= */
  const HALL = P.hall('vats'), X0 = HALL.x0, X1 = HALL.x1, Z0 = HALL.z0, Z1 = HALL.z1, HY = HALL.h, LX = X1 - X0, LZ = Z1 - Z0;
  const WK = P.vatWalkway, WKZ = (WK.z0 + WK.z1) / 2, DECK = WK.y;
  const VATS = [1, 2, 3, 4, 5, 6, 7, 8].map((n) => P.machine('VAT-' + n));
  const XS = P.vat.xs, MIDX = [X0 + 1.4].concat(XS.slice(0, -1).map((x, i) => (x + XS[i + 1]) / 2)).concat([XS[XS.length - 1] + 2.1]);   /* between the vats: hangers, posts, lamps */
  const ROWS = [{ row: 'south', zc: P.vat.zSouth, sgn: 1, aisle: (P.vat.zSouth + P.vat.length / 2 + Z1) / 2 }, { row: 'north', zc: P.vat.zNorth, sgn: -1, aisle: (P.vat.zNorth - P.vat.length / 2 + Z0) / 2 }];
  const LAMP_Y = 7.0, LAMP_Z = [ROWS[0].aisle + 0.4, WKZ, ROWS[1].aisle - 0.2], LAMPS = [];
  MIDX.forEach((x) => LAMP_Z.forEach((z) => LAMPS.push([x, z])));
  const RACK_Y = 5.5, YM = RACK_Y + 0.085, LINK_X = X0 + 2.4, DRAIN_Z = [ROWS[0].aisle - 1.1, ROWS[1].aisle + 0.9];
  /* a vat's own lengthways place lx (towards the walkway is +) as a z of the hall */
  const rowZ = (r, lx) => r.zc - r.sgn * lx;
  /* local places on the racks, the same for every vat: milk, cleaning supply and return, the insulated service line */
  const LXM = -3.1, LXC1 = -3.4, LXC2 = -3.62, LXW = -3.9, LZM = -0.35;

  function hoop(parent, p, axis, r, tube, m, seg, o) {
    const x = mesh(new T.TorusGeometry(r, tube, 8, seg || 28).rotateX(PI / 2), m, parent, null, null, o); x.position.set(p[0], p[1], p[2]);
    x.quaternion.setFromUnitVectors(UP, new T.Vector3(axis[0], axis[1], axis[2]).normalize()); return x;
  }
  function dome(r, depth, seg) { const pts = []; for (let i = 0; i <= 10; i++) { const a = i / 10 * PI / 2; pts.push([r * Math.cos(a), depth * Math.sin(a)]); } return lathe(pts, seg || 56); }
  /* a hand rail along a straight stretch at deck height y: stanchions, top rail, knee rail, kick plate */
  function rail(parent, a, b, y) {
    const SP = PIPE, dx = b[0] - a[0], dz = b[1] - a[1], len = Math.hypot(dx, dz), n = Math.max(1, Math.ceil(len / 1.45));
    for (let i = 0; i <= n; i++) { const x = a[0] + dx * i / n, z = a[1] + dz * i / n; rod(parent, [x, y, z], [x, y + 1.1, z], 0.019, SP, 8); }
    rod(parent, [a[0], y + 1.1, a[1]], [b[0], y + 1.1, b[1]], 0.022, SP, 10); rod(parent, [a[0], y + 0.56, a[1]], [b[0], y + 0.56, b[1]], 0.016, SP, 8);
    const kp = mesh(box(len, 0.11, 0.008), mat.steel, parent, [(a[0] + b[0]) / 2, y + 0.055, (a[1] + b[1]) / 2], [0, Math.atan2(-dz, dx), 0], { cast: false });
    return kp;
  }

  function buildHall(hm) {
    const H = K.hall(root, { hall: 'vats', lamps: LAMPS, lampY: LAMP_Y, beams: [-17.5, -25, -32.5], floor: mat.floorCheese,
      /* this hall's own marks on the floor picture: acid-proof tiles, the falls to the channels, damp patches, the dark under the vats and the walkway */
      paintFloor: (g, F) => {
        const w = F.size;
        DRAIN_Z.forEach((z) => { const y = F.pz(z), r = 3.6 * F.mz, fg = g.createLinearGradient(0, y - r, 0, y + r); fg.addColorStop(0, 'rgba(60,54,46,0)'); fg.addColorStop(0.5, 'rgba(60,54,46,.16)'); fg.addColorStop(1, 'rgba(60,54,46,0)'); g.fillStyle = fg; g.fillRect(F.px(X0 + 1.5), y - r, (LX - 3) * F.mx, 2 * r); });
        let seed = 977; const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
        F.blur(0.35);                                                                                       /* damp: wash water lies where the floor falls */
        for (let i = 0; i < 70; i++) { const dz = DRAIN_Z[i % 2] + (rnd() - 0.5) * 3.2, x = X0 + 2 + rnd() * (LX - 4), rx = 0.5 + rnd() * 1.6, rz = 0.25 + rnd() * 0.6;
          g.fillStyle = 'rgba(44,38,30,' + (0.05 + rnd() * 0.09).toFixed(3) + ')'; g.beginPath(); g.ellipse(F.px(x), F.pz(dz), rx * F.mx, rz * F.mz, 0, 0, 7); g.fill(); }
        VATS.forEach((m) => { for (let i = 0; i < 3; i++) { g.fillStyle = 'rgba(44,38,30,.10)'; g.beginPath(); g.ellipse(F.px(m.x + (rnd() - 0.5) * 2.4), F.pz(m.z + (m.row === 'south' ? 3.4 : -3.4) + (rnd() - 0.5) * 1.6), (0.7 + rnd()) * F.mx, (0.4 + rnd() * 0.5) * F.mz, 0, 0, 7); g.fill(); } });
        F.blur(0.7); g.fillStyle = 'rgba(30,24,18,.62)';                                                      /* a wide soft dark under the vats and the walkway, then a tighter one */
        VATS.forEach((m) => F.rect(m, 0.25)); g.fillRect(F.px(WK.x0 - 0.3), F.pz(WK.z0 - 1.6), (WK.x1 - WK.x0 + 0.6) * F.mx, (WK.z1 - WK.z0 + 3.2) * F.mz);
        F.blur(0.3); g.fillStyle = 'rgba(26,20,14,.68)';
        VATS.forEach((m) => F.rect({ x: m.x, z: m.z, w: m.w - 0.8, d: m.d - 0.5 }, 0)); g.fillRect(F.px(WK.x0), F.pz(WK.z0), (WK.x1 - WK.x0) * F.mx, (WK.z1 - WK.z0) * F.mz);
        F.blur(0);
        g.fillStyle = 'rgba(52,46,40,.13)';                                                                  /* tile joints, 0.3 m */
        for (let x = X0; x < X1; x += 0.3) g.fillRect(F.px(x) - 0.6, 0, 1.2, w);
        for (let z = Z0; z < Z1; z += 0.3) g.fillRect(0, F.pz(z) - 0.6, w, 1.2);
        g.fillStyle = 'rgba(255,252,246,.05)'; for (let i = 0; i < 900; i++) g.fillRect(F.px(X0 + Math.floor(rnd() * LX / 0.3) * 0.3), F.pz(Z0 + Math.floor(rnd() * LZ / 0.3) * 0.3), 0.3 * F.mx, 0.3 * F.mz);   /* tiles differ a little */
      } });
    H.uniforms.uReflK.value = num('wet', 0.9);                                                               /* a washed floor: a little more of the faded copy */
    const SB = mat.steelBrushed, SP = PIPE, flat = { cast: false, flat: true };

    /* drain channels with a slotted grate along both aisles */
    const slot = ctex(32, 64, (g, w, h) => { g.fillStyle = '#c9cdd0'; g.fillRect(0, 0, w, h); g.fillStyle = '#2a2d30'; g.fillRect(7, 10, w - 14, 20); g.fillRect(7, 42, w - 14, 20); }, { repeat: true });
    const DL = LX - 4; slot.repeat.set(1, DL / 0.3);
    const grate = variant(mat.steel, { map: slot, roughness: 0.4 }, 'grate');
    DRAIN_Z.forEach((z) => {
      mesh(new T.PlaneGeometry(0.2, DL).rotateX(-PI / 2), grate, root, [(X0 + X1) / 2, 0.006, z], [0, PI / 2, 0], { cast: false, flat: true, keep: true });
      [-0.12, 0.12].forEach((d) => mesh(box(DL + 0.1, 0.012, 0.035), mat.steel, root, [(X0 + X1) / 2, 0.004, z + d], null, flat));
    });
    /* fabric air ducts under the roof, one over each row */
    ROWS.forEach((r) => {
      mesh(cyl(0.38, LX - 1.2, 28, true), mat.white, root, [(X0 + X1) / 2, 7.95, r.zc], [0, 0, PI / 2], { cast: false, flat: true, ao: 0.86 });
      for (let x = X0 + 2; x < X1; x += 3) { mesh(new T.TorusGeometry(0.385, 0.014, 6, 28), mat.steelDark, root, [x, 7.95, r.zc], [0, PI / 2, 0], flat); mesh(box(0.03, HY - 8.33, 0.03), mat.steelDark, root, [x, (HY + 8.33) / 2, r.zc], null, flat); }
    });

    /* ---- the walkway between the rows, at manway height: deck, stringers, posts, rails, the stair at the east end ---- */
    const wl = WK.x1 - WK.x0, wd = WK.z1 - WK.z0, wxc = (WK.x0 + WK.x1) / 2;
    const deckPic = ctex(256, 256, (g, w, h) => { g.fillStyle = '#c2c6c9'; g.fillRect(0, 0, w, h); g.fillStyle = 'rgba(40,44,48,.5)'; for (let i = 0; i < 8; i++) for (let j = 0; j < 8; j++) { g.save(); g.translate(16 + i * 32, 16 + j * 32); g.rotate((i + j) % 2 ? 0.78 : -0.78); g.fillRect(-9, -2, 18, 4); g.restore(); } }, { repeat: true });
    deckPic.repeat.set(wl / 0.6, wd / 0.6);
    mesh(box(wl, 0.045, wd), mat.steel, root, [wxc, DECK - 0.0225, WKZ], null, { ao: 0.8, flat: true });
    mesh(new T.PlaneGeometry(wl, wd).rotateX(-PI / 2), variant(mat.steel, { map: deckPic, roughness: 0.5 }, 'tread plate'), root, [wxc, DECK + 0.002, WKZ], null, { cast: false, flat: true, keep: true });
    [WK.z0 + 0.05, WK.z1 - 0.05].forEach((z) => mesh(box(wl, 0.22, 0.09), SB, root, [wxc, DECK - 0.155, z], null, { flat: true, ao: 0.8 }));
    for (let x = WK.x0 + 0.6; x < WK.x1; x += 1.25) mesh(box(0.06, 0.12, wd - 0.2), SB, root, [x, DECK - 0.105, WKZ], null, { flat: true, ao: 0.7, cast: false });
    MIDX.map((x) => Math.min(WK.x1 - 0.25, Math.max(WK.x0 + 0.25, x))).forEach((x) => [WK.z0 + 0.35, WK.z1 - 0.35].forEach((z) => {
      mesh(rbox(0.14, DECK - 0.26, 0.14, 0.014, 1), SB, root, [x, (DECK - 0.26) / 2, z]); mesh(rbox(0.3, 0.018, 0.3, 0.004, 1), SP, root, [x, 0.009, z]);
      mesh(rbox(0.4, 0.07, 0.4, 0.02, 1), mat.floorCheese, root, [x, 0.0, z], null, { cast: false });
    }));
    MIDX.map((x) => Math.min(WK.x1 - 0.25, Math.max(WK.x0 + 0.25, x))).forEach((x) => mesh(box(0.1, 0.16, wd - 0.2), SB, root, [x, DECK - 0.34, WKZ], null, { flat: true, ao: 0.75 }));
    const gaps = XS.map((x) => [x - 0.68, x + 0.68]);
    [WK.z0, WK.z1].forEach((z) => { let a = WK.x0; gaps.concat([[WK.x1, WK.x1]]).forEach((gp) => { if (gp[0] - a > 0.3) rail(root, [a, z], [gp[0], z], DECK); a = gp[1]; }); });
    rail(root, [WK.x0, WK.z0], [WK.x0, WK.z1], DECK);
    { const st = WK.stair, n = 13, rise = DECK / n, run = (st.w - 0.4) / n, x0 = WK.x1, zs = [st.z - st.d / 2 + 0.06, st.z + st.d / 2 - 0.06];
      for (let i = 1; i < n; i++) mesh(box(run + 0.04, 0.03, st.d - 0.14), mat.steel, root, [x0 + run * (i - 0.5), DECK - rise * i, st.z], null, { ao: 0.85 });
      zs.forEach((z) => { rod(root, [x0, DECK - 0.1, z], [x0 + run * n, 0.02, z], 0.05, SB, 8); rod(root, [x0, DECK + 1.1, z], [x0 + run * n, 1.05, z], 0.022, SP, 10); rod(root, [x0, DECK + 0.56, z], [x0 + run * n, 0.52, z], 0.016, SP, 8);
        [0, 0.5, 1].forEach((u) => rod(root, [x0 + run * n * u, DECK * (1 - u), z], [x0 + run * n * u, DECK * (1 - u) + 1.1 - 0.05 * u, z], 0.019, SP, 8)); });
      rail(root, [WK.x1, WK.z0], [WK.x1, st.z - st.d / 2], DECK); rail(root, [WK.x1, st.z + st.d / 2], [WK.x1, WK.z1], DECK); }

    /* ---- the pipe racks under the roof, one along the aisle end of each row, hung from the roof ---- */
    const xe = XS[XS.length - 1] + 0.8;
    ROWS.forEach((r) => {
      const zb = rowZ(r, (LXM + LXW) / 2);
      MIDX.forEach((x) => { mesh(box(0.06, 0.06, 1.3), SB, root, [x, RACK_Y - 0.03, zb], null, flat); [-0.6, 0.6].forEach((d) => mesh(box(0.016, HY - RACK_Y, 0.016), mat.steelDark, root, [x, (HY + RACK_Y) / 2, zb + d], null, flat)); });
      const run = (lx, y, rr, m, xa) => { mesh(cyl(rr, xe - xa, 14, true), m, root, [(xa + xe) / 2, y, rowZ(r, lx)], [0, 0, PI / 2], { flat: true }); mesh(cyl(rr * 1.05, 0.03, 14), SP, root, [xe, y, rowZ(r, lx)], [0, 0, PI / 2], { flat: true }); };
      run(LXC1, RACK_Y + 0.04, 0.04, SP, LINK_X + 0.3); run(LXC2, RACK_Y + 0.04, 0.04, SP, LINK_X + 0.6); run(LXW, RACK_Y + 0.085, 0.085, mat.white, X0 + 0.02);
      mesh(box(xe - X0 - 1, 0.012, 0.3), mat.steel, root, [(X0 + 1 + xe) / 2, RACK_Y + 0.26, rowZ(r, LXC1 + 0.05)], null, { flat: true });    /* the cable tray: a closed one */
      [-0.15, 0.15].forEach((d) => mesh(box(xe - X0 - 1, 0.07, 0.012), mat.steel, root, [(X0 + 1 + xe) / 2, RACK_Y + 0.29, rowZ(r, LXC1 + 0.05) + d], null, { flat: true }));
    });
    /* cleaning supply and return: in through the south wall from the process hall, along the west side to both racks */
    const yIn = 3.72, zs = ROWS[0], zn = ROWS[1];
    [[-53.9, LINK_X + 0.3, LXC1, 2.6], [-53.4, LINK_X + 0.6, LXC2, 3.0]].forEach((c) => {
      pipe(root, [[c[0], yIn, Z1 - 0.03], [c[0], yIn, Z1 - c[3]], [c[1], yIn, Z1 - c[3]], [c[1], RACK_Y + 0.04, Z1 - c[3]], [c[1], RACK_Y + 0.04, rowZ(zn, c[2])]], 0.04, SP, { bend: 0.12, unions: 2.5 });
      ringAt(root, [c[0], yIn, Z1 - 0.04], [0, 0, 1], 0.09, 0.02, SP, 20);
    });
    /* the milk from the pasteurisers: in through the south wall, up to the racks; AMBER as far as the vat in focus (drawn) */
    const hr = ROWS.filter((r) => r.row === hm.row)[0], bx = (m) => m.x + (m.row === 'south' ? LZM : -LZM) * sideOf(m), hbx = bx(hm);
    const AR = 0.058, MR = 0.05, zt = Z1 - 2.2, S = [LINK_X, YM, rowZ(zs, LXM)], N = [LINK_X, YM, rowZ(zn, LXM)];
    pipe(root, [[-53.65, yIn, Z1 - 0.03], [-53.65, yIn, zt], [LINK_X, yIn, zt], [LINK_X, YM, zt], S], AR, AMBER_PIPE, { bend: 0.13, unions: 2.5 });
    ringAt(root, [-53.65, yIn, Z1 - 0.04], [0, 0, 1], 0.1, 0.02, SP, 20);
    mesh(new T.SphereGeometry(0.075, 16, 12), SP, root, S); mesh(new T.SphereGeometry(0.075, 16, 12), SP, root, N);
    const hx = (x) => Math.max(x, LINK_X + 0.08);
    ROWS.forEach((r) => {
      const z = rowZ(r, LXM), on = r === hr;
      if (on) rod(root, [LINK_X, YM, z], [hbx, YM, z], AR, AMBER_PIPE, 14, { flat: true });
      rod(root, [on ? hx(hbx) : LINK_X, YM, z], [xe, YM, z], MR, SP, 14, { flat: true });
    });
    rod(root, S, N, hr === zn ? AR : MR, hr === zn ? AMBER_PIPE : SP, 14, { flat: true });

    /* curd and whey headers under the walkway, through the east wall to the buffer tanks and the whey tanks */
    ROWS.forEach((r) => {
      [[4.95, 0.5, 0.07], [4.1, 0.82, 0.06]].forEach((h) => { const z = rowZ(r, h[0]);
        rod(root, [XS[0] - 0.4, h[1], z], [X1 - 0.02, h[1], z], h[2], SP, 14); ringAt(root, [X1 - 0.03, h[1], z], [1, 0, 0], h[2] * 1.6, 0.02, SP, 20);
        MIDX.slice(1).forEach((x) => { mesh(rbox(0.06, h[1] - h[2], 0.06, 0.008, 1), SB, root, [x + 0.5, (h[1] - h[2]) / 2, z]); }); });
    });

    /* two doors: to the process hall (south wall) and to draining and pressing (east wall) */
    const door = (x, z, ry) => { const g = new T.Group(); g.position.set(x, 0, z); g.rotation.y = ry; root.add(g);
      mesh(rbox(1.36, 2.36, 0.06, 0.01, 1), SB, g, [0, 1.18, 0], null, { cast: false });
      mesh(rbox(1.16, 2.2, 0.05, 0.012, 1), L.brushed(1.2, 2.2), g, [0, 1.14, 0.03], null, { cast: false });
      mesh(cyl(0.2, 0.012, 28), mat.dark, g, [0, 1.62, 0.06], [PI / 2, 0, 0], { cast: false }); mesh(new T.TorusGeometry(0.2, 0.018, 8, 28), SP, g, [0, 1.62, 0.062], null, { cast: false });
      mesh(rbox(1.12, 0.3, 0.012, 0.004, 1), SP, g, [0, 0.2, 0.06], null, { cast: false }); mesh(rbox(0.03, 0.34, 0.05, 0.01, 1), SP, g, [0.46, 1.1, 0.08], null, { cast: false }); };
    const dp = P.door('door-process-vats'), dv = P.door('door-vats-press');
    if (dp) door(dp.x, Z1 - 0.03, PI); if (dv) door(X1 - 0.03, dv.z, -PI / 2);

    /* a wall sign in dark grey, on the end wall the camera looks at */
    { const t = ctex(1024, 256, (g, w, h) => { g.fillStyle = L.css(PAL.darkGrey); g.fillRect(0, 0, w, h); g.fillStyle = L.css(PAL.white); g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = '700 96px ' + FONT; g.fillText('CHEESE VATS', w / 2, 96); g.font = '500 54px ' + FONT; g.fillText('Raw side  ·  hairnet and coat', w / 2, 190); });
      const west = me.sx > 0;
      mesh(new T.PlaneGeometry(2.4, 0.6).rotateY(west ? PI / 2 : -PI / 2), new T.MeshStandardMaterial({ map: t, roughness: 0.6, name: 'wall sign' }), root, [west ? X0 + 0.012 : X1 - 0.012, num('sy', 6.8), hm.z - (hm.row === 'south' ? 1 : -1) * num('sz', 2.2)], null, { cast: false, keep: true }); }
    return H;
  }

  /* ================= a cheese vat =================
     An enclosed horizontal vat on four legs, modelled with its length along its own x: -x is the aisle end (agitator
     drive, milk and cleaning pipes down from the rack, the operator's panel), +x the walkway end (manway at deck
     height, the spur from the walkway, curd and whey outlets to the headers under the walkway). sd = +1 or -1: the
     side (own z) that looks towards the camera, where the panel and the flank manway are. */
  let sdNow = 1;
  function sideOf(m) { return (m.row === 'south' ? 1 : -1) * me.sx; }
  function vat(m, hero) {
    const g = new T.Group(); g.position.set(m.x, 0, m.z); g.rotation.y = m.rot; root.add(g);
    const sd = sideOf(m), z = (v) => v * sd; sdNow = sd;
    const SB = mat.steelBrushed, SP = PIPE, Rv = m.w / 2, HL = m.d / 2, HD = 0.52, CL = HL - HD, CY = m.h - Rv;
    const headX = (rho) => CL + HD * Math.sqrt(Math.max(0, 1 - (rho / Rv) * (rho / Rv))), topY = (lz) => CY + Math.sqrt(Rv * Rv - lz * lz);

    /* the body: brushed cladding with its seams, polished dished ends */
    mesh(new T.CylinderGeometry(Rv, Rv, 2 * CL, 72, 1, true), L.brushed(10.6, 4), g, [0, CY, 0], [0, 0, PI / 2]);
    mesh(dome(Rv, HD, 72), SP, g, [CL, CY, 0], [0, 0, -PI / 2]); mesh(dome(Rv, HD, 72), SP, g, [-CL, CY, 0], [0, 0, PI / 2]);
    [-CL, -CL / 3, CL / 3, CL].forEach((x, i) => mesh(new T.TorusGeometry(Rv + 0.003, i % 3 ? 0.009 : 0.016, 6, 72), SP, g, [x, CY, 0], [0, PI / 2, 0]));
    mesh(box(2 * CL, 0.012, 0.05), SP, g, [0, CY - Rv * 0.5, z(Rv * 0.866 + 0.004)], [z(-PI / 3), 0, 0], { cast: false });         /* the cladding's lengthways lap */

    /* four legs on plinths, saddle pads, braces */
    const lz = 1.2, ly = CY - Math.sqrt(Rv * Rv - lz * lz), phi = Math.asin(lz / Rv);
    [-1.5, 0, 1.5].forEach((x) => {
      [-1, 1].forEach((s) => {
        mesh(rbox(0.56, 0.08, 0.56, 0.02, 1), mat.floorCheese, g, [x, 0.04, s * lz], null, { cast: false });
        mesh(cyl(0.19, 0.022, 22), SP, g, [x, 0.091, s * lz]); mesh(cyl(0.06, 0.12, 12), SP, g, [x, 0.15, s * lz]);
        mesh(cyl(0.13, ly - 0.14, 22), SB, g, [x, 0.2 + (ly - 0.14) / 2, s * lz]);
        mesh(rbox(0.5, 0.03, 0.42, 0.01, 1), SB, g, [x, CY - (Rv + 0.012) * Math.cos(phi), s * (Rv + 0.012) * Math.sin(phi)], [-s * phi, 0, 0]);
        mesh(box(0.02, 0.34, 0.3), SB, g, [x, ly - 0.02, s * (lz - 0.12)], [s * 0.5, 0, 0], { ao: 0.8 });
      });
      rod(g, [x, 0.62, -lz], [x, 0.62, lz], 0.03, SB, 10);
      if (hero) { rod(g, [x, 0.62, -lz], [x, ly - 0.25, 0], 0.02, SB, 8); rod(g, [x, 0.62, lz], [x, ly - 0.25, 0], 0.02, SB, 8); }
    });
    [-1, 1].forEach((s) => rod(g, [-1.5, 0.62, s * lz], [1.5, 0.62, s * lz], 0.03, SB, 10));

    /* the agitator drive on the aisle end: bearing flange, lantern, gearbox, motor standing on it */
    const dx = -HL;
    ringAt(g, [dx - 0.0, CY, 0], [1, 0, 0], 0.36, 0.1, SB, 32); ringAt(g, [dx - 0.2, CY, 0], [1, 0, 0], 0.16, 0.34, SP, 22);
    if (hero) for (let i = 0; i < 12; i++) { const a = i / 12 * PI * 2; mesh(cyl(0.016, 0.03, 6), SP, g, [dx - 0.06, CY + Math.sin(a) * 0.3, Math.cos(a) * 0.3], [0, 0, PI / 2]); }
    mesh(rbox(0.44, 0.46, 0.44, 0.06, 3), SB, g, [dx - 0.6, CY, 0]); mesh(rbox(0.38, 0.03, 0.52, 0.01, 1), SP, g, [dx - 0.6, CY - 0.245, 0]); ringAt(g, [dx - 0.6, CY + 0.25, 0], [0, 1, 0], 0.2, 0.05, SP, 28);
    mesh(cyl(0.17, 0.6, 28), mat.steelBrushed, g, [dx - 0.6, CY + 0.57, 0]); mesh(cyl(0.18, 0.15, 28), mat.steelDark, g, [dx - 0.6, CY + 0.945, 0]);
    for (let i = 0; i < 14; i++) { const a = i / 14 * PI * 2; mesh(box(0.012, 0.5, 0.03), mat.steelBrushed, g, [dx - 0.6 + Math.cos(a) * 0.178, CY + 0.56, Math.sin(a) * 0.178], [0, -a + PI / 2, 0], { cast: false }); }
    mesh(rbox(0.15, 0.16, 0.12, 0.02, 1), mat.steelDark, g, [dx - 0.6, CY + 0.6, z(0.22)]);
    [-0.2, 0.2].forEach((s) => rod(g, [dx - 0.6, CY - 0.3, s], [-headX(1.0) + 0.02, CY - 0.98, s], 0.022, SB, 8));
    /* on the aisle end: a sight glass with its lamp, a temperature probe, a sample cock */
    { const p = [0.8, z(-0.75)], x = -headX(Math.hypot(p[0], p[1]));
      ringAt(g, [x - 0.03, CY + p[0], p[1]], [1, 0, 0], 0.14, 0.1, SP, 24); mesh(cyl(0.105, 0.012, 24), mat.dark, g, [x - 0.085, CY + p[0], p[1]], [0, 0, PI / 2], { cast: false });
      ringAt(g, [x - 0.02, CY + p[0] + 0.32, p[1] + z(0.2)], [1, 0, 0], 0.06, 0.12, SP, 16); mesh(cyl(0.05, 0.05, 16), mat.dark, g, [x - 0.1, CY + p[0] + 0.32, p[1] + z(0.2)], [0, 0, PI / 2]); }
    { const p = [-0.55, z(-0.85)], x = -headX(Math.hypot(p[0], p[1])); rod(g, [x + 0.02, CY + p[0], p[1]], [x - 0.16, CY + p[0], p[1]], 0.018, SP, 8); mesh(cyl(0.055, 0.09, 18), mat.white, g, [x - 0.2, CY + p[0], p[1]], [0, 0, PI / 2]); mesh(cyl(0.057, 0.012, 18), mat.steel, g, [x - 0.25, CY + p[0], p[1]], [0, 0, PI / 2]); }
    { const p = [-0.8, z(0.7)], x = -headX(Math.hypot(p[0], p[1])); rod(g, [x + 0.02, CY + p[0], p[1]], [x - 0.12, CY + p[0], p[1]], 0.02, SP, 8); mesh(new T.SphereGeometry(0.04, 12, 8), SP, g, [x - 0.12, CY + p[0], p[1]]); rod(g, [x - 0.12, CY + p[0], p[1]], [x - 0.12, CY + p[0] - 0.1, p[1]], 0.012, SP, 6); rod(g, [x - 0.12, CY + p[0] + 0.03, p[1]], [x - 0.2, CY + p[0] + 0.1, p[1]], 0.008, mat.dark, 6); }
    /* the name plate on the aisle end */
    { const p = [0.5, z(0.95)], x = -headX(Math.hypot(p[0], p[1])) - 0.07, lines = hero ? [[m.id, 120, 700], ['Cheese vat  ·  ' + C.num(m.nominalLitres) + ' L', 44, 600], ['Record id ' + m.id, 38, 500]] : [[m.id, 150, 700]];
      mesh(rbox(0.012, hero ? 0.3 : 0.24, hero ? 0.54 : 0.48, 0.003, 1), SP, g, [x + 0.008, CY + p[0], p[1]]); rod(g, [x + 0.01, CY + p[0], p[1]], [x + 0.1, CY + p[0], p[1]], 0.02, SP, 8);
      mesh(new T.PlaneGeometry(hero ? 0.5 : 0.44, hero ? 0.27 : 0.2).rotateY(-PI / 2), plateMat(lines, 720, hero ? 390 : 330), g, [x, CY + p[0], p[1]], null, { cast: false, keep: true });
      if (hero) [[-0.22, 0.11], [0.22, 0.11], [-0.22, -0.11], [0.22, -0.11]].forEach((b) => mesh(cyl(0.008, 0.006, 8), SP, g, [x - 0.002, CY + p[0] + b[1], p[1] + b[0]], [0, 0, PI / 2])); }

    /* the walkway end: the manway at deck height with its hand wheel, a sight glass, the spur from the walkway */
    { const my = 0.82, x = headX(my); ringAt(g, [x + 0.03, CY + my, 0], [1, 0, 0], 0.31, 0.16, SP, 32); ringAt(g, [x + 0.125, CY + my, 0], [1, 0, 0], 0.345, 0.035, SB, 32);
      hoop(g, [x + 0.24, CY + my, 0], [1, 0, 0], 0.13, 0.014, SP, 24); rod(g, [x + 0.14, CY + my, 0], [x + 0.24, CY + my, 0], 0.018, SP, 8); rod(g, [x + 0.24, CY + my, -0.13], [x + 0.24, CY + my, 0.13], 0.01, SP, 6); rod(g, [x + 0.24, CY + my - 0.13, 0], [x + 0.24, CY + my + 0.13, 0], 0.01, SP, 6);
      mesh(rbox(0.07, 0.12, 0.1, 0.012, 1), SB, g, [x + 0.1, CY + my, z(-0.39)]);
      for (let i = 0; i < 6; i++) { const a = i / 6 * PI * 2 + 0.52; mesh(cyl(0.02, 0.07, 6), SP, g, [x + 0.14, CY + my + Math.sin(a) * 0.365, Math.cos(a) * 0.365], [0, 0, PI / 2]); }
      const q = [0.1, z(1.0)], xq = headX(Math.hypot(q[0], q[1])); ringAt(g, [xq + 0.03, CY + q[0], q[1]], [1, 0, 0], 0.12, 0.1, SP, 22); mesh(cyl(0.09, 0.012, 22), mat.dark, g, [xq + 0.085, CY + q[0], q[1]], [0, 0, PI / 2], { cast: false }); }
    { const a = HL + 0.03, b = 5.5 - (WK.z1 - WK.z0) / 2, len = b - a, w = 1.36;
      mesh(box(len, 0.045, w), mat.steel, g, [(a + b) / 2, DECK - 0.0225, 0], null, { ao: 0.8, flat: true });
      [-w / 2 + 0.04, w / 2 - 0.04].forEach((s) => mesh(box(len, 0.16, 0.07), SB, g, [(a + b) / 2, DECK - 0.125, s], null, { flat: true, ao: 0.8 }));
      [-w / 2, w / 2].forEach((s) => rail(g, [a + 0.12, s], [b, s], DECK)); }

    /* on top: the milk inlet with its valve, the cleaning line with two spray heads, a vent, a level transmitter */
    const PM = hero ? AMBER_PIPE : SP, PR = hero ? 0.058 : 0.05, zm = z(LZM), zc = z(0.42);
    pipe(g, [[LXM + (hero ? 0 : 0.03), YM, zm], [-1.5, YM, zm], [-1.5, topY(zm) + 0.02, zm]], PR, PM, { bend: 0.14 });
    actuatedValve(g, -2.35, YM, zm, 0.075, false); ringAt(g, [-1.5, topY(zm) + 0.03, zm], [0, 1, 0], 0.1, 0.05, SP, 20);
    pipe(g, [[LXC1 + 0.02, RACK_Y + 0.04, zc], [-2.75, RACK_Y + 0.04, zc], [-2.75, 4.95, zc], [1.3, 4.95, zc], [1.3, topY(zc) + 0.02, zc]], 0.038, SP, { bend: 0.1, unions: 1.6 });
    rod(g, [-0.7, 4.95, zc], [-0.7, topY(zc) + 0.02, zc], 0.038, SP, 12); [-0.7, 1.3].forEach((x) => ringAt(g, [x, topY(zc) + 0.035, zc], [0, 1, 0], 0.09, 0.05, SP, 20));
    actuatedValve(g, -2.75, 5.2, zc, 0.06, false);
    { const x = 0.4, zz = z(-0.45), y = topY(zz); rod(g, [x, y - 0.02, zz], [x, y + 0.42, zz], 0.04, SP, 12); mesh(new T.TorusGeometry(0.1, 0.04, 10, 14, PI), SP, g, [x + 0.1, y + 0.42, zz]); rod(g, [x + 0.2, y + 0.42, zz], [x + 0.2, y + 0.3, zz], 0.04, SP, 12); }
    { const x = 1.75, y = topY(0); rod(g, [x, y - 0.02, 0], [x, y + 0.2, 0], 0.028, SP, 10); mesh(cyl(0.065, 0.11, 18), mat.white, g, [x, y + 0.25, 0]); mesh(cyl(0.067, 0.014, 18), mat.dark, g, [x, y + 0.312, 0]); }
    /* the manway on the upper flank, towards the camera's side */
    { const a = 0.72, n = [0, Math.cos(a), z(Math.sin(a))], at = (d) => [-0.55, CY + (Rv + d) * n[1], (Rv + d) * n[2]];
      ringAt(g, at(0.03), n, 0.3, 0.16, SP, 32); ringAt(g, at(0.125), n, 0.335, 0.035, SB, 32); hoop(g, at(0.23), n, 0.12, 0.013, SP, 24); rod(g, at(0.14), at(0.23), 0.018, SP, 8);
      if (hero) for (let i = 0; i < 6; i++) { const b = i / 6 * PI * 2, c = at(0.14), u = [1, 0, 0], v = [0, -n[2], n[1]], rr = 0.355;
        ringAt(g, [c[0] + (u[0] * Math.cos(b) + v[0] * Math.sin(b)) * rr, c[1] + (u[1] * Math.cos(b) + v[1] * Math.sin(b)) * rr, c[2] + (u[2] * Math.cos(b) + v[2] * Math.sin(b)) * rr], n, 0.02, 0.07, SP, 6); } }
    /* under the vat: the curd outlet with its valve, to the header under the walkway; the whey draw-off from the walkway end */
    pipe(g, [[1.0, CY - Rv + 0.02, 0], [1.0, 0.5, 0], [4.95, 0.5, 0]], 0.06, SP, { bend: 0.14 });
    mesh(new T.SphereGeometry(0.1, 16, 12), SP, g, [1.0, 0.8, 0]); rod(g, [1.0, 0.8, 0], [1.0, 0.8, z(0.3)], 0.014, SP, 6); mesh(rbox(0.035, 0.035, 0.22, 0.008, 1), mat.dark, g, [1.0, 0.8, z(0.36)]);
    { const zz = z(-0.6), x = headX(Math.hypot(1.0, 0.6)); pipe(g, [[x - 0.02, CY - 1.0, zz], [3.1, CY - 1.0, zz], [3.1, 0.82, zz], [4.1, 0.82, zz]], 0.05, SP, { bend: 0.12 }); mesh(new T.SphereGeometry(0.08, 14, 10), SP, g, [3.1, 1.25, zz]); }

    /* the operator's panel on a pedestal by the aisle end, turned towards the aisle; it carries the vat's own screen */
    const c = new T.Group(); c.position.set(-3.45, 0, z(1.4)); c.rotation.y = sd > 0 ? -PI / 4 : -3 * PI / 4; g.add(c);
    mesh(rbox(0.14, 1.0, 0.14, 0.016, 1), SB, c, [0, 0.5, -0.02]); mesh(cyl(0.17, 0.018, 24), SP, c, [0, 0.009, -0.02]);
    mesh(rbox(0.8, 1.0, 0.28, 0.05, 4), L.brushed(1.2, 1.2), c, [0, 1.5, 0]); mesh(rbox(0.73, 0.93, 0.02, 0.012, 1), SB, c, [0, 1.5, 0.142]);
    mesh(rbox(0.86, 0.03, 0.34, 0.01, 1), SB, c, [0, 2.01, 0.01]);
    mesh(rbox(0.56, 0.37, 0.014, 0.008, 1), mat.dark, c, [0, 1.66, 0.155]);
    const scr = K.screen({ title: m.id + '   Cheese vat', empty: 'No make lot shown' }); if (hero) heroScreen = scr;
    mesh(new T.PlaneGeometry(0.512, 0.32), scr.material, c, [0, 1.66, 0.1635], null, { cast: false, recv: false, keep: true });
    [-0.22, -0.1, 0.02].forEach((x, i) => { mesh(cyl(0.024, 0.012, 16), SP, c, [x, 1.33, 0.155], [PI / 2, 0, 0]); mesh(cyl(0.017, 0.02, 14), i === 1 ? mat.white : mat.dark, c, [x, 1.33, 0.165], [PI / 2, 0, 0]); });
    mesh(cyl(0.045, 0.01, 18), mat.warmGrey, c, [0.24, 1.33, 0.155], [PI / 2, 0, 0]); mesh(cyl(0.03, 0.035, 16), mat.dark, c, [0.24, 1.33, 0.175], [PI / 2, 0, 0]);
    mesh(new T.PlaneGeometry(0.3, 0.075), plateMat([[m.id, 96, 700]], 512, 128), c, [0, 1.905, 0.1535], null, { cast: false, keep: true });
    return g;
  }
  /* a vat's own place (lx, lz) as a place of the hall */
  function W(m, lx, lz) { const c = Math.cos(m.rot), s = Math.sin(m.rot); return [m.x + lx * c + lz * s, m.z - lx * s + lz * c]; }

  /* what stands about in a hall in use, in steel, white and dark grey only (drawn, not recorded) */
  function extras(hm) {
    const SB = mat.steelBrushed, SP = PIPE, sd = sideOf(hm);
    /* a sample trolley: beakers in a white crate, a clipboard */
    { const p = W(hm, num('tx', -4.9), sd * num('tz', -1.7)), g = new T.Group(); g.position.set(p[0], 0, p[1]); g.rotation.y = 0.5; root.add(g);
      mesh(rbox(0.9, 0.03, 0.52, 0.012, 1), SB, g, [0, 0.88, 0]); mesh(rbox(0.84, 0.02, 0.46, 0.008, 1), SB, g, [0, 0.3, 0]);
      [[-0.41, -0.22], [0.41, -0.22], [-0.41, 0.22], [0.41, 0.22]].forEach((q) => { rod(g, [q[0], 0.1, q[1]], [q[0], 0.88, q[1]], 0.016, SP, 8); mesh(cyl(0.045, 0.03, 14), mat.dark, g, [q[0], 0.045, q[1]], [0, 0, PI / 2]); });
      rod(g, [-0.47, 0.98, -0.22], [-0.47, 0.98, 0.22], 0.014, SP, 8); [-0.22, 0.22].forEach((zz) => rod(g, [-0.41, 0.88, zz], [-0.47, 0.98, zz], 0.014, SP, 8));
      mesh(rbox(0.44, 0.16, 0.32, 0.02, 2), mat.white, g, [0.16, 0.975, 0.02]);
      for (let i = 0; i < 6; i++) { const x = 0.03 + (i % 3) * 0.13, zz = -0.05 + Math.floor(i / 3) * 0.14; mesh(cyl(0.035, 0.2, 12), mat.white, g, [x, 1.02, zz]); mesh(cyl(0.022, 0.03, 10), mat.dark, g, [x, 1.135, zz]); }
      mesh(rbox(0.23, 0.012, 0.32, 0.004, 1), mat.white, g, [-0.24, 0.9, 0.02], [0, 0.2, 0]); mesh(rbox(0.3, 0.2, 0.38, 0.02, 1), mat.white, g, [0, 0.42, 0]); }
    /* a wash-down hose on its reel, on a post in the aisle */
    { const p = W(hm, num('rx', -5.2), sd * num('rz', -3.6)), g = new T.Group(); g.position.set(p[0], 0, p[1]); g.rotation.y = hm.rot + PI / 2; root.add(g);
      mesh(rbox(0.3, 0.02, 0.3, 0.005, 1), SP, g, [0, 0.01, 0]); mesh(rbox(0.07, 1.3, 0.07, 0.012, 1), SB, g, [0, 0.65, 0]);
      [-0.03, -0.21].forEach((zz) => mesh(cyl(0.32, 0.025, 28), SB, g, [0, 1.22, zz + 0.12], [PI / 2, 0, 0]));
      for (let i = 0; i < 5; i++) mesh(new T.TorusGeometry(0.21 + (i % 2) * 0.035, 0.022, 8, 28), mat.white, g, [0, 1.22, 0.07 - i * 0.032]);
      rod(g, [0.22, 1.2, 0], [0.22, 0.5, 0], 0.022, mat.white, 8); mesh(cyl(0.026, 0.16, 10), SP, g, [0.22, 0.42, 0]); }
  }

  /* ================= the scene ================= */
  /* the figures of the make lot as this scene shows them; kilograms only when the make has ended at the time shown */
  function facts(id, S, step) {
    const mk = S && S.make ? S.make : null; if (!mk || mk.vat_id !== id) return null;
    const at = step && typeof step.at === 'function' ? step.at(S) : (S.as_of || null);
    const ended = mk.t_end != null && mk.t_end !== '' && mk.kg != null && (!at || t16(mk.t_end) <= t16(at));
    return { machine: id, vat_id: mk.vat_id, make_lot_id: mk.make_lot_id, litres: mk.litres, kg: ended ? mk.kg : null, t_start: mk.t_start, t_end: ended ? mk.t_end : null, ended: ended, at: at || null,
      record_id: mk.source_record_id || mk.record_id || ('MAKE/' + mk.make_lot_id) };   /* the journey's card names the record the same way */
  }
  function screenSpec(id, f) {
    if (!f) return { title: id + '   Cheese vat', empty: 'No make lot shown' };
    return { title: id + '   Cheese vat', badge: f.ended ? 'MAKE ENDED' : 'MAKING', left: ['MAKE LOT', f.make_lot_id], right: f.ended ? ['KG OF CHEESE OUT', C.num(f.kg)] : ['LITRES OF MILK IN', C.num(f.litres)],
      rows: [['Milk in', C.num(f.litres) + ' L', ''], ['Cheese out', f.ended ? C.num(f.kg) + ' kg' : 'not recorded yet', ''],
        ['Start, end', hhmm(f.t_start) + ' to ' + (f.ended ? hhmm(f.t_end) : '...'), String(f.t_start).slice(0, 10)]], foot: f.record_id ? 'Record ' + f.record_id : 'Make lot ' + f.make_lot_id };
  }

  async function make(env) {
    const renderer = env.renderer, q = env.q, hm = P.machine(env.machine);
    if (!hm || hm.kind !== 'vat') throw new Error('The record names vat ' + env.machine + ', which plan.js does not hold.');
    const scene = new T.Scene(); scene.background = new T.Color(L.background);
    const camera = new T.PerspectiveCamera(40, innerWidth / innerHeight, 0.3, 200);
    /* the camera stands in the vat's aisle, to the east of it (to the west for the last vat of a row) */
    const sx = (me.sx = hm.x >= XS[XS.length - 1] - 0.1 ? -1 : 1), sz = hm.row === 'south' ? 1 : -1, sd = sideOf(hm);
    root = new T.Group(); heroScreen = null;
    const H = buildHall(hm);
    VATS.forEach((m) => vat(m, m.id === hm.id));
    extras(hm);
    const still = new T.Group(); scene.add(still); K.bake(root, still); root = null;
    const screen = heroScreen; let shown = null;

    const clampX = (x) => Math.min(X1 - 1.0, Math.max(X0 + 1.0, x)), clampZ = (z) => Math.min(Z1 - 1.0, Math.max(Z0 + 1.0, z));
    let stop = P.stopFor(hm.id) || P.stops.vats;
    if (q.get('cam') !== 'plan' || !P.stopFor(hm.id)) {
      const c = (q.get('cam') || '').split(',').map(Number), d = c.length >= 6 && c.every(isFinite) ? c : [7.4, 1.7, 7.3, -0.3, 2.25, 0.6, 40];
      stop = { pos: [clampX(hm.x + sx * d[0]), d[1], clampZ(hm.z + sz * d[2])], target: [hm.x + sx * d[3], d[4], hm.z + sz * d[5]], fov: d[6] || 40, near: 0.3, far: 200 };
    }

    /* light: the hall picture for the steel, a warm bounce from the floor, lamps as soft pools; one lamp draws the shadow, once */
    K.hemi(scene, num('hemi', 0.34));
    const lampAt = (x, z, k, o) => K.spot(scene, [x, LAMP_Y - 0.05, z], k, o), OTH = num('oth', 0.8);
    const near = (x) => MIDX.slice().sort((a, b) => Math.abs(a - x) - Math.abs(b - x))[0];
    const az = LAMP_Z[sz > 0 ? 0 : 2], bz = LAMP_Z[sz > 0 ? 2 : 0];
    /* the key: the aisle lamp on the camera's side of the vat, turned onto it; the vats beyond stay in softer light */
    me.lights = [lampAt(near(hm.x + sx * 3.75), az, num('key', 4.6), { shadow: true, target: [hm.x, 1.6, hm.z + sz * 0.6], angle: 0.8, pen: 0.9 }),
      lampAt(near(hm.x - sx * 3.75), az, num('fill', 0.7)), lampAt(near(hm.x - sx * 11.25), az, 0.7 * OTH), lampAt(near(hm.x - sx * 18.75), az, 0.5 * OTH),
      lampAt(near(hm.x + sx * 3.75), WKZ, 0.6 * OTH), lampAt(near(hm.x - sx * 3.75), WKZ, 0.7 * OTH), lampAt(near(hm.x - sx * 3.75), bz, 0.5 * OTH)];

    /* two people (drawn, not recorded), in the pale work clothes and hairnets of the raw side: an operator at the
       vat's panel, a second on the walkway with her papers */
    const pp = W(hm, -3.45, sd * 1.4), op = W(hm, num('px', -4.75), sd * num('pz', 1.15)), wk = [hm.x - sx * num('wx', -1.25), WKZ + sz * num('wz', 0.55)];
    const castList = q.get('people') === '0' ? [] : [['man', 'm_idle_look_around_01', op[0], op[1], Math.atan2(pp[0] - op[0], pp[1] - op[1]) + PI + num('pr', 0), 1.8],
      ['woman', 'f_idle_neutral_01', wk[0], wk[1], Math.atan2(stop.pos[0] - wk[0], stop.pos[2] - wk[1]) + num('wr', 0.5) * sx * sz, 1.68]];
    const [, environment, folk] = await Promise.all([L.ready(), K.environment(renderer, scene, { intensity: num('env', 0.6) }),
      castList.length ? K.people(scene, castList).catch((e) => { console.warn('people not shown: ' + (e && e.message || e)); return []; }) : Promise.resolve([])]);
    K.rawCoat(folk);                                                          /* raw side: the grey coats, as at reception (picture pass) */
    if (folk.length >= 4) { folk[2].position.y = DECK; folk[3].position.y = DECK + 0.012; }               /* the second stands on the walkway */

    /* the faded copy for the floor: drawn once, and again when the window changes */
    const copy = K.floorCopy({ renderer: renderer, scene: scene, camera: camera, floor: H.floor, uniforms: H.uniforms, hide: folk.filter((o) => o.isMesh) });

    const an = W(hm, -(hm.d / 2) + 0.3, sd * 0.9);
    Object.assign(me, { machine: hm.id, scene: scene, camera: camera, stop: stop, environment: environment, lampFace: H.lampFace });
    return { scene: scene, camera: camera, stop: stop,
      anchor: [an[0], hm.h - 0.35, an[1]],                                     /* where the card's line ends: the vat's shoulder at the aisle end */
      show: function (step, S) {                                               /* one step only: 7, the make in the vat */
        shown = facts(hm.id, S, step);
        if (screen) screen.set(screenSpec(hm.id, shown));
        if (D.stops.redraw) D.stops.redraw();
      },
      frame: function () { return false; },                                    /* nothing moves here */
      figures: function () { return shown; },
      resize: function () { copy.draw(); },
      dispose: function () { copy.dispose(); } };
  }

  /* this scene's own page: the read decides the vat and fills the screen and the card */
  async function alone(q) {
    const LOT = q.get('lot') || 'M2665-55', AS_OF = q.get('as_of') || '2026-09-20T23:59';
    const data = await R.get('dairy', { as_of: AS_OF, days: 2 });
    const rec = (data.make_orders || []).filter((p) => p.make_lot_id === LOT)[0];
    if (!rec) throw new Error('The read "dairy" at ' + AS_OF + ' holds no make order of make lot ' + LOT + '.');
    const S = { make: rec, makes: [rec], as_of: AS_OF }, f = facts(rec.vat_id, S, null), forced = q.get('vat');
    Object.assign(me, { lot: LOT, asOf: AS_OF, record: rec });
    return { machine: forced || rec.vat_id, step: null, S: S,
      state: { machine: forced || rec.vat_id, vat_id: rec.vat_id, make_lot_id: rec.make_lot_id, litres: rec.litres, kg: f.kg, ended: f.ended, t_start: rec.t_start, t_end: f.t_end, t_recorded: rec.t_recorded,
        record_id: rec.source_record_id, as_of: AS_OF, source: 'records', read: R.log[R.log.length - 1], reads: R.count, drawn: ['hall', 'vats', 'walkway', 'pipes', 'light', 'people', 'amber line in the milk pipe'] },
      card: { kicker: 'Cheese vat ' + rec.vat_id + ' · make lot ' + rec.make_lot_id, value: f.ended ? C.num(rec.kg) : C.num(rec.litres), unit: f.ended ? 'kg of cheese' : 'L of milk in',
        sub: f.ended ? 'From ' + C.num(rec.litres) + ' L of milk' : 'The make has not ended at ' + C.when(AS_OF),
        rows: [['Start', C.when(rec.t_start)], ['End', f.ended ? C.when(rec.t_end) : 'not recorded yet']],
        record: rec.source_record_id, time: rec.t_recorded, source: 'records', side: q.get('side') === 'right' ? 'right' : 'left' } };
  }

  D.stops.register('vats', { make: make, alone: alone });
})();
