/* The alarm on the plant model (wave 4, task 4A-M, issues 265 to 268). Classic script, sets DAIRY.alarm. Style in alarm.css.
   Loaded after labels.js and before inmap.js and page.js (README, "Wave 4: the alarm on the model").

   When the records hold an alarm at the page's clock, four numbered red labels stand on the model:
     1  the alarm on its machine              state.alarm (alarms: the newest row with classification 'alarm' by the clock)
     2  the lots in scope by the rule         state.alarm_view.counts, .window, .lines (scope?trigger=&brief=1, notice)
     3  the in-scope pallets still in store   state.alarm_view.in_store (notice.totals.pallets_in_cold_store; per aisle: the
                                              pallets of cold-pallets whose lot the scope names, counted here)
     4  the pallets that already left         state.alarm_view.left (notice.totals and notice.customers)
   THE PAGE WORKS OUT NO SCOPE: every lot, pallet, machine and customer is the answer of the reads alarms, scope and notice at
   ONE read time, state.as_of (data.js). A read that failed: the label says "could not be read" and shows no figure.
   What is detected is worded from the alarm's own record (evidence.detail), never by the page.

   It hands the model what to draw red (live.scope): the lots (red pallets, a mast and cap above their bin columns), the
   uncertain lots (a red outline), the machines of the affected windows (a red frame) and of the uncertain ones (a red outline).

   Doors:  DAIRY.alarm.init(ctx)   .apply(state) -> labels   .layout(camera, canvas)   (from cards.onUpdate)
           .steps(n | null[, { compact }])   null: all four. n = 0..4: labels 1 to n only (the journey); compact: the round
                                             red numbers alone on their places, no text (the journey's card carries it)
           .rects() -> [{ id: 'A1'..'A4', x, y, w, h }]   the shown labels (labels.js and panels.js keep clear of them)
           .on (an alarm label is shown)   .places -> { A1: [x, y, z], ... } (model metres)   .shown(id)   .dots() (screen points)
   window.__state.alarm_labels = { A1: { n, title, kicker, head, lines: [text], shown, in_view, compact, failed }, ... } the texts as shown;
   in_view (fixer): true/false whether the label's place is inside the window and not under a page element (card, ribbon,
   standing line, clock, bars); null when the label is not asked for (steps(n) with n below it) or all labels are put away.
   Body class `dairy-alarm-on` while an alarm label is shown.
   SIZES: inside the map (inmap=1) map labels, a little larger than the others (title 15 px); hidden below a plate width of
   360 px like every label. Elsewhere page elements read from the back of a room: the head line 44 px at 1080 lines.
   DRAWN, not recorded: the place of a label and its leader; the red marks on the model (live.js). */
(function () {
  'use strict';
  var D = (window.DAIRY = window.DAIRY || {}), C = D.cards, P = D.plan, T = window.THREE;
  var q = new URLSearchParams(window.location.search), INMAP = q.get('inmap') === '1';
  var alarm = (D.alarm = { on: false, inmap: INMAP, places: {}, last: null });
  var IDS = ['A1', 'A2', 'A3', 'A4'];
  if (!C || !P || !T) {
    alarm.init = alarm.apply = alarm.layout = alarm.steps = function () { return null; };
    alarm.rects = alarm.dots = function () { return []; }; alarm.shown = function () { return false; };
    return;
  }
  var TINY = 360;                                // plate width on screen below which no label stands (as labels.js)
  var MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var NS = 'http://www.w3.org/2000/svg';
  /* (picture pass) also the cold store tour's aisle counters, its pallet label and its dock strip (the journey's numbers keep clear of them) */
  var CHROME = '.dairy-clock, .dairy-bar, .dairy-standing, .dairy-card, #dairy-status, .dairy-headline, .dairy-follow, .dairy-journey-btn, .dairy-ribbon, .dairy-calendar';
  var OTHERS = CHROME + ', .dairy-count, .tc-label, .tc-dock';
  /* (fixer) a place under the page's own elements (CHROME: card, ribbon, standing line, clock, bars) is out of view; the tour's
     counters and strip stand ON the model's things, so a label keeps clear of them but its place under one is still in view */

  /* ---------- words (the figures are the reads') ---------- */
  function num(n) { return C.num(n); }
  function plural(n, one, many) { return n === 1 ? one : many; }
  function cap(s) { s = String(s || ''); return s.charAt(0).toUpperCase() + s.slice(1); }
  function when(t) { var m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(String(t || '')); return m ? (+m[3]) + ' ' + MON[+m[2] - 1] + ', ' + m[4] + ':' + m[5] : ''; }
  function lineNo(id) { return String(id || '').replace(/^LN-/, ''); }
  function andList(a) { return a.length <= 1 ? a.join('') : a.slice(0, -1).join(', ') + ' and ' + a[a.length - 1]; }
  /* the basis of the window in a few words: the read's own text up to its first clause ("last verified deep clean") */
  function basisWords(b) { b = String(b || ''); var s = b.split(/ completed| \(|, | before /)[0]; return s.length > 3 && s.length < 60 ? s : ''; }
  var NOT_READ = 'could not be read';

  /* ---------- what each label says ---------- */
  function texts(s) {
    var a = s.alarm, v = s.alarm_view || {}, out = {};
    if (!a) return out;
    var ev = a.evidence || {}, det = ev.detail || {};
    var what = det.listeria_spp ? 'Listeria ' + det.listeria_spp : cap(ev.value || a.classification || 'alarm');
    var where = a.equipment || a.lot_id || '';
    var l1a = [(a.kind === 'swab_result' ? 'Swab ' : 'Sample ') + a.sample_id, a.lot_id ? 'lot ' + a.lot_id : ''];
    out.A1 = { kicker: 'Alarm', head: what + (where ? ' on ' + where : ''), lines: [l1a, ['recorded ' + when(a.t_recorded)]],
      big: { head: what + (where ? ' on ' + where : ''), lines: [l1a.concat(['recorded ' + when(a.t_recorded)])] } };      // alone: one line under the head (picture pass)
    if (v.pending) return out;                   // inside the twin, before the reads of this alarm answered: label 1 alone
    var c = v.counts, failS = v.failed === 'scope', failN = v.failed === 'notice' || failS;
    if (failS || !c) out.A2 = { kicker: 'In scope by the rule', head: NOT_READ, lines: [], failed: 'scope' };
    else {
      var sus = c.suspect ? ', ' + c.suspect + ' suspect' : '', all = c.affected + c.uncertain + (c.suspect || 0);
      var head = c.affected + plural(c.affected, ' lot', ' lots') + ' affected, ' + c.uncertain + ' uncertain' + sus;
      var w = v.window, ln = v.lines || [], l1 = [], bw = basisWords(w && w.from_basis);
      var lnWords = failN ? 'lines: ' + NOT_READ : ln.length ? plural(ln.length, 'Line ', 'Lines ') + andList(ln.map(lineNo)) : '';
      if (lnWords) l1.push(lnWords);
      var l2 = w && w.from ? ['since ' + when(w.from) + (bw ? ' (' + bw + ')' : '')] : [];
      out.A2 = { kicker: 'In scope by the rule', head: head, lines: [l1, l2].filter(function (x) { return x.length; }), failed: failN ? 'notice' : null,
        big: { head: c.affected + ' affected, ' + c.uncertain + ' uncertain' + sus,       // alone: two lines under the head (picture pass)
          lines: [[plural(all, 'lot', 'lots') + (lnWords && !failN ? ', ' + lnWords.charAt(0).toLowerCase() + lnWords.slice(1) : '')], failN ? [lnWords] : [],
            w && w.from ? ['since ' + when(w.from) + (bw ? ' (' + bw + ')' : '')] : []].filter(function (x) { return x.length; }) } };
    }
    var st = v.in_store, lf = v.left;
    if (failN || !st || st.pallets == null) out.A3 = { kicker: 'Still here', head: NOT_READ, lines: [], failed: failS ? 'scope' : 'notice' };
    else {
      var aisles = Object.keys(st.by_aisle || {}).sort(), l3 = aisles.map(function (k) { return 'aisle ' + k + ' ' + st.by_aisle[k]; });
      var red3 = st.pallets > 0 ? (st.uncertain ? 'red in their bins, outlined if uncertain' : 'shown red in their bins') : '';
      var miss = st.mismatch ? ['the cold store read lists ' + st.rows.length + ' of them'] : [];
      var p3 = num(st.pallets) + plural(st.pallets, ' pallet', ' pallets');
      out.A3 = { kicker: 'Still here', head: p3 + ' in the cold store', lines: [l3.concat(red3 ? [red3] : []), miss].filter(function (x) { return x.length; }),
        big: { head: p3, lines: [['in the cold store'], l3, red3 ? [red3] : [], miss].filter(function (x) { return x.length; }) } };
    }
    if (failN || !lf || lf.pallets == null) out.A4 = { kicker: 'Already left', head: NOT_READ, lines: [], failed: failS ? 'scope' : 'notice' };
    else {
      var r = lf.on_road || {}, p4 = num(lf.pallets) + plural(lf.pallets, ' pallet', ' pallets'), c4 = 'to ' + num(lf.customers) + plural(lf.customers, ' customer', ' customers');
      var onTr = r.trucks ? num(r.pallets) + plural(r.pallets, ' pallet', ' pallets') + ' on ' + r.trucks + plural(r.trucks, ' truck', ' trucks') : '';
      var road = onTr ? onTr + ' on the road' : 'none on the road';
      out.A4 = { kicker: 'Already left', head: p4 + ' ' + c4, lines: [[road]], big: { head: p4, lines: onTr ? [[c4], [onTr], ['on the road']] : [[c4], [road]] } };
    }
    return out;
  }

  /* ---------- where each label points (plan.js, model metres) and what it must not cover ---------- */
  function boxOf(m, y0) { return { x0: m.x - m.w / 2, x1: m.x + m.w / 2, y0: y0 == null ? 0 : y0, y1: (m.y || 0) + (m.h || 0), z0: m.z - m.d / 2, z1: m.z + m.d / 2 }; }
  function hallMid(id, y) { var h = P.hall(id); return h ? [(h.x0 + h.x1) / 2, y || 0, (h.z0 + h.z1) / 2] : null; }
  function targets(s) {
    var a = s.alarm, v = s.alarm_view || {}, t = {};
    var am = a && a.equipment ? P.machine(a.equipment) : null;
    t.A1 = { p: am ? P.anchor(a.equipment) : (a && a.equipment ? hallMid(a.equipment, 0) : null) || hallMid('HALL-B', 0), box: am ? boxOf(am) : null };
    /* 2: a line the notice names other than the alarm's own (its cutter), else the alarm's line */
    var lines = (v.lines || []).filter(function (id) { return P.lines[id]; }), own = null;
    lines.forEach(function (id) { if (a && P.lines[id].cutter === a.equipment) own = id; });
    var other = lines.filter(function (id) { return id !== own; }), alts2 = [];
    /* the other lines' cutters (the last first), then the alarm's own line further along it: the first in the window is used */
    other.slice().reverse().concat(own ? [own] : []).forEach(function (id) {
      var cm = id === own ? null : P.machine(P.lines[id].cutter), lm = P.machine(id);
      if (cm) alts2.push({ p: [cm.x, (cm.y || 0) + cm.h, cm.z], box: boxOf(cm) });
      if (lm) alts2.push({ p: [lm.x, (lm.y || 0) + lm.h, lm.z + lm.d * 0.25], box: null });
    });
    t.A2 = alts2.length ? { p: alts2[0].p, box: alts2[0].box, alts: alts2 } : { p: t.A1.p, box: null };
    /* 3: the red columns of the pallets in store (their caps above the racks), else the cold store's middle */
    var rows = (v.in_store && v.in_store.rows) || [], bx = null, top = P.cold.rackHeight + 2.6;
    rows.forEach(function (r) {
      var b = P.binPosition(r.aisle, r.bay, r.level); if (!b) return;
      if (!bx) bx = { x0: b.x, x1: b.x, z0: b.z, z1: b.z };
      bx.x0 = Math.min(bx.x0, b.x); bx.x1 = Math.max(bx.x1, b.x); bx.z0 = Math.min(bx.z0, b.z); bx.z1 = Math.max(bx.z1, b.z);
    });
    if (bx) {
      /* the point: the middle of the aisle with most of them */
      var by = (v.in_store && v.in_store.by_aisle) || {}, best = Object.keys(by).sort(function (x, y) { return by[y] - by[x] || (x < y ? -1 : 1); })[0], xs = [], z = null;
      rows.forEach(function (r) { if (r.aisle === best) { var b = P.binPosition(r.aisle, r.bay, r.level); if (b) { xs.push(b.x); z = b.z; } } });
      xs.sort(function (m, n) { return m - n; });
      /* (picture pass) one box per aisle's red pallets, not one over both aisles: the label stands beside the aisle it points
         at (a short leader) and still covers none of them */
      var per = {};
      rows.forEach(function (r) { var b = P.binPosition(r.aisle, r.bay, r.level); if (!b) return; var o = per[r.aisle] || (per[r.aisle] = { x0: b.x, x1: b.x, z0: b.z, z1: b.z });
        o.x0 = Math.min(o.x0, b.x); o.x1 = Math.max(o.x1, b.x); o.z0 = Math.min(o.z0, b.z); o.z1 = Math.max(o.z1, b.z); });
      var boxes3 = Object.keys(per).sort().map(function (k) { var o = per[k]; return { x0: o.x0 - 0.5, x1: o.x1 + 0.5, y0: 0, y1: top, z0: o.z0 - 0.7, z1: o.z1 + 0.7, aisle: k }; });
      var boxOfAisle = function (k) { for (var i = 0; i < boxes3.length; i++) if (boxes3[i].aisle === k) return boxes3[i]; return boxes3[0]; };
      var box3 = boxOfAisle(best);
      var p3 = xs.length ? [xs[Math.floor(xs.length / 2)], top, z] : [(bx.x0 + bx.x1) / 2, top, (bx.z0 + bx.z1) / 2];
      /* then each red pallet's own column, east first (nearest the dock): one of them may be in the window when the middle is not */
      var alts3 = [{ p: p3, box: box3, keep: boxes3 }];
      rows.map(function (r) { var b = P.binPosition(r.aisle, r.bay, r.level); if (b) b.aisle = r.aisle; return b; }).filter(Boolean).sort(function (m, n) { return n.x - m.x || m.z - n.z; })
        .forEach(function (b, i) { if (i % 4 === 0) alts3.push({ p: [b.x, top, b.z], box: boxOfAisle(b.aisle), keep: boxes3 }); });
      t.A3 = { p: p3, box: box3, keep: boxes3, alts: alts3 };
    } else t.A3 = { p: hallMid('cold', 0), box: null };
    var dk = P.hall('dock');
    t.A4 = dk ? { p: [dk.x0 + (dk.x1 - dk.x0) * 0.6, 0, (dk.z0 + dk.z1) / 2], box: null,
      alts: [0.6, 0.25].map(function (f) { return { p: [dk.x0 + (dk.x1 - dk.x0) * f, 0, (dk.z0 + dk.z1) / 2], box: null }; })
        .concat([0.25, 0.75].map(function (f) { return { p: [dk.x0 + (dk.x1 - dk.x0) * 0.4, 0, dk.z0 + (dk.z1 - dk.z0) * f], box: null }; })) } : { p: hallMid('dock', 0), box: null };
    return t;
  }

  /* ---------- page elements ---------- */
  var ctx = null, layer = null, svg = null, els = {}, state = null, built = null, tg = null, upTo = null, compact = false, cam = null, cv = null, sig = '', standOrig = null;
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = String(text); return e; }
  function make(id) {
    var e = el('div', 'dairy-alarm-label'); e.setAttribute('data-id', id); e.style.display = 'none'; layer.appendChild(e);
    var g = document.createElementNS(NS, 'g'); g.appendChild(document.createElementNS(NS, 'line')); g.appendChild(document.createElementNS(NS, 'circle')); g.style.display = 'none'; svg.appendChild(g);
    return { el: e, leader: g, box: null, at: null, size: null, sig: '' };
  }
  /* the text of a label as it is shown: inside the map one line under the title (the mock's look), alone two or more */
  /* alone the head is shorter (44 px) and the rest goes to the lines under it: the same words and figures */
  function headShown(lab) { return !INMAP && lab.big ? lab.big.head : lab.head; }
  function rowsShown(lab) {
    var join = function (l) { return l.filter(Boolean).join(' · '); };
    if (INMAP) return [lab.lines.map(join).filter(Boolean).join(' · ')].filter(Boolean);
    return (lab.big ? lab.big.lines : lab.lines).map(join).filter(Boolean);
  }
  function fill(id, lab, n) {
    var it = els[id] || (els[id] = make(id)), rows = lab ? rowsShown(lab) : [], s = JSON.stringify([lab && lab.kicker, lab && headShown(lab), rows, compact]);
    if (s === it.sig) return;
    it.sig = s; it.size = null;
    while (it.el.firstChild) it.el.removeChild(it.el.firstChild);
    if (!lab) return;
    it.el.classList.toggle('is-compact', compact); it.el.classList.toggle('is-failed', !!lab.failed && lab.head === NOT_READ);
    it.el.appendChild(el('span', 'n', n));
    if (compact) return;
    var t = el('div', 't');
    if (INMAP) { t.appendChild(el('span', 'k', lab.kicker + ' · ')); t.appendChild(el('span', 'h', lab.head)); }
    else { t.appendChild(el('div', 'k', lab.kicker)); t.appendChild(el('div', 'h', headShown(lab))); }
    it.el.appendChild(t);
    rows.forEach(function (r) { it.el.appendChild(el('div', 'l', r)); });
  }

  /* ---------- layout ---------- */
  var v3 = new T.Vector3(), R = null;
  function proj(p) { v3.set(p[0], p[1], p[2]).project(cam); return { x: R.left + (v3.x + 1) / 2 * R.width, y: R.top + (1 - v3.y) / 2 * R.height, ok: v3.z > -1 && v3.z < 1 }; }
  function outline(bx) {
    if (!bx) return null;
    var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    [bx.x0, bx.x1].forEach(function (x) { [bx.y0, bx.y1].forEach(function (y) { [bx.z0, bx.z1].forEach(function (z) { var p = proj([x, y, z]); if (!p.ok) return; x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y); }); }); });
    return isFinite(x0) ? { x: x0, y: y0, w: x1 - x0, h: y1 - y0 } : null;
  }
  function plateWidth() {
    var pl = P.site.plate, xs = [];
    [pl.x0, pl.x1].forEach(function (x) { [pl.z0, pl.z1].forEach(function (z) { var p = proj([x, 0, z]); if (p.ok) xs.push(p.x); }); });
    return xs.length ? Math.max.apply(null, xs) - Math.min.apply(null, xs) : 0;
  }
  function hit(a, b, g) { return a.x < b.x + b.w + g && b.x < a.x + a.w + g && a.y < b.y + b.h + g && b.y < a.y + a.h + g; }
  function covers(r, p, m) { return p.x > r.x - m && p.x < r.x + r.w + m && p.y > r.y - m && p.y < r.y + r.h + m; }
  function pageBox(e) { if (!e || !e.isConnected || e.hidden) return null; var r = e.getBoundingClientRect(); if (!(r.width && r.height)) return null; var cs = getComputedStyle(e); return cs.display !== 'none' && cs.visibility !== 'hidden' ? { x: r.left, y: r.top, w: r.width, h: r.height } : null; }
  /* the sides tried for each label, best first (the mock's places: 1 above left, 2 right, 3 below left, 4 right) */
  var SIDES = { A1: ['NW', 'N', 'W', 'NE', 'SW', 'E', 'S', 'SE'], A2: ['E', 'NE', 'SE', 'N', 'S', 'W', 'NW', 'SW'],
    A3: ['SW', 'S', 'W', 'SE', 'NW', 'N', 'E', 'NE'], A4: ['E', 'SE', 'NE', 'S', 'N', 'W', 'SW', 'NW'] };
  /* (picture pass) in the map label 3 stands right under its aisle's red pallets first: a short leader, not across the store */
  if (INMAP) SIDES.A3 = ['S', 'SE', 'SW', 'E', 'W', 'N', 'NE', 'NW'];
  function place(side, a, B, w, h, d) {
    var k = d * 0.75;
    switch (side) {
      case 'N': return { x: a.x - w / 2, y: B.y - d - h };
      case 'S': return { x: a.x - w / 2, y: B.y + B.h + d };
      case 'E': return { x: B.x + B.w + d, y: a.y - h / 2 };
      case 'W': return { x: B.x - d - w, y: a.y - h / 2 };
      case 'NE': return { x: B.x + B.w + k, y: B.y - k - h };
      case 'NW': return { x: B.x - k - w, y: B.y - k - h };
      case 'SE': return { x: B.x + B.w + k, y: B.y + B.h + k };
      default: return { x: B.x - k - w, y: B.y + B.h + k };
    }
  }
  function hidden() {
    var b = document.body.classList;
    if (D.stops && D.stops.current) return true;                         // an eye-level scene is the picture
    if (!INMAP && b.contains('bare')) return true;                       // ui=0: no page elements
    if (b.contains('dairy-journey-on') && upTo == null) return true;     // the journey holds its picture; it calls steps(n)
    return false;
  }
  function away() { IDS.forEach(function (id) { var it = els[id]; if (!it) return; it.el.style.display = 'none'; it.leader.style.display = 'none'; it.box = null; it.at = null; it.inView = null; }); }
  function layout(camera, canvas) {
    if (!ctx) return;
    if (camera && camera.isCamera) { cam = camera; cv = canvas || cv; }
    cam = cam || ctx.camera; cv = cv || ctx.canvas;
    var was = alarm.on;
    alarm.on = false;
    if (!built || !state || !state.alarm || hidden()) { away(); return finish(was); }
    cam.updateMatrixWorld(); R = cv.getBoundingClientRect();
    if (INMAP && plateWidth() < TINY) { away(); return finish(was); }
    var W = window.innerWidth, H = window.innerHeight, u = H / 1080, EDGE = INMAP ? 6 : 16 * u, GAP = INMAP ? 6 : 14 * u;
    var REACH = INMAP ? [28, 55, 95, 150, 220] : [50 * u, 100 * u, 170 * u, 260 * u, 380 * u, 520 * u];
    var page = INMAP ? [] : [].map.call(document.querySelectorAll(OTHERS), pageBox).filter(Boolean);
    var chrome = INMAP ? [] : [].map.call(document.querySelectorAll(CHROME), pageBox).filter(Boolean);
    var want = IDS.filter(function (id, i) { return built[id] && (upTo == null || i < upTo); });
    /* measure */
    want.forEach(function (id) { var it = els[id]; it.el.style.display = ''; if (!it.size) it.size = { w: it.el.offsetWidth, h: it.el.offsetHeight }; });
    IDS.forEach(function (id) { if (want.indexOf(id) < 0 && els[id]) { els[id].el.style.display = 'none'; els[id].leader.style.display = 'none'; els[id].box = null; els[id].at = null; els[id].inView = null; } });
    var pts = {}, keep = [], always = [];
    /* (picture pass) a place under a page element (the journey's ribbon, card or standing line) is not in view either */
    var under = function (q) { for (var j = 0; j < chrome.length; j++) if (covers(chrome[j], q, 24 * u)) return true; return false; };
    var inWin = function (q) { return q.ok && q.x >= EDGE && q.x <= W - EDGE && q.y >= EDGE && q.y <= H - EDGE && !under(q); };
    want.forEach(function (id) {
      /* (fixer) the journey's round numbers stand ONLY on their own place (alarm.places, the first of the list): when it is out of
         view the number is not shown (in_view false), never moved onto another thing; the full labels may still try the others */
      var t = tg[id], c = t ? (compact ? [t] : (t.alts || [t])) : [], k, q = { ok: false }, pick = t;
      for (k = 0; k < c.length; k++) { q = c[k].p ? proj(c[k].p) : { ok: false }; pick = c[k]; if (inWin(q)) break; }      // the first of its places in the window
      els[id].inView = inWin(q);
      pts[id] = q; var o = pick && pick.box ? outline(pick.box) : null; pts[id].B = o; pts[id].p = pick && pick.p;
      var ks = pick && pick.keep ? pick.keep.map(outline).filter(Boolean) : o ? [o] : [];
      ks.forEach(function (k) { keep.push(k); if (id === 'A1' || id === 'A3') always.push(k); });      // never over the alarm's machine nor the red pallets
    });
    /* (picture pass) on the page alone a label first tries to leave the stations' own points free (where the panels' lines
       end: the things of the model), so the model stays readable round the labels */
    var feet = [];
    if (!INMAP && D.panels && D.panels.feet) { var F = D.panels.feet() || {}; Object.keys(F).forEach(function (k) { if (k === 'alarm' || !F[k]) return; var q = proj(F[k]); if (q.ok) feet.push(q); }); }
    var placed = [], leads = [];
    alarm._keep = always.slice();
    /* the leader of a label at r: from its place to the nearest point of r */
    function leadOf(a, r) { return [a.x, a.y, Math.min(Math.max(a.x, r.x), r.x + r.w), Math.min(Math.max(a.y, r.y), r.y + r.h)]; }
    function crosses(s, r, pad) {                 // a segment through a rectangle (its two ends left out)
      for (var i = 2; i <= 22; i++) { var f = i / 24, x = s[0] + (s[2] - s[0]) * f, y = s[1] + (s[3] - s[1]) * f; if (x > r.x - pad && x < r.x + r.w + pad && y > r.y - pad && y < r.y + r.h + pad) return true; }
      return false;
    }
    want.forEach(function (id) {
      var it = els[id], a = pts[id], w = it.size.w, h = it.size.h, found = null;
      if (!inWin(a)) { it.box = null; return; }    // its place is out of the window: no label (as labels.js)
      var B = a.B || { x: a.x, y: a.y, w: 0, h: 0 };
      /* strict: also clear of the other places' dots and things; level 2 lets a leader cross; never over a page element,
         another alarm label, the alarm's machine or the red pallets */
      var clear = function (r, strict, level) {
        if (r.x < EDGE || r.y < EDGE || r.x + r.w > W - EDGE || r.y + r.h > H - EDGE) return false;
        var j, s = leadOf(a, r);
        for (j = 0; j < placed.length; j++) if (hit(r, placed[j], GAP)) return false;
        for (j = 0; j < page.length; j++) if (hit(r, page[j], GAP)) return false;
        for (j = 0; j < always.length; j++) if (hit(r, always[j], 4)) return false;
        for (j = 0; j < want.length; j++) { var p = pts[want[j]]; if (p.ok && covers(r, p, INMAP ? 6 : 12 * u)) return false; }
        if (level < 2) {
          for (j = 0; j < placed.length; j++) if (crosses(s, placed[j], 2)) return false;
          for (j = 0; j < leads.length; j++) if (crosses(leads[j], r, 2)) return false;
        }
        if (strict) for (j = 0; j < keep.length; j++) if (always.indexOf(keep[j]) < 0 && hit(r, keep[j], 2)) return false;
        if (strict) for (j = 0; j < feet.length; j++) if (covers(r, feet[j], 10 * u)) return false;
        return true;
      };
      if (compact) {
        /* the number alone: just above its place, or beside it; (picture pass) beside the box of what it points at when the
           place is inside it (the red pallets), and clear of the tour's aisle counters (page elements here) */
        var offs = [[0, -1], [1, -1], [-1, -1], [1, 0], [-1, 0], [0, 1], [1, 1], [-1, 1]], d0 = INMAP ? 12 : 26 * u;
        for (var k = 0; k < 3 && !found; k++) for (var o = 0; o < offs.length && !found; o++) {
          var dd = d0 * (k + 1), r0 = { x: Math.round(a.x + offs[o][0] * (dd + w / 2) - w / 2), y: Math.round(a.y + offs[o][1] * (dd + h / 2) - h / 2), w: w, h: h };
          if (clear(r0, false, 1)) found = r0;
        }
        for (var dc = 0; dc < REACH.length && !found; dc++) for (var sc = 0; sc < SIDES[id].length && !found; sc++) {
          var pc = place(SIDES[id][sc], a, B, w, h, REACH[dc] * 0.5), rc = { x: Math.round(pc.x), y: Math.round(pc.y), w: w, h: h };
          if (clear(rc, false, 2)) found = rc;
        }
      } else {
        for (var pass = 0; pass < 2 && !found; pass++) for (var di = 0; di < REACH.length && !found; di++) for (var si = 0; si < SIDES[id].length && !found; si++) {
          var p0 = place(SIDES[id][si], a, B, w, h, REACH[di]), r = { x: Math.round(p0.x), y: Math.round(p0.y), w: w, h: h };
          if (clear(r, pass === 0, 1)) found = r;
        }
        /* last resort: the free place nearest to its place, on a grid (first with no leader crossing a label) */
        for (var lv = 1; lv <= 2 && !found; lv++) {
          var best = null, bd = Infinity, stp = INMAP ? 10 : 20 * u;
          for (var gy = EDGE; gy <= H - EDGE - h; gy += stp) for (var gx = EDGE; gx <= W - EDGE - w; gx += stp) {
            var cxg = Math.min(Math.max(a.x, gx), gx + w), cyg = Math.min(Math.max(a.y, gy), gy + h), dq = (cxg - a.x) * (cxg - a.x) + (cyg - a.y) * (cyg - a.y); if (dq >= bd) continue;
            var rg = { x: Math.round(gx), y: Math.round(gy), w: w, h: h }; if (clear(rg, false, lv)) { best = rg; bd = dq; }
          }
          found = best;
        }
      }
      if (!found) { it.box = null; return; }
      placed.push(found); leads.push(leadOf(a, found)); it.box = found; it.at = a;
    });
    /* write */
    IDS.forEach(function (id) {
      var it = els[id]; if (!it) return;
      var ln = it.leader.firstChild, dot = it.leader.lastChild;
      if (!it.box) { it.el.style.display = 'none'; it.leader.style.display = 'none'; return; }
      it.el.style.display = ''; it.el.style.transform = 'translate(' + it.box.x + 'px,' + it.box.y + 'px)';
      alarm.on = true; if (pts[id] && pts[id].p) alarm.places[id] = pts[id].p.slice();
      var a = it.at, r = it.box, nx = Math.min(Math.max(a.x, r.x), r.x + r.w), ny = Math.min(Math.max(a.y, r.y), r.y + r.h);
      if (compact) { var cx = r.x + r.w / 2, cy = r.y + r.h / 2, dx = a.x - cx, dy = a.y - cy, dl = Math.hypot(dx, dy) || 1; nx = cx + dx / dl * r.w / 2; ny = cy + dy / dl * r.h / 2; }
      ln.setAttribute('x1', a.x); ln.setAttribute('y1', a.y); ln.setAttribute('x2', nx); ln.setAttribute('y2', ny);
      dot.setAttribute('cx', a.x); dot.setAttribute('cy', a.y); dot.setAttribute('r', INMAP ? 4 : 7 * u);
      it.leader.style.display = '';
    });
    return finish(was);
  }
  function finish(was) {
    document.body.classList.toggle('dairy-alarm-on', alarm.on);
    publish();
    if (alarm.on !== was) { standingLine(); tellTwin(); }
    return null;
  }
  /* (picture pass) in the twin's map: tell the twin when the four labels stand on the model, so it puts its own alarm ring
     and words over the dairy away while they do (77-plant-in-map.js); they come back when the labels go (a small plate) */
  function tellTwin() {
    if (!INMAP || window.parent === window) return;
    try { window.parent.postMessage({ type: 'dairy-inmap-alarm', on: alarm.on }, window.location.origin); } catch (e) { /* no twin */ }
  }
  /* the standing line (alone): the red marks are drawn, the lots, pallets and customers are the reads' */
  function standingLine() {
    var e = document.querySelector('.dairy-standing'); if (!e || INMAP) return;
    if (standOrig == null) standOrig = e.textContent;
    e.textContent = standOrig + (alarm.on ? ' Red marks of the alarm are drawn; lots, pallets and customers are the reads’ answer.' : '');
  }

  /* window.__state.alarm_labels: the texts exactly as shown */
  function publish() {
    var out = alarm.last || (alarm.last = {});
    IDS.forEach(function (id, i) {
      var lab = built && built[id], it = els[id];
      if (!lab) { delete out[id]; return; }
      out[id] = { n: i + 1, kicker: lab.kicker, head: headShown(lab), title: lab.kicker + ' · ' + headShown(lab), lines: compact ? [] : rowsShown(lab),
        shown: !!(it && it.box), in_view: it && it.inView != null ? it.inView : null, compact: compact, failed: lab.failed || null };
    });
    if (state) state.alarm_labels = out;
  }

  /* ---------- the set handed to the model (live.js draws it; nothing is decided here) ---------- */
  function handOver(s, later) {
    var L = D.live; if (!L || !L.scope) return;
    var v = s && s.alarm ? s.alarm_view : null, n = upTo == null ? 4 : upTo;
    if (!v || !v.counts || (document.body.classList.contains('dairy-journey-on') && upTo == null)) { if (handed) { handed = false; L.scope(null, { later: later }); } return; }
    /* the journey builds up: 2 the machines and lots of the rule, 3 the pallets in store (1 is the alarm's own frame, always drawn) */
    var set = { lots: n >= 3 ? v.lots.all : [], pallets: [], uncertain: n >= 3 ? v.lots.uncertain : [],
      machines: n >= 2 ? v.machines.affected : [], machines_uncertain: n >= 2 ? v.machines.uncertain : [] };
    handed = true; L.scope(set, { later: later });
  }
  var handed = false;
  /* the figures on the things keep clear of the labels: lay them out again when the labels changed without a camera move */
  function others() { if (D.labels && D.labels.layout && D.labels.on) { try { D.labels.layout(); } catch (e) { console.error(e); } } }

  /* ---------- the doors ---------- */
  alarm.init = function (c) {
    if (ctx) return alarm;
    ctx = c;
    document.body.classList.toggle('dairy-alarm-big', !INMAP);
    layer = el('div', 'dairy-alarm' + (INMAP ? ' is-map' : ' is-page'));
    svg = document.createElementNS(NS, 'svg'); svg.setAttribute('class', 'dairy-alarm-leaders'); layer.appendChild(svg);
    document.body.appendChild(layer);
    C.onUpdate(function (camera, canvas) { layout(camera, canvas); });
    window.addEventListener('resize', function () { IDS.forEach(function (id) { if (els[id]) els[id].size = null; }); layout(); });
    /* the journey, an eye-level scene and ui changes switch the labels without a clock step: look, cheaply */
    window.setInterval(function () {
      if (!state || !state.alarm) return;
      var k = !!(D.stops && D.stops.current) + '|' + document.body.classList.contains('dairy-journey-on') + '|' + document.body.classList.contains('bare');
      if (k !== sig) { sig = k; handOver(state, false); layout(); others(); }
    }, 250);
    return alarm;
  };
  /* after every clock step, before live.js draws it (page.js calls this first) */
  alarm.apply = function (s) {
    if (!ctx || !s) return null;
    state = s; built = texts(s); tg = s.alarm ? targets(s) : null;
    alarm.places = {}; if (tg) IDS.forEach(function (id) { if (built[id] && tg[id] && tg[id].p) alarm.places[id] = tg[id].p.slice(); });
    IDS.forEach(function (id, i) { fill(id, built[id], String(i + 1)); });
    handOver(s, true);
    layout();
    return alarm.last;
  };
  alarm.layout = layout;
  alarm.steps = function (n, opts) {
    upTo = n == null ? null : Math.max(0, Math.min(4, Math.floor(+n) || 0));
    compact = !!(opts && opts.compact) && upTo != null;
    if (state) { IDS.forEach(function (id, i) { if (els[id]) fill(id, built && built[id], String(i + 1)); }); handOver(state, false); }
    layout(); others();
    return alarm.last;
  };
  alarm.rects = function () { return IDS.filter(function (id) { return els[id] && els[id].box; }).map(function (id) { var r = els[id].box; return { id: id, x: r.x, y: r.y, w: r.w, h: r.h }; }); };
  alarm.dots = function () { return IDS.filter(function (id) { return els[id] && els[id].box && els[id].at; }).map(function (id) { return { id: id, x: els[id].at.x, y: els[id].at.y }; }); };
  alarm.shown = function (id) { return !!(els[id] && els[id].box); };
  /* what a page element should not cover while the labels stand: the alarm's machine, the red pallets, the labels' places */
  alarm.keepClear = function () {
    if (!alarm.on) return [];
    var out = (alarm._keep || []).map(function (r) { return { x: r.x, y: r.y, w: r.w, h: r.h }; }), m = INMAP ? 6 : 14 * window.innerHeight / 1080;
    alarm.dots().forEach(function (p) { out.push({ x: p.x - m, y: p.y - m, w: 2 * m, h: 2 * m }); });
    /* (picture pass) on the page alone a wider margin round each shown label, so a panel never reads as one block with it */
    if (!INMAP && !compact) alarm.rects().forEach(function (r) { var g = 12 * window.innerHeight / 1080; out.push({ x: r.x - g, y: r.y - g, w: r.w + 2 * g, h: r.h + 2 * g }); });
    return out;
  };
})();
