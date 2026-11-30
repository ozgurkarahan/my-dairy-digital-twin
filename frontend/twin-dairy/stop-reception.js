/* The new 3D dairy: the eye-level scene `reception` under the drive-through canopy (wave 3, task 3A, issue 250).
   Classic script; registers with DAIRY.stops and hangs its own things on DAIRY.stopReception. Uses plan.js, look.js,
   cards.js, reads.js, stop-kit.js and stops.js and changes none. Loading it builds nothing: DAIRY.stops calls
   make(env) when the journey reaches step 4.

   FROM THE RECORDS: which bay the tanker stands at (env.machine, `BAY-n` of the tanker run's `bay`), the tanker's id
   (on the screen, on its number plate and on its rear door), the time it arrived, and the intake tests: which tests,
   their order (by `t_tested`), their values, units and results, exactly as recorded. Inside the live page they come
   from the journey's story pack (S.run and S.run.intake_tests); on this scene's own page from the reads `moves` (the
   tanker run) and `lab` (its intake_tests[]), GET only, which also fill the card there. "All passed" is the pack's own
   field; on the own page it is worked out by the pack's rule (tools/dairy_story_pack.py: every result is passed,
   normal or negative).
   DRAWN, NOT RECORDED: the canopy, the yard, the buildings and the far line of trees beyond it, every shape and size
   (the tanker has the footprint of the model's; its rear lamps are grey, because red means "in scope"), the light (the
   tests are recorded shortly before five in the morning; the picture shows a pale early day with the canopy's lamps on,
   so that the bay can be read),
   the two people and their grey raw-side coats, the sampling things on the station's shelf, the pace at which the
   tests appear on the screen, the words "hose locked" and "unloading released", the hose going on after the last
   test and the amber in the hose and the pipes once it is on. The records hold no time for the hose: only that the
   tests were done before the unloading ended.

   The shell (north wall to the laboratory, ceiling, floor with its faded copy, lamp fittings), the lamps, the people
   and the materials are the kit's. This file holds what only this place has: the canopy's columns, roof and islands,
   the laboratory's window and door, the tanker at eye-level detail, the intake station (screen, hose post, parking
   place of the hose), the intake skid of plan.js (air eliminator, strainer, pump, flow meter), the milk pipes, the
   yard, the office and the east wing far behind, the sky. The screen is this file's own picture, in the kit's screen
   style: the kit's screen takes three rows and the intake has four tests.

   OWN PAGE: stop-reception.html?run=demo-A   &bare=1 no card, no page text   &spin=1 a frame on every tick
   &tanker_run=T-1031/2026-09-19/1   &as_of=...   &at=end the last picture at once (&at=3.2 the picture 3.2 s in;
   without it the tests appear one by one)   &cam=dx,dy,dz,tx,ty,tz,fov a camera relative to the bay   &people=0
   &lens=0. The other parameters (sun, hemi, exp, env, pace ...) are tuning aids; none is read inside the live page. */
(function () {
  'use strict';
  const T = window.THREE, D = window.DAIRY, L = D.look, P = D.plan, C = D.cards, R = D.reads, K = D.stopKit;
  if (!K || !D.stops) { console.warn('stop-reception.js: stop-kit.js and stops.js must be loaded first'); return; }
  const { mesh, box, rbox, cyl, lathe, smooth, ringAt, rod, pipe, ctex, variant, plateMat, foot, actuatedValve, num, mat, PAL, PIPE, AMBER_PIPE, FONT } = K;
  const PI = Math.PI, me = (D.stopReception = {});
  const STILL = new URLSearchParams(window.location.search).get('still') === '1';
  const hhmm = (t) => String(t || '').slice(11, 16), cap = (s) => String(s || '').replace(/^./, (c) => c.toUpperCase());
  const OK = ['passed', 'normal', 'negative'];                 /* the pack's rule for "all passed" (tools/dairy_story_pack.py) */
  let root = null;                                             /* the still scenery of the scene being built */

  const HALL = P.hall('reception'), X0 = HALL.x0, X1 = HALL.x1, Z0 = HALL.z0, Z1 = HALL.z1, HY = HALL.h, LX = X1 - X0, LZ = Z1 - Z0, XC = (X0 + X1) / 2;
  const LAMPS = []; [-55.5, -47, -38.5].forEach((x) => [29, 36].forEach((z) => LAMPS.push([x, z])));
  const LAMP_Y = 5.75, ISL = 0.22;                             /* the islands' height */
  const COLS = [[-58.6, 25.7], [-35.4, 25.7], [-58.6, 32.5], [-35.4, 32.5], [-58.6, 39.4], [-47, 39.4], [-35.4, 39.4]];   /* as in model-site.js */

  /* a slotted drain grate, w wide and len long, lying along z */
  function grate(x, z, w, len, alongX, pitch) {
    const t = ctex(32, 64, (g, cw, ch) => { g.fillStyle = '#c3c7ca'; g.fillRect(0, 0, cw, ch); g.fillStyle = '#2a2d30'; g.fillRect(6, 8, cw - 12, 20); g.fillRect(6, 40, cw - 12, 20); }, { repeat: true });
    t.repeat.set(1, len / ((pitch || 0.12) * 2));
    const geo = new T.PlaneGeometry(w, len).rotateX(-PI / 2); if (alongX) geo.rotateY(PI / 2);
    mesh(geo, variant(mat.steel, { map: t, roughness: 0.45 }, 'grate'), root, [x, 0.007, z], null, { cast: false, flat: true, keep: true });
  }
  /* a dark sign with pale letters */
  function signMat(lines, w, h) {
    const t = ctex(w, h, (g) => { g.fillStyle = L.css(PAL.darkGrey); g.fillRect(0, 0, w, h); g.fillStyle = L.css(PAL.white); g.textAlign = 'center'; g.textBaseline = 'middle';
      const total = lines.reduce((s, l) => s + l[1] * 1.3, 0); let y = (h - total) / 2;
      lines.forEach((l) => { g.font = (l[2] || 700) + ' ' + l[1] + 'px ' + FONT; y += l[1] * 0.65; g.fillText(l[0], w / 2, y); y += l[1] * 0.65; }); });
    return new T.MeshStandardMaterial({ map: t, roughness: 0.6, name: 'sign' });
  }

  /* ================= the canopy ================= */
  function buildCanopy(b, isl) {
    const tk = { x: b.x - 0.3, z: b.z, w: 16.8, d: 2.3 };
    const SB = mat.steelBrushed, SP = PIPE;
    const H = K.hall(root, { hall: 'reception', walls: ['north'], lamps: LAMPS, lampY: LAMP_Y, beams: [25.7, 32.5, 39.4], floor: mat.floorRaw,
      paintFloor: (g, F) => {
        const w = F.size, fx = F.px, fz = F.pz, mx = F.mx, mz = F.mz;
        /* the two lanes: a little darker where the wheels run, the marks of the model (a bar and an arrow head) */
        P.bays.forEach((lane) => {
          F.blur(0.2); g.fillStyle = 'rgba(44,38,32,.2)'; [-1.02, 1.02].forEach((dz) => g.fillRect(0, fz(lane.z + dz - 0.3), w, 0.6 * mz)); F.blur(0);
          g.fillStyle = 'rgba(240,240,236,.62)';
          for (let ax = -56; ax <= -38; ax += 9) { g.fillRect(fx(ax - 1.2), fz(lane.z - 0.15), 2.4 * mx, 0.3 * mz);
            g.beginPath(); g.moveTo(fx(ax + 2.1), fz(lane.z)); g.lineTo(fx(ax + 1.2), fz(lane.z - 0.75)); g.lineTo(fx(ax + 1.2), fz(lane.z + 0.75)); g.closePath(); g.fill(); }
        });
        /* the dark under the tanker and beside the islands */
        F.blur(0.6); g.fillStyle = 'rgba(28,23,18,.6)'; F.rect(tk, 0.25);
        F.blur(0.22); g.fillStyle = 'rgba(20,16,12,.82)'; F.rect(tk, -0.12); g.fillStyle = 'rgba(28,23,18,.5)'; F.rect(isl, 0.12); F.rect({ x: XC, z: 39.55, w: LX - 1.5, d: 0.9 }, 0.12);
        COLS.forEach((c) => F.round({ x: c[0], z: c[1] }, 0.75));
        /* wet from the wash-down hose, round the hose post */
        F.blur(0.5); g.fillStyle = 'rgba(40,36,32,.2)'; F.round({ x: b.x - 7.6, z: isl.z + 1.6 }, 1.5); F.round({ x: b.x - 9.6, z: b.z - 0.4 }, 1.1); F.blur(0);
        /* joints sawn into the slab */
        g.fillStyle = 'rgba(52,46,40,.3)'; [-53.5, -47, -40.5].forEach((x) => g.fillRect(fx(x) - 1, 0, 2, w)); [29, 36].forEach((z) => g.fillRect(0, fz(z + 2.45) - 1, w, 2));
      } });

    /* the roof over the canopy (it gives the shade), its edge, the beams across the lanes, the columns */
    mesh(box(LX + 1.6, 0.22, LZ + 1.2), mat.roof, root, [XC, HY + 0.3, (Z0 + Z1) / 2 + 0.2], null, { flat: true, recv: false });
    mesh(box(LX + 1.9, 0.7, 0.16), mat.warmGrey, root, [XC, HY + 0.25, Z1 + 0.86], null, { flat: true });
    [X0 - 0.88, X1 + 0.88].forEach((x) => mesh(box(0.16, 0.7, LZ + 1.2), mat.warmGrey, root, [x, HY + 0.25, (Z0 + Z1) / 2 + 0.2], null, { flat: true }));
    [-52.8, -47, -41.2].forEach((x) => mesh(box(0.24, 0.36, LZ), mat.wall, root, [x, HY - 0.18, (Z0 + Z1) / 2], null, { cast: false, flat: true, ao: 0.9 }));
    [X0 + 0.12, X1 - 0.12].forEach((x) => mesh(box(0.24, 0.5, LZ), mat.wall, root, [x, HY - 0.25, (Z0 + Z1) / 2], null, { cast: false, flat: true, ao: 0.92 }));
    COLS.forEach((c) => {
      mesh(cyl(0.2, HY, 24), mat.steelDark, root, [c[0], HY / 2, c[1]], null, { flat: true, ao: 0.95 });
      mesh(rbox(0.9, 0.55, 0.9, 0.05, 2), mat.warmGrey, root, [c[0], 0.275, c[1]], null, { ao: 0.9 });
      mesh(cyl(0.3, 0.03, 24), mat.steelDark, root, [c[0], 0.565, c[1]]); mesh(rbox(0.5, 0.04, 0.5, 0.01, 1), mat.steelDark, root, [c[0], HY - 0.64, c[1]], null, { cast: false, flat: true });
    });
    /* the islands between and beside the lanes */
    mesh(rbox(isl.w, ISL, isl.d, 0.05, 3), mat.warmGrey, root, [isl.x, ISL / 2, isl.z], null, { flat: true, ao: 0.93 });
    if (Math.abs(isl.z - 32.5) > 0.1) mesh(rbox(LX - 1.5, ISL, 1.9, 0.05, 3), mat.warmGrey, root, [XC, ISL / 2, 32.5], null, { flat: true, ao: 0.93 });
    mesh(rbox(LX - 1.5, ISL, 0.9, 0.05, 3), mat.warmGrey, root, [XC, ISL / 2, 39.55], null, { flat: true, ao: 0.93 });
    /* on the south kerb: the cabinet of the cleaning line and two low posts (drawn) */
    { const g = new T.Group(); g.position.set(b.x - 5.6, ISL, 39.62); g.rotation.y = PI; root.add(g);
      [-0.38, 0.38].forEach((x) => mesh(rbox(0.06, 0.3, 0.3, 0.01, 1), SB, g, [x, 0.15, 0])); mesh(rbox(0.9, 1.25, 0.36, 0.03, 3), L.brushed(1.2, 1.2), g, [0, 0.92, 0]);
      mesh(rbox(0.8, 1.12, 0.02, 0.012, 2), SB, g, [0, 0.92, 0.182], null, { ao: 0.96 }); mesh(rbox(0.03, 0.18, 0.035, 0.01, 1), SP, g, [0.3, 0.95, 0.205]);
      mesh(new T.PlaneGeometry(0.5, 0.11), plateMat([['CLEANING LINE', 84, 700]], 1024, 226), g, [0, 1.32, 0.1935], null, { cast: false, keep: true });
      pipe(g, [[-0.25, 1.545, 0], [-0.25, 2.3, 0], [-0.25, 2.3, -0.2]], 0.035, SP, { bend: 0.09 }); rod(g, [-0.25, 2.3, -0.2], [-0.25, 2.3, -0.45], 0.035, SP, 12);
      [-1.6, 1.9].forEach((x) => { mesh(cyl(0.07, 0.9, 16), SB, g, [x, 0.45, 0.1]); mesh(new T.SphereGeometry(0.07, 16, 8, 0, PI * 2, 0, PI / 2), SB, g, [x, 0.9, 0.1]); }); }
    /* drains across the two ends of each lane */
    grate(X0 + 0.3, (Z0 + Z1) / 2, 0.3, LZ); grate(X1 - 0.3, (Z0 + Z1) / 2, 0.3, LZ);
    P.bays.forEach((lane) => grate(XC, lane.z - 1.95, 0.13, LX - 1.6, true, 0.09));                 /* and a gully along each lane, on the island's side */
    /* hanging bay numbers over the middle of each lane */
    P.bays.forEach((lane) => { mesh(new T.PlaneGeometry(1.7, 0.56).rotateY(-PI / 2), signMat([['BAY ' + lane.bay, 150, 700]], 512, 170), root, [-46.86, 4.72, lane.z], null, { cast: false, keep: true });
      [-0.7, 0.7].forEach((dz) => rod(root, [-46.88, 5.0, lane.z + dz], [-46.88, HY - 0.36, lane.z + dz], 0.012, mat.steelDark, 6, { cast: false })); });

    /* the laboratory behind the north wall: its window onto the bays and the door the samples go through */
    P.insideWindows.filter((w) => w.hall === 'lab').forEach((w) => {
      const xc = (w.x0 + w.x1) / 2, yc = (w.y0 + w.y1) / 2, len = Math.abs(w.x1 - w.x0), hh = w.y1 - w.y0, z = Z0 + 0.02;
      mesh(box(len, hh, 0.02), mat.dark, root, [xc, yc, z], null, { cast: false, flat: true });
      mesh(new T.PlaneGeometry(len, hh), mat.glassOffice, root, [xc, yc, z + 0.025], null, { cast: false, recv: false, flat: true, keep: true });
      for (let i = 0; i <= 7; i++) mesh(box(i % 7 ? 0.05 : 0.08, hh + 0.14, 0.08), SB, root, [w.x0 + len * i / 7, yc, z + 0.03], null, { cast: false, flat: true });
      [w.y0 - 0.035, w.y1 + 0.035].forEach((y) => mesh(box(len + 0.16, 0.07, 0.08), SB, root, [xc, y, z + 0.03], null, { cast: false, flat: true }));
      mesh(box(len + 0.3, 0.03, 0.16), SB, root, [xc, w.y0 - 0.08, z + 0.07], null, { cast: false, flat: true });
    });
    { const d = P.door('door-lab-reception'), z = Z0 + 0.03;
      mesh(rbox(d.w + 0.16, 2.36, 0.06, 0.01, 1), SB, root, [d.x, 1.18, z], null, { cast: false });
      mesh(rbox(d.w - 0.04, 2.2, 0.05, 0.012, 1), L.brushed(1.2, 2.2), root, [d.x, 1.14, z + 0.03], null, { cast: false });
      mesh(cyl(0.2, 0.012, 28), mat.dark, root, [d.x, 1.62, z + 0.06], [PI / 2, 0, 0], { cast: false }); mesh(new T.TorusGeometry(0.2, 0.018, 8, 28), SP, root, [d.x, 1.62, z + 0.062], null, { cast: false });
      mesh(rbox(d.w - 0.08, 0.3, 0.012, 0.004, 1), SP, root, [d.x, 0.2, z + 0.06], null, { cast: false }); mesh(rbox(0.03, 0.34, 0.05, 0.01, 1), SP, root, [d.x - 0.46, 1.1, z + 0.08], null, { cast: false });
      mesh(new T.PlaneGeometry(2.6, 0.62), signMat([['LABORATORY', 96, 700], ['Milk samples in here', 52, 500]], 1024, 244), root, [d.x - 0.3, 2.95, Z0 + 0.012], null, { cast: false, keep: true }); }
    mesh(new T.PlaneGeometry(3.4, 0.8), signMat([['RAW MILK RECEPTION', 96, 700], ['Raw side  ·  no unloading before the intake tests', 46, 500]], 1400, 330), root, [-50.5, 4.7, Z0 + 0.012], null, { cast: false, keep: true });
    return H;
  }

  /* ================= the tanker, at eye-level detail =================
     Its length along its own +x, the cab at +x, the ground at y = 0, the middle of the vehicle at x = 0: the place of
     DAIRY.model.tanker(), so that the picture matches the model under it. Its north side (-z) faces the intake station. */
  function tanker(b, tankerId) {
    const g = new T.Group(); g.position.set(b.x, 0, b.z); g.rotation.y = b.rot || 0; root.add(g);
    const SB = mat.steelBrushed, SP = PIPE, SD = mat.steelDark, DK = mat.dark;
    const CLAD = variant(mat.steel, { roughness: num('clad', 0.72), metalness: 0.9, roughnessMap: mat.steelBrushed.roughnessMap }, 'tanker cladding');
    const TYRE = variant(mat.dark, { roughness: 0.92 }, 'tyre'), GUARD = variant(mat.dark, { side: T.DoubleSide }, 'mudguard');
    const RT = 1.15, YA = 2.4, XA = -8.35, LT = 11.0;                                      /* the tank: radius, axis height, rear tip, length */
    const capPts = smooth([[0, 0], [0.55, 0.018], [0.95, 0.085], [1.1, 0.19], [RT, 0.33]], 12);
    mesh(lathe(capPts.concat(capPts.slice().reverse().map((p) => [p[0], LT - p[1]])), 64), CLAD, g, [XA, YA, 0], [0, 0, -PI / 2]);
    [-7.75, -6.1, -4.45, -2.8, -1.15, 0.5, 2.05].forEach((x) => ringAt(g, [x, YA, 0], [1, 0, 0], RT + 0.012, 0.075, L.brushed(7.2, 0.3), 64));   /* the bands over the cladding's seams */
    [XA + 0.33, XA + LT - 0.33].forEach((x) => ringAt(g, [x, YA, 0], [1, 0, 0], RT + 0.006, 0.03, SP, 64));                              /* the weld rings of the dished ends */
    /* the top: walkway, three manholes, the folded rail */
    mesh(box(9.6, 0.035, 0.52), SD, g, [-2.9, YA + RT + 0.04, 0.42]); [-6.4, -2.9, 0.6].forEach((x) => { mesh(cyl(0.3, 0.16, 28), SP, g, [x, YA + RT + 0.05, -0.1]); mesh(cyl(0.33, 0.03, 28), SB, g, [x, YA + RT + 0.14, -0.1]); });
    rod(g, [-7.6, YA + RT + 0.12, 0.72], [1.8, YA + RT + 0.12, 0.72], 0.016, SP, 8);
    /* the ladder up the rear end */
    { const z0 = 0.42, a = [-8.55, 1.5], c = [-8.02, YA + RT + 0.1];
      [-0.19, 0.19].forEach((dz) => rod(g, [a[0], a[1], z0 + dz], [c[0], c[1], z0 + dz], 0.018, SP, 10));
      for (let i = 0; i < 8; i++) { const u = 0.06 + i * 0.125; rod(g, [a[0] + (c[0] - a[0]) * u, a[1] + (c[1] - a[1]) * u, z0 - 0.19], [a[0] + (c[0] - a[0]) * u, a[1] + (c[1] - a[1]) * u, z0 + 0.19], 0.013, SP, 8); }
      [0.3, 0.8].forEach((u) => [-0.19, 0.19].forEach((dz) => rod(g, [a[0] + (c[0] - a[0]) * u, a[1] + (c[1] - a[1]) * u, z0 + dz], [a[0] + (c[0] - a[0]) * u + 0.3, a[1] + (c[1] - a[1]) * u + 0.05, z0 + dz], 0.012, SP, 6))); }
    /* frame, cradles, axles, wheels */
    [-0.48, 0.48].forEach((z) => mesh(box(11.2, 0.24, 0.1), DK, g, [-2.75, 1.07, z]));
    [-7.75, -6.1, -4.45, -2.8, -1.15, 0.5, 2.05].forEach((x) => mesh(box(0.1, 0.3, 1.7), SB, g, [x, 1.3, 0], null, { ao: 0.8 }));
    const tyreGeo = lathe([[0.3, -0.17], [0.43, -0.19], [0.5, -0.165], [0.52, -0.1], [0.52, 0.1], [0.5, 0.165], [0.43, 0.19], [0.3, 0.17]], 32);
    function wheel(x, z, wide) {
      const w = new T.Group(); w.position.set(x, 0.52, z); w.scale.z = wide || 1; g.add(w); const s = z < 0 ? -1 : 1;
      mesh(tyreGeo, TYRE, w, null, [PI / 2, 0, 0]); mesh(cyl(0.305, 0.3, 28), mat.white, w, null, [PI / 2, 0, 0]); mesh(cyl(0.2, 0.33, 20), SB, w, null, [PI / 2, 0, 0]); mesh(cyl(0.09, 0.4, 14), SD, w, null, [PI / 2, 0, 0]);
      for (let i = 0; i < 10; i++) { const a = i / 10 * PI * 2; mesh(cyl(0.015, 0.03, 6), SP, w, [Math.cos(a) * 0.15, Math.sin(a) * 0.15, s * 0.165], [PI / 2, 0, 0]); }
      mesh(new T.CylinderGeometry(0.62, 0.62, 0.46, 24, 1, true, PI / 2 + 0.25, PI - 0.5), GUARD, g, [x, 0.56, z], [PI / 2, 0, 0], { ao: 0.9 });
    }
    [-5.0, -6.3, -7.6].forEach((x) => { [-1.02, 1.02].forEach((z) => wheel(x, z)); mesh(cyl(0.065, 2.0, 12), DK, g, [x, 0.52, 0], [PI / 2, 0, 0]); [-0.48, 0.48].forEach((z) => mesh(box(0.5, 0.36, 0.12), DK, g, [x, 0.78, z])); });
    [-1.02, 1.02].forEach((z) => mesh(box(0.02, 0.46, 0.44), DK, g, [-8.27, 0.47, z]));
    mesh(box(4.0, 0.06, 1.9), DK, g, [-6.2, 0.97, 0], null, { ao: 0.6 });                                              /* mud flaps */
    mesh(box(2.4, 0.4, 1.3), DK, g, [-3.2, 0.78, 0], null, { ao: 0.7 }); [-0.7, 0.7].forEach((z) => mesh(cyl(0.16, 1.0, 16), SD, g, [-3.4, 0.62, z], [0, 0, PI / 2], { ao: 0.8 }));   /* air tanks, the spare's box */
    [-0.9, 0.9].forEach((z) => { mesh(box(0.14, 0.9, 0.14), SD, g, [0.8, 0.52, z]); mesh(box(0.3, 0.03, 0.26), SD, g, [0.8, 0.06, z]); });   /* landing legs */
    [-1.2, 1.2].forEach((z) => [0.48, 0.72].forEach((y) => rod(g, [-4.2, y, z], [0.3, y, z], 0.026, SB, 8)));                         /* side rails */
    [-1.2, 1.2].forEach((z) => [-4.1, -1.9, 0.2].forEach((x) => rod(g, [x, 0.4, z], [x, 1.0, z * 0.5], 0.02, SD, 6)));
    mesh(cyl(0.115, 3.6, 20), L.brushed(3.6, 0.7), g, [-1.95, 1.02, -1.02], [0, 0, PI / 2]); mesh(cyl(0.12, 0.05, 20), DK, g, [-3.77, 1.02, -1.02], [0, 0, PI / 2]);   /* the tube for the tanker's own hose */

    /* the rear: bumper, lamps (no red in this picture: red means "in scope"), the number plate with the tanker's id */
    mesh(rbox(0.1, 0.15, 2.46, 0.02, 2), SB, g, [-8.52, 0.52, 0]); [-0.62, 0.62].forEach((z) => mesh(box(0.3, 0.3, 0.06), SD, g, [-8.36, 0.68, z]));
    [-0.9, 0.9].forEach((z) => { mesh(rbox(0.04, 0.11, 0.44, 0.012, 1), DK, g, [-8.578, 0.52, z]); [-0.14, 0, 0.14].forEach((dz, i) => mesh(cyl(0.042, 0.012, 16), i === 1 ? mat.warmGrey : SD, g, [-8.6, 0.52, z + dz], [0, 0, PI / 2], { cast: false })); });
    mesh(new T.PlaneGeometry(0.52, 0.115).rotateY(-PI / 2), plateMat([[tankerId, 170, 700]], 1024, 228), g, [-8.573, 0.52, 0], null, { cast: false, keep: true });
    /* the rear cabinet under the tank's end: two doors with their lock rods; on the near door the sample point and the outlet with its valve */
    const CX = -7.98, CY0 = 0.8, CY1 = 1.6, CR = CX - 0.4, CM = (CY0 + CY1) / 2;           /* CR: its rear face */
    mesh(rbox(0.8, CY1 - CY0, 2.36, 0.03, 2), L.brushed(2.4, 0.9), g, [CX, CM, 0]);
    mesh(box(0.02, CY1 - CY0 - 0.06, 0.014), DK, g, [CR + 0.004, CM, 0.03], null, { cast: false });
    [[-0.55, 1], [0.6, -1]].forEach((d) => { const zr = d[0] + d[1] * 0.36;
      mesh(rbox(0.026, CY1 - CY0 - 0.09, 1.06, 0.012, 2), SB, g, [CR - 0.012, CM, d[0]], null, { ao: 0.96 });
      rod(g, [CR - 0.045, CY0 + 0.03, zr], [CR - 0.045, CY1 - 0.03, zr], 0.012, SP, 8); [CY0 + 0.07, CM + 0.2, CY1 - 0.07].forEach((y) => mesh(rbox(0.03, 0.035, 0.06, 0.006, 1), SP, g, [CR - 0.04, y, zr]));
      mesh(rbox(0.022, 0.03, 0.24, 0.008, 1), SP, g, [CR - 0.06, CM - 0.08, zr - d[1] * 0.1]); mesh(rbox(0.03, 0.05, 0.05, 0.008, 1), DK, g, [CR - 0.06, CM - 0.08, zr - d[1] * 0.22]);
      [CY0 + 0.1, CM, CY1 - 0.1].forEach((y) => mesh(cyl(0.016, 0.09, 8), SP, g, [CR - 0.022, y, d[0] - d[1] * 0.535])); });
    mesh(new T.PlaneGeometry(0.6, 0.29).rotateY(-PI / 2), plateMat([['RAW MILK', 104, 700], ['Tanker ' + tankerId, 76, 600]], 800, 388), g, [CR - 0.027, CM + 0.03, 0.72], null, { cast: false, keep: true });
    /* the sample point: a small cock */
    const SZ = -0.5, SY = 1.3;
    ringAt(g, [CR - 0.06, SY, SZ], [1, 0, 0], 0.022, 0.1, SP, 12); mesh(new T.SphereGeometry(0.034, 14, 10), SP, g, [CR - 0.11, SY, SZ]); rod(g, [CR - 0.11, SY, SZ], [CR - 0.11, SY - 0.09, SZ], 0.012, SP, 8);
    rod(g, [CR - 0.11, SY + 0.02, SZ], [CR - 0.11, SY + 0.07, SZ - 0.09], 0.008, SP, 6); mesh(rbox(0.024, 0.024, 0.09, 0.008, 1), DK, g, [CR - 0.11, SY + 0.075, SZ - 0.12]);
    mesh(cyl(0.05, 0.012, 16), SP, g, [CR - 0.03, SY, SZ], [0, 0, PI / 2]);
    mesh(new T.PlaneGeometry(0.42, 0.095).rotateY(-PI / 2), plateMat([['SAMPLE POINT', 100, 700]], 1024, 232), g, [CR - 0.027, SY + 0.17, SZ - 0.04], null, { cast: false, keep: true });
    /* the outlet: a stub out of the same door, a butterfly valve with its lever, the coupling the hose goes on */
    const OY = 0.98, OZ = -0.9, OX = CR - 0.27;
    rod(g, [CR, OY, OZ], [OX, OY, OZ], 0.04, SP, 16); ringAt(g, [CR - 0.03, OY, OZ], [1, 0, 0], 0.075, 0.016, SP, 20); for (let i = 0; i < 6; i++) { const a = i / 6 * PI * 2; mesh(cyl(0.007, 0.012, 6), SP, g, [CR - 0.042, OY + Math.sin(a) * 0.06, OZ + Math.cos(a) * 0.06], [0, 0, PI / 2]); }
    ringAt(g, [CR - 0.14, OY, OZ], [1, 0, 0], 0.07, 0.05, SB, 20); rod(g, [CR - 0.14, OY + 0.065, OZ], [CR - 0.14, OY + 0.2, OZ + 0.1], 0.011, SP, 8); mesh(rbox(0.03, 0.03, 0.13, 0.01, 1), DK, g, [CR - 0.14, OY + 0.215, OZ + 0.15], [0.6, 0, 0]);
    ringAt(g, [OX, OY, OZ], [1, 0, 0], 0.056, 0.04, SP, 20);
    mesh(new T.PlaneGeometry(0.26, 0.09).rotateY(-PI / 2), plateMat([['OUTLET', 100, 700]], 720, 250), g, [CR - 0.027, OY - 0.11, OZ + 0.02], null, { cast: false, keep: true });

    /* the tractor unit: seen only past the tank, so it is plain */
    mesh(box(6.2, 0.3, 0.9), DK, g, [5.3, 0.85, 0]); mesh(cyl(0.5, 0.06, 24), SD, g, [3.9, 1.2, 0]);
    [-0.98, 0.98].forEach((z) => { wheel(4.3, z, 1.45); wheel(7.35, z); mesh(cyl(0.3, 1.1, 20), L.brushed(1.8, 1.1), g, [5.75, 0.72, z * 1.05], [0, 0, PI / 2]); });
    mesh(rbox(2.3, 2.7, 2.48, 0.2, 4), mat.white, g, [7.1, 2.15, 0]); mesh(rbox(1.5, 0.5, 2.2, 0.14, 3), mat.white, g, [6.75, 3.68, 0]);
    [-1.245, 1.245].forEach((z) => { mesh(rbox(0.95, 0.8, 0.02, 0.008, 1), DK, g, [7.5, 2.6, z], null, { cast: false }); mesh(rbox(0.07, 0.48, 0.24, 0.02, 1), DK, g, [8.05, 2.55, z * 1.17]); rod(g, [8.0, 2.75, z], [8.05, 2.75, z * 1.15], 0.014, DK, 6); });
    mesh(rbox(0.04, 1.0, 2.2, 0.01, 1), DK, g, [8.25, 2.75, 0], null, { cast: false }); mesh(rbox(0.3, 0.5, 2.5, 0.06, 2), DK, g, [8.2, 0.6, 0]);
    g.updateMatrixWorld(true);
    return { group: g, outlet: g.localToWorld(new T.Vector3(OX - 0.02, OY, OZ)), sample: g.localToWorld(new T.Vector3(CR - 0.11, SY, SZ)) };
  }

  /* ================= the intake skid of plan.js: air eliminator, strainer, pump, flow meter ================= */
  function skid(m) {
    const g = new T.Group(); g.position.set(m.x, ISL, m.z); g.rotation.y = (m.rot || 0) + PI; root.add(g);   /* its flow runs from east to west: in at the far end, out towards the silos */
    const SB = mat.steelBrushed, SP = PIPE, Y = 0.62;
    [-0.5, 0.5].forEach((z) => mesh(rbox(3.9, 0.07, 0.07, 0.02, 2), SB, g, [0, 0.2, z])); [-1.9, -0.65, 0.65, 1.9].forEach((x) => mesh(rbox(0.07, 0.068, 1.06, 0.02, 2), SB, g, [x, 0.2, 0]));
    [-1.85, 0, 1.85].forEach((x) => [-0.5, 0.5].forEach((z) => foot(g, x, z, 0.17)));
    /* air eliminator: a tall vessel, a vent valve on top */
    const er = 0.3, dome = []; for (let i = 1; i <= 7; i++) { const a = i / 7 * PI / 2; dome.push([er * Math.cos(a), 1.62 + 0.13 * Math.sin(a)]); }
    mesh(lathe([[0.05, 0.36], [0.08, 0.4], [er - 0.03, 0.56], [er, 0.6], [er, 1.62]].concat(dome), 40), L.brushed(1.9, 1.1), g, [-1.4, 0, 0]);
    [0.66, 1.56].forEach((y) => mesh(new T.TorusGeometry(er + 0.003, 0.01, 8, 40), SP, g, [-1.4, y, 0], [PI / 2, 0, 0]));
    [0.5, 2.6, 4.7].forEach((a) => rod(g, [-1.4 + Math.cos(a) * 0.27, 0.24, Math.sin(a) * 0.27], [-1.4 + Math.cos(a) * 0.27, 0.7, Math.sin(a) * 0.27], 0.022, SB, 8));
    actuatedValve(g, -1.4, 1.83, 0, 0.04, false); mesh(cyl(0.02, 0.1, 8), SP, g, [-1.4, 1.78, 0]);
    mesh(new T.PlaneGeometry(0.3, 0.085).rotateY(PI / 2), plateMat([[m.id, 96, 700]], 512, 144), g, [-1.4 + er + 0.012, 1.34, 0], null, { cast: false, keep: true });
    mesh(rbox(0.02, 0.11, 0.33, 0.004, 1), SP, g, [-1.4 + er + 0.002, 1.34, 0]);
    /* the line through the skid */
    pipe(g, [[-1.4, 0.37, 0], [-1.4, 0.3, 0], [-2.1, 0.3, 0], [-2.1, 0.3, 0.45]], 0.045, SP, { bend: 0.09 });                       /* in, from the hose post */
    pipe(g, [[-1.12, Y + 0.3, 0], [-0.95, Y + 0.3, 0], [-0.95, Y, 0], [1.9, Y, 0], [1.9, Y, -0.38]], 0.045, SP, { bend: 0.09 });  /* out, through strainer, pump and meter */
    /* strainer: a slanted housing with its clamp and handle */
    mesh(cyl(0.085, 0.5, 20), SB, g, [-0.52, Y - 0.12, 0], [0, 0, 0.75]); ringAt(g, [-0.38, Y - 0.27, 0], [0.68, -0.73, 0], 0.1, 0.03, SP, 20); rod(g, [-0.3, Y - 0.36, -0.07], [-0.3, Y - 0.36, 0.07], 0.012, SP, 6);
    /* pump */
    mesh(rbox(0.95, 0.02, 0.46, 0.004, 1), SB, g, [0.25, 0.25, 0.02]); mesh(box(0.34, 0.24, 0.22), SB, g, [0.4, 0.38, 0.02]);
    mesh(cyl(0.17, 0.09, 28), SP, g, [0.02, Y, 0], [0, 0, PI / 2]); mesh(cyl(0.1, 0.07, 20), SB, g, [0.1, Y, 0], [0, 0, PI / 2]);
    mesh(cyl(0.135, 0.5, 28), SB, g, [0.4, Y, 0], [0, 0, PI / 2]); mesh(new T.SphereGeometry(0.135, 24, 10, 0, PI * 2, 0, PI / 2), SB, g, [0.65, Y, 0], [0, 0, -PI / 2]).scale.y = 0.45;
    /* flow meter: a flanged tube with its head */
    [0.98, 1.3].forEach((x) => ringAt(g, [x, Y, 0], [1, 0, 0], 0.09, 0.025, SP, 20)); mesh(cyl(0.07, 0.3, 20), mat.white, g, [1.14, Y, 0], [0, 0, PI / 2]);
    mesh(cyl(0.025, 0.14, 10), SP, g, [1.14, Y + 0.13, 0]); mesh(rbox(0.17, 0.17, 0.13, 0.02, 2), mat.white, g, [1.14, Y + 0.28, 0]); mesh(rbox(0.012, 0.1, 0.09, 0.004, 1), mat.dark, g, [1.23, Y + 0.28, 0], null, { cast: false });
    /* the skid's own small cabinet */
    mesh(rbox(0.1, 0.9, 0.1, 0.014, 1), SB, g, [1.75, 0.65, 0.42]); mesh(rbox(0.46, 0.62, 0.22, 0.03, 2), L.brushed(1.2, 1.2), g, [1.75, 1.36, 0.42]); mesh(rbox(0.012, 0.2, 0.14, 0.004, 1), mat.dark, g, [1.985, 1.44, 0.42], null, { cast: false });
    return g;
  }

  /* ================= the intake station at the tanker's rear: the screen, the hose post ================= */
  function station(b, isl, o) {
    const SB = mat.steelBrushed, SP = PIPE;
    /* the station's cabinet, turned to the lane: the screen under a hood, a shelf with the sampling things, a locked lower part */
    const c = new T.Group(); c.position.set(o.cab[0], ISL, o.cab[1]); c.rotation.y = o.cabRot; root.add(c);
    mesh(rbox(0.98, 0.1, 0.32, 0.01, 1), mat.dark, c, [0, 0.05, -0.02]);
    mesh(rbox(1.04, 0.94, 0.38, 0.03, 3), L.brushed(1.2, 1.2), c, [0, 0.57, -0.02]); mesh(rbox(0.92, 0.82, 0.02, 0.012, 2), SB, c, [0, 0.57, 0.172], null, { ao: 0.96 });
    mesh(rbox(0.03, 0.18, 0.035, 0.01, 1), SP, c, [0.38, 0.62, 0.195]); [0.26, 0.88].forEach((y) => mesh(cyl(0.014, 0.08, 8), SP, c, [-0.47, y, 0.178]));
    mesh(new T.PlaneGeometry(0.5, 0.105), plateMat([['BAY ' + b.bay + '  ·  INTAKE', 84, 700]], 1024, 218), c, [-0.1, 0.84, 0.1835], null, { cast: false, keep: true });
    mesh(rbox(1.14, 0.03, 0.54, 0.008, 1), SB, c, [0, 1.055, 0.05]);
    mesh(rbox(1.04, 0.76, 0.3, 0.03, 3), L.brushed(1.2, 1.2), c, [0, 1.45, -0.06]); mesh(rbox(1.18, 0.035, 0.52, 0.012, 1), SB, c, [0, 1.85, 0.04], [0.1, 0, 0]);
    mesh(rbox(0.96, 0.64, 0.014, 0.008, 1), mat.dark, c, [0, 1.46, 0.092], null, { cast: false });
    const scr = makeScreen(); mesh(new T.PlaneGeometry(0.88, 0.55), scr.material, c, [0, 1.46, 0.1005], null, { cast: false, recv: false, keep: true });
    for (let i = 0; i < 8; i++) mesh(cyl(0.008, 0.006, 6), SP, c, [(i % 4 < 2 ? -1 : 1) * (i % 2 ? 0.495 : 0.3), i < 4 ? 1.8 : 1.1, 0.092], [PI / 2, 0, 0], { cast: false });
    mesh(rbox(0.36, 0.035, 0.2, 0.008, 1), SP, c, [-0.26, 1.088, 0.2]);                                                                                           /* a tray of sample bottles */
    for (let i = 0; i < 4; i++) { const x = -0.38 + i * 0.08; mesh(cyl(0.026, 0.11, 14), mat.white, c, [x, 1.16, 0.2]); mesh(cyl(0.018, 0.022, 10), mat.dark, c, [x, 1.226, 0.2]); }
    mesh(rbox(0.19, 0.1, 0.15, 0.012, 2), mat.steelDark, c, [0.22, 1.12, 0.2]); mesh(rbox(0.17, 0.014, 0.13, 0.004, 1), mat.white, c, [0.22, 1.176, 0.2], null, { cast: false });   /* the box of the rapid test */
    rod(c, [0.44, 1.078, 0.28], [0.44, 1.078, 0.1], 0.006, SP, 6); mesh(rbox(0.03, 0.03, 0.1, 0.008, 1), mat.dark, c, [0.44, 1.086, 0.3]);                        /* the thermometer's probe */
    /* the hose post: the line comes up it to an air-worked valve and turns to the lane; beside it the parking place of the hose's free end */
    const px = o.post[0], pz = o.post[1];
    mesh(rbox(0.1, 1.3, 0.1, 0.014, 1), SB, root, [px, ISL + 0.65, pz - 0.14]); mesh(rbox(0.3, 0.02, 0.3, 0.005, 1), SP, root, [px, ISL + 0.01, pz - 0.14]);
    [0.5, 1.0].forEach((y) => mesh(rbox(0.05, 0.03, 0.16, 0.008, 1), SB, root, [px, ISL + y, pz - 0.06]));
    actuatedValve(root, px, 1.16, pz, 0.055, false);
    ringAt(root, [o.fix.x, o.fix.y + 0.02, o.fix.z], [0, 1, 0], 0.056, 0.07, SP, 20);
    rod(root, [px, ISL + 1.0, pz - 0.14], [o.park.x, o.park.y + 0.22, o.park.z], 0.02, SB, 8); rod(root, [o.park.x, o.park.y + 0.22, o.park.z], [o.park.x, o.park.y + 0.02, o.park.z], 0.045, SP, 16);
    /* a crate of sample bottles on the island, a wash-down reel on the nearest column side */
    { const g = new T.Group(); g.position.set(o.cab[0] + 0.75, ISL, o.cab[1] - 0.25); g.rotation.y = 0.3; root.add(g);
      mesh(rbox(0.42, 0.3, 0.32, 0.02, 2), mat.white, g, [0, 0.15, 0]); for (let i = 0; i < 6; i++) { mesh(cyl(0.03, 0.12, 10), mat.white, g, [-0.13 + (i % 3) * 0.13, 0.33, -0.07 + Math.floor(i / 3) * 0.14]); mesh(cyl(0.02, 0.025, 8), mat.dark, g, [-0.13 + (i % 3) * 0.13, 0.4, -0.07 + Math.floor(i / 3) * 0.14]); } }
    return scr;
  }

  /* the milk's way from the hose post to the skid and on towards the silos: its own group, because it turns amber once the hose is on */
  function milkPipes(g, b, isl, m, o) {
    const px = o.post[0], pz = o.post[1], Y1 = ISL + 0.3, Y2 = ISL + 0.62, zs = m.z + 0.66, zn = m.z - 0.38;
    pipe(g, [[o.fix.x, o.fix.y + 0.04, o.fix.z], [o.fix.x, 1.16, o.fix.z], [px, 1.16, pz], [px, Y1, pz], [px, Y1, zs], [m.x + 2.35, Y1, zs], [m.x + 2.35, Y1, m.z - 0.45], [m.x + 2.1, Y1, m.z - 0.45]], 0.045, PIPE, { bend: 0.09, unions: 1.6 });
    pipe(g, [[m.x - 1.9, Y2, m.z + 0.38], [m.x - 2.25, Y2, m.z + 0.38], [m.x - 2.25, Y2, zn], [-58.2, Y2, zn], [-58.2, 5.9, zn], [-58.2, 5.9, Z0 + 0.05]], 0.05, PIPE, { bend: 0.14, unions: 2.4 });
    for (let x = m.x + 1.6; x > px + 0.4; x -= 1.7) { mesh(rbox(0.05, Y1 - ISL, 0.05, 0.008, 1), mat.steelBrushed, root, [x, (ISL + Y1) / 2 - 0.02, zs]); }
    for (let x = m.x - 3.0; x > -57.6; x -= 2.1) { mesh(rbox(0.05, Y2 - ISL, 0.05, 0.008, 1), mat.steelBrushed, root, [x, (ISL + Y2) / 2 - 0.03, zn]); }
    ringAt(root, [-58.2, 5.9, Z0 + 0.04], [0, 0, 1], 0.11, 0.02, PIPE, 20);
  }

  /* ================= outside: the yard, the office in the courtyard, the east wing, the road, the sky ================= */
  const SKY = ['#aab3ba', '#cdd2d5', '#e3e2de', '#c6c2bb'];      /* overhead, half way, the horizon, the ground far away: greys only */
  function outside() {
    const flat = { cast: false, flat: true }, far = { cast: false };
    mesh(new T.PlaneGeometry(900, 900).rotateX(-PI / 2), mat.apron, root, [0, -0.03, 0], null, { cast: false, flat: true, ao: num('yard', 0.8) });
    mesh(new T.PlaneGeometry(900, 9).rotateX(-PI / 2), mat.road, root, [0, -0.02, 68.5], null, { cast: false, flat: true, ao: 0.8 });
    /* the low hedge of the model (drawn there in warm grey too) between the exit lane and the visitors' forecourt, and along the road */
    mesh(rbox(1.2, 0.8, 33.5, 0.15, 2), mat.warmGrey, root, [-22, 0.4, 43.75], null, far);
    [[-77.5, -34.5], [-23.5, -9], [1, 70.5]].forEach((s) => mesh(rbox(s[1] - s[0], 0.8, 1.2, 0.15, 2), mat.warmGrey, root, [(s[0] + s[1]) / 2, 0.4, 62.9], null, far));
    /* the site's fence along the road, behind the hedge */
    for (let x = -78; x <= -8; x += 3) mesh(box(0.07, 1.9, 0.07), mat.steelDark, root, [x, 0.95, 61.9], null, { cast: false, flat: true });
    [0.5, 1.15, 1.8].forEach((y) => mesh(box(70, 0.05, 0.04), mat.steelDark, root, [-43, y, 61.9], null, { cast: false, flat: true }));
    /* lamp masts along the exit lane */
    [[-28.5, 27], [-28.5, 47], [-46, 52], [-36, 58], [-70, 46]].forEach((p) => { mesh(cyl(0.09, 8, 10), mat.steelDark, root, [p[0], 4, p[1]], null, { flat: true }); mesh(rbox(0.9, 0.08, 0.26, 0.02, 1), mat.steelDark, root, [p[0] - 0.4, 8, p[1]], null, far); });
    /* the office: two glazed storeys with wooden fins */
    const of = P.hall('office'), ow = of.x1 - of.x0, od = of.z1 - of.z0, ox = (of.x0 + of.x1) / 2, oz = (of.z0 + of.z1) / 2;
    mesh(box(ow - 1.2, 7.0, od - 1.2), mat.white, root, [ox, 3.5, oz], null, far);
    [1.72, 5.5].forEach((y) => mesh(box(ow - 0.4, 3.3, od - 0.4), mat.glassOffice, root, [ox, y, oz], null, { cast: false, recv: false, flat: true, keep: true }));
    mesh(box(ow + 0.3, 0.4, od + 0.3), mat.white, root, [ox, 3.6, oz], null, flat); mesh(box(ow + 1.4, 0.45, od + 1.4), mat.roof, root, [ox, 7.38, oz], null, flat);
    /* seen from the canopy the fins close up into one block: the wood tone is paled with the wall's, so it does not read as amber */
    const WOODFAR = variant(mat.wood, { color: new T.Color(PAL.wood).lerp(new T.Color(PAL.wall), num('woodpale', 0.5)) }, 'wood seen from far');
    for (let fx = of.x0 + 0.2; fx <= of.x1 - 0.1; fx += 1.48) mesh(box(0.16, 7.1, 0.38), WOODFAR, root, [fx, 3.6, of.z1 + 0.08], null, { flat: true });
    for (let fz = of.z0 + 0.2; fz <= of.z1 - 0.1; fz += 1.48) mesh(box(0.38, 7.1, 0.16), WOODFAR, root, [of.x0 - 0.08, 3.6, fz], null, { flat: true });
    /* the east wing across the courtyard: pale panels over a darker foot, a parapet */
    [['changing', 0], ['carton', 0], ['cold', 0]].forEach((h) => { const r = P.hall(h[0]), len = r.z1 - r.z0, zc = (r.z0 + r.z1) / 2;
      mesh(box(10, r.h, len), mat.wall, root, [r.x0 + 5, r.h / 2, zc], null, { flat: true });
      mesh(box(0.1, 1.1, len), mat.warmGrey, root, [r.x0 - 0.05, 0.55, zc], null, flat); mesh(box(0.3, 0.3, len + 0.2), mat.warmGrey, root, [r.x0 + 0.05, r.h + 0.1, zc], null, flat);
      for (let z = r.z0 + 3; z < r.z1 - 1; z += 3) mesh(box(0.03, r.h - 1.2, 0.06), mat.warmGrey, root, [r.x0 - 0.02, r.h / 2 + 0.55, z], null, flat); });
    /* the sky: a pale day */
    const pic = ctex(2048, 1024, (g, w, h) => { const gr = g.createLinearGradient(0, 0, 0, h); gr.addColorStop(0, SKY[0]); gr.addColorStop(0.3, SKY[1]); gr.addColorStop(0.497, SKY[2]); gr.addColorStop(0.503, SKY[3]); gr.addColorStop(1, SKY[3]); g.fillStyle = gr; g.fillRect(0, 0, w, h);
      /* far away: a soft line of trees and low roofs on the flat land, in grey */
      let seed = 97; const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
      g.filter = 'blur(1.5px)'; g.fillStyle = 'rgba(150,154,152,.55)';
      for (let x = 0; x < w;) { const ww = 8 + rnd() * 34, hh = rnd() < 0.2 ? 0 : 3 + rnd() * 9; g.beginPath(); g.ellipse(x + ww / 2, h * 0.5, ww * 0.62, hh, 0, PI, 2 * PI); g.fill(); x += ww * 0.8; }
      g.fillStyle = 'rgba(176,178,174,.5)'; g.fillRect(0, h * 0.5 - 2.5, w, 4); g.filter = 'none'; });
    mesh(new T.SphereGeometry(430, 24, 16), new T.MeshBasicMaterial({ map: pic, side: T.BackSide, toneMapped: false, fog: false, depthWrite: false, name: 'sky' }), root, [XC, 0, 32], null, { cast: false, recv: false, keep: true });
  }

  /* ================= the station's screen: this file's own picture, in the kit's screen style =================
     set(v): v = { title, badge, tanker, arrived, rows: [{ name, time, value, result }], shown (how many rows carry
     their result), foot }. Every text is handed over; nothing here is a sample value. */
  function makeScreen() {
    const c = document.createElement('canvas'); c.width = 960; c.height = 600;
    const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.anisotropy = 16;
    const m = new T.MeshBasicMaterial({ map: t, name: 'screen', toneMapped: false, fog: false }); m.color.setScalar(0.86);
    function set(v) {
      v = v || {}; const g = c.getContext('2d'), w = c.width, h = c.height;
      g.textAlign = 'left'; g.textBaseline = 'middle'; g.fillStyle = '#12181d'; g.fillRect(0, 0, w, h); g.fillStyle = '#212c35'; g.fillRect(0, 0, w, 84);
      g.fillStyle = '#e9edf0'; g.font = '600 44px ' + FONT; g.fillText(v.title || '', 30, 44);
      if (v.badge) { g.font = '700 36px ' + FONT; const bw = Math.max(170, g.measureText(v.badge).width + 48); g.strokeStyle = '#e9edf0'; g.lineWidth = 4; g.strokeRect(w - 30 - bw, 17, bw, 52); g.textAlign = 'center'; g.fillText(v.badge, w - 30 - bw / 2, 45); g.textAlign = 'left'; }
      if (!v.rows) { g.fillStyle = '#8a959d'; g.font = '400 36px ' + FONT; g.fillText(v.empty || 'No tanker at this bay', 30, 150); t.needsUpdate = true; return; }
      g.fillStyle = K.AMBER; g.fillRect(30, 104, 9, 96);
      g.fillStyle = '#9aa5ad'; g.font = '400 28px ' + FONT; g.fillText('TANKER', 58, 120); g.fillStyle = '#ffffff'; g.font = '600 58px ' + FONT; g.fillText(v.tanker || '', 58, 170);
      g.textAlign = 'right'; g.fillStyle = '#9aa5ad'; g.font = '400 28px ' + FONT; g.fillText('ARRIVED', w - 32, 120); g.fillStyle = '#ffffff'; g.font = '600 58px ' + FONT; g.fillText(v.arrived || '', w - 32, 170); g.textAlign = 'left';
      v.rows.slice(0, 4).forEach((r, i) => { const y = 262 + 70 * i, on = i < v.shown;
        g.fillStyle = on ? '#ffffff' : '#5f6a72'; g.font = '600 40px ' + FONT; g.fillText(r.name, 30, y);
        if (on) { g.fillStyle = '#9aa5ad'; g.font = '400 30px ' + FONT; g.fillText(r.time, 340, y + 2); g.fillStyle = '#ffffff'; g.font = '600 44px ' + FONT; g.fillText(r.value, 470, y);
          g.textAlign = 'right'; g.font = '600 40px ' + FONT; g.fillText(r.result, w - 32, y); g.textAlign = 'left'; }
        else { g.fillStyle = '#5f6a72'; g.font = '600 40px ' + FONT; g.fillText('·  ·  ·', 470, y); }
        g.fillStyle = '#26313a'; g.fillRect(30, y + 34, w - 60, 2); });
      g.fillStyle = '#212c35'; g.fillRect(0, h - 66, w, 66); g.fillStyle = '#b4bdc4'; g.font = '400 28px ' + FONT; g.fillText(v.foot || '', 30, h - 32);
      t.needsUpdate = true;
    }
    set({ title: '' });
    return { material: m, set: set };
  }

  /* ================= the scene ================= */
  async function make(env) {
    const renderer = env.renderer, q = env.q, bm = P.machine(env.machine);
    if (!bm || bm.kind !== 'bay') throw new Error('The record names bay ' + env.machine + ', which plan.js does not hold.');
    const b = P.bayPosition(bm.bay), im = P.machine('INTAKE-' + bm.bay);
    if (!b || !im) throw new Error('plan.js holds no place for a tanker or no intake skid at ' + env.machine + '.');
    const run0 = env.S && env.S.run ? env.S.run : null, tankerId = run0 ? String(run0.tanker_id) : '';
    const scene = new T.Scene(); scene.background = new T.Color(SKY[2]); scene.fog = new T.Fog(new T.Color(SKY[2]), num('fog0', 120), num('fog1', 900));
    const camera = new T.PerspectiveCamera(32, innerWidth / innerHeight, 0.3, 900);
    root = new T.Group();
    /* the island the station stands on: between the lanes (bay 2) or along the laboratory's wall (bay 1) */
    const north = Math.min(0.95, im.z - Z0 - 0.02), isl = { x: XC, z: im.z + (0.95 - north) / 2, w: LX - 1.5, d: 0.95 + north };
    const edge = isl.z + isl.d / 2;                                                         /* the island's edge on the lane */
    const post = [b.x - num('hx', 7.45), edge - 0.24], o = { post: post, cab: [b.x - num('cx', 9.05), im.z + num('cz', 0.2)], cabRot: num('cr', -1.0),
      fix: new T.Vector3(post[0], 1.08, post[1] + 0.17), park: new T.Vector3(post[0] - 0.04, 1.06, post[1] - 0.5) };
    const H = buildCanopy(b, isl);
    const tk = tanker(b, tankerId);
    skid(im);
    const screen = station(b, isl, o);
    outside();
    const still = new T.Group(); scene.add(still); K.bake(root, still);
    /* the milk's pipes, merged on their own */
    const pipesG = new T.Group(), pipesStill = new T.Group(); root = pipesG; milkPipes(pipesG, b, isl, im, o); scene.add(pipesStill); K.bake(pipesG, pipesStill); root = null;
    const pipeMeshes = pipesStill.children.filter((x) => x.isMesh && /pipe/.test(x.material.name)); pipeMeshes.forEach((x) => { x.userData.base = x.material; });

    /* the hose: parked on its post until the tests are done, then onto the tanker's outlet (drawn) */
    const ribs = ctex(16, 4, (g, w, h) => { g.fillStyle = '#ffffff'; g.fillRect(0, 0, w, h); g.fillStyle = '#b9b9b9'; g.fillRect(0, 0, 5, h); g.fillStyle = '#dedede'; g.fillRect(5, 0, 3, h); }, { repeat: true }); ribs.repeat.set(70, 1);
    const HOSE = variant(mat.white, { roughness: 0.5, map: ribs }, 'hose'), AMBER_HOSE = variant(AMBER_PIPE, { map: ribs, emissiveMap: ribs }, 'hose'), HR = 0.04, F = o.fix, B = tk.outlet, PK = o.park;
    const REST = [F, new T.Vector3(F.x - 0.05, 0.8, F.z - 0.03), new T.Vector3(F.x - 0.45, 0.42, F.z - 0.1), new T.Vector3(F.x - 1.0, ISL + 0.065, (F.z + PK.z) / 2), new T.Vector3(PK.x - 0.42, 0.42, PK.z + 0.1), new T.Vector3(PK.x - 0.04, 0.8, PK.z + 0.02), PK];
    const ON = [F, new T.Vector3(F.x - 0.02, 0.8, F.z + 0.1), new T.Vector3(F.x - 0.25, 0.3, edge + 0.32), new T.Vector3((F.x + B.x) / 2 - 0.25, 0.062, (edge + B.z) / 2 + 0.15), new T.Vector3(B.x - 0.62, 0.36, B.z - 0.2), new T.Vector3(B.x - 0.3, 0.95, B.z - 0.01), B];
    const hose = new T.Mesh(new T.BufferGeometry(), HOSE); hose.castShadow = false; hose.receiveShadow = true; scene.add(hose);
    const endC = new T.Mesh(cyl(0.056, 0.11, 18), PIPE); endC.castShadow = false; scene.add(endC);
    const blot = L.contactShadow(0.34, 0.22, 0.75); scene.add(blot);
    const pts = REST.map((p) => p.clone()), UPV = new T.Vector3(0, 1, 0), tan = new T.Vector3();
    let hoseU = -1;
    function setHose(u) {
      if (u === hoseU) return; hoseU = u; const e = u * u * (3 - 2 * u), lift = Math.sin(PI * u) * 0.34;
      pts.forEach((p, i) => { p.lerpVectors(REST[i], ON[i], e); if (i > 3) p.y += lift * (i - 3) / 3; });
      const curve = new T.CatmullRomCurve3(pts, false, 'centripetal'); hose.geometry.dispose(); hose.geometry = new T.TubeGeometry(curve, 56, HR, 10, false);
      curve.getTangent(1, tan); endC.position.copy(pts[6]).addScaledVector(tan, -0.04); endC.quaternion.setFromUnitVectors(UPV, tan);
      blot.position.set(pts[3].x, pts[3].z > edge + 0.05 ? 0.012 : ISL + 0.012, pts[3].z); blot.visible = pts[3].z > edge + 0.05 || pts[3].z < edge - 0.1;
    }
    setHose(0);

    /* the camera: behind the tanker and a little to the island's side, at eye height, looking along the lane and out
       of the far end of the canopy. The stop of plan.js looks at bay 1 from outside; this one follows the record's bay. */
    const cq = (q.get('cam') || '').split(',').map(Number), d = cq.length >= 6 && cq.every(isFinite) ? cq : [-15.1, 1.7, -1.55, 0, 0.5, -0.95, 32];
    const stop = { pos: [b.x + d[0], d[1], b.z + d[2]], target: [b.x + d[3], d[4], b.z + d[5]], fov: d[6] || 32, near: 0.3, far: 900 };

    /* light: a pale day outside (one soft light with the shadow, drawn once: it gives the canopy's shade), the warm
       bounce, the canopy's lamps as weak pools, the hall picture for the steel */
    K.hemi(scene, num('hemi', 0.38));                                        /* picture pass: brighter and warmer, nearer the halls' light */
    const sun = new T.DirectionalLight(0xfff6ec, num('sun', 1.0)), sd = new T.Vector3(num('sx', -0.55), num('sy', 0.75), num('sz', 0.36)).normalize();
    sun.target.position.set(b.x - 2, 0, 33); sun.position.copy(sun.target.position).addScaledVector(sd, 90); sun.castShadow = true;
    { const s = sun.shadow, half = 27; s.mapSize.set(num('smap', 2048), num('smap', 2048)); s.camera.left = -half; s.camera.right = half; s.camera.top = half; s.camera.bottom = -half; s.camera.near = 30; s.camera.far = 170;
      s.bias = -0.0006; s.normalBias = 0.05; s.radius = num('soft', 5); s.blurSamples = 12; }
    scene.add(sun); scene.add(sun.target);
    K.spot(scene, [-55.5, LAMP_Y - 0.05, 29], num('key', 3.2), { shadow: true, target: [b.x - 8.2, 0.8, b.z - 0.9], angle: 0.9, pen: 0.9 });
    const LK = num('lampk', 0.6); [[-55.5, 36], [-47, 36], [-47, 29], [-38.5, 29]].forEach((l) => K.spot(scene, [l[0], LAMP_Y - 0.05, l[1]], LK));

    /* two people (drawn, not recorded): the driver at the outlet, a laboratory worker on her way in with the papers.
       Raw side: the models' coats are greyed, the caps stay white. */
    const man = [b.x + num('px', -6.85), b.z + num('pz', -1.5), num('pr', -0.8)], woman = [b.x + num('wx', 5.2), b.z + num('wz', -9.9), num('wr', 1.57)];
    const castList = q.get('people') === '0' ? [] : [['man', q.get('pose') || 'm_idle_neutral_01', man[0], man[1], man[2], 1.82], ['woman', 'f_idle_neutral_01', woman[0], woman[1], woman[2], 1.7]];
    const [, environment, folk] = await Promise.all([L.ready(), K.environment(renderer, scene, { intensity: num('env', 0.6) }),
      castList.length ? K.people(scene, castList).catch((e) => { console.warn('people not shown: ' + (e && e.message || e)); return []; }) : Promise.resolve([])]);
    K.rawCoat(folk);

    /* soft darks where things stand (the lamps' own shadow is wide and pale) */
    const blots = [blot]; const dark = (x, y, z, rx, rz, k) => { const m = L.contactShadow(rx, rz, k); m.position.set(x, y + 0.013, z); scene.add(m); blots.push(m); };
    [-5.0, -6.3, -7.6].forEach((x) => [-1.02, 1.02].forEach((z) => dark(b.x + x, 0, b.z + z, 0.5, 0.34, 0.9))); dark(b.x - 6.4, 0, b.z, 2.6, 1.25, 0.8);
    dark(o.cab[0], ISL, o.cab[1], 0.75, 0.5, 0.8); dark(post[0], ISL, post[1] - 0.14, 0.3, 0.3, 0.8); dark(im.x, ISL, im.z, 2.3, 0.8, 0.7);
    H.uniforms.uReflK.value = num('refl', 0.45);
    const copy = K.floorCopy({ renderer: renderer, scene: scene, camera: camera, floor: H.floor, uniforms: H.uniforms, hide: folk.filter((x) => x.isMesh).concat(blots) });

    /* ---------- what the records say, and the drawn pace ---------- */
    const PACE = num('pace', 1.15), T0 = 1.0, HOSE_S = 1.5;
    let run = null, tests = [], allPassed = false, t = 0, playing = false, TH = Infinity, END = 0, lastKey = '';
    const atQ = q.get('at'), fixed = atQ == null ? null : atQ === 'end' ? Infinity : parseFloat(atQ);
    function state(tt) {
      const n = tests.length, shown = tt < T0 ? 0 : Math.min(n, Math.floor((tt - T0) / PACE) + 1), done = n > 0 && tt >= T0 + (n - 1) * PACE + 0.55;
      const u = Math.min(1, Math.max(0, (tt - TH) / HOSE_S));
      return { shown: shown, done: done, u: u, flowing: tt >= TH + HOSE_S + 0.25 };
    }
    function apply(tt) {
      const s = state(tt), key = s.shown + '|' + s.done + '|' + s.flowing + '|' + (s.u > 0);
      if (key !== lastKey) { lastKey = key;
        if (!run) screen.set({ title: 'BAY ' + bm.bay + '   Intake tests' });
        else screen.set({ title: 'BAY ' + run.bay + '   Intake tests', badge: s.done ? (allPassed ? 'PASS' : 'NOT PASSED') : null, tanker: String(run.tanker_id), arrived: hhmm(run.t_arrive), shown: s.shown,
          rows: tests.map((x) => ({ name: cap(x.test), time: hhmm(x.t_tested), value: x.value != null ? x.value + (x.unit ? ' ' + x.unit : '') : '', result: String(x.result) })),
          foot: !s.done ? 'Test ' + s.shown + ' of ' + tests.length + '  ·  hose locked' : (allPassed ? 'Unloading released' : 'Hose stays locked') + '  ·  Record ' + run.run_id });
        hose.material = s.flowing ? AMBER_HOSE : HOSE; pipeMeshes.forEach((x) => { x.material = s.flowing ? AMBER_PIPE : x.userData.base; });
      }
      setHose(s.u); me.now = s;
    }

    Object.assign(me, { machine: bm.id, scene: scene, camera: camera, stop: stop, environment: environment, sun: sun, lampFace: H.lampFace });
    return { scene: scene, camera: camera, stop: stop,
      anchor: [tk.sample.x, tk.sample.y, tk.sample.z],                          /* where the card's line ends: the sample point on the tanker's rear */
      show: function (step, S) {                                               /* one step only: 4, the intake tests of the tanker run */
        run = S && S.run ? S.run : null;
        tests = run && run.intake_tests ? run.intake_tests.slice().sort((x, y) => (x.t_tested < y.t_tested ? -1 : x.t_tested > y.t_tested ? 1 : 0)) : [];
        allPassed = run ? (run.intake_tests_all_passed != null ? run.intake_tests_all_passed === true : tests.length > 0 && tests.every((x) => OK.indexOf(x.result) >= 0)) : false;
        const last = T0 + Math.max(0, tests.length - 1) * PACE;
        TH = allPassed ? last + 1.3 : Infinity; END = allPassed ? TH + HOSE_S + 0.3 : last + 0.6;
        lastKey = ''; t = fixed != null ? Math.min(fixed, END) : STILL ? END : 0; playing = fixed == null && !STILL; apply(t);
        if (D.stops.redraw) D.stops.redraw();
      },
      frame: function (dt) { if (!playing) return false; t += dt; if (t >= END) { t = END; playing = false; } apply(t); return true; },
      figures: function () {
        if (!run) return null; const s = state(t);
        return { machine: bm.id, bay: run.bay, run_id: run.run_id, tanker_id: run.tanker_id, t_arrive: run.t_arrive,
          tests: tests.map((x) => ({ test: x.test, value: x.value, unit: x.unit, result: x.result, t_tested: x.t_tested })),
          rows_shown: s.shown, all_passed: allPassed, badge: s.done ? (allPassed ? 'PASS' : 'NOT PASSED') : null, hose: s.u >= 1 ? 'on' : s.u > 0 ? 'going on' : 'parked', amber: s.flowing };
      },
      resize: function () { copy.draw(); },
      dispose: function () { copy.dispose(); hose.geometry.dispose(); } };
  }

  /* this scene's own page: the reads decide the bay and fill the screen and the card */
  async function alone(q) {
    const RUN = q.get('tanker_run') || 'T-1031/2026-09-19/1', AS_OF = q.get('as_of') || (RUN.split('/')[1] || '2026-09-19') + 'T23:59';
    const [mv, lab] = await Promise.all([R.get('moves', { as_of: AS_OF }), R.get('lab', { as_of: AS_OF })]);
    const row = (mv.tanker_runs || []).filter((r) => r.run_id === RUN)[0];
    if (!row) throw new Error('The read "moves" at ' + AS_OF + ' holds no tanker run ' + RUN + '.');
    const tests = (lab.intake_tests || []).filter((x) => x.run_id === RUN).sort((x, y) => (x.t_tested < y.t_tested ? -1 : x.t_tested > y.t_tested ? 1 : 0));
    if (!tests.length) throw new Error('The read "lab" at ' + AS_OF + ' holds no intake test of tanker run ' + RUN + '.');
    const all = tests.every((x) => OK.indexOf(x.result) >= 0), done = tests[tests.length - 1].t_tested;
    const run = Object.assign({}, row, { intake_tests: tests, intake_tests_all_passed: all });
    Object.assign(me, { run: run, asOf: AS_OF });
    return { machine: 'BAY-' + row.bay, step: q.get('step') ? { id: q.get('step') } : null, S: { run: run, testsDone: done },
      state: { machine: 'BAY-' + row.bay, run_id: row.run_id, tanker_id: row.tanker_id, bay: row.bay, t_arrive: row.t_arrive,
        tests: tests.map((x) => ({ test: x.test, value: x.value, unit: x.unit, result: x.result, t_tested: x.t_tested })), all_passed: all,
        source: 'records', reads: R.count, read: R.log.slice(-2),
        drawn: ['canopy, yard and buildings', 'tanker shape', 'daylight', 'people', 'sampling things', 'pace of the tests', 'hose', 'amber in the hose and pipes', 'the words hose locked and unloading released'] },
      card: { kicker: 'Intake tests · tanker ' + row.tanker_id, value: tests.length + ' tests', pass: all, sub: 'In their recorded order; they release the unloading.',
        rows: tests.map((x) => [x.test + ' · ' + hhmm(x.t_tested), (x.value != null ? x.value + (x.unit ? ' ' + x.unit : '') + ' · ' : '') + x.result]),
        record: row.run_id, time: done, source: 'records', side: q.get('side') === 'left' ? 'left' : 'right' } };
  }

  D.stops.register('reception', { make: make, alone: alone });
})();
