/* The live 3D dairy (wave 2, task 2A, issue 226): the clock and the records. Draws nothing.
   Classic script, sets DAIRY.data. Uses DAIRY.reads (GET only, never a write) and DAIRY.plan (the silo capacity).

   FROM THE RECORDS: every row in `state` is a row of a read, with its own field names, nothing dropped:
     dairy (days=2)    pasteurisations, make orders, pack runs with their stops, ripening (calculated by the server)
     cold-pallets      every pallet in its recorded bin and its stock type
     moves (days=4)    tanker runs (arrival, end of unloading, or the server's calculated end) and trucks
     lab               intake tests, samples and results (a swab with no result recorded = awaited)
     clean-sheets      each machine's hand cleans; a deep clean's verification is the rule's, from the server
     silos             level per silo (calculated by the server), today's receipts and draws
     alarms            the newest alarm recorded by the clock
     plant             the lines (equipment) and a person's production stops; only on opening and on a jump
     scope, notice     (wave 4) only while an alarm is recorded by the clock, in the same step at the same minute:
                       scope?trigger=<alarm's sample_id>&brief=1 (the rule's lots and windows), then notice?lots=<every
                       lot it names> (pallets in store, despatched, customers). state.scope, state.notice unchanged;
                       state.alarm_view lists, counts and joins them (alarmView below), it decides nothing
   WORKED OUT HERE from those rows (named so on the page): which machine runs at the clock minute (a row started and not
   ended), litres received today (sum of the unloadings ended today), counts. ASSUMED: the silo capacity of plan.js.

   The clock: minutes since 25 Oct 2026 00:00 (record times have no time zone), as on the old 3D page.
   The rule that makes play equal to a jump: every figure belongs to one read time. While playing, the clock moves in
   whole steps (STEP below); each step is one set of reads at exactly that minute, then stateAt(rec, minute). Steps never
   overlap: the next waits for the answers. A page that played to a time and a page opened there hold the same state.
   A run holds records only up to its cursor and this page never moves it: a later time shows the cursor's time.

   Inside the twin (embed=1) the twin owns the clock and hands over its records (dairy, cold, moves, holds, lines and,
   when it holds them, lab and clean-sheets); what it does not hand over is read here once per hand-over, at the
   handed as_of, never per frame. */
(function () {
  'use strict';
  var D = (window.DAIRY = window.DAIRY || {}), R = D.reads, P = D.plan;
  var q = new URLSearchParams(window.location.search);
  var EMBED = q.get('embed') === '1' && window.parent !== window;
  if (!R.defaults.run && !R.defaults.db) R.defaults.db = 'twin';          // the published history, as on the old page

  /* ---------- the clock ---------- */
  var EPOCH = Date.UTC(2026, 9, 25);
  function iso(m) { return new Date(EPOCH + Math.floor(m) * 60000).toISOString().slice(0, 16); }
  function minute(s) {
    if (typeof s === 'number') return s;
    if (!s) return null;
    var v = Date.parse(String(s).slice(0, 16) + 'Z');
    return isNaN(v) ? null : (v - EPOCH) / 60000;
  }
  function M(s) { var v = minute(s); return v == null ? Infinity : v; }      // an end not recorded yet: still open
  function at(s) { var v = minute(s); return v == null ? Infinity : v; }    // a start that is missing never counts as started
  function day(m) { return iso(m).slice(0, 10); }
  function cmp(a, b) { return a < b ? -1 : a > b ? 1 : 0; }
  /* clock minutes per step at each speed (minutes a second): about two steps a second */
  var STEP = { 10: 5, 60: 30, 360: 180 };
  function stepOf(spd) { return STEP[spd] || Math.max(1, Math.round(spd / 2)); }

  var data = {
    iso: iso, minute: minute, STEP: STEP, stepOf: stepOf, embed: EMBED,
    run: R.defaults.run || null, db: R.defaults.run ? null : (R.defaults.db || 'twin'),
    rec: null, state: null, cursor: null, limit: Infinity, capped: false, error: null,
  };
  var now = null, playing = false, spd = 60, lastStep = 0, listeners = [], chain = Promise.resolve(), timer = null, goal = null;
  var lines = [], holds = [];

  /* ---------- reads: one step = one set of reads at exactly one minute ---------- */
  function env(name, params) {
    return R.envelope(name, params).then(function (b) { if (b.cursor) { data.cursor = b.cursor; data.limit = M(b.cursor); } return b.data; });
  }
  function plantRows(plant) {
    /* the lines: each line's effective equipment row (the latest valid_from); a person's production stops from events */
    var by = {};
    (plant.equipment || []).forEach(function (e) { var id = e.line_id; if (!id) return; if (!by[id] || String(e.valid_from || '') > String(by[id].valid_from || '')) by[id] = e; });
    lines = Object.keys(by).sort().map(function (k) { return by[k]; });
    holds = (plant.events || []).filter(function (e) { return /^production_(hold|hold_lifted|resumed)$/.test(e.event_type); });
  }
  /* (wave 4) the newest alarm recorded by the clock: a row with classification 'alarm' (the same rule as stateAt) */
  function alarmAt(rows, T) {
    var alarm = null;
    (rows || []).forEach(function (a) { if (a.classification === 'alarm' && at(a.t_recorded) <= T && (!alarm || cmp(a.t_recorded, alarm.t_recorded) > 0 || (a.t_recorded === alarm.t_recorded && cmp(a.sample_id, alarm.sample_id) > 0))) alarm = a; });
    return alarm;
  }
  /* (wave 4) the rule's answer for the alarm, read at the step's minute: scope (brief) and then notice for every lot it names.
     A failed read is kept as `failed` ('scope' or 'notice'): the page then says "could not be read", never a figure. */
  function scopeRead(a, trigger) {
    return R.envelope('scope', { as_of: a, trigger: trigger, brief: 1 }).then(function (b) { return { data: b.data }; }, function (e) { console.warn('3D dairy: ' + e.message); return { error: e }; });
  }
  function lotsOf(scope) {
    var g = (scope && scope.groups) || {}, out = [];
    ['affected', 'uncertain', 'suspect'].forEach(function (k) { (g[k] || []).forEach(function (x) { if (x && x.lot && out.indexOf(x.lot) < 0) out.push(x.lot); }); });
    return out;
  }
  function alarmReads(a, alarm, pre) {
    if (!alarm) return Promise.resolve(null);
    var trig = alarm.sample_id;
    return (pre && pre.trigger === trig ? pre.p : scopeRead(a, trig)).then(function (s) {
      var out = { trigger: trig, as_of: a, scope: null, notice: null, failed: null };
      if (s.error || !s.data) { out.failed = 'scope'; return out; }
      out.scope = s.data;
      var lots = lotsOf(s.data);
      if (!lots.length) return out;                           // nothing in scope: no notice to ask
      return R.envelope('notice', { as_of: a, lots: lots.join(',') }).then(function (b) { out.notice = b.data; return out; },
        function (e) { console.warn('3D dairy: ' + e.message); out.failed = 'notice'; return out; });
    });
  }
  function readStep(m, withPlant) {
    var a = iso(m), n0 = R.count;
    /* while playing forward the alarm of the last step stays recorded (only a newer one can replace it): its scope read is
       started with the others; used only if the step's own alarms name the same trigger (the answer is the same read) */
    var guess = !withPlant && data.rec && data.rec.alarm_reads && data.rec.alarm_reads.trigger && now != null && m > now ? data.rec.alarm_reads.trigger : null;
    var pre = guess ? { trigger: guess, p: scopeRead(a, guess) } : null;
    return Promise.all([
      env('dairy', { as_of: a, days: 2 }), env('cold-pallets', { as_of: a }), env('moves', { as_of: a, days: 4 }),
      env('lab', { as_of: a, days: 3 }), env('clean-sheets', { as_of: a, days: 14 }), env('silos', { as_of: a, days: 2 }),
      env('alarms', { as_of: a }), withPlant ? env('plant', { as_of: a, window_days: 9 }) : null,
    ]).then(function (r) {
      if (r[7]) plantRows(r[7]);
      return alarmReads(a, alarmAt(r[6], m), pre).then(function (ar) {
        lastStep = R.count - n0;
        return { as_of: a, minute: m, dairy: r[0], cold: r[1], moves: r[2], lab: r[3], sheets: r[4], silos: r[5], alarms: r[6], lines: lines, holds: holds, alarm_reads: ar };
      });
    });
  }

  /* ---------- what is true at a clock minute ---------- */
  /* a person's production stop holds from its time until it is lifted (as the old page and the scope rule read it) */
  function heldAt(rec, line, T) {
    var lifts = {};
    (rec.holds || []).forEach(function (e) { if (e.event_type && e.event_type !== 'production_hold' && e.ref_id != null) lifts[e.ref_id] = Math.min(lifts[e.ref_id] == null ? Infinity : lifts[e.ref_id], M(e.t_event)); });
    for (var i = 0; i < (rec.holds || []).length; i++) {
      var h = rec.holds[i], t, u = Infinity, ln = null, hall = null;
      if (h.event_type === undefined) { t = h.t; ln = h.line ? 'LN-' + String(h.line).replace(/\D+/g, '') : null; hall = h.hall || null; }   // the twin's own list
      else {
        if (h.event_type !== 'production_hold' || (h.status != null && h.status !== 'stopped')) continue;
        var id = String(h.location_id || h.subject_id || ''), l = /^LN-(\d)$/.exec(id), hl = /^(?:HALL-)?([AB])$/.exec(id), det = h.detail || {};
        if (typeof det === 'string') { try { det = JSON.parse(det); } catch (e) { det = {}; } }
        t = minute(h.t_event); u = Math.min(det.t_lifted ? M(det.t_lifted) : Infinity, lifts[h.source_record_id] == null ? Infinity : lifts[h.source_record_id]);
        ln = l ? id : null; hall = hl ? hl[1] : null;
      }
      if (t != null && T >= t && T < u && (ln === line.line_id || (hall && hall === line.hall))) return true;
    }
    return false;
  }
  function openAt(rows, T) {      // the latest row started by T and not ended at T
    var o = null; (rows || []).forEach(function (r) { if (at(r.t_start) <= T && T < M(r.t_end) && (!o || cmp(r.t_start, o.t_start) > 0)) o = r; }); return o;
  }
  function lastAt(rows, T) {      // the latest row ended by T
    var o = null; (rows || []).forEach(function (r) { if (r.t_end && M(r.t_end) <= T && (!o || cmp(r.t_end, o.t_end) > 0)) o = r; }); return o;
  }
  /* (wave 4) state.alarm_view: the reads scope and notice, listed, counted and joined, never decided here (README, Wave 4).
     Joined here: the pallets of cold-pallets whose lot_id the scope names, counted per aisle. The figure shown for the
     pallets in store is notice's own total; `mismatch` says when the join counts another number. */
  function uniq(list) { var o = []; list.forEach(function (x) { if (x != null && o.indexOf(x) < 0) o.push(x); }); return o; }
  function alarmView(alarm, ar, pallets) {
    var v = { trigger: alarm.sample_id, as_of: ar ? ar.as_of : null, failed: ar ? ar.failed : null, pending: !ar, counts: null,
      lots: { affected: [], uncertain: [], suspect: [], all: [] }, window: null, machines: { affected: [], uncertain: [] }, lines: [], in_store: null, left: null };
    var sc = ar && ar.scope; if (!sc) return v;
    var g = sc.groups || {}, ids = function (k) { return uniq((g[k] || []).map(function (x) { return x && x.lot; })); };
    v.counts = sc.counts || null;
    v.lots = { affected: ids('affected'), uncertain: ids('uncertain'), suspect: ids('suspect') };
    v.lots.all = uniq(v.lots.affected.concat(v.lots.uncertain, v.lots.suspect));
    var w = (sc.windows || [])[0];
    v.window = w ? { machine: w.machine, from: w.from, to: w.to, from_basis: w.from_basis, running: w.running } : null;
    v.machines = { affected: uniq((sc.windows || []).concat(sc.grater_windows || []).map(function (x) { return x.machine; })),
      uncertain: uniq((sc.uncertainty_windows || []).map(function (x) { return x.machine; })) };
    var nt = ar.notice; if (!nt) return v;
    v.lines = uniq((nt.lots || []).map(function (l) { return l.line_id; })).sort();
    var all = {}, unc = {}, rows = [], by = {};
    v.lots.all.forEach(function (l) { all[l] = true; }); v.lots.uncertain.forEach(function (l) { unc[l] = true; });
    (pallets || []).forEach(function (p) { if (all[p.lot_id]) { rows.push(p); if (p.aisle) by[p.aisle] = (by[p.aisle] || 0) + 1; } });
    var t = nt.totals || {}, n = t.pallets_in_cold_store;
    v.in_store = { pallets: n == null ? null : n, by_aisle: by, rows: rows,
      held: rows.filter(function (p) { return p.stock_type && p.stock_type !== 'unrestricted'; }).length,
      uncertain: rows.filter(function (p) { return unc[p.lot_id]; }).length, mismatch: n == null || rows.length !== n };
    v.left = { pallets: t.pallets_despatched == null ? null : t.pallets_despatched, customers: t.customers == null ? null : t.customers,
      on_road: { pallets: t.pallets_on_trucks == null ? null : t.pallets_on_trucks, trucks: t.trucks_on_road == null ? null : t.trucks_on_road },
      list: (nt.customers || []).map(function (c) { return { name: c.name, town: c.town == null ? null : c.town, channel: c.channel, pallets: c.pallets, pallets_arrived: c.pallets_arrived }; }) };
    return v;
  }
  function stateAt(rec, T) {
    var d = rec.dairy || {}, mv = rec.moves || {}, lab = rec.lab || {}, cold = rec.cold || {}, si = rec.silos || {}, today = day(T);
    /* reception */
    var runs = mv.tanker_runs || [], byRun = function (a, b) { return cmp(a.t_arrive, b.t_arrive) || cmp(a.run_id, b.run_id); };
    var atBay = runs.filter(function (r) { return !r.open && at(r.t_arrive) <= T && T < M(r.t_unload_end || r.t_unload_end_calculated); }).sort(byRun);
    var onRoad = runs.filter(function (r) { return at(r.t_depart) <= T && T < M(r.t_arrive); }).sort(function (a, b) { return cmp(a.t_depart, b.t_depart) || cmp(a.run_id, b.run_id); });
    var bayIds = atBay.map(function (r) { return r.run_id; });
    var tests = (lab.intake_tests || []).filter(function (x) { return bayIds.indexOf(x.run_id) >= 0 && at(x.t_tested) <= T; })
      .sort(function (a, b) { return cmp(a.t_recorded, b.t_recorded) || cmp(a.t_tested, b.t_tested) || cmp(a.test_id, b.test_id); });
    var ended = runs.filter(function (r) { return r.t_unload_end && day(minute(r.t_unload_end)) === today && M(r.t_unload_end) <= T; });
    var reception = { at_bay: atBay, on_road: onRoad, intake_tests: tests,
      received_today: { litres: ended.reduce(function (s, r) { return s + (+r.litres || 0); }, 0), loads: ended.length, basis: 'calculated' } };
    /* silos: the server's rows, each with today's receipts and draws (ended today, by the clock) */
    var todays = function (rows, id) { return (rows || []).filter(function (r) { return r.silo_id === id && r.t_end && day(minute(r.t_end)) === today && M(r.t_end) <= T; }); };
    var siloRows = (si.silos || []).map(function (s) { return Object.assign({}, s, { receipts: todays(si.receipts, s.silo_id), draws: todays(si.draws, s.silo_id) }); });
    var silos = { rows: siloRows, total_litres: siloRows.reduce(function (s, r) { return s + (+r.level_litres || 0); }, 0), capacity_litres_assumed: P.silo.capacityLitres };
    /* pasteurisers and vats: running from a recorded start to a recorded end */
    var ids = function (list, rows, key) { var a = (list || []).slice(); (rows || []).forEach(function (r) { if (r[key] && a.indexOf(r[key]) < 0) a.push(r[key]); }); return a.sort(); };
    var pasteurisers = ids(d.pasteurisers, d.pasteurisation, 'pasteuriser_id').map(function (id) {
      var rows = (d.pasteurisation || []).filter(function (r) { return r.pasteuriser_id === id; }), o = openAt(rows, T);
      return { pasteuriser_id: id, state: o ? 'running' : 'idle', row: o, last: lastAt(rows, T) };
    });
    var vats = ids(d.vats, d.make_orders, 'vat_id').map(function (id) {
      var rows = (d.make_orders || []).filter(function (r) { return r.vat_id === id; }), o = openAt(rows, T);
      return { vat_id: id, state: o ? 'making' : 'empty', row: o, last: lastAt(rows, T) };
    });
    var rp = d.ripening || {}, ripening = { kg: rp.kg == null ? null : rp.kg, make_lots: rp.make_lots == null ? null : rp.make_lots, basis: rp.basis || null };
    /* lines: running, stopped (a recorded stop, or a person's production stop) or idle; the machine's last deep clean; swabs awaited */
    var machines = (rec.sheets && rec.sheets.machines) || [], results = lab.results || [];
    var hasResult = function (id) { return results.some(function (x) { return x.sample_id === id && at(x.t_recorded) <= T; }); };
    var lineRows = (rec.lines || []).map(function (e) {
      var rows = (d.pack_runs || []).filter(function (r) { return r.line_id === e.line_id; }), o = openAt(rows, T), state = 'idle', reason = null;
      if (heldAt(rec, e, T)) { state = 'stopped'; reason = 'stopped by a person’s decision'; }
      else if (o) {
        var s = (o.stops || []).filter(function (x) { return at(x.t_start) <= T && T < M(x.t_end); })[0];
        state = s ? 'stopped' : 'running'; reason = s ? (s.reason || null) : null;
      }
      var mc = machines.filter(function (x) { return x.equipment === e.machine_id; })[0], deep = null;
      ((mc && mc.cleans) || []).forEach(function (c) { if (c.clean_type === 'deep' && at(c.t_start) <= T && (!deep || cmp(c.t_start, deep.t_start) > 0)) deep = c; });
      var swabs = (lab.samples || []).filter(function (x) { return (x.equipment_id === e.machine_id || x.equipment_id === e.line_id) && at(x.t_taken) <= T && !hasResult(x.sample_id); })
        .sort(function (a, b) { return cmp(a.t_taken, b.t_taken) || cmp(a.sample_id, b.sample_id); });
      return { line_id: e.line_id, hall: e.hall, machine_id: e.machine_id, kind: e.kind, state: state, reason: reason, row: o, last: lastAt(rows, T),
        clean: deep ? { row: deep, verified: !!(deep.verification && deep.verification.verified === true) } : null, swabs_awaited: swabs };
    });
    /* cold store */
    var pallets = cold.pallets || [], byAisle = {};
    pallets.forEach(function (p) { if (p.aisle) byAisle[p.aisle] = (byAisle[p.aisle] || 0) + 1; });
    var coldState = { pallets: pallets, count: cold.count == null ? pallets.length : cold.count, held: cold.held || 0, lots: cold.lots == null ? null : cold.lots, by_aisle: byAisle, in_scope: null };
    /* dock: a truck loads from its recorded loading start until its recorded departure (a planned departure is not one) */
    var planned = function (t, k) { return (t.planned || []).indexOf(k) >= 0; };
    var trucks = mv.trucks || [];
    var loading = trucks.filter(function (t) { return at(t.t_load_start) <= T && (planned(t, 't_depart') || T < M(t.t_depart)); })
      .sort(function (a, b) { return cmp(a.t_load_start, b.t_load_start) || cmp(a.truck_id, b.truck_id); });
    var departed = trucks.filter(function (t) { return !planned(t, 't_depart') && t.t_depart && day(minute(t.t_depart)) === today && M(t.t_depart) <= T; }).length;
    /* the newest alarm recorded by the clock */
    var alarm = alarmAt(rec.alarms, T);
    /* (wave 4) the rule's answer for that alarm, read at the records' own time (scope and notice of the same step) */
    var ar = alarm && rec.alarm_reads && rec.alarm_reads.trigger === alarm.sample_id ? rec.alarm_reads : null;
    var view = alarm ? alarmView(alarm, ar, pallets) : null;
    if (view && view.in_store) coldState.in_scope = view.in_store.pallets;
    var n = function (list, k, v) { return list.filter(function (x) { return x[k] === v; }).length; };
    return {
      as_of: iso(T), minute: T, run: data.run, db: data.db, cursor: data.cursor, capped: data.capped, playing: playing, speed: spd, embed: EMBED,
      records_as_of: rec.as_of,
      reception: reception, silos: silos, pasteurisers: pasteurisers, vats: vats, ripening: ripening, lines: lineRows, cold: coldState,
      dock: { loading: loading, departed_today: departed }, alarm: alarm,
      scope: ar && ar.scope ? ar.scope : null, notice: ar && ar.notice ? ar.notice : null, alarm_view: view,
      counts: { tankers_at_bay: atBay.length, tankers_on_road: onRoad.length, silos_holding: siloRows.filter(function (s) { return +s.level_litres > 0; }).length,
        pasteurisers_running: n(pasteurisers, 'state', 'running'), vats_making: n(vats, 'state', 'making'),
        lines_running: n(lineRows, 'state', 'running'), lines_stopped: n(lineRows, 'state', 'stopped'), lines_idle: n(lineRows, 'state', 'idle'),
        pallets: pallets.length, pallets_held: pallets.filter(function (p) { return p.stock_type && p.stock_type !== 'unrestricted'; }).length, trucks_loading: loading.length },
      reads: { count: R.count, last_step: lastStep },
    };
  }

  /* ---------- the steps (alone) ---------- */
  function emit(s) { data.state = s; listeners.forEach(function (fn) { try { fn(s); } catch (e) { console.error(e); } }); return s; }
  function fail(e) { data.error = String((e && e.message) || e); playing = false; listeners.forEach(function (fn) { if (fn.onError) fn.onError(e); }); throw e; }
  function cap(m) {
    m = Math.floor(m);
    data.capped = m > data.limit;
    return data.capped ? Math.floor(data.limit) : m;
  }
  /* one step, after any step under way (never two at once) */
  function step(m, withPlant) {
    var job = chain.then(function () {
      return readStep(m, withPlant).then(function (rec) { now = m; data.rec = rec; return emit(stateAt(rec, m)); });
    });
    chain = job.catch(function () {});
    return job.catch(fail);
  }
  function learnCursor() {
    if (!data.run) return Promise.resolve();
    return env('cold-pallets', { as_of: iso(0) });              // the first answer tells the cursor
  }
  data.start = function () {
    if (EMBED) return fromTwin();
    return learnCursor().then(function () {
      var asked = minute(q.get('as_of')), m = asked != null ? asked : (isFinite(data.limit) ? data.limit : minute('2026-11-03T15:00'));
      if (q.get('speed') && +q.get('speed') > 0) spd = +q.get('speed');
      return step(cap(m), true);
    });
  };
  data.go = function (x) {
    var m = minute(x);
    if (m == null || !isFinite(m)) return Promise.reject(new Error('Not a clock time: ' + x));
    stop();
    if (EMBED) { window.parent.postMessage({ src: 'twin-3d', kind: 'go', minute: Math.floor(m) }, window.location.origin); return waitFor(Math.floor(m)); }
    return step(cap(m), true);
  };
  function stop() { playing = false; goal = null; if (timer) { clearTimeout(timer); timer = null; } }
  /* playing: one step, then wait so that the clock keeps its speed (a slow answer slows the clock, never skips a step) */
  function tick() {
    timer = null;
    if (!playing) return;
    var size = stepOf(spd), end = Math.min(goal ? goal.m : Infinity, Math.floor(data.limit));
    var next = Math.min(now + size, end);
    if (next <= now) { finish(); return; }
    var t0 = performance.now();
    if (next >= end) playing = false;                            // the last step: the state it gives says paused
    step(next, false).then(function () {
      if (!playing) { finish(); return; }
      timer = setTimeout(tick, Math.max(0, (size / spd) * 1000 - (performance.now() - t0)));
    }, function () { finish(); });
  }
  function finish() {
    var g = goal; stop();
    if (data.state) { data.state.playing = false; emit(data.state); }
    if (g) g.done(data.state);
  }
  data.play = function (on) {
    if (EMBED) return;
    on = !!on;
    if (on === playing) return;
    if (!on) { finish(); return; }
    if (now == null || now >= Math.floor(data.limit)) { if (data.state) emit(data.state); return; }
    playing = true; if (data.state) { data.state.playing = true; emit(data.state); }
    timer = setTimeout(tick, 0);
  };
  data.playTo = function (x, speed) {
    var m = minute(x);
    if (m == null) return Promise.reject(new Error('Not a clock time: ' + x));
    if (speed) data.speed(speed);
    stop();
    m = Math.floor(Math.min(m, data.limit));
    if (m <= now) return step(m, true);
    return new Promise(function (done) { goal = { m: m, done: done }; playing = true; timer = setTimeout(tick, 0); });
  };
  data.speed = function (v) { if (v > 0) spd = +v; if (data.state) { data.state.speed = spd; emit(data.state); } return spd; };
  data.on = function (fn, onError) { if (onError) fn.onError = onError; listeners.push(fn); return fn; };
  data.status = function () { return { minute: now, playing: playing, speed: spd, limit: data.limit, cursor: data.cursor, capped: data.capped, step: stepOf(spd) }; };
  data.stateAt = stateAt;
  data.readStep = readStep;

  /* ---------- inside the twin ---------- */
  var inbox = { records: null, clock: null }, waiters = [];
  function waitFor(m) { return new Promise(function (ok) { var w = { m: m, ok: ok }; waiters.push(w); setTimeout(function () { var i = waiters.indexOf(w); if (i >= 0) { waiters.splice(i, 1); ok(data.state); } }, 15000); }); }
  function settle(s) { waiters = waiters.filter(function (w) { if (s && s.minute === w.m) { w.ok(s); return false; } return true; }); }
  /* the twin's records, completed with the reads it does not hand over (at the handed as_of, once per hand-over) */
  function handOver(msg) {
    var a = msg.as_of, opt = function (name, p) { return R.envelope(name, Object.assign({ as_of: a }, p)).then(function (b) { return b.data; }, function (e) { console.warn('3D dairy: ' + e.message); return null; }); };
    var n0 = R.count;
    return Promise.all([opt('silos', { days: 2 }), msg.lab != null ? msg.lab : opt('lab', { days: 3 }), msg.cleanSheets != null ? msg.cleanSheets : opt('clean-sheets', { days: 14 }),
      msg.alarms != null ? msg.alarms : opt('alarms', {})]).then(function (r) {
      if (msg.lines && msg.lines.length) plantRows({ equipment: msg.lines, events: [] });
      /* (wave 4) the rule's answer for the alarm at the handed as_of, once per hand-over, like silos and alarms */
      return alarmReads(a, alarmAt(r[3], minute(a)), null).then(function (ar) {
        lastStep = R.count - n0;
        return { as_of: a, minute: minute(a), dairy: msg.dairy, cold: msg.cold, moves: msg.moves, lab: r[1], sheets: r[2], silos: r[0], alarms: r[3], lines: lines, holds: msg.holds || [], alarm_reads: ar };
      });
    });
  }
  function fromTwin() {
    return new Promise(function (ready) {
      var started = false;
      function show() { if (!data.rec || now == null) return; var s = emit(stateAt(data.rec, now)); settle(s); if (!started) { started = true; ready(s); } }
      window.addEventListener('message', function (e) {
        var m = e.data;
        if (e.origin !== window.location.origin || e.source !== window.parent || !m || m.src !== 'twin') return;
        if (m.kind === 'records') {
          inbox.records = m;
          chain = chain.then(function () { return handOver(m).then(function (rec) { if (inbox.records === m) { data.rec = rec; show(); } }); }).catch(function (err) { console.error(err); });
        } else if (m.kind === 'clock') {
          inbox.clock = m; now = Math.floor(m.T); playing = !!m.playing; spd = m.spd || spd;
          data.twin = { run: !!m.run, view: m.view, shown: m.shown };
          show();
        }
      });
      window.parent.postMessage({ src: 'twin-3d', kind: 'hello' }, window.location.origin);
    });
  }

  D.data = data;
})();
