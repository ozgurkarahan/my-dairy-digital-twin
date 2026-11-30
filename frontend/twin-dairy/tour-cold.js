/* The new 3D dairy, wave 3, task 3D (issue 253): steps 10, 11 and A3 of the guided journey on the live model.
   The cold store readable in two seconds (plan, section 6) and the dock. Classic script, sets DAIRY.tourCold.
   Doors: DAIRY.tourCold.show(step, S, extra) -> { view } (the camera stop of the step), DAIRY.tourCold.hide().
          DAIRY.tourCold.figures (also window.__tourCold): what is shown, as plain numbers, for the checks.

   FROM THE RECORDS
     step 10  the pallets of the followed lot in the page's own cold-pallets read at the step's time (state.cold.pallets):
              the count per aisle, the headline, the bins. One pallet's label: its own row of that read; best before and
              the customer's name from the story pack (read notice).
     step 11  the lot's trucks in their recorded order of loading (moves.trucks of the page's read at the step's time:
              times, pallets, packs and lots; a truck's pallets and lots are recorded when it leaves). How many of a
              truck's pallets are of the lot: the story pack. The lot's pallets still in the store at each recorded
              event: one cold-pallets read at that event's time (GET, once, when the step opens).
     A3       the pallets of the GIVEN scope (DAIRY.live.scope: the lots of the read `scope` at the alarm's time, handed
              over by the journey; wave 4, nothing from the story pack) that are in the page's cold-pallets read at that
              time: count per aisle, bins. The headline's count is the read `notice`'s own (extra.alarm.in_store.pallets);
              a count joined here that differs is published as `mismatch`. A failed read: the headline says so, nothing red.
              This file decides no lot. The dark HOLD band is live.js's and follows stock_type alone.
   DRAWN, NO RECORD (also said on the page where it matters)
     - the camera's view (from the dock side, turned a little to the north, 38 degrees down, close enough that the
       store is the picture: tightened by the picture pass);
       rack plinths in place of the model's rack frames, and one bold floor letter per aisle in place of the model's
       quieter ones, on the dock floor in front of each lane's mouth, where no pallet hides it (frames and letters of the
       model are put away on these steps and come back on leaving);
     - the thin marker above each block of concerned pallets (amber the lot, red in scope) with the aisle's counter on
       top of it, as in wave 1's cold store; the dark frame round the pallet whose label is open;
     - step 11: the REPLAY. The page's clock stays at the step's time. The cold store and the dock of each recorded
       event up to that time (a loading start, a departure) are drawn one after the other (live.preview), each from
       the read at its own minute, which the strip shows; the pace of the replay is drawn. Which dock door a trailer
       stands at is drawn (live.js). The counter stands over the place where the lot's block stood (story pack).
   COLOUR: amber the followed lot, red in scope; nothing else is coloured.
   Address, for trying: &tcam=az,el,dist,tx,tz,fov (degrees from the south, metres; a part left empty keeps the step's own),
   &tbeat=milliseconds of one replay beat (default 1500), &still=1 or &fast=1: no replay by itself (the button replays). */
(function () {
  'use strict';
  var D = (window.DAIRY = window.DAIRY || {}), T = window.THREE;
  var q = new URLSearchParams(window.location.search);
  var tc = (D.tourCold = { shown: null, figures: null });
  var P, L, C, ctx = null;
  var st = { tok: 0, group: null, plinths: null, frames: null, markers: [], frame: null, counters: [], placed: [], label: null, strip: null, layer: null, svg: null, cache: {}, previewing: false };
  var NO_REPLAY = q.get('still') === '1' || q.get('fast') === '1', BEAT = +q.get('tbeat') > 0 ? +q.get('tbeat') : 1500;

  /* ---------- the views: from the dock side, about 35 degrees down, the aisles running away from the viewer ---------- */
  var VIEWS = {
    '10': { az: 128, el: 38, dist: 76, tx: 35, tz: 17, fov: 37 },      // picture pass: the store fills the frame; the lot's block clear of the headline and the label
    '11': { az: 122, el: 36, dist: 96, tx: 56, tz: 3, fov: 46 },          // picture pass: the lot's truck clear above the strip
    'A3': { az: 122, el: 38, dist: 72, tx: 38.5, tz: 23, fov: 40 }       // picture pass: the two red blocks and their counters large, the high-care hall out of the way
  };
  function viewOf(id) {
    var v = Object.assign({}, VIEWS[id] || VIEWS['10']);
    (q.get('tcam') || '').split(',').forEach(function (x, i) { var k = ['az', 'el', 'dist', 'tx', 'tz', 'fov'][i]; if (k && x !== '' && isFinite(+x)) v[k] = +x; });
    var az = v.az * Math.PI / 180, el = v.el * Math.PI / 180;
    return { pos: [v.tx + v.dist * Math.sin(az) * Math.cos(el), v.dist * Math.sin(el), v.tz + v.dist * Math.cos(az) * Math.cos(el)], target: [v.tx, 0, v.tz], fov: v.fov };
  }

  /* ---------- small helpers ---------- */
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = String(text); return e; }
  function hm(t) { return String(t || '').slice(11, 16); }
  function dm(t) { var m = /^\d{4}-(\d{2})-(\d{2})/.exec(String(t || '')); return m ? (+m[2]) + ' ' + ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][+m[1] - 1] : ''; }
  function plural(n, one, many) { return n + ' ' + (n === 1 ? one : many); }
  function planned(t, k) { return (t.planned || []).indexOf(k) >= 0; }
  function binOf(p) { var b = P.binPosition(p.aisle, p.bay, p.level); if (b) return b; var x = P.parseBin(p.bin); return x ? P.binPosition(x.aisle, x.bay, x.level) : null; }
  function perAisle(list) { var o = {}; list.forEach(function (p) { var a = p.aisle || (P.parseBin(p.bin) || {}).aisle; if (a) o[a] = (o[a] || 0) + 1; }); return o; }
  function redraw() { if (ctx && ctx.redraw) ctx.redraw(); }
  function recKey(s) { return s.as_of + '|' + (s.records_as_of || '') + '|' + ((s.cold && s.cold.pallets) || []).length; }

  /* ---------- once: the things this file adds to the scene and to the page ---------- */
  function setup() {
    if (ctx) return true;
    if (!D.page || !D.page.ctx || !D.plan || !D.look || !D.cards) return false;
    P = D.plan; L = D.look; C = D.cards; ctx = D.page.ctx;
    var g = st.group = new T.Group(); g.name = 'the cold store in the tour (tour-cold.js)'; g.visible = false; ctx.scene.add(g);
    /* the model's rack frames (posts every eight bays) and plinths are one mesh of the material look.mat.rack, used for
       nothing else: on these steps it is put away and only the low plinths are drawn again, so nothing stands
       between the viewer and a pallet */
    st.frames = [];
    ctx.scene.traverse(function (o) { if (o.isMesh && !o.isInstancedMesh && o.name === 'still rack') st.frames.push(o); });
    var geos = P.aisles.map(function (a) { var r = a.rack, b = new T.BoxGeometry(r.x1 - r.x0 + 0.6, 0.14, P.cold.rackDepth + 0.3); b.translate((r.x0 + r.x1) / 2, 0.07, (r.z0 + r.z1) / 2); return b; });
    st.plinths = new T.Mesh(T.BufferGeometryUtils.mergeGeometries(geos, false), L.mat.rack); st.plinths.receiveShadow = true; st.plinths.castShadow = false; st.plinths.matrixAutoUpdate = false; g.add(st.plinths);
    /* one large floor letter per aisle at the mouth of its lane, bold, in place of the model's quieter ones */
    st.letters = [];
    P.aisles.forEach(function (a) {
      ctx.scene.children.forEach(function (o) { if (o.isMesh && Math.abs(o.position.x - a.letter.x) < 0.01 && Math.abs(o.position.z - a.letter.z) < 0.01 && o.position.y < 0.1) st.letters.push(o); });
      var t = L.groundText(a.aisle, 2.9, { square: true, weight: 700, color: L.css(L.palette.ink) });
      t.rotation.y = a.letter.rot; t.position.set(P.cold.rackX1 + 5.2, 0.04, a.letter.z); g.add(t);      // on the dock floor in front of the lane's mouth: no pallet, no curtain rail and not the goods door stands between it and the viewer
    });
    st.unit = new T.BoxGeometry(1, 1, 1);
    /* page elements of this file: their own layer (put away with ui=0 like the page's) */
    st.layer = el('div', 'tc-layer'); document.body.appendChild(st.layer);
    st.svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); st.svg.setAttribute('class', 'tc-line');
    st.svg.appendChild(document.createElementNS('http://www.w3.org/2000/svg', 'line')); st.svg.appendChild(document.createElementNS('http://www.w3.org/2000/svg', 'circle'));
    st.svg.style.display = 'none'; st.layer.appendChild(st.svg);
    C.onUpdate(place);
    /* inside the twin the clock's minute comes first and the records of that minute in a second hand-over: when the
       records under a shown step change, the step is drawn again from them (alone this never happens: one read per step) */
    if (D.data && D.data.on) D.data.on(function (s) {
      var l = st.last; if (!tc.shown || !l || !s || !s.cold || s.as_of !== l.as_of || recKey(s) === l.key) return;
      tc.show(l.step, l.S, l.extra);
    });
    window.addEventListener('resize', function () { if (tc.shown) setTimeout(place, 0); });
    return true;
  }
  function racks(on) {      // on = the tour's look: frames away, plinths drawn
    if (st.group.visible === on) return;
    st.group.visible = on; st.frames.concat(st.letters).forEach(function (m) { m.visible = !on; });
    L.redrawShadows(ctx.renderer); redraw();
  }

  /* ---------- page elements that follow a point of the model ---------- */
  function place() {
    if (!ctx || !tc.shown) return;
    var cam = ctx.camera, cv = ctx.canvas;
    st.placed.forEach(function (it) { var p = C.project(it.point, cam, cv); it.el.style.display = p.visible ? '' : 'none'; it.el.style.left = p.x + 'px'; it.el.style.top = p.y + 'px'; });
    var jc = document.querySelector('.dairy-card.is-journey'), u = window.innerHeight / 1080;
    /* the headline stands between the calendar and the journey's card; when the card is too wide for that, under the calendar */
    var hl = document.querySelector('.dairy-headline'), cal = document.querySelector('.dairy-calendar');
    if (hl && cal && jc) {
      hl.style.left = ''; hl.style.top = ''; hl.style.transform = '';
      var a = cal.getBoundingClientRect(), b = jc.getBoundingClientRect(), w = hl.getBoundingClientRect().width, gap = 16 * u;
      if (b.left - a.right >= w + 2 * gap) { hl.style.left = Math.round((a.right + b.left) / 2) + 'px'; }
      else { hl.style.left = Math.round(a.left) + 'px'; hl.style.top = Math.round(a.bottom + 14 * u) + 'px'; hl.style.transform = 'none'; }
    }
    if (st.label) {
      /* the label stands under the journey's card, on the right; its thin line goes to its pallet */
      var lb = st.label.el;
      lb.style.top = Math.round((jc ? jc.getBoundingClientRect().bottom : 56 * u) + 18 * u) + 'px';
      var r = lb.getBoundingClientRect(), p = C.project(st.label.point, cam, cv), line = st.svg.firstChild, dot = st.svg.lastChild;
      if (p.visible) {
        var y1 = Math.min(Math.max(p.y, r.top + 24 * u), r.bottom - 24 * u);
        line.setAttribute('x1', r.left); line.setAttribute('y1', y1); line.setAttribute('x2', p.x); line.setAttribute('y2', p.y);
        dot.setAttribute('cx', p.x); dot.setAttribute('cy', p.y); dot.setAttribute('r', 6 * u); st.svg.style.display = '';
      } else st.svg.style.display = 'none';
    }
  }
  /* the blocks of a set of pallets: the bays of an aisle that hold some of them and touch each other */
  function blocksOf(list) {
    var K = P.cold.pallet, bays = {}, blocks = [];
    list.forEach(function (p) { var b = binOf(p); if (!b) return; var a = p.aisle || P.parseBin(p.bin).aisle, bay = +p.bay || P.parseBin(p.bin).bay, k = a + '|' + bay, o = bays[k] || (bays[k] = { aisle: a, bay: bay, x: b.x, z: b.z, top: 0, n: 0 }); o.top = Math.max(o.top, b.y + K.h / 2); o.n += 1; });
    Object.keys(bays).map(function (k) { return bays[k]; }).sort(function (a, b) { return a.aisle < b.aisle ? -1 : a.aisle > b.aisle ? 1 : a.bay - b.bay; }).forEach(function (o) {
      var last = blocks[blocks.length - 1];
      if (last && last.aisle === o.aisle && o.bay - last.bay1 <= 1) { last.bay1 = o.bay; last.x1 = o.x; last.top = Math.max(last.top, o.top); last.n += o.n; }
      else blocks.push({ aisle: o.aisle, bay0: o.bay, bay1: o.bay, x0: o.x, x1: o.x, z: o.z, top: o.top, n: o.n });
    });
    return blocks;
  }
  /* a thin vertical marker above each block (drawn), and the aisle's counter on top of the marker of its largest block */
  var UP = 2.6;
  /* (wave 4 picture pass) red: when live.js already stands its own red masts and caps above these columns (drawn.scope_markers),
     no second marker is drawn here; the aisle's counter then stands on live.js's caps (rack height + 2.6 m) */
  function markers(blocks, tone) {
    var mat = tone === 'red' ? L.mat.red : L.mat.amber, tops = {};
    var dr = D.live && D.live.st && D.live.st.drawn, liveMasts = tone === 'red' && dr && dr.scope_markers > 0, capY = P.cold.rackHeight + 2.6;
    blocks.forEach(function (b) {
      var x = (b.x0 + b.x1) / 2, y = liveMasts ? Math.max(capY, b.top) : b.top + UP;
      if (!liveMasts) st.markers.push(box(mat, x, b.top + UP / 2, b.z, 0.14, UP, 0.14));
      if (!tops[b.aisle] || b.n > tops[b.aisle].n) tops[b.aisle] = { n: b.n, point: [x, y, b.z] };
    });
    return tops;
  }
  function counter(aisle, n, tone, point) {
    var c = C.counter({ aisle: aisle, count: n, tone: tone, point: point });
    c.el.classList.add('tc-count'); c.aisle = aisle; st.counters.push(c); return c;
  }
  function box(mat, x, y, z, sx, sy, sz) { var m = new T.Mesh(st.unit, mat); m.position.set(x, y, z); m.scale.set(sx, sy, sz); m.castShadow = false; m.receiveShadow = false; m.updateMatrix(); m.matrixAutoUpdate = false; st.group.add(m); return m; }
  function clearScene() { st.markers.forEach(function (m) { st.group.remove(m); }); st.markers = []; }
  function clear() {
    st.tok += 1;
    if (st.previewing && D.live && D.live.preview) { D.live.preview(null); st.previewing = false; }
    st.counters.forEach(function (c) { c.remove(); }); st.counters = [];
    st.placed.forEach(function (it) { it.el.remove(); }); st.placed = [];
    if (C) C.headline(null);
    if (st.label) { st.label.el.remove(); st.label = null; }
    if (st.svg) st.svg.style.display = 'none';
    if (st.strip) { st.strip.el.remove(); st.strip = null; }
    clearScene();
    document.body.classList.remove('tc-on', 'tc-dock-on', 'tc-replay');
  }
  function publish(f) { tc.figures = f; window.__tourCold = f; }

  /* ---------- step 10: the lot's pallets, the counters, the headline, one label ---------- */
  function lotStep(step, S, state) {
    var mine = (state.cold.pallets || []).filter(function (p) { return p.lot_id === S.lot; }), per = perAisle(mine);
    var tops = markers(blocksOf(mine), 'amber');
    Object.keys(per).sort().forEach(function (a) { if (tops[a]) counter(a, per[a], 'amber', tops[a].point); });
    C.headline(mine.length, (mine.length === 1 ? 'pallet' : 'pallets') + ' of lot ' + S.lot);
    /* the pallet whose label opens: top level, the far end of the block (nearest the label on the right) */
    var one = mine.map(function (p) { return { p: p, b: binOf(p) }; }).filter(function (x) { return x.b; }).sort(function (a, b) { return b.p.level - a.p.level || b.p.bay - a.p.bay; })[0], lab = null;
    if (one) {
      var p = one.p, b = one.b, K = P.cold.pallet, cust = (S.customers || []).filter(function (c) { return c.customer_gln === p.customer_gln; })[0];
      lab = { pallet_id: p.pallet_id, sscc: p.sscc, lot_id: p.lot_id, best_before: S.cold.best_before, packs: p.packs, cases: p.cases, customer_gln: p.customer_gln || null, customer: cust ? cust.name : null, bin: p.bin, stock_type: p.stock_type };
      var e = el('div', 'tc-label');
      e.appendChild(el('div', 'h', 'Pallet label · ' + p.pallet_id));
      var s = el('div', 'sscc'); s.appendChild(el('small', '', 'SSCC')); s.appendChild(el('b', '', '(00) ' + p.sscc)); e.appendChild(s);
      var dl = el('dl', '');
      [['Lot', p.lot_id], ['Best before', S.cold.best_before || 'not recorded'], ['Packs · cases', C.num(p.packs) + ' · ' + C.num(p.cases)],
        ['Customer', p.customer_gln ? (cust ? cust.name + ' · ' : '') + 'GLN ' + p.customer_gln : 'not recorded'], ['Bin', p.bin], ['Stock type', p.stock_type]]
        .forEach(function (r) { dl.appendChild(el('dt', '', r[0])); dl.appendChild(el('dd', '', r[1])); });
      e.appendChild(dl);
      e.appendChild(el('div', 'r', 'Record ' + (p.source_table ? p.source_table + ' / ' : '') + (p.source_record_id || p.pallet_id) + ' · read at ' + C.when(state.as_of)));
      st.layer.appendChild(e);
      st.label = { el: e, point: [b.x, b.y + K.h / 2, b.z] };
      /* a thin dark frame round that pallet (drawn) */
      var t = 0.07, hx = K.along / 2, hy = K.h / 2, hz = K.deep / 2;
      [-1, 1].forEach(function (i) { [-1, 1].forEach(function (j) {
        st.markers.push(box(L.mat.cut, b.x, b.y + i * hy, b.z + j * hz, K.along + t, t, t));
        st.markers.push(box(L.mat.cut, b.x + i * hx, b.y, b.z + j * hz, t, K.h + t, t));
        st.markers.push(box(L.mat.cut, b.x + i * hx, b.y + j * hy, b.z, t, t, K.deep + t));
      }); });
    }
    publish({ step: step.id, as_of: state.as_of, lot: S.lot, headline: mine.length, per_aisle: per, bins: mine.map(function (p) { return p.bin; }).sort(), label: lab });
  }

  /* ---------- A3: the in-scope pallets still in store ---------- */
  function scopeStep(step, S, state, extra) {
    /* the scope is GIVEN: the lots the journey handed to live.scope (the rule's answer, the read `scope` at this minute);
       the count of the headline is the read `notice`'s own (extra.alarm.in_store.pallets); a failed read draws nothing */
    var sc = D.live && D.live.st && D.live.st.scope, v = extra && extra.alarm, ids = {}, lots = {};
    if (sc) { ids = sc.pallets || {}; lots = sc.lots || {}; }
    var mine = sc ? (state.cold.pallets || []).filter(function (p) { return ids[p.pallet_id] || lots[p.lot_id]; }) : [], per = perAisle(mine);
    var blocks = blocksOf(mine), tops = markers(blocks, 'red');
    Object.keys(per).sort().forEach(function (a) { if (tops[a]) counter(a, per[a], 'red', tops[a].point); });
    var told = v && v.in_store && typeof v.in_store.pallets === 'number' ? v.in_store.pallets : null, n = told != null ? told : mine.length;
    if (!sc || (v && v.failed)) C.headline(null, 'In scope: the read ' + ((v && v.failed) || 'scope') + ' could not be read', 'red');
    else C.headline(n, (n === 1 ? 'pallet' : 'pallets') + ' in scope, still here', 'red');
    publish({ step: step.id, as_of: state.as_of, source: 'reads', headline: sc && !(v && v.failed) ? n : null, joined: mine.length, mismatch: told != null && told !== mine.length,
      per_aisle: per, bins: mine.map(function (p) { return p.bin; }).sort(),
      on_hold: mine.filter(function (p) { return p.stock_type && p.stock_type !== 'unrestricted'; }).length, failed: (v && v.failed) || (sc ? null : 'scope'),
      blocks: blocks.map(function (b) { return { aisle: b.aisle, bays: [b.bay0, b.bay1], pallets: b.n }; }) });
  }

  /* ---------- step 11: the dock ---------- */
  function coldAt(t) {      // the cold-pallets read at a recorded event's minute: once (GET)
    var k = (D.reads.defaults.run || D.reads.defaults.db || '') + '|' + t;
    if (!st.cache[k]) st.cache[k] = D.reads.get('cold-pallets', { as_of: t });
    return st.cache[k];
  }
  function dockStep(step, S, state, my) {
    var Tm = state.as_of, rec = D.data && D.data.rec, all = (rec && rec.moves && rec.moves.trucks) || [], want = {};
    (S.truckIds || []).forEach(function (id) { want[id] = true; });
    var hero = {}; (S.trucks || []).forEach(function (t) { hero[t.truck_id] = t; });
    /* the lot's trucks in their recorded order of loading, each its own row of the page's moves read */
    var mine = all.filter(function (t) { return want[t.truck_id] && t.t_load_start && t.t_load_start <= Tm; }).sort(function (a, b) { return a.t_load_start < b.t_load_start ? -1 : a.t_load_start > b.t_load_start ? 1 : 0; });
    var left = function (t, at) { return !planned(t, 't_depart') && t.t_depart && t.t_depart <= at; };
    /* the recorded events up to the step's time: a loading start, a departure */
    var events = [];
    mine.forEach(function (t) { events.push({ t: t.t_load_start, kind: 'load', truck: t }); if (left(t, Tm)) events.push({ t: t.t_depart, kind: 'left', truck: t }); });
    events.sort(function (a, b) { return a.t < b.t ? -1 : a.t > b.t ? 1 : a.kind === 'left' ? -1 : 1; });
    var lotCount = function (pallets) { return (pallets || []).filter(function (p) { return p.lot_id === S.lot; }).length; };
    var nowCount = lotCount(state.cold.pallets), perNow = perAisle((state.cold.pallets || []).filter(function (p) { return p.lot_id === S.lot; }));
    var aisles = Object.keys(perNow); if (!aisles.length) aisles = Object.keys(perAisle(S.cold.pallets || []));

    /* the strip: one cell per truck, in the order of loading */
    var e = el('div', 'tc-dock'), head = el('div', 'hd'), when = el('div', 'w'), cnt = el('div', 'n'), cells = el('div', 'cells'), again = el('button', 'again', 'Replay'); again.type = 'button';
    head.appendChild(when); head.appendChild(again); head.appendChild(cnt); e.appendChild(head); e.appendChild(cells);
    var cell = mine.map(function (t, i) {
      var c = el('div', 'cell'), a = el('div', 'a'), d = el('div', 'd');
      a.appendChild(el('i', '', i + 1)); a.appendChild(el('span', '', t.truck_id)); a.appendChild(el('small', '', ''));
      c.appendChild(a); c.appendChild(d); cells.appendChild(c);
      return { el: c, b: a.lastChild, d: d, truck: t };
    });
    st.layer.appendChild(e); st.strip = { el: e };
    document.body.classList.add('tc-dock-on');
    /* the counter stands above the place of the lot's block (the bins of the lot's pallets in the story pack) */
    var tops = markers(blocksOf(S.cold.pallets || []), 'amber');
    var cF = aisles.sort().map(function (a) { return tops[a] ? counter(a, 0, 'amber', tops[a].point) : null; });

    var tags = {}, replaying = false;
    /* while the replay runs the strip's minute is the only time on the page that counts: the journey's card is put away and
       the calendar (the step's time) is dimmed by tour-cold.css; both come back with the final picture */
    function replayOn(on) { replaying = on; document.body.classList.toggle('tc-replay', on); }
    function draw(at, n, per, trailers, words) {
      when.textContent = ''; when.appendChild(el('span', '', (replaying ? 'Replay · the dock at the read of ' : 'The dock, from the read at this minute · ') + dm(at) + ' ')); when.appendChild(el('b', '', hm(at))); if (words) when.appendChild(el('span', 'ev', ' · ' + words));
      cnt.textContent = ''; cnt.appendChild(el('span', '', 'Lot ' + S.lot + ' still in the store ')); cnt.appendChild(el('b', '', n)); cnt.appendChild(el('span', '', n === 1 ? ' pallet' : ' pallets'));
      cF.forEach(function (c) { if (c) { c.set(per[c.aisle] || 0, 'amber'); c.el.classList.add('tc-count'); } });
      var doors = {}; (trailers || []).forEach(function (x) { doors[x.truck_id] = x.door; });
      cell.forEach(function (c) {
        var t = c.truck, h = hero[t.truck_id], started = t.t_load_start <= at, gone = left(t, at);
        c.el.className = 'cell' + (!started ? ' is-later' : gone ? ' is-left' : ' is-loading');
        c.b.textContent = !started ? 'not yet here' : gone ? 'left ' + hm(t.t_depart) : 'loading';
        c.d.textContent = '';
        if (gone) {      // its own row of the moves read: pallets and lots; the followed lot in bold, with the pallets of it (story pack)
          c.d.appendChild(el('span', '', plural(t.pallets, 'pallet', 'pallets') + ' · '));
          (t.lots || []).forEach(function (l) { c.d.appendChild(el(l.lot_id === S.lot ? 'b' : 'span', '', l.lot_id + (l.lot_id === S.lot && h ? ': ' + plural(h.hero_lot_pallets, 'pallet', 'pallets') : '') + ' ')); });
        } else if (started) c.d.appendChild(el('em', '', 'Since ' + hm(t.t_load_start) + (doors[t.truck_id] ? ', at door ' + doors[t.truck_id] + ' (which door: drawn)' : '') + '. Pallets and lots: recorded when it leaves.'));
      });
      /* a name above each of the lot's trailers that stands at a door now */
      Object.keys(tags).forEach(function (id) { if (!doors[id] || !want[id]) { var it = tags[id]; it.el.remove(); st.placed = st.placed.filter(function (x) { return x !== it; }); delete tags[id]; } });
      Object.keys(doors).filter(function (id) { return want[id] && P.dockDoor(doors[id]); }).sort(function (a, b) { return doors[a] - doors[b]; }).forEach(function (id, k) {
        var dd = P.dockDoor(doors[id]);
        if (!tags[id]) { tags[id] = { el: el('div', 'tc-tag', id), point: null }; st.layer.appendChild(tags[id].el); st.placed.push(tags[id]); }
        tags[id].point = [dd.trailer.x + 1, 4.6 + 5.5 * k, dd.trailer.z];      // two neighbours: the second name stands higher
      });
      place(); redraw();
    }
    function fig(replayed) {
      publish({ step: step.id, as_of: Tm, lot: S.lot, in_store: nowCount, per_aisle: perNow, replay: replayed,
        trucks: mine.map(function (t) { var h = hero[t.truck_id], g = left(t, Tm); return { truck_id: t.truck_id, t_load_start: t.t_load_start, t_depart: g ? t.t_depart : null, left: !!g,
          pallets: g ? t.pallets : null, lots: g ? (t.lots || []).map(function (l) { return l.lot_id; }) : null, lot_pallets: h ? h.hero_lot_pallets : null }; }),
        trailers: (D.live.st.drawn && D.live.st.drawn.trailers) || [] });
    }
    function final(replayed) {
      if (st.previewing && D.live.preview) { D.live.preview(null); st.previewing = false; }
      replayOn(false);
      draw(Tm, nowCount, perNow, (D.live.st.drawn && D.live.st.drawn.trailers) || [], 'the step’s time');
      fig(replayed);
    }
    final(null);
    if (!D.live.preview || !events.length) { again.hidden = true; return; }

    function loadingAt(at) {
      return all.filter(function (t) { return t.t_load_start && t.t_load_start <= at && (planned(t, 't_depart') || !t.t_depart || at < t.t_depart); })
        .sort(function (a, b) { return a.t_load_start < b.t_load_start ? -1 : a.t_load_start > b.t_load_start ? 1 : a.truck_id < b.truck_id ? -1 : 1; });
    }
    function replay() {
      my = ++st.tok;      // a replay under way stops
      Promise.all(events.map(function (ev) { return coldAt(ev.t); })).then(function (reads) {
        if (my !== st.tok) return;
        var seen = [], i = 0;
        (function beat() {
          if (my !== st.tok) return;
          if (i >= events.length) { final(seen); return; }
          var ev = events[i], cold = reads[i], pallets = cold.pallets || [], lotP = pallets.filter(function (p) { return p.lot_id === S.lot; });
          var pre = Object.assign({}, state, { as_of: ev.t, cold: Object.assign({}, state.cold, { pallets: pallets, count: cold.count, held: cold.held || 0 }), dock: { loading: loadingAt(ev.t), departed_today: null } });
          var drawn = D.live.preview(pre); st.previewing = true; replayOn(true);
          draw(ev.t, lotP.length, perAisle(lotP), (drawn && drawn.trailers) || [], ev.truck.truck_id + (ev.kind === 'load' ? ' starts loading' : ' leaves'));
          seen.push({ t: ev.t, kind: ev.kind, truck_id: ev.truck.truck_id, in_store: lotP.length, trailers: ((drawn && drawn.trailers) || []).map(function (x) { return x.truck_id + '@' + x.door; }) });
          i += 1; setTimeout(beat, BEAT);
        })();
      }, function (err) { console.warn('3D dairy, the dock replay: ' + ((err && err.message) || err)); if (my === st.tok) final(null); });
    }
    again.addEventListener('click', function () { again.blur(); replay(); });
    if (NO_REPLAY) return;      // the button still replays
    /* start once the camera has arrived (or after four seconds) */
    var t0 = Date.now();
    (function wait() { if (my !== st.tok) return; if ((D.journey && D.journey.arrived) || Date.now() - t0 > 4000) replay(); else setTimeout(wait, 120); })();
  }

  /* ---------- the doors ---------- */
  tc.show = function (step, S, extra) {
    if (!step || !S || !setup()) return null;
    var state = D.data && D.data.state; if (!state || !state.cold) return null;
    clear();
    var my = st.tok, id = String(step.id);
    tc.shown = id; document.body.classList.add('tc-on');
    st.last = { step: step, S: S, extra: extra, as_of: state.as_of, key: recKey(state) };
    racks(true);
    try {
      if (id === '10') lotStep(step, S, state);
      else if (id === '11') dockStep(step, S, state, my);
      else if (id === 'A3') scopeStep(step, S, state, extra);
      else { tc.hide(); return null; }
    } catch (e) { console.error(e); }
    place(); redraw();
    return { view: viewOf(id) };
  };
  tc.hide = function () {
    if (!ctx) return;
    clear(); tc.shown = null; st.last = null; publish(null);
    racks(false); redraw();
  };
  tc.view = viewOf;
})();
