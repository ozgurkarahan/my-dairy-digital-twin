/* The cut-away model of the new dairy (task 1B, issue 221): the page's own script.
   Classic script; uses plan.js, look.js, cards.js, reads.js (changes none) and model-kit.js, model-site.js,
   model-plant.js. Everything of this page hangs on DAIRY.model.

   Address:  model.html?run=demo-A&as_of=2026-11-01T15:00   the clock time whose records are shown
             &tour=1        one slow glide of about 20 seconds (reception and silos, the cheese wing, cold store, dock)
             &film=1        the glide stands on its opening view and is stepped by tools/dairy3d_film.py --stepped
             &spin=1        draw every frame (for the frame-rate tool)
             &tour_u=0.5    one still of the glide (0 = start, 1 = end); &ui=0 hides the page elements
             &cam=az,el,dist,tx,tz,fov   another still camera (degrees and metres), for trying a picture
   Signals:  window.__ready, window.__error, window.__info = {triangles, calls},
             window.__state = the figures shown, for a checker to compare with the reads.

   FROM THE RECORDS (read once per clock time, never per frame):
     silos         level and current lot of each silo (the level is CALCULATED by the server; the capacity of
                   200,000 L is an assumption of plan.js and is named as one on the panel)
     cold-pallets  every pallet in its recorded bin; the pallets of the followed lot in amber
     dairy         running pasteurisers, making vats, running lines; ripening tonnes (calculated)
   DRAWN, NOT RECORDED: the amber line, every vehicle, hedges and trees, the cooling units, the shapes of
   all machines, which ripening places are filled (the number of pallets is worked out from the tonnes). */
(function () {
  'use strict';
  var T = window.THREE, D = window.DAIRY, P = D.plan, L = D.look, C = D.cards, M = D.model, PI = Math.PI;
  var q = new URLSearchParams(window.location.search);
  var HERO = q.get('lot') || 'L263053A';
  var st = M.st = { renderer: null, scene: null, camera: null, canvas: null, live: null, panels: {}, dirty: true, tour: null };

  function fail(e) { window.__error = String((e && e.stack) || e); var d = document.createElement('div'); d.className = 'dairy-error'; d.textContent = 'The model could not be drawn: ' + String((e && e.message) || e); document.body.appendChild(d); }

  /* ---------- camera ---------- */
  var VIEW = { az: 15, el: 38.5, dist: 338, tx: -8.5, tz: -8, fov: 20.5 };       // this page's own still camera (the base's stop 'model' leaves much road below)
  function stillCamera(cam) {
    var v = Object.assign({}, VIEW), o = (q.get('cam') || '').split(',').map(Number);
    ['az', 'el', 'dist', 'tx', 'tz', 'fov'].forEach(function (k, i) { if (isFinite(o[i]) && q.get('cam') && String(q.get('cam')).split(',')[i] !== '') v[k] = o[i]; });
    var az = v.az * PI / 180, el = v.el * PI / 180;
    if (q.get('stop') === 'base') return L.applyStop(cam, P.stops.model, cam.aspect);
    return L.applyStop(cam, { pos: [v.tx + v.dist * Math.sin(az) * Math.cos(el), v.dist * Math.sin(el), v.tz + v.dist * Math.cos(az) * Math.cos(el)], target: [v.tx, 0, v.tz], fov: v.fov, near: 20, far: 900 }, cam.aspect);
  }
  /* the glide: positions and what the camera looks at, from reception and the silos along the cheese wing to the cold store and the dock */
  var TOUR = { seconds: +(q.get('tour_s') || 18), hold: 2.5, fov: 27,
    pos: [[-88, 46, 104], [-58, 54, 74], [-14, 60, 56], [34, 60, 58], [78, 52, 84], [104, 44, 92]],
    look: [[-54, 5, 14], [-45, 3, -10], [-10, 2, -22], [32, 3, -14], [40, 2, 12], [46, 2, 24]] };
  function tourFrame(cam, u) {
    var e = u * u * (3 - 2 * u), t = 0.04 + 0.92 * (0.35 * u + 0.65 * e);
    var p = st.tour.pos.getPoint(t), l = st.tour.look.getPoint(t);
    cam.fov = TOUR.fov; cam.near = 4; cam.far = 900; cam.position.copy(p); cam.lookAt(l); cam.updateProjectionMatrix(); cam.updateMatrixWorld();
  }

  /* ---------- still pieces made here: soft dark patches under machines, the amber line ---------- */
  function blotMesh() {
    var c = document.createElement('canvas'); c.width = c.height = 128; var g = c.getContext('2d'), img = g.createImageData(128, 128), sm = M.smooth;
    for (var y = 0; y < 128; y++) for (var x = 0; x < 128; x++) { var u = Math.min(x, 127 - x) / 127, v = Math.min(y, 127 - y) / 127, a = sm(0, 0.3, u) * sm(0, 0.3, v), i = (y * 128 + x) * 4; img.data[i] = 34; img.data[i + 1] = 27; img.data[i + 2] = 20; img.data[i + 3] = Math.round(255 * a); }
    g.putImageData(img, 0, 0);
    var tex = new T.CanvasTexture(c); tex.colorSpace = T.SRGBColorSpace;
    var geos = M.blots.map(function (b) { var pg = new T.PlaneGeometry(b[2], b[3]); pg.rotateX(-PI / 2); pg.translate(b[0], 0.012, b[1]); return pg; });
    var mesh = new T.Mesh(T.BufferGeometryUtils.mergeGeometries(geos, false), new T.MeshBasicMaterial({ map: tex, transparent: true, opacity: 0.42, depthWrite: false, toneMapped: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }));
    mesh.name = 'soft dark patches under machines'; mesh.renderOrder = 0.5; mesh.matrixAutoUpdate = false;
    return mesh;
  }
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
  /* the product's way through the plant. Drawn: no record holds a path. It starts on plan.paths (the tanker's
     lane to bay 1) and ends at a dock door; in between it passes the stations in the order of the process. */
  function thread() {
    var Y = 0.45, s3 = P.machine('SILO-3'), p2 = P.machine('PAST-2'), ln = P.lines['LN-3'], dd = P.dockDoor(2), F = P.aisle('F');
    var main = P.paths.tankerIn[1].concat([[-47, 27.3], [-57, 27.3], [-57, s3.z], [-53.2, s3.z], [-53.2, p2.z], [-44, p2.z], [-44, -16.5], [-24.9, -16.5], [-24.9, -29.5], [19, -29.5], [19, -11.55],
      [48, -11.55], [48, -8.7], [ln.x + 1.4, -8.7], [ln.x + 1.4, 11.2], [55.4, 11.2], [55.4, dd.z], [dd.trailer.x - 1.5, dd.z]]);
    var spur = [[55.4, 14.6], [55.4, (F.lane.z0 + F.lane.z1) / 2], [36, (F.lane.z0 + F.lane.z1) / 2]];
    var g = new T.Group(); g.name = 'amber line (drawn)';
    [[main, 1500], [spur, 200]].forEach(function (t) { var tube = new T.Mesh(new T.TubeGeometry(rounded(t[0], Y, 1.4), t[1], 0.27, 8, false), L.mat.amber); tube.castShadow = false; g.add(tube); });
    var dot = new T.CylinderGeometry(0.95, 0.95, 0.14, 28), dots = [[-47, 29], [-57, s3.z], [-53.2, p2.z], [-44, -16.5], [-10, -29.5], [11, -29.5], [34, -11.55], [ln.x + 1.4, -4], [ln.x + 1.4, 11.2], [36, (F.lane.z0 + F.lane.z1) / 2], [57.5, dd.z]];
    var im = new T.InstancedMesh(dot, L.mat.amber, dots.length), o = new T.Object3D(); dots.forEach(function (d, i) { o.position.set(d[0], Y + 0.08, d[1]); o.updateMatrix(); im.setMatrixAt(i, o.matrix); }); g.add(im);
    return g;
  }

  /* ---------- the records at the clock time ---------- */
  function running(rows, asOf) { return (rows || []).filter(function (r) { return r.t_start && r.t_start <= asOf && (!r.t_end || r.t_end > asOf); }); }
  function read(asOf) {
    var p = asOf ? { as_of: asOf } : {};
    return Promise.all([D.reads.envelope('silos', p), D.reads.envelope('cold-pallets', p), D.reads.envelope('dairy', p)]).then(function (r) {
      return { as_of: r[0].as_of, cursor: r[0].cursor, run: r[0].run, silos: r[0].data, cold: r[1].data, dairy: r[2].data };
    });
  }

  var lit = null;
  function litMat() { return lit || (lit = new T.MeshBasicMaterial({ color: L.palette.white, toneMapped: false, name: 'lit mark (the white of the palette, not lit by the scene)' })); }
  function frame(x, z, w, d, mat, t) {      // a flat outline on the floor round a machine
    var g = [], a = function (bw, bd, bx, bz) { var b = new T.BoxGeometry(bw, 0.06, bd); b.translate(bx, 0.045, bz); g.push(b); };
    a(w + t, t, x, z - d / 2); a(w + t, t, x, z + d / 2); a(t, d - t, x - w / 2, z); a(t, d - t, x + w / 2, z);
    var mesh = new T.Mesh(T.BufferGeometryUtils.mergeGeometries(g, false), mat); mesh.castShadow = false; return mesh;
  }
  function instances(geo, mat, list, place, cast) {
    var im = new T.InstancedMesh(geo, mat, Math.max(1, list.length)), o = new T.Object3D();
    list.forEach(function (it, i) { place(o, it, i); o.updateMatrix(); im.setMatrixAt(i, o.matrix); });
    im.count = list.length; im.castShadow = cast !== false; im.receiveShadow = !mat.isMeshBasicMaterial; im.instanceMatrix.needsUpdate = true;
    return im;
  }

  /* draw everything the records drive, and fill window.__state with the figures shown */
  function applyLive(rec) {
    if (st.live) { st.scene.remove(st.live); st.live.traverse(function (o) { if (o.geometry) o.geometry.dispose(); }); }
    var g = st.live = new T.Group(); g.name = 'from the records at ' + rec.as_of; st.scene.add(g);
    var asOf = rec.as_of, m = L.mat, state = { run: rec.run, as_of: asOf, cursor: rec.cursor, followed_lot: HERO };

    /* silos: the white level on each silo's gauge strip */
    var G = M.gauge, cap = P.silo.capacityLitres;
    state.silos = (rec.silos.silos || []).map(function (s) {
      var pm = P.machine(s.silo_id), litres = +s.level_litres || 0, share = Math.max(0, Math.min(1, litres / cap));
      if (pm && share > 0) { var h = Math.max(0.12, share * G.h), fill = new T.Mesh(new T.CylinderGeometry(G.r, G.r, h, 8, 1, true, G.theta - G.arc / 2, G.arc), litMat()); fill.position.set(pm.x, G.y0 + h / 2, pm.z); fill.castShadow = false; g.add(fill); }
      return { silo_id: s.silo_id, level_litres: litres, level_basis: s.level_basis, silo_lot_id: s.silo_lot_id || null, share_of_assumed_capacity: Math.round(share * 1000) / 1000 };
    });
    state.silo_capacity_litres_assumed = cap;
    state.silo_total_litres = state.silos.reduce(function (a, s) { return a + s.level_litres; }, 0);

    /* cold store: every pallet in its recorded bin */
    var cp = P.cold.pallet, pale = [], hero = [], held = [], noBin = 0, byAisle = {};
    (rec.cold.pallets || []).forEach(function (p) {
      var b = P.binPosition(p.aisle, p.bay, p.level) || (function (x) { return x ? P.binPosition(x.aisle, x.bay, x.level) : null; })(P.parseBin(p.bin));
      if (!b) { noBin += 1; return; }
      byAisle[p.aisle] = (byAisle[p.aisle] || 0) + 1;
      (p.lot_id === HERO ? hero : pale).push(b);
      if (p.stock_type && p.stock_type !== 'unrestricted') held.push(b);
    });
    var pg = new T.BoxGeometry(cp.along - 0.06, cp.h - 0.04, cp.deep - 0.08), put = function (o, b) { o.position.set(b.x, b.y, b.z); };
    if (pale.length) g.add(instances(pg, m.palletPale, pale, put));
    if (hero.length) g.add(instances(pg, m.palletAmber, hero, put));
    if (held.length) g.add(instances(new T.BoxGeometry(cp.along - 0.02, 0.34, cp.deep - 0.04), m.holdBand, held, put, false));
    state.pallets = (rec.cold.pallets || []).length; state.pallets_count_read = rec.cold.count; state.hero_pallets = hero.length; state.held_pallets = rec.cold.held; state.pallets_by_aisle = byAisle; state.pallets_without_bin = noBin; state.cold_lots = rec.cold.lots;

    /* ripening: the tonnes are calculated by the server; the number of pallet places filled follows from them */
    var rip = rec.dairy.ripening || {}, nRip = rip.kg == null ? 0 : P.ripeningPalletsFor(rip.kg), rp = P.ripening.pallet, places = [];
    for (var i = 0; i < nRip; i++) places.push(P.ripeningPosition(i));
    if (places.length) {
      var rim = instances(new T.BoxGeometry(rp.w - 0.05, rp.h - 0.08, rp.d - 0.06), m.cheese, places, function (o, b) { o.position.set(b.x, b.y, b.z); }), col = new T.Color(), seed = 3;
      for (var j = 0; j < places.length; j++) { seed = (seed * 16807) % 2147483647; var v = 0.84 + 0.16 * (seed / 2147483647); rim.setColorAt(j, col.setRGB(v, v, v)); }
      g.add(rim);
    }
    state.ripening = { kg: rip.kg == null ? null : rip.kg, make_lots: rip.make_lots == null ? null : rip.make_lots, basis: rip.basis || null, pallet_places_drawn: nRip, pallet_places: P.ripening.places };

    /* running machines: a quiet lit mark; the line running the followed lot gets the amber mark */
    var past = running(rec.dairy.pasteurisation, asOf), vats = running(rec.dairy.make_orders, asOf), runs = running(rec.dairy.pack_runs, asOf);
    past.forEach(function (r) { var pm = P.machine(r.pasteuriser_id); if (!pm) return; g.add(frame(pm.x, pm.z, pm.w + 1.0, pm.d + 1.0, litMat(), 0.26)); var b = new T.Mesh(new T.SphereGeometry(0.3, 14, 10), litMat()); b.position.set(pm.x - 1.1, 2.42, pm.z - 2.66); g.add(b); });
    var ring = new T.TorusGeometry(P.vat.diameter / 2 + 0.07, 0.11, 8, 44);
    vats.forEach(function (r) { var pm = P.machine(r.vat_id); if (!pm) return; [-0.63, 0.63].forEach(function (dz) { var t = new T.Mesh(ring, litMat()); t.position.set(pm.x, 0.9 + P.vat.diameter / 2, pm.z + dz); t.castShadow = false; g.add(t); }); });
    var heroLine = null;
    runs.forEach(function (r) { var ln = P.lines[r.line_id]; if (!ln) return; var isHero = r.lot_id === HERO; if (isHero) heroLine = r; g.add(frame(ln.x, (ln.z0 + ln.z1) / 2 + 0.2, 3.3, ln.z1 - ln.z0 + 0.2, isHero ? m.amber : litMat(), isHero ? 0.36 : 0.22)); });
    state.running = { pasteurisers: past.map(function (r) { return { pasteuriser_id: r.pasteuriser_id, make_lot_id: r.make_lot_id, vat_id: r.vat_id, t_start: r.t_start }; }),
      vats: vats.map(function (r) { return { vat_id: r.vat_id, make_lot_id: r.make_lot_id, litres: r.litres, t_start: r.t_start }; }),
      lines: runs.map(function (r) { return { line_id: r.line_id, lot_id: r.lot_id, slicer_id: r.slicer_id, t_start: r.t_start, packs_so_far: r.packs_so_far ? r.packs_so_far.qty : null, packs_basis: r.packs_so_far ? r.packs_so_far.basis : null }; }),
      followed_line: heroLine ? heroLine.line_id : null };
    state.packs_today = rec.dairy.packs_today ? { qty: rec.dairy.packs_today.qty, basis: rec.dairy.packs_today.basis } : null;
    state.reads = D.reads.count;

    panels(rec, state, { hero: hero, heroLine: heroLine, heroRows: (rec.cold.pallets || []).filter(function (p) { return p.lot_id === HERO; }) });
    window.__state = state;
    L.redrawShadows(st.renderer); st.dirty = true;
    return state;
  }

  /* ---------- the page elements: clock, station panels, the one card, the standing line ---------- */
  function setPanel(key, fields) {
    var p = st.panels[key];
    if (!p) { p = st.panels[key] = C.panel(fields); var s = p.el.querySelector('.s'); if (s) { s.style.whiteSpace = 'pre'; s.style.fontVariantNumeric = 'tabular-nums'; s.style.lineHeight = '1.28'; } }
    else p.set(fields);
    return p;
  }
  function panels(rec, s, x) {
    var num = C.num, when = C.when, R = s.running;
    var clock = C.headline(null, 'Twin clock: ' + when(s.as_of)); clock.style.left = 'calc(48 * var(--u))'; clock.style.top = 'calc(24 * var(--u))'; clock.style.transform = 'none';   // this page's place for it: top left, clear of the model
    var holding = s.silos.filter(function (v) { return v.level_litres > 0; }), fullest = s.silos.slice().sort(function (a, b) { return b.level_litres - a.level_litres; })[0], empty = s.silos.filter(function (v) { return !(v.level_litres > 0); });
    setPanel('silos', { title: 'Raw milk silos', value: num(s.silo_total_litres), unit: 'L, calculated',
      sub: holding.length + ' of ' + s.silos.length + ' silos hold milk' + (fullest && fullest.level_litres > 0 ? '\nfullest ' + fullest.silo_id + ', ' + num(fullest.level_litres) + ' L' : '') + (empty.length ? '\nempty ' + empty.map(function (v) { return v.silo_id; }).join(', ') : '') + '\ncapacity ' + num(s.silo_capacity_litres_assumed) + ' L each (assumed)', point: [-93, 0, 12] });
    setPanel('past', { title: 'Pasteurisers', value: R.pasteurisers.length + ' of ' + (rec.dairy.pasteurisers || []).length, unit: 'running',
      sub: R.pasteurisers.length ? R.pasteurisers.map(function (r) { return r.pasteuriser_id + ' ' + r.make_lot_id; }).join('\n') : 'none running at this time', point: [-25, 0, 12] });
    setPanel('vats', { title: 'Cheese vats', value: R.vats.length + ' of ' + (rec.dairy.vats || []).length, unit: 'making',
      sub: R.vats.length ? R.vats.map(function (r) { return r.vat_id; }).join(', ') : 'none making at this time', point: [-43, H('vats') + 0.6, -40] });
    var byLine = R.lines.slice().sort(function (a, b) { return a.line_id < b.line_id ? -1 : 1; });
    setPanel('lines', { title: 'Lines', value: R.lines.length + ' of ' + Object.keys(P.lines).length, unit: 'running', tone: R.followed_line ? 'amber' : null,
      sub: byLine.length ? (byLine.length > 1 ? 'lots ' + byLine[0].lot_id + ' to ' + byLine[byLine.length - 1].lot_id : byLine[0].line_id + ' lot ' + byLine[0].lot_id) + (R.followed_line ? '\n' + R.followed_line + ' runs lot ' + HERO : '') : 'none running at this time', point: [80, 0, 3] });
    setPanel('cold', { title: 'Cold store', value: num(s.pallets), unit: 'pallets', tone: s.hero_pallets ? 'amber' : null,
      sub: s.pallets ? s.cold_lots + ' lots · ' + s.held_pallets + ' on hold' + (s.hero_pallets ? '\n' + s.hero_pallets + ' of lot ' + HERO : '') : 'no pallet in store at this time', point: [19.5, 0, 57] });
    /* the one card: the followed lot where the records hold it at this time */
    var rows = x.heroRows;
    if (rows.length) {
      var aisles = rows.map(function (p) { return p.aisle; }).filter(function (a, i, l) { return l.indexOf(a) === i; }).sort(), cx = 0, cy = 0, cz = 0;
      x.hero.forEach(function (b) { cx += b.x; cy = Math.max(cy, b.y); cz += b.z; });
      C.card({ kicker: 'Cold store · aisle ' + aisles.join(', ') + ' · lot ' + HERO, value: rows.length, unit: 'pallets', side: 'right',
        sub: num(rows.reduce(function (a, p) { return a + (+p.packs || 0); }, 0)) + ' packs, sliced on ' + rows[0].line_id + ' in hall ' + rows[0].hall,
        rows: [['Bins', rows[0].bin + ' to ' + rows[rows.length - 1].bin], ['Put away', when(rows.reduce(function (a, p) { return p.t_put_away > a ? p.t_put_away : a; }, ''))]],
        record: rows[0].source_record_id + ' to ' + rows[rows.length - 1].source_record_id, time: s.as_of, source: 'records', anchor: [cx / x.hero.length, cy + 0.7, cz / x.hero.length] });
    } else if (x.heroLine) {
      var r = x.heroLine, ps = r.packs_so_far || {};
      C.card({ kicker: 'Line ' + r.line_id.slice(3) + ' · ' + r.slicer_id + ' · lot ' + HERO, value: num(ps.qty), unit: 'packs so far', side: 'right', sub: 'Running since ' + when(r.t_start) + ', ' + num(r.rate_per_h) + ' packs an hour',
        rows: [['Make lots', (r.make_lots || []).map(function (v) { return v.make_lot_id; }).join(', ')], ['Stops', String((r.stops || []).length)]], record: r.source_record_id, time: s.as_of, source: ps.basis === 'calculated' ? 'calculated' : 'records', note: ps.basis === 'calculated' ? 'recorded rate x minutes run' : null, anchor: P.anchor(r.slicer_id) });
    } else {
      var top = s.silos.slice().sort(function (a, b) { return b.level_litres - a.level_litres; })[0];
      if (top) C.card({ kicker: 'Raw milk silo · ' + top.silo_id, value: num(top.level_litres), unit: 'L of ' + num(s.silo_capacity_litres_assumed) + ' L (assumed capacity)', side: 'right', tone: 'plain', sub: top.silo_lot_id ? 'Silo lot ' + top.silo_lot_id : 'empty', time: s.as_of, source: 'calculated', note: 'receipts less draws recorded by this time', anchor: P.anchor(top.silo_id) });
    }
    C.standing();
    if (q.get('ui') === '0') document.querySelector('.dairy-layer').style.display = 'none';   // the bare picture, for looking at the model
  }
  function H(id) { return P.hall(id).h; }

  /* cards.update draws the card's thin line from the middle of the card's edge; on this page it starts at the
     card's bottom-left corner instead, so that it crosses as little of the ripening racks as possible */
  function cardsUpdate(cam, canvas) {
    C.update(cam, canvas);
    var card = document.querySelector('.dairy-card'), line = document.querySelector('svg.dairy-anchor line');
    if (card && line) { var r = card.getBoundingClientRect(); line.setAttribute('x1', r.left + 6); line.setAttribute('y1', r.bottom - 6); }
  }

  /* ---------- drawing ---------- */
  function draw() {
    st.renderer.render(st.scene, st.camera);
    window.__info = { triangles: st.renderer.info.render.triangles, calls: st.renderer.info.render.calls };
    st.dirty = false;
  }
  function size() {
    st.renderer.setSize(window.innerWidth, window.innerHeight, false); st.camera.aspect = window.innerWidth / window.innerHeight;
    if (!st.touring) stillCamera(st.camera); st.camera.updateProjectionMatrix(); cardsUpdate(st.camera, st.canvas); st.dirty = true;
  }

  function start() {
    var canvas = st.canvas = document.getElementById('dairy-model'), renderer = st.renderer = L.makeRenderer(canvas);
    var scene = st.scene = new T.Scene(); scene.background = new T.Color(L.background);
    var cam = st.camera = new T.PerspectiveCamera(20, window.innerWidth / window.innerHeight, 20, 900);
    L.keyLight(scene, { bounds: P.site.plate });
    var k = new M.Kit(); M.buildSite(k, scene); M.buildPlant(k); M.still = k.build(scene); M.stillTriangles = Math.round(k.triangles);
    scene.add(blotMesh()); scene.add(thread());
    stillCamera(cam); if (M.cutaway) M.cutaway(cam);                      // wave 2: the walls between this camera and the floors are switched off (model-kit.js)
    var spin = q.get('spin') === '1', film = q.get('film') === '1', tour = q.get('tour') === '1' && !film, tourStill = film ? null : q.get('tour_u');      // tour_u=0..1: one still of the glide, for checking it
    if (tour || film || tourStill != null) st.tour = { pos: new T.CatmullRomCurve3(TOUR.pos.map(function (p) { return new T.Vector3(p[0], p[1], p[2]); }), false, 'catmullrom', 0.5), look: new T.CatmullRomCurve3(TOUR.look.map(function (p) { return new T.Vector3(p[0], p[1], p[2]); }), false, 'catmullrom', 0.5) };
    window.addEventListener('resize', size);

    return Promise.all([L.ready(), L.loadEnvironment(renderer, scene, 'studio', q.get('env') ? { intensity: +q.get('env') } : {}), read(q.get('as_of'))]).then(function (r) {
      M.environment = r[1];
      applyLive(r[2]);
      if (tour || film || tourStill != null) { st.touring = true; if (tourStill != null) C.clearCard();
        tourFrame(cam, tourStill != null ? Math.min(1, Math.max(0, +tourStill)) : 0); }
      cardsUpdate(cam, canvas); draw();
      return new Promise(function (done) { requestAnimationFrame(function () { draw(); requestAnimationFrame(function () { cardsUpdate(cam, canvas); draw(); done(); }); }); });
    }).then(function () {
      window.__ready = true;
      var t0 = null;
      (function loop(t) {
        if (tour && !window.__tourDone) {
          if (t0 == null) t0 = t;
          if (M.filmFrame((t - t0) / 1000)) window.__tourDone = true;
        } else if (spin || st.dirty) draw();
        requestAnimationFrame(loop);
      })(performance.now());
    });
  }

  /* the glide at second 'sec' of the film: the opening view is held for TOUR.hold seconds with the one card,
     then the card goes and the camera glides for TOUR.seconds. Returns true when the glide is over.
     The page plays it by the clock (tour=1); the film tool can also step it frame by frame. */
  M.filmFrame = window.__filmFrame = function (sec) {
    if (!st.tour) return true;
    var u = Math.min(1, Math.max(0, (sec - TOUR.hold) / TOUR.seconds));
    if (sec > TOUR.hold && !st.cardGone) { C.clearCard(); st.cardGone = true; }
    tourFrame(st.camera, u); cardsUpdate(st.camera, st.canvas); draw();
    return u >= 1;
  };
  M.filmLength = function () { return TOUR.hold + TOUR.seconds + 0.6; }; window.__filmLength = M.filmLength();

  /* for wave 2 (the playing clock): read another clock time and redraw what the records drive */
  M.setClock = function (asOf) { return read(asOf).then(applyLive).then(function (s) { cardsUpdate(st.camera, st.canvas); return s; }); };
  M.applyLive = applyLive; M.view = VIEW; M.tourPath = TOUR;

  try { start().catch(fail); } catch (e) { fail(e); }
})();
