/* The live 3D dairy (wave 2, task 2C, issue 229): Follow. A click on a thing in the model follows its batch: the batch
   turns amber through the whole plant (live.js draws the amber), its record card opens, a small bar says what is followed.
   Classic script, sets DAIRY.follow (and window.__follow for a checker). Uses DAIRY.reads (GET only), DAIRY.live.pick and
   .mark, DAIRY.panels.card, DAIRY.cards; each only when it is there.

   FROM THE RECORDS:
     a pallet, a line, a truck give a pack lot (the pallet's lot_id; the line's running or last pack run; the truck's lots[]).
     From a pack lot ONE read `trace?lots=...` at the page's as_of gives the batch: lots, make lots, silo lots, tanker runs,
     farms, pallets, trucks (its nodes of type truck), customers. The counts on the bar are the counts of that answer.
     A vat, a pasteuriser, a silo, a tanker: the records cannot trace forward from these (the milk arriving now is sliced
     about six weeks later), so only what the page's own records link is marked: a make lot with its vat, its
     pasteurisation row and the silo draw that names it; a silo lot with its draws (make lots) and receipts (tanker runs);
     a tanker run with its silo receipt. The bar then says "The records trace from a pack lot. This batch has no pack lot yet."
     Nothing is guessed: a link that is not in a record is not drawn.
   DRAWN: the amber itself (live.js), the bar.
   When the trace is read again: the trace's pallets, trucks and customers depend on the clock (a pallet appears at its
   put-away, a truck at its loading). The trace is read once per click; then again after a jump (the clock moved while not
   playing) and, while the clock plays, at most once every 180 clock minutes (6 steps at 1 h/s). Never per frame.

   Doors: DAIRY.follow.lot(lotId) -> promise of `current`; .pick(pick) -> promise; .clear(); .current (null or
   { kind, id, lot, make_lot, set, counts, traced, as_of, line }); address ?follow=L263053A. */
(function () {
  'use strict';
  var D = (window.DAIRY = window.DAIRY || {});
  var q = new URLSearchParams(window.location.search);
  var REREAD_PLAYING = 180;                       // clock minutes between two trace reads while the clock plays
  var HONEST = 'The records trace from a pack lot. This batch has no pack lot yet.';
  var ctx = null, bar = null, token = 0, down = null;
  var follow = { current: null, busy: false };

  function $el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = String(text); return e; }
  function state() { return (D.data && D.data.state) || window.__state || null; }
  function rec() { return (D.data && D.data.rec) || {}; }
  function uniq(a) { var o = []; (a || []).forEach(function (x) { if (x != null && x !== '' && o.indexOf(x) < 0) o.push(x); }); return o; }
  function plural(n, one, many) { return n + ' ' + (n === 1 ? one : (many || one + 's')); }
  function publish() { window.__follow = follow.current ? JSON.parse(JSON.stringify(follow.current)) : null; }
  function setMode(m) { if (D.page && D.page.mode !== 'journey') D.page.mode = m; }

  function mark(set) { try { if (D.live && D.live.mark) D.live.mark(set); } catch (e) { console.error(e); } if (ctx && ctx.redraw) ctx.redraw(); }
  function showCard(pick) {
    try { if (D.panels && D.panels.card) { D.panels.card(pick); return; } } catch (e) { console.error(e); }
    if (!pick && D.cards) D.cards.clearCard();
  }

  /* ---------- the bar ---------- */
  function ensureBar() {
    if (bar && bar.isConnected) return bar;
    bar = $el('div', 'dairy-follow'); bar.setAttribute('role', 'status'); bar.hidden = true;
    var t = $el('div', 'dairy-follow-t'), c = $el('div', 'dairy-follow-c'), h = $el('div', 'dairy-follow-h'), x = $el('button', 'dairy-follow-x', '×');
    x.type = 'button'; x.setAttribute('aria-label', 'Stop following'); x.title = 'Stop following (Esc)';
    x.addEventListener('click', function () { follow.clear(); });
    bar.appendChild(t); bar.appendChild(c); bar.appendChild(h); bar.appendChild(x); document.body.appendChild(bar);
    return bar;
  }
  /* the bar: "Following lot L263053A" on the first line, what the trace gives on the second (the sentence is cut at its colon) */
  function say(text, honest) {
    var b = ensureBar(), i = (text || '').indexOf(': ');
    b.children[0].textContent = i > 0 ? text.slice(0, i) : (text || '');
    b.children[1].textContent = i > 0 ? text.slice(i + 2).split(', ').join(' · ') : ''; b.children[1].hidden = !(i > 0);
    b.children[2].textContent = honest || ''; b.children[2].hidden = !honest;
    b.hidden = !text;
    relayout();
  }
  /* the station panels keep clear of the bar: they are laid out again after every cards.update */
  function relayout() { try { if (ctx && D.cards && D.cards.update) D.cards.update(ctx.camera, ctx.canvas); } catch (e) { console.error(e); } }

  /* ---------- the batch of a pack lot: one trace read ---------- */
  function traceSet(d) {
    var trucks = uniq((d.nodes || []).filter(function (n) { return n.type === 'truck'; }).map(function (n) { return n.id; }));
    (d.deliveries || []).forEach(function (x) { if (x.truck_id && trucks.indexOf(x.truck_id) < 0) trucks.push(x.truck_id); });
    var set = { lots: uniq(d.lots), make_lots: uniq(d.make_lots), silo_lots: uniq(d.silo_lots), tanker_runs: uniq(d.tanker_runs), pallets: uniq(d.pallets), trucks: trucks };
    var counts = { lots: set.lots.length, pallets: set.pallets.length, make_lots: set.make_lots.length, silo_lots: set.silo_lots.length,
      tanker_runs: set.tanker_runs.length, farms: uniq(d.farms).length, trucks: trucks.length, customers: uniq((d.customers || []).map(function (c) { return typeof c === 'string' ? c : c.customer_gln; })).length };
    return { set: set, counts: counts };
  }
  function lotWords(c) {
    return plural(c.pallets, 'pallet') + ', ' + plural(c.make_lots, 'make lot') + ', ' + plural(c.silo_lots, 'silo lot') + ', ' +
      plural(c.tanker_runs, 'tanker run') + ', ' + plural(c.farms, 'farm') + ', ' + plural(c.trucks, 'truck') + ', ' + plural(c.customers, 'customer');
  }
  function readTrace(lots, my) {
    var s = state(), asOf = s ? s.as_of : undefined;
    follow.busy = true;
    return D.reads.get('trace', { as_of: asOf, lots: lots.join(',') }).then(function (d) {
      if (my !== token) return null;
      var t = traceSet(d), lotNode = (d.nodes || []).filter(function (n) { return n.id === lots[0]; })[0];
      follow.busy = false;
      return { set: t.set, counts: t.counts, as_of: d.as_of || asOf, minute: D.data ? D.data.minute(d.as_of || asOf) : null, node: lotNode && lotNode.record };
    }, function (e) { if (my === token) follow.busy = false; throw e; });
  }
  function followLots(lots, from) {
    var my = ++token;
    lots = uniq(lots);
    setMode('follow');
    say('Reading the trace of lot ' + lots.join(', ') + '…');
    return readTrace(lots, my).then(function (r) {
      if (!r) return follow.current;
      follow.current = { kind: from.kind, id: from.id, lot: lots[0], lots: lots, traced: true, set: r.set, counts: r.counts, as_of: r.as_of, minute: r.minute, line: '' };
      follow.current.line = 'Following lot ' + lots.join(', ') + ': ' + lotWords(r.counts);
      say(follow.current.line, r.counts.trucks === 0 && r.counts.pallets > 0 ? 'No truck has loaded this lot by the time shown.' : '');
      mark(r.set);
      if (from.card === 'lot' && D.cards && r.node && (!D.page || D.page.mode !== 'journey')) lotCard(r.node);
      publish();
      return follow.current;
    }).catch(function (e) {
      if (my !== token) return follow.current;
      say('The trace could not be read: ' + ((e && e.message) || e)); console.error(e);
      throw e;
    });
  }
  /* the card of a pack lot followed by its id (no thing was clicked): its record in the trace */
  function lotCard(r) {
    var anchor = null, s = state(), ln = s && (s.lines || []).filter(function (l) { return (l.row && l.row.lot_id === r.lot_id) || (l.last && l.last.lot_id === r.lot_id); })[0];
    if (ln && D.plan) anchor = D.plan.anchor(ln.machine_id) || D.plan.anchor(ln.line_id);
    var c = D.cards.card({ kicker: 'Pack lot · ' + r.lot_id, value: D.cards.num(r.qty), unit: r.unit || '', sub: 'Followed through the plant in amber',
      record: r.source_record_id, time: r.t_recorded || r.t_event, source: 'records', anchor: anchor, side: 'right' });
    if (c) c.classList.add('is-live');
    relayout();
  }

  /* ---------- what the page's own records link, for a thing with no pack lot yet ---------- */
  function makeLotSet(m, s, r) {
    var set = { lots: [], make_lots: [m], silo_lots: [], tanker_runs: [], pallets: [], trucks: [] }, ex = { vats: [], pasteurisers: [] };
    ((r.dairy && r.dairy.make_orders) || []).forEach(function (x) { if (x.make_lot_id === m && x.vat_id) ex.vats.push(x.vat_id); });
    ((r.dairy && r.dairy.pasteurisation) || []).forEach(function (x) { if (x.make_lot_id === m && x.pasteuriser_id) ex.pasteurisers.push(x.pasteuriser_id); });
    ((r.silos && r.silos.draws) || []).forEach(function (x) { if (x.make_lot_id === m && x.silo_lot_id && at(x.t_recorded || x.t_end, s)) set.silo_lots.push(x.silo_lot_id); });
    set.silo_lots = uniq(set.silo_lots); ex.vats = uniq(ex.vats); ex.pasteurisers = uniq(ex.pasteurisers);
    return { set: set, words: 'Following make lot ' + m + (ex.vats.length ? ' (' + ex.vats.concat(ex.pasteurisers).join(', ') + ')' : '') + (set.silo_lots.length ? ', milk from silo lot ' + set.silo_lots.join(', ') : '') };
  }
  function at(t, s) { return !t || !s || !D.data || D.data.minute(t) <= s.minute; }    // a record already written at the clock
  function upstream(pick, s, r) {
    var row = pick.row || {}, k = pick.kind, id = pick.id;
    if (k === 'vat' || k === 'pasteuriser') {
      var list = k === 'vat' ? s.vats : s.pasteurisers, key = k === 'vat' ? 'vat_id' : 'pasteuriser_id';
      var e = (list || []).filter(function (x) { return x[key] === id; })[0] || {};
      var o = row.make_lot_id ? row : (e.row || (row.row) || e.last || row.last || {});
      if (!o.make_lot_id) return { set: null, words: (k === 'vat' ? 'Vat ' : 'Pasteuriser ') + id + ': no make lot recorded by the time shown.' };
      return makeLotSet(o.make_lot_id, s, r);
    }
    if (k === 'silo') {
      var sr = row.silo_id ? row : ((s.silos && s.silos.rows) || []).filter(function (x) { return x.silo_id === id; })[0] || {};
      var lot = sr.silo_lot_id;
      var draws = ((r.silos && r.silos.draws) || []).filter(function (x) { return (lot ? x.silo_lot_id === lot : x.silo_id === id) && at(x.t_recorded || x.t_end, s); });
      var rcpt = ((r.silos && r.silos.receipts) || []).filter(function (x) { return (lot ? x.silo_lot_id === lot : x.silo_id === id) && at(x.t_recorded || x.t_end, s); });
      if (!lot) return { set: null, words: 'Silo ' + id + ': no silo lot in it by the time shown.' };
      var set = { lots: [], make_lots: uniq(draws.map(function (x) { return x.make_lot_id; })), silo_lots: [lot], tanker_runs: uniq(rcpt.map(function (x) { return x.run_id; })), pallets: [], trucks: [] };
      return { set: set, words: 'Following silo lot ' + lot + ' in ' + id + ': ' + plural(set.tanker_runs.length, 'tanker load') + ' in, ' + plural(set.make_lots.length, 'make lot') + ' drawn' };
    }
    if (k === 'tanker') {
      var run = row.run_id || id;
      var rc = ((r.silos && r.silos.receipts) || []).filter(function (x) { return x.run_id === run && at(x.t_recorded || x.t_end, s); });
      var set2 = { lots: [], make_lots: [], silo_lots: uniq(rc.map(function (x) { return x.silo_lot_id; })), tanker_runs: [run], pallets: [], trucks: [] };
      return { set: set2, words: 'Following tanker run ' + run + (set2.silo_lots.length ? ', unloaded into silo lot ' + set2.silo_lots.join(', ') : ', not unloaded into a silo by the time shown') };
    }
    return null;
  }

  /* ---------- the pack lot of a pallet, a line, a truck ---------- */
  function packLots(pick, s) {
    var row = pick.row || {}, k = pick.kind, id = pick.id;
    if (k === 'pallet') {
      if (row.lot_id) return [row.lot_id];
      var p = ((s.cold && s.cold.pallets) || []).filter(function (x) { return x.pallet_id === id; })[0];
      return p && p.lot_id ? [p.lot_id] : [];
    }
    if (k === 'line') {
      var l = (s.lines || []).filter(function (x) { return x.line_id === id || x.machine_id === id; })[0] || row;
      var o = (l.row && l.row.lot_id ? l.row : null) || (row.lot_id ? row : null) || (l.last && l.last.lot_id ? l.last : null) || (row.row && row.row.lot_id ? row.row : null) || (row.last && row.last.lot_id ? row.last : null);
      return o ? [o.lot_id] : [];
    }
    if (k === 'truck') {                                    // a truck's lots are recorded at its departure
      var lotIds = function (list) { return uniq((list || []).map(function (x) { return typeof x === 'string' ? x : x && x.lot_id; })); };
      if (row.lots && row.lots.length) return lotIds(row.lots);
      var t = (((rec().moves) || {}).trucks || []).filter(function (x) { return x.truck_id === id; })[0];
      return t ? lotIds(t.lots) : [];
    }
    return null;
  }

  /* ---------- a pick (from a click, or given) ---------- */
  follow.pick = function (pick) {
    if (!pick) { follow.clear(); return Promise.resolve(null); }
    var s = state(); if (!s) return Promise.resolve(null);
    setMode('follow');
    showCard(pick);
    var lots = packLots(pick, s);
    if (lots) {
      if (!lots.length) { token++; mark(null); follow.current = { kind: pick.kind, id: pick.id, lot: null, traced: false, set: null, counts: null, line: pick.id + ': no pack lot recorded by the time shown.' }; say(follow.current.line); publish(); return Promise.resolve(follow.current); }
      return followLots(lots, { kind: pick.kind, id: pick.id });
    }
    var u = upstream(pick, s, rec());
    token++;
    if (!u) { follow.clear(); return Promise.resolve(null); }
    follow.current = { kind: pick.kind, id: pick.id, lot: null, traced: false, set: u.set, counts: u.set ? { make_lots: u.set.make_lots.length, silo_lots: u.set.silo_lots.length, tanker_runs: u.set.tanker_runs.length } : null, as_of: s.as_of, minute: s.minute, line: u.words };
    say(u.words, HONEST);
    mark(u.set);
    publish();
    return Promise.resolve(follow.current);
  };
  follow.lot = function (lotId) {
    if (!lotId) return Promise.reject(new Error('follow.lot needs a lot id'));
    return followLots([String(lotId)], { kind: 'lot', id: String(lotId), card: 'lot' });
  };
  follow.clear = function () {
    token++; follow.busy = false;
    var had = !!follow.current; follow.current = null;
    mark(null); say('');
    if (had && (!D.page || D.page.mode !== 'journey')) showCard(null);
    setMode('live'); publish();
  };
  follow.HONEST = HONEST;

  /* ---------- after each clock step: read the trace again after a jump, or every 180 clock minutes while playing ---------- */
  function onStep(s) {
    var c = follow.current;
    if (!c || !c.traced || c.minute == null || follow.busy || s.minute === c.minute) return;
    if (D.page && D.page.mode === 'journey') return;
    var jump = !s.playing, far = Math.abs(s.minute - c.minute) >= REREAD_PLAYING;
    if (!jump && !far) return;
    var my = ++token;
    readTrace(c.lots, my).then(function (r) {
      if (!r || !follow.current) return;
      follow.current.set = r.set; follow.current.counts = r.counts; follow.current.as_of = r.as_of; follow.current.minute = r.minute;
      follow.current.line = 'Following lot ' + c.lots.join(', ') + ': ' + lotWords(r.counts);
      say(follow.current.line, r.counts.trucks === 0 && r.counts.pallets > 0 ? 'No truck has loaded this lot by the time shown.' : '');
      mark(r.set); publish();
    }).catch(function (e) { console.error(e); });
  }

  /* ---------- a click (not a drag) on the canvas ---------- */
  function onDown(e) { if (e.button !== 0) { down = null; return; } down = { x: e.clientX, y: e.clientY, t: performance.now() }; }
  function onUp(e) {
    var d = down; down = null;
    if (!d || e.button !== 0) return;
    if (Math.hypot(e.clientX - d.x, e.clientY - d.y) > 5 || performance.now() - d.t > 300) return;
    if (D.page && D.page.mode === 'journey') return;          // the journey owns the amber while it runs
    var r = ctx.canvas.getBoundingClientRect(), nx = (e.clientX - r.left) / r.width * 2 - 1, ny = -((e.clientY - r.top) / r.height) * 2 + 1, pick = null;
    try { pick = D.live && D.live.pick ? D.live.pick(nx, ny) : null; } catch (err) { console.error(err); }
    if (pick) follow.pick(pick).catch(function (err) { console.error(err); });
    else if (follow.current || (D.page && D.page.mode === 'follow')) follow.clear();
  }

  follow.init = function (c) {
    ctx = c; ensureBar();
    c.canvas.addEventListener('pointerdown', onDown);
    c.canvas.addEventListener('pointerup', onUp);
    window.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape' || (D.page && D.page.mode === 'journey')) return;
      if (e.target && /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
      if (follow.current || (D.page && D.page.mode === 'follow')) { follow.clear(); e.preventDefault(); }
    });
    if (D.data && D.data.on) D.data.on(onStep);
    var lot = q.get('follow');
    if (lot) whenReady(function () { follow.lot(lot).catch(function (e) { console.error(e); }); });
  };
  function whenReady(fn) { (function wait() { if (window.__ready) fn(); else setTimeout(wait, 100); })(); }

  publish();
  D.follow = follow;
})();
