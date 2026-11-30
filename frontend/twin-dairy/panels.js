/* The live 3D dairy (wave 2, task 2B, issue 227): the station panels on the twin's clock, the one record card, the
   clock and the standing line. Classic script, sets DAIRY.panels. Uses cards.js (the panel, the card, project) and
   plan.js (where each station is); draws nothing in 3D and reads nothing: every figure comes from `state`
   (data.js), the reads of ONE clock minute, state.as_of. Nothing is remembered from an earlier step except, to decide
   a flash, which records the last step held.

   Which read each panel's figures come from (all through data.js's state):
     Reception      moves.tanker_runs (at the bays, on the way; litres on board = the server's sum of the recorded farm
                    pickups, calculated) and lab.intake_tests of the tankers at a bay; received today = sum of the
                    unloadings ended today (calculated by data.js)
     Silos          silos (level per silo, calculated by the server; today's receipts and draws); capacity from plan.js
                    (assumed)
     Pasteurisers   dairy.pasteurisation (the open run; the last ended run: lowest and highest temperature, holding time)
     Vats           dairy.make_orders (the open make; litres; kilograms of the last ended make). The litres counter of a
                    vat that is filling runs between the recorded t_milk_start and t_milk_end, from state.as_of only
     Press, brine   no read: "not recorded"
     Ripening       dairy.ripening (kilograms and make lots, calculated by the server)
     Lines          dairy.pack_runs (lot, rate, packs so far calculated by the server, recorded stops), plant (a person's
                    production stop), clean-sheets (the last deep clean and the rule's verification), lab.samples and
                    lab.results (a swab with no result recorded by the clock)
     Cold store     cold-pallets (pallets, on hold, lots, per aisle); in scope only when state.cold.in_scope is set
     Dock           moves.trucks (loading from t_load_start to the recorded departure; pallets and lots are recorded at
                    departure; the customer is its GLN and channel, no name)
     Alarm          alarms (the newest detection recorded by the clock)

   Two sizes: every panel is compact (title, one key figure, at most one short line) until it is in focus;
   D.panels.focus(station) opens one (a click on a panel does the same; a click on the open one closes it).
   Flash rule: a panel flashes once when the records behind it changed (a tanker came or left a bay, an intake test,
   a load received, a run started or ended, a pallet put away or loaded, a truck left, an alarm) AND the clock moved
   forward by at most one playing step since the last draw (D.data.stepOf of the speed). A first draw, a jump, a jump
   back or a redraw of the same minute never flashes.
   D.panels.apply(state) returns the texts exactly as on screen, in the OPEN form for every station, and `figures`,
   the raw numbers shown, for a checker. */
(function () {
  'use strict';
  var D = (window.DAIRY = window.DAIRY || {}), C = D.cards, P = D.plan;
  var q = new URLSearchParams(window.location.search), UI = q.get('ui') !== '0';
  var ORDER = ['alarm', 'reception', 'silos', 'pasteurisers', 'vats', 'press_brine', 'ripening', 'lines', 'cold', 'dock'];
  var DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  var MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var NS = 'http://www.w3.org/2000/svg';

  /* Where each panel sits: on the side of its station that faces out of the building, `dir` = that side in the plan
     (x east, z south) and `r` = how far from the station's point on the screen, in u (1/1080 of the window's height).
     The side turns with the model when the camera turns, so a panel stays at the edge of its hall from any view; the
     panel's corner or edge that faces the station is the one put there. A panel whose station is out of the picture
     is put away (the open one and the alarm stay). Panels never overlap each other, a station's point, the clock,
     the clock bar, the standing line, the card or the journey's elements; the open panel never covers its own station. */
  var SLOT = {
    reception:    { dir: [-0.55, 1], r: 115 },
    silos:        { dir: [-1, 0], r: 80 },
    pasteurisers: { dir: [-1, 0.38], r: 215 },
    vats:         { dir: [0, -1], r: 105 },
    press_brine:  { dir: [0, -1], r: 150 },
    ripening:     { dir: [-0.1, -1], r: 150 },
    lines:        { dir: [1, 0], r: 235 },
    cold:         { dir: [-0.75, 1], r: 140 },
    dock:         { dir: [1, -0.75], r: 140 },
  };
  var TITLE = { reception: 'Reception', silos: 'Raw milk silos', pasteurisers: 'Pasteurisers', vats: 'Cheese vats', press_brine: 'Press and brine',
    ripening: 'Ripening store', lines: 'Packing lines', cold: 'Cold store', dock: 'Dock', alarm: 'Alarm' };

  var ctx = null, layer = null, svg = null, clockEl = null, standingEl = null, items = {}, focused = null, tones = {}, prev = null, last = null, cardEl = null;
  var panels = (D.panels = { flashed: [] });

  /* ---------- words and figures ---------- */
  function num(n) { return C.num(n); }
  function cap(s) { s = String(s || ''); return s.charAt(0).toUpperCase() + s.slice(1); }
  function plural(n, one, many) { return n === 1 ? one : many; }
  function dayOf(t) { return String(t || '').slice(0, 10); }
  /* a record time: '14:30' on the clock's day, else '31 Oct 00:10' */
  function hm(t, asOf) {
    var m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(String(t || ''));
    if (!m) return '';
    return (dayOf(t) === dayOf(asOf) ? '' : (+m[3]) + ' ' + MON[+m[2] - 1] + ' ') + m[4] + ':' + m[5];
  }
  function dayWords(t) { var m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(t || '')); return m ? (+m[3]) + ' ' + MON[+m[2] - 1] : ''; }
  function minutes(t) { var v = Date.parse(String(t || '').slice(0, 16) + 'Z'); return isNaN(v) ? null : v / 60000; }
  function t1(v) { return v == null || isNaN(v) ? '' : Number(v).toFixed(1); }
  function clockWords(s) { var d = new Date(Date.parse(s.as_of + 'Z')); return DAYS[d.getUTCDay()] + ' ' + C.when(s.as_of); }
  function sum(rows, k) { return (rows || []).reduce(function (a, r) { return a + (+r[k] || 0); }, 0); }
  function ids(list, k) { return list.map(function (x) { return x[k]; }); }

  /* a line of an open panel: text parts, each with an optional PASS or FAIL badge, joined by ' · ' */
  function L(parts, cls) {
    parts = (Array.isArray(parts) ? parts : [parts]).filter(function (p) { return p != null && p !== ''; }).map(function (p) { return typeof p === 'string' ? { text: p } : p; });
    return { parts: parts, cls: cls || '', text: parts.map(function (p) { return p.text + (p.badge ? ' ' + p.badge : ''); }).join(' · ') };
  }
  /* intake test: PASS when the record says passed, or an antibiotic screen is negative */
  function testPart(x) {
    var r = String(x.result || ''), u = x.unit === 'C' ? ' °C' : x.unit === 'SH' ? ' °SH' : x.unit ? ' ' + x.unit : '', badge = null, text;
    if (r === 'passed' || (x.test === 'antibiotic' && r === 'negative')) badge = 'PASS';
    else if (r === 'failed' || r === 'positive') badge = 'FAIL';
    if (x.test === 'temperature') text = 'Temperature ' + x.value + u;
    else if (x.test === 'acidity') text = 'Acidity ' + x.value + u;
    else if (x.test === 'sensory') text = 'Smell and look ' + r;
    else if (x.test === 'antibiotic') text = 'Antibiotics ' + r;
    else text = cap(x.test) + ' ' + (x.value != null ? x.value + u : r);
    return { text: text, badge: badge };
  }

  /* ---------- what each panel shows at the clock (from state only) ---------- */
  function reception(s) {
    var r = s.reception || {}, bays = r.at_bay || [], road = r.on_road || [], rec = r.received_today || {}, lines = [], fig = { at_bay: [], tests: [] };
    bays.forEach(function (t) {
      var calc = t.litres == null, onBoard = calc ? t.litres_collected : t.litres, farms = (t.stops || []).length;
      lines.push(L(['Bay ' + t.bay + ': ' + t.tanker_id, num(onBoard) + ' L on board' + (calc ? ' (calculated)' : ''), farms + plural(farms, ' farm', ' farms')], 'is-head'));
      fig.at_bay.push({ run_id: t.run_id, tanker_id: t.tanker_id, bay: t.bay, litres_on_board: onBoard, litres_basis: calc ? 'calculated' : 'recorded', farms: farms });
      var tests = (r.intake_tests || []).filter(function (x) { return x.run_id === t.run_id; });
      if (!tests.length) lines.push(L('Intake tests not recorded yet', 'is-sub'));
      for (var i = 0; i < tests.length; i += 2) lines.push(L(tests.slice(i, i + 2).map(testPart), 'is-sub'));
      tests.forEach(function (x) { fig.tests.push({ test_id: x.test_id, run_id: x.run_id, test: x.test, value: x.value, result: x.result }); });
    });
    if (!bays.length) lines.push(L('No tanker on site'));
    var next = road.slice().sort(function (a, b) { return String(a.t_arrive) < String(b.t_arrive) ? -1 : 1; })[0];
    var nextCalc = next && next.calculated && (next.calculated.fields || []).indexOf('t_arrive') >= 0;
    lines.push(L(['On the way: ' + road.length + plural(road.length, ' tanker', ' tankers'), next ? 'next due ' + hm(next.t_arrive, s.as_of) + (nextCalc ? ' (calculated)' : '') : '']));
    lines.push(L('Received today: ' + num(rec.litres || 0) + ' L in ' + (rec.loads || 0) + plural(rec.loads || 0, ' load', ' loads') + ' (calculated)'));
    fig.on_road = road.length; fig.next_due = next ? next.t_arrive : null; fig.received_today_litres = rec.litres || 0; fig.received_today_loads = rec.loads || 0;
    fig.tankers_at_bay = bays.length;
    return { value: String(bays.length), unit: plural(bays.length, 'tanker on site', 'tankers on site'), line: road.length + ' on the way', lines: lines, figures: fig,
      sig: [ids(bays, 'run_id'), ids(r.intake_tests || [], 'test_id'), rec.loads].join('|') };
  }

  function silos(s) {
    var si = s.silos || {}, rows = si.rows || [], lines = [], fig = { total_litres: si.total_litres, capacity_litres_assumed: si.capacity_litres_assumed, silos: {} };
    var holding = rows.filter(function (r) { return +r.level_litres > 0; }).length;
    rows.forEach(function (r) {
      var rc = r.receipts || [], dr = r.draws || [], parts = [r.silo_id + ' ' + num(r.level_litres) + ' L'];
      if (rc.length) { var lr = rc[rc.length - 1]; parts.push(rc.length + plural(rc.length, ' load in', ' loads in') + ', last ' + (lr.tanker_id || lr.run_id) + ' ' + hm(lr.t_end, s.as_of)); }
      if (dr.length) { var ld = dr[dr.length - 1]; parts.push(dr.length + ' drawn, last for ' + (ld.make_lot_id || ld.source_record_id) + ' ' + hm(ld.t_end, s.as_of)); }
      lines.push(L(parts));
      fig.silos[r.silo_id] = { level_litres: r.level_litres, silo_lot_id: r.silo_lot_id, receipts_today: rc.length, receipts_litres: sum(rc, 'litres'), draws_today: dr.length, draws_litres: sum(dr, 'litres') };
    });
    lines.push(L('Levels calculated: loads in less milk drawn, today', 'is-note'));
    lines.push(L('Capacity ' + num(si.capacity_litres_assumed) + ' L each (assumed)', 'is-note'));
    fig.holding = holding;
    return { value: num(si.total_litres), unit: 'L', line: holding + ' of ' + rows.length + ' silos hold milk · calculated', lines: lines, figures: fig,
      sig: rows.map(function (r) { return r.silo_id + ':' + r.level_litres + ':' + (r.receipts || []).length + ':' + (r.draws || []).length; }).join('|') };
  }

  function pasteurisers(s) {
    var list = s.pasteurisers || [], run = list.filter(function (p) { return p.state === 'running'; }), lines = [], fig = { running: run.length, total: list.length };
    list.forEach(function (p) {
      var r = p.row, l = p.last, f = fig[p.pasteuriser_id] = { state: p.state, make_lot_id: r ? r.make_lot_id : null, vat_id: r ? r.vat_id : null, t_start: r ? r.t_start : null, litres: r ? r.litres : null, last: null };
      if (r) lines.push(L([p.pasteuriser_id + ' running', r.make_lot_id + (r.vat_id ? ' into ' + r.vat_id : ''), 'since ' + hm(r.t_start, s.as_of)], 'is-head'));
      else lines.push(L(p.pasteuriser_id + ' idle', 'is-head'));
      if (l) {
        lines.push(L([{ text: 'Last run ' + l.make_lot_id + ' ended ' + hm(l.t_end, s.as_of), badge: l.result === 'passed' ? 'PASS' : l.result === 'failed' ? 'FAIL' : null }], 'is-sub'));
        lines.push(L([t1(l.temp_min_c) + '–' + t1(l.temp_max_c) + ' °C (limit ' + t1(l.temp_limit_c) + ')', 'held ' + l.hold_s + ' s (limit ' + l.hold_limit_s + ')'], 'is-sub'));
        f.last = { make_lot_id: l.make_lot_id, temp_min_c: l.temp_min_c, temp_max_c: l.temp_max_c, temp_limit_c: l.temp_limit_c, hold_s: l.hold_s, hold_limit_s: l.hold_limit_s, result: l.result, litres: l.litres, t_end: l.t_end };
      }
    });
    return { value: run.length + ' of ' + list.length, unit: 'running', line: run.length ? ids(run, 'pasteuriser_id').join(', ') : 'none running', lines: lines, figures: fig,
      sig: list.map(function (p) { return (p.row ? p.row.source_record_id : '-') + '/' + (p.last ? p.last.source_record_id : '-'); }).join('|') };
  }

  /* litres in a vat while it fills: counted between the recorded start and end of filling, from the clock only */
  function counted(r, asOf) {
    var a = minutes(r.t_milk_start), b = minutes(r.t_milk_end), t = minutes(asOf);
    if (a == null || b == null || r.litres == null || !(b > a) || t >= b) return null;
    return t <= a ? 0 : Math.floor(r.litres * (t - a) / (b - a));
  }
  function vats(s) {
    var list = s.vats || [], mk = list.filter(function (v) { return v.state === 'making'; }), lines = [], fig = { making: mk.length, total: list.length }, star = false;
    list.forEach(function (v) {
      var r = v.row, l = v.last, f = fig[v.vat_id] = { state: v.state, make_lot_id: r ? r.make_lot_id : null, litres: r ? r.litres : null, t_start: r ? r.t_start : null, litres_counted: null, last_kg: l ? l.kg : null, last_make_lot_id: l ? l.make_lot_id : null };
      if (r) {
        var c = counted(r, s.as_of); f.litres_counted = c;
        if (c != null) star = true;
        lines.push(L([v.vat_id + ' making', r.make_lot_id, c != null ? num(c) + ' of ' + num(r.litres) + ' L in*' : r.litres != null ? num(r.litres) + ' L' : 'filling', 'since ' + hm(r.t_start, s.as_of)]));
      } else lines.push(L([v.vat_id + ' empty', l ? 'last ' + l.make_lot_id + (l.kg != null ? ': ' + num(l.kg) + ' kg' : '') : '']));
    });
    if (star) lines.push(L('* counted between the recorded start and end of filling', 'is-note'));
    return { value: mk.length + ' of ' + list.length, unit: 'making', line: mk.length ? ids(mk, 'vat_id').join(', ') : 'all empty', lines: lines, figures: fig,
      sig: list.map(function (v) { return (v.row ? v.row.source_record_id : '-') + '/' + (v.last ? v.last.source_record_id : '-'); }).join('|') };
  }

  function pressBrine() {
    return { value: '', unit: '', none: 'not recorded, drawn only', line: 'not recorded, drawn only', lines: [L('Not recorded'), L('Drawn only: the records hold no pressing or brining step', 'is-note')], figures: {}, sig: '' };
  }

  function ripening(s) {
    var r = s.ripening || {};
    if (r.kg == null) return { value: '', unit: '', none: 'not recorded', line: 'not recorded', lines: [L('Not recorded at this time')], figures: { kg: null, make_lots: null }, sig: '' };
    var t = Math.round(r.kg / 1000);
    return { value: num(t), unit: 't ripening', line: num(r.make_lots) + ' make lots · calculated',
      lines: [L(num(r.kg) + ' kg in ' + num(r.make_lots) + ' make lots'), L('Calculated from the make orders and the pack runs', 'is-note')],
      figures: { kg: r.kg, tonnes: t, make_lots: r.make_lots, basis: r.basis }, sig: r.kg + '/' + r.make_lots };
  }

  function lines_(s) {
    var list = s.lines || [], lines = [], star = false, n = function (st) { return list.filter(function (x) { return x.state === st; }); };
    var run = n('running'), stop = n('stopped'), idle = n('idle');
    var fig = { running: run.length, stopped: stop.length, idle: idle.length, total: list.length };
    list.forEach(function (x) {
      var r = x.row, ps = r && r.packs_so_far, calc = ps && ps.basis === 'calculated', packs = ps ? num(ps.qty) + ' packs' + (calc ? '*' : '') : '';
      if (calc) star = true;
      if (x.state === 'running') lines.push(L([x.line_id + ' running', r.lot_id, num(r.rate_per_h) + '/h', packs], 'is-head'));
      else if (x.state === 'stopped') { lines.push(L(x.line_id + ' stopped: ' + (x.reason || 'reason not recorded'), 'is-head is-stop')); if (r) lines.push(L([r.lot_id, num(r.rate_per_h) + '/h', packs], 'is-sub')); }
      else lines.push(L([x.line_id + ' idle', x.last ? 'last lot ' + x.last.lot_id + ' ended ' + hm(x.last.t_end, s.as_of) : ''], 'is-head'));
      var cl = x.clean, sw = x.swabs_awaited || [];
      lines.push(L([cl ? 'deep clean ' + dayWords(cl.row.t_end || cl.row.t_start) + (cl.verified ? ' verified' : ' not verified') : 'no deep clean recorded',
        sw.length === 1 ? 'swab ' + sw[0].sample_id + ' awaited' : sw.length ? sw.length + ' swabs awaited' : ''], 'is-sub'));
      fig[x.line_id] = { state: x.state, reason: x.reason, lot_id: r ? r.lot_id : null, rate_per_h: r ? r.rate_per_h : null, packs_so_far: ps ? ps.qty : null, packs_basis: ps ? ps.basis : null,
        clean_id: cl ? cl.row.clean_id : null, clean_verified: cl ? cl.verified : null, swabs_awaited: sw.length, swab_ids: ids(sw, 'sample_id') };
    });
    if (star) lines.push(L('* packs so far calculated: recorded rate × minutes run', 'is-note'));
    var line = stop.length ? ids(stop, 'line_id').join(', ') + ' stopped' : !list.length ? 'no line recorded' : run.length === list.length ? 'all running' : idle.length === list.length ? 'all idle' : ids(idle, 'line_id').join(', ') + ' idle';
    return { value: run.length + ' of ' + list.length, unit: 'running', line: line, lines: lines, figures: fig,
      sig: list.map(function (x) { return x.line_id + ':' + x.state + ':' + (x.row ? x.row.source_record_id + ':' + (x.row.stops || []).length : '-') + ':' + (x.clean ? x.clean.row.clean_id + x.clean.verified : '') + ':' + ids(x.swabs_awaited || [], 'sample_id').join(','); }).join('|') };
  }

  function cold(s) {
    var c = s.cold || {}, aisles = Object.keys(c.by_aisle || {}).sort(), lines = [];
    lines.push(L(num(c.count) + ' pallets in store'));
    lines.push(L([(c.held || 0) + ' on hold', (c.lots == null ? '?' : c.lots) + plural(c.lots, ' lot', ' lots')]));
    if (aisles.length) lines.push(L('Aisles ' + aisles.map(function (a) { return a + ' ' + c.by_aisle[a]; }).join(' · ')));
    if (c.in_scope != null) lines.push(L(num(c.in_scope) + ' in scope', 'is-red'));
    return { value: num(c.count), unit: 'pallets', line: (c.held || 0) + ' on hold · ' + (c.lots == null ? '?' : c.lots) + plural(c.lots, ' lot', ' lots'), lines: lines,
      figures: { pallets: c.count, held: c.held || 0, lots: c.lots, by_aisle: c.by_aisle || {}, in_scope: c.in_scope },
      sig: c.count + '/' + c.held + '/' + c.in_scope };
  }

  function dock(s) {
    var d = s.dock || {}, ld = d.loading || [], lines = [], fig = { loading: ld.length, departed_today: d.departed_today || 0, trucks: [] };
    ld.forEach(function (t) {
      var planned = (t.planned || []).indexOf('t_depart') >= 0;
      lines.push(L([t.truck_id, t.channel, 'GLN ' + t.customer_gln], 'is-head'));
      lines.push(L(['loading since ' + hm(t.t_load_start, s.as_of), 'departure ' + hm(t.t_depart, s.as_of) + (planned ? ' (planned)' : '')], 'is-sub'));
      lines.push(L(t.pallets > 0 ? [num(t.pallets) + ' pallets', (t.lots || []).length + ' lots'] : 'pallets and lots recorded at departure', 'is-sub'));
      fig.trucks.push({ truck_id: t.truck_id, channel: t.channel, customer_gln: t.customer_gln, pallets: t.pallets, lots: (t.lots || []).length, t_load_start: t.t_load_start, t_depart: t.t_depart, departure_planned: planned });
    });
    if (!ld.length) lines.push(L('No truck loading'));
    lines.push(L((d.departed_today || 0) + plural(d.departed_today || 0, ' truck', ' trucks') + ' left today'));
    return { value: String(ld.length), unit: plural(ld.length, 'truck loading', 'trucks loading'), line: (d.departed_today || 0) + ' left today', lines: lines, figures: fig,
      sig: ids(ld, 'truck_id').join(',') + '/' + d.departed_today };
  }

  function alarm(s) {
    var a = s.alarm;
    if (!a) return { value: '', unit: '', line: 'no alarm', lines: [L('No alarm recorded')], figures: null, sig: '', hidden: true };
    /* (wave 4) while the alarm's labels stand on the model (alarm.js), label 1 says the same: this panel is put away */
    var away = !!(D.alarm && D.alarm.shown && D.alarm.shown('A1'));
    var ev = a.evidence || {}, det = ev.detail || {}, what = det.listeria_spp ? 'Listeria ' + det.listeria_spp : cap(ev.value || a.classification || 'alarm');
    var ln = (s.lines || []).filter(function (x) { return a.equipment && x.machine_id === a.equipment && x.line_id !== a.equipment; })[0];
    var where = a.equipment || a.lot_id || '', onLine = ln ? 'Line ' + ln.line_id + ' · ' : '';   // the line in the short line keeps the panel narrow
    var lines = [L(what + (where ? ' on ' + where : '') + (ln ? ', line ' + ln.line_id : '')), L([(a.kind === 'swab_result' ? 'Swab ' : 'Sample ') + a.sample_id, det.site ? det.site : '', a.zone != null ? 'zone ' + a.zone : '']),
      L(a.lot_id ? 'Lot ' + a.lot_id : ''), L(['Recorded ' + C.when(a.t_recorded), a.report_id ? 'report ' + a.report_id : ''], 'is-note')].filter(function (l) { return l.text; });
    return { title: 'Alarm · recorded ' + C.when(a.t_recorded), value: what + (where ? ' on ' + where : ''), unit: '', line: onLine + (a.kind === 'swab_result' ? 'swab ' : 'sample ') + a.sample_id + (a.lot_id ? ' · lot ' + a.lot_id : ''),
      lines: lines, figures: { sample_id: a.sample_id, equipment: a.equipment || null, lot_id: a.lot_id || null, t_recorded: a.t_recorded, value: ev.value || null }, sig: a.sample_id + '/' + a.t_recorded, hidden: away };
  }
  var MAKE = { reception: reception, silos: silos, pasteurisers: pasteurisers, vats: vats, press_brine: pressBrine, ripening: ripening, lines: lines_, cold: cold, dock: dock, alarm: alarm };

  /* ---------- where each station is (plan.js), and its point for the thin line ---------- */
  function mean(points) { var a = [0, 0, 0]; points.forEach(function (p) { a[0] += p[0]; a[1] += p[1]; a[2] += p[2]; }); return points.length ? a.map(function (v) { return v / points.length; }) : null; }
  function anchors(list) { return list.map(function (id) { try { return P.anchor(id); } catch (e) { return null; } }).filter(Boolean); }
  function hallPoint(id, yShare) { var h = P.hall(id); return [(h.x0 + h.x1) / 2, h.h * (yShare == null ? 1 : yShare), (h.z0 + h.z1) / 2]; }
  function feet() {
    var f = {};
    var bay = function (n) { var b = P.bayPosition(n); return b ? [b.x, 3, b.z] : null; };
    f.reception = mean([bay(1), bay(2)].filter(Boolean)) || hallPoint('reception', 0.5);
    f.silos = mean(anchors(['SILO-1', 'SILO-2', 'SILO-3', 'SILO-4', 'SILO-5', 'SILO-6'])) || hallPoint('process');
    f.pasteurisers = anchors(['PAST-2'])[0] || hallPoint('process', 0.3);
    f.vats = mean(anchors(['VAT-1', 'VAT-2', 'VAT-3', 'VAT-4', 'VAT-5', 'VAT-6', 'VAT-7', 'VAT-8'])) || hallPoint('vats', 0.5);
    f.press_brine = mean([hallPoint('press', 0.4), hallPoint('brine', 0.4)]);
    f.ripening = hallPoint('ripening', 0.9);
    f.lines = mean(anchors(['LN-1', 'LN-2', 'LN-3', 'LN-4', 'LN-5'])) || mean([hallPoint('HALL-A', 0.3), hallPoint('HALL-B', 0.3)]);
    f.cold = hallPoint('cold', 0.25);
    f.dock = hallPoint('dock', 0.4);
    f.alarm = f.lines;
    return f;
  }
  var FEET = null;
  function alarmFoot(a) { if (a && a.equipment) { var p = anchors([a.equipment])[0]; if (p) return p; } return FEET.lines; }

  /* ---------- the page elements ---------- */
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = String(text); return e; }
  function make(station) {
    var it = C.panel({ title: TITLE[station] });
    it.point = null;                                          // placed here, not by cards.update
    it.el.classList.add('dairy-station'); it.el.setAttribute('data-station', station);
    it.ls = el('div', 'ls'); it.el.appendChild(it.ls);
    it.el.addEventListener('click', function (e) { e.stopPropagation(); panels.focus(focused === station ? null : station); });
    it.station = station; it.size = { w: 0, h: 0 };
    var g = document.createElementNS(NS, 'g'); g.appendChild(document.createElementNS(NS, 'line')); g.appendChild(document.createElementNS(NS, 'circle')); svg.appendChild(g); it.leader = g;
    return it;
  }
  function fill(it, p) {
    it.set({ title: p.title || TITLE[it.station], value: p.value, unit: p.unit });
    it.set(p.none ? { none: p.none } : { sub: p.line, none: null });
    while (it.ls.firstChild) it.ls.removeChild(it.ls.firstChild);
    p.lines.forEach(function (l) {
      var d = el('div', l.cls);
      l.parts.forEach(function (part, i) {
        if (i) d.appendChild(document.createTextNode(' · '));
        d.appendChild(document.createTextNode(part.text));
        if (part.badge) { d.appendChild(document.createTextNode(' ')); d.appendChild(el('span', 'dairy-pass' + (part.badge === 'FAIL' ? ' is-fail' : ''), part.badge)); }
      });
      it.ls.appendChild(d);
    });
  }
  function classes(it) {
    var st = it.station, e = it.el;
    e.classList.toggle('is-open', focused === st);
    e.classList.toggle('is-alarm', st === 'alarm');
    e.classList.toggle('is-amber', st !== 'alarm' && tones[st] === 'amber');
    it.leader.setAttribute('class', st === 'alarm' ? 'is-red' : tones[st] === 'amber' ? 'is-amber' : '');
  }
  function measure() {
    Object.keys(items).forEach(function (k) {
      var it = items[k], e = it.el; if (it.hidden) { e.style.display = 'none'; return; }
      e.style.display = ''; it.size = { w: e.offsetWidth, h: e.offsetHeight };
    });
  }

  /* ---------- layout: each panel beside its station, clear of the others, after every camera move ---------- */
  function box(e) { if (!e || !e.isConnected || e.hidden) return null; var r = e.getBoundingClientRect(); return r.width && r.height && getComputedStyle(e).display !== 'none' ? { x: r.left, y: r.top, w: r.width, h: r.height } : null; }
  function hit(a, b, g) { return a.x < b.x + b.w + g && b.x < a.x + a.w + g && a.y < b.y + b.h + g && b.y < a.y + a.h + g; }
  /* the page's other elements a panel must keep clear of (the clock bar, the standing line, the card, the status line,
     and Follow's bar, the journey's button, ribbon and calendar); hidden ones do not count */
  var OTHERS = '.dairy-bar, .dairy-standing, .dairy-card, #dairy-status, .dairy-headline, .dairy-follow, .dairy-journey-btn, .dairy-ribbon, .dairy-calendar, .dairy-alarm-label';   // (wave 4) the alarm's labels win
  var DIRS = [];                                              // sixteen directions, nearest to straight up and down first
  [0, 8, 4, 12, 2, 6, 10, 14, 1, 7, 9, 15, 3, 5, 11, 13].forEach(function (k) { var a = -Math.PI / 2 + k * Math.PI / 8; DIRS.push([Math.cos(a), Math.sin(a)]); });
  /* the free place nearest to (x, y) for a w x h panel, on the screen and clear of `taken`; null if none within `reach` */
  function free(x, y, w, h, taken, W, H, u, reach) {
    var pad = 16 * u, gap = 10 * u;
    var cx = function (v) { return Math.min(Math.max(v, pad), Math.max(pad, W - pad - w)); }, cy = function (v) { return Math.min(Math.max(v, pad), Math.max(pad, H - pad - h)); };
    var ok = function (b) { for (var i = 0; i < taken.length; i++) if (hit(b, taken[i], gap)) return false; return true; };
    for (var r = 0; r <= reach; r += 12 * u) {
      for (var i = 0; i < (r ? DIRS.length : 1); i++) {
        var b = { x: cx(x + DIRS[i][0] * r), y: cy(y + DIRS[i][1] * r), w: w, h: h };
        if (ok(b)) return b;
      }
    }
    return null;
  }
  /* last resort: every place on a grid, the nearest free one */
  function anywhere(x, y, w, h, taken, W, H, u) {
    var pad = 16 * u, best = null, bd = Infinity, st = 20 * u;
    for (var gy = pad; gy <= H - pad - h; gy += st) for (var gx = pad; gx <= W - pad - w; gx += st) {
      var d = (gx - x) * (gx - x) + (gy - y) * (gy - y); if (d >= bd) continue;
      var b = { x: gx, y: gy, w: w, h: h }, clear = true;
      for (var i = 0; i < taken.length && clear; i++) if (hit(b, taken[i], 10 * u)) clear = false;
      if (clear) { best = b; bd = d; }
    }
    return best;
  }
  function zone(q, rx, ry) { return { x: q.x - rx, y: q.y - ry, w: 2 * rx, h: 2 * ry }; }
  /* the panel's place on the side of its station that faces out of the building (see SLOT) */
  function slotAt(st, q, foot, w, h, u, cam, cv) {
    var s = SLOT[st], f = C.project([foot[0] + s.dir[0] * 10, foot[1], foot[2] + s.dir[1] * 10], cam, cv), sx = f.x - q.x, sy = f.y - q.y, n = Math.hypot(sx, sy);
    if (!(n > 1)) { sx = s.dir[0]; sy = s.dir[1]; n = Math.hypot(sx, sy); }
    sx /= n; sy /= n;
    var m = Math.max(Math.abs(sx), Math.abs(sy)), ax = 0.5 - 0.5 * sx / m, ay = 0.5 - 0.5 * sy / m;
    return { x: q.x + sx * s.r * u - ax * w, y: q.y + sy * s.r * u - ay * h };
  }
  function layout() {
    if (!ctx || !FEET) return;
    var cam = ctx.camera, cv = ctx.canvas, W = window.innerWidth, H = window.innerHeight, u = H / 1080;
    var page = [box(clockEl)].concat([].map.call(document.querySelectorAll(OTHERS), box)).filter(Boolean), placed = [];
    if (D.alarm && D.alarm.keepClear) page = page.concat(D.alarm.keepClear());     // (wave 4) the alarm's machine, the red pallets, the labels' places
    /* the compact panels first, where they are without an open one (so opening a panel moves none of them); the open
       panel last, clear of the page, the alarm and its own station; a compact panel under the open one waits */
    var order = ORDER.filter(function (s) { return s !== focused; }).concat(focused ? [focused] : []);
    var Q = {};                                               // each station's point on the screen
    order.forEach(function (st) { if (items[st] && !items[st].hidden) { var f = st === 'alarm' ? alarmFoot(last && last.alarm) : FEET[st]; Q[st] = { foot: f, q: C.project(f, cam, cv) }; } });
    var dots = Object.keys(Q).filter(function (k) { return Q[k].q.visible; }).map(function (k) { return { st: k, b: zone(Q[k].q, 26 * u, 26 * u) }; });
    order.forEach(function (st) {
      var it = items[st]; if (!it) return;
      var line = it.leader.firstChild, dot = it.leader.lastChild, hide = function () { it.el.style.display = 'none'; it.leader.style.display = 'none'; it.box = null; };
      if (it.hidden || !UI || !Q[st]) { hide(); return; }
      var foot = Q[st].foot, q = Q[st].q, open = focused === st, w = it.size.w, h = it.size.h, b = null;
      if (!q.visible && !open && st !== 'alarm') { hide(); return; }
      var own = q.visible ? [open ? zone(q, 130 * u, 85 * u) : zone(q, 40 * u, 30 * u)] : [];
      if (st === 'alarm') {                                   // the alarm stays in view: beside the clock, its line goes to the machine
        var ck = box(clockEl), tk = page.concat(placed);
        b = free(ck ? ck.x + ck.w + 24 * u : 48 * u, ck ? ck.y : 24 * u, w, h, tk, W, H, u, 900 * u) || anywhere(48 * u, 24 * u, w, h, tk, W, H, u);
      } else if (open) {
        var tk0 = page.concat(own, items.alarm.box ? [items.alarm.box] : []), p0 = q.visible ? slotAt(st, q, foot, w, h, u, cam, cv) : { x: 48 * u, y: 150 * u };
        b = free(p0.x, p0.y, w, h, tk0, W, H, u, 1000 * u) || anywhere(p0.x, p0.y, w, h, tk0, W, H, u);
        if (b) ORDER.forEach(function (o) { var x = items[o]; if (o !== st && o !== 'alarm' && x.box && hit(x.box, b, 4 * u)) { x.el.style.display = 'none'; x.leader.style.display = 'none'; x.box = null; } });
      } else {
        var tk1 = page.concat(placed, own, dots.filter(function (d) { return d.st !== st; }).map(function (d) { return d.b; })), p1 = slotAt(st, q, foot, w, h, u, cam, cv);
        b = free(p1.x, p1.y, w, h, tk1, W, H, u, 320 * u) || anywhere(p1.x, p1.y, w, h, tk1, W, H, u);
      }
      if (!b) { hide(); return; }
      placed.push(b);
      it.el.style.display = ''; it.el.style.left = Math.round(b.x) + 'px'; it.el.style.top = Math.round(b.y) + 'px';
      it.box = b;
      var nx = Math.min(Math.max(q.x, b.x), b.x + b.w), ny = Math.min(Math.max(q.y, b.y), b.y + b.h);
      if (q.visible && Math.hypot(q.x - nx, q.y - ny) > 12 * u) {
        line.setAttribute('x1', nx); line.setAttribute('y1', ny); line.setAttribute('x2', q.x); line.setAttribute('y2', q.y);
        dot.setAttribute('cx', q.x); dot.setAttribute('cy', q.y); dot.setAttribute('r', 5 * u); it.leader.style.display = '';
      } else it.leader.style.display = 'none';
    });
  }

  /* ---------- the doors ---------- */
  /* (wave 4 picture pass) the stations' points, model metres: alarm.js keeps its labels off them first */
  panels.feet = function () { return FEET; };
  panels.init = function (c) {
    ctx = c; FEET = feet();
    standingEl = C.standing(); standingEl.classList.add('is-live');   // also makes cards.js's layer
    layer = standingEl.parentNode;
    svg = document.createElementNS(NS, 'svg'); svg.setAttribute('class', 'dairy-leaders'); layer.insertBefore(svg, layer.firstChild);
    clockEl = el('div', 'dairy-clock'); layer.appendChild(clockEl);
    ORDER.forEach(function (st) { items[st] = make(st); });
    C.onUpdate(function () { layout(); });
    window.addEventListener('resize', function () { measure(); layout(); });
    if (!UI) layer.style.display = 'none';
  };

  panels.apply = function (s) {
    last = s;
    if (!ctx) return null;
    clockEl.textContent = 'Twin clock: ' + clockWords(s) + (s.capped ? ' (the run’s limit)' : '');
    clockEl.classList.toggle('is-embed', !!s.embed);
    var out = { clock: clockEl.textContent }, figures = {}, sigs = {};
    ORDER.forEach(function (st) {
      var p = MAKE[st](s), it = items[st];
      it.hidden = !!p.hidden;
      fill(it, p); classes(it);
      it.el.classList.toggle('is-quiet', /^0( |$)/.test(String(p.value)));   // nothing going on there now: its figure is drawn quieter
      out[st] = { title: p.title || TITLE[st], value: p.value, unit: p.unit, line: p.none || p.line, lines: p.lines.map(function (l) { return l.text; }), expanded: focused === st, shown: !p.hidden };
      figures[st] = p.figures; sigs[st] = p.sig;
    });
    out.figures = figures;
    /* the flash rule (see the head of this file) */
    var key = s.run + '|' + s.db, step = D.data && D.data.stepOf ? D.data.stepOf(s.speed) : 30, d = prev && prev.key === key ? s.minute - prev.minute : null;
    panels.flashed = [];
    if (d != null && d > 0 && d <= step) ORDER.forEach(function (st) { if (sigs[st] !== prev.sigs[st] && !items[st].hidden) { items[st].flash(); panels.flashed.push(st); } });
    if (!prev || prev.minute !== s.minute || prev.key !== key) prev = { minute: s.minute, key: key, sigs: sigs };
    panels.last = out;
    measure(); layout();
    return out;
  };

  /* one station's panel open (the others compact), or none */
  panels.focus = function (station) {
    focused = station && items[station] ? station : null;
    Object.keys(items).forEach(function (k) { classes(items[k]); });
    if (panels.last) ORDER.forEach(function (st) { if (panels.last[st]) panels.last[st].expanded = focused === st; });
    measure(); layout();
    return focused;
  };
  panels.focused = function () { return focused; };
  /* amber for a followed batch (set by Follow), null to clear; the alarm stays red */
  panels.tone = function (station, tone) {
    if (!items[station] || station === 'alarm') return;
    tones[station] = tone === 'amber' ? 'amber' : null; classes(items[station]);
  };

  /* ---------- the one record card for a picked thing ---------- */
  function entry(list, key, id) { return (list || []).filter(function (x) { return x[key] === id; })[0] || null; }
  function rowOf(pick, list, key) {          // pick.row may be the record's row or the state's entry for the machine
    var r = pick.row, e = entry(list, key, pick.id);
    if (r && r.state !== undefined && ('last' in r)) { e = r; r = null; }
    return { e: e, r: r || (e && (e.row || e.last)) || null };
  }
  function point(p, dy) { return p ? [p.x, (p.y || 0) + (dy || 0), p.z] : null; }
  function cardFor(pick, s) {
    var k = pick.kind, id = pick.id, o = null, A = s.as_of;
    if (k === 'tanker') {
      var t = pick.row || entry((s.reception.at_bay || []).concat(s.reception.on_road || []), 'run_id', id) || entry((s.reception.at_bay || []).concat(s.reception.on_road || []), 'tanker_id', id);
      if (!t) return null;
      var calc = t.litres == null, cf = (t.calculated && t.calculated.fields) || [], tests = (s.reception.intake_tests || []).filter(function (x) { return x.run_id === t.run_id; });
      var passed = tests.filter(function (x) { return testPart(x).badge === 'PASS'; }).length;
      o = { kicker: 'Tanker ' + t.tanker_id + (t.bay ? ' · bay ' + t.bay : ' · on the way'), value: num(calc ? t.litres_collected : t.litres), unit: 'L on board',
        sub: (t.stops || []).length + ' farms: ' + ids(t.stops || [], 'farm_id').join(', '),
        rows: [['Left', hm(t.t_depart, A) + (cf.indexOf('t_depart') >= 0 ? ' (calculated)' : '')], [t.bay ? 'Arrived' : 'Due', hm(t.t_arrive, A) + (cf.indexOf('t_arrive') >= 0 ? ' (calculated)' : '')]],
        record: t.source_record_id, time: t.bay ? t.t_arrive : t.t_depart, source: calc ? 'calculated' : 'records', note: calc ? 'litres: the sum of the recorded farm pickups' : null,
        anchor: t.bay ? point(P.bayPosition(t.bay), 3.5) : null };
      if (t.bay) o.rows.push(['Unloading ends', hm(t.t_unload_end || t.t_unload_end_calculated, A) + (t.t_unload_end ? '' : ' (calculated)')]);
      if (tests.length) { o.rows.push(['Intake tests', tests.length + ' recorded, ' + passed + ' PASS']); }
    } else if (k === 'silo') {
      var x = rowOf(pick, s.silos.rows, 'silo_id'), si = x.r && x.r.silo_id ? (entry(s.silos.rows, 'silo_id', x.r.silo_id) || x.r) : null;
      if (!si) return null;
      var rc = si.receipts || [], dr = si.draws || [];
      o = { kicker: 'Raw milk silo ' + si.silo_id, value: num(si.level_litres), unit: 'L', sub: si.silo_lot_id ? 'Silo lot ' + si.silo_lot_id : 'Empty',
        rows: [['Loads in today', rc.length + (rc.length ? ', ' + num(sum(rc, 'litres')) + ' L' : '')], ['Drawn today', dr.length + (dr.length ? ', ' + num(sum(dr, 'litres')) + ' L' : '')],
          ['Capacity', num(s.silos.capacity_litres_assumed) + ' L (assumed)']],
        record: si.silo_lot_id || null, time: A, source: 'calculated', note: 'loads in less milk drawn, recorded by this time', anchor: P.anchor(si.silo_id) };
    } else if (k === 'pasteuriser') {
      var y = rowOf(pick, s.pasteurisers, 'pasteuriser_id'), r = y.r;
      if (!r) return null;
      var pid = r.pasteuriser_id || id;
      if (!r.t_end) o = { kicker: 'Pasteuriser ' + pid + ' · running', value: hm(r.t_start, A), unit: 'start', sub: 'Make lot ' + r.make_lot_id + (r.vat_id ? ' into ' + r.vat_id : ''),
        rows: [['Temperature limit', t1(r.temp_limit_c) + ' °C'], ['Holding limit', r.hold_limit_s + ' s']], record: r.source_record_id, time: r.t_start, source: 'records',
        note: 'temperatures and holding time are recorded when the run ends', anchor: P.anchor(pid) };
      else o = { kicker: 'Pasteuriser ' + pid + ' · run ended ' + hm(r.t_end, A), value: t1(r.temp_min_c) + '–' + t1(r.temp_max_c), unit: '°C', pass: r.result === 'passed' ? true : r.result === 'failed' ? false : undefined,
        sub: 'Make lot ' + r.make_lot_id + (r.vat_id ? ' into ' + r.vat_id : ''),
        rows: [['Held', r.hold_s + ' s (limit ' + r.hold_limit_s + ' s)'], ['Temperature limit', t1(r.temp_limit_c) + ' °C'], ['Litres', num(r.litres)], ['Flow diversions', String(r.flow_diversions)],
          ['Ran', hm(r.t_start, A) + ' to ' + hm(r.t_end, A)]], record: r.source_record_id, time: r.t_end, source: 'records', anchor: P.anchor(pid) };
    } else if (k === 'vat') {
      var z = rowOf(pick, s.vats, 'vat_id'), m = z.r;
      if (!m) return null;
      var vid = m.vat_id || id, cnt = m.t_end ? null : counted(m, A), filling = !m.t_end && m.litres == null;
      o = { kicker: 'Cheese vat ' + vid + (m.t_end ? ' · make ended ' + hm(m.t_end, A) : ' · making'),
        value: m.t_end && m.kg != null ? num(m.kg) : filling ? hm(m.t_milk_start || m.t_start, A) : num(cnt != null ? cnt : m.litres),
        unit: m.t_end && m.kg != null ? 'kg of cheese' : filling ? 'filling since' : cnt != null ? 'of ' + num(m.litres) + ' L in' : 'L in', sub: 'Make lot ' + m.make_lot_id + (m.product ? ' · ' + m.product : ''),
        rows: [['Milk in', m.t_milk_end ? hm(m.t_milk_start, A) + ' to ' + hm(m.t_milk_end, A) : 'from ' + hm(m.t_milk_start || m.t_start, A)],
          ['Litres', m.litres != null ? num(m.litres) : 'recorded when filling ends'], ['Started', hm(m.t_start, A)]],
        record: m.source_record_id, time: m.t_end || m.t_start, source: 'records', note: cnt != null ? 'counted between the recorded start and end' : null, anchor: P.anchor(vid) };
    } else if (k === 'line') {
      var w = rowOf(pick, s.lines, 'line_id'), e = w.e || entry(s.lines, 'line_id', (w.r && w.r.line_id) || id), pr = w.r;
      if (!e && !pr) return null;
      var ps = pr && pr.packs_so_far, cl = e && e.clean, sw = (e && e.swabs_awaited) || [], lid = (e && e.line_id) || pr.line_id;
      o = { kicker: 'Line ' + lid + ' · ' + (e ? e.state + (e.state === 'stopped' && e.reason ? ': ' + e.reason : '') : 'pack run'),
        value: ps ? num(ps.qty) : '', unit: ps ? (ps.basis === 'calculated' ? 'packs so far' : 'packs') : '', sub: pr ? 'Lot ' + pr.lot_id + ' · ' + num(pr.rate_per_h) + ' packs an hour' : 'No pack run',
        rows: [], record: pr ? pr.source_record_id : null, time: pr ? (pr.t_end || pr.t_start) : A, source: ps && ps.basis === 'calculated' ? 'calculated' : 'records',
        note: ps && ps.basis === 'calculated' ? 'recorded rate × minutes run, less the recorded stops' : null, anchor: anchors([(e && e.machine_id) || (pr && pr.slicer_id) || lid])[0] || null };
      if (pr) o.rows.push(['Ran', hm(pr.t_start, A) + (pr.t_end ? ' to ' + hm(pr.t_end, A) : ', still running')]);
      if (pr && pr.make_lots) o.rows.push(['Make lots', ids(pr.make_lots, 'make_lot_id').join(', ')]);
      o.rows.push(['Deep clean', cl ? dayWords(cl.row.t_end || cl.row.t_start) + (cl.verified ? ', verified' : ', not verified') : 'none recorded']);
      if (sw.length) o.rows.push(['Swabs awaited', ids(sw, 'sample_id').join(', ')]);
    } else if (k === 'pallet') {
      var pl = pick.row || entry(s.cold.pallets, 'pallet_id', id) || entry(s.cold.pallets, 'sscc', id);
      if (!pl) return null;
      var pos = P.binPosition && pl.aisle ? P.binPosition(pl.aisle, pl.bay, pl.level) : null;
      o = { kicker: 'SSCC (00) ' + pl.sscc, value: num(pl.packs), unit: 'packs', sub: num(pl.cases) + ' cases · lot ' + pl.lot_id,
        rows: [['Lot', pl.lot_id], ['Bin', pl.bin], ['Stock type', pl.stock_type], ['Put away', hm(pl.t_put_away, A)], ['Packed on', pl.line_id]],
        record: pl.source_record_id, time: pl.t_put_away, source: 'records', anchor: pos ? [pos.x, pos.y + 0.8, pos.z] : null, label: true,
        hold: pl.stock_type && pl.stock_type !== 'unrestricted' ? 'HOLD · ' + String(pl.stock_type).replace(/_/g, ' ').toUpperCase() : null };
      if (pl.best_before) o.rows.splice(1, 0, ['Best before', pl.best_before]);
    } else if (k === 'truck') {
      var tk = pick.row || entry(s.dock.loading, 'truck_id', id);
      if (!tk) return null;
      var pln = (tk.planned || []).indexOf('t_depart') >= 0, dh = P.hall('dock');
      o = { kicker: 'Truck ' + tk.truck_id + ' · ' + tk.channel, value: tk.pallets > 0 ? num(tk.pallets) : hm(tk.t_load_start, A), unit: tk.pallets > 0 ? 'pallets' : 'loading since',
        sub: 'Customer GLN ' + tk.customer_gln + ' (' + tk.channel + ')',
        rows: [['Departure', hm(tk.t_depart, A) + (pln ? ' (planned)' : '')], tk.pallets > 0 ? ['Lots', ids(tk.lots || [], 'lot_id').join(', ')] : ['Pallets', 'recorded at departure']],
        record: tk.source_record_id, time: tk.t_load_start, source: 'records', anchor: [(dh.x0 + dh.x1) / 2, 3, (dh.z0 + dh.z1) / 2] };
    }
    if (o && pick.point) o.anchor = pick.point;
    return o;
  }
  panels.card = function (pick) {
    cardEl = null;
    if (!pick || !last) { C.clearCard(); if (ctx) C.update(ctx.camera, ctx.canvas); return null; }
    var o = cardFor(pick, last);
    if (!o) { C.clearCard(); if (ctx) C.update(ctx.camera, ctx.canvas); return null; }
    o.side = 'right'; o.tone = o.tone || 'plain';
    var c = C.card(o); c.classList.add('is-live');
    var jb = box(document.querySelector('.dairy-journey-btn'));            // top right, under the journey's button when there is one
    var cb = box(c);
    if (jb && cb && hit(cb, jb, 0)) c.style.top = Math.round(jb.y + jb.h + 16 * window.innerHeight / 1080) + 'px';
    if (o.label) { c.classList.add('is-label'); if (o.hold) c.insertBefore(el('div', 'dairy-hold', o.hold), c.querySelector('.r')); }
    cardEl = c;
    if (ctx) C.update(ctx.camera, ctx.canvas);              // its thin line, and the panels move clear of it
    return c;
  };
  /* (issue 281) the same card as plain words for the twin's map, which draws it (inmap.js pickAt): nothing is drawn here
     and nothing new is worked out; the record line and the source words as cards.js writes them. null when the thing
     has no record at the clock. */
  panels.cardFor = function (pick) {
    if (!pick || !last) return null;
    var o = cardFor(pick, last);
    if (!o) return null;
    var src = C.SOURCE[o.source] ? o.source : 'records';
    return { kicker: o.kicker || '', value: o.value == null ? '' : String(o.value), unit: o.unit || '', pass: o.pass === undefined ? null : o.pass,
      sub: o.sub || '', rows: (o.rows || []).map(function (r) { return [String(r[0]), String(r[1] == null ? '' : r[1])]; }), hold: o.hold || '',
      record: [o.record ? 'Record ' + o.record : '', o.time ? C.when(o.time) : ''].filter(Boolean).join(' · '),
      source: src, source_words: C.SOURCE[src], note: o.note || '' };
  };
})();
