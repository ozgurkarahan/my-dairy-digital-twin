/* The plant model in the map (task M3, issue 262): a figure on every thing of the model. Classic script, sets
   DAIRY.labels. Uses cards.js (num, when, onUpdate), plan.js (where each thing stands) and what data.js holds at the
   clock; draws nothing in 3D, reads nothing, changes no other module. Style in labels.css (the twin's own label look).

   On with inmap=1 or labels=1 in the address (labels=1 alone: the station panels are put away by labels.css).
   Doors:  DAIRY.labels.init(ctx)   .apply(state) -> labels   .layout(camera, canvas)   .level ('far' | 'middle' | 'near')
           .texts  { id: { far, middle, near, short: [text] } }   every form of every label, for a checker
           .figures { id: raw numbers }   .flashed [ids flashed at the last step]   .rects() -> the shown rectangles
   window.__state.labels = { id: { name, lines: [text], level, shown, form, tone } }, the texts exactly as shown.
   The file wires itself in (D.data.on and cards.onUpdate, once page.js has made its ctx): page.js needs no change, and
   a second call of init or apply by the page does no harm.

   FROM THE RECORDS, through data.js's `state` (the reads of ONE clock minute, state.as_of):
     vats            state.vats (the open make order: make lot, start, litres; the last ended one: make lot, kg, end)
     lines           state.lines (the open pack run: lot, rate, packs so far calculated by the server; a recorded stop
                     and its reason; the last ended run: lot, counted packs, end)
     silos           state.silos (level per silo, calculated by the server; today's loads in and draws), their total
     pasteurisers    state.pasteurisers (the open run: make lot, vat, start; the last ended run: lowest and highest
                     temperature, holding time)
     tanker bays     state.reception (tankers on site; litres and loads received today, calculated by data.js; the tanker
                     at each recorded bay and the litres on board)
     ripening        state.ripening (kg and make lots, calculated by the server)
     cold store      state.cold (pallets, held, lots, per aisle)
     dock            state.dock (trucks loading, departures today)
     alarm           state.alarm (the newest detection recorded by the clock)
   Two figures are not in `state` and are taken from the raw answer of the SAME clock step (DAIRY.data.rec.dairy):
     make lots completed today and their kg  = the make orders ended today by the clock (counted and summed here)
     packs today per hall                    = dairy.packs_today (calculated by the server)
   NOT RECORDED: pressing and brining ("not recorded").
   COLOUR (the palette rule): a label is amber when live.js draws its thing amber (state.drawn.marked: the followed
   batch), red on the alarm's machine (state.alarm.equipment) and on what a GIVEN scope names (live.js's scope set).
   No scope is worked out here. Everything else is the twin's blue name and dark figure.
   (wave 4) While the alarm's labels stand (alarm.js) they win: no label lies under them or over their dots, and this file's
   own `alarm` label gives way to their label 1. A line whose lot at the clock the reads call affected is red, uncertain
   'red-outline' (state.alarm_view).

   THREE LEVELS, by the width of the model's base plate on the screen (worked out from the camera at every layout):
     far     below LEVELS.middle px   one total per station, as many as fit (below LEVELS.tiny px the model is a
                                      thumbnail and carries no label)
     middle  from LEVELS.middle px    name and key figure per thing, the stations' totals
     near    from LEVELS.near px      the full label (make lot, since, litres; lot, packs so far, rate; the last lot when idle)
   LAYOUT: each label stands beside its thing with a short leader and a dot at the thing. Labels are placed in the
   order of ORDER; a label that would lie over another label, over another thing's dot, over a page element or over the
   window's edge tries its other sides, then a longer leader, then a shorter form, and is left out if nothing fits.
   A thing outside the window gets no label. The same camera and the same records always give the same picture.
   FLASH: a label flashes once (the twin's blue) when one of its figures changed and the clock moved forward by at most
   FLASH_MAX minutes since the last draw; a first draw, a jump back or a redraw of the same minute never flashes. */
(function () {
  'use strict';
  var D = (window.DAIRY = window.DAIRY || {}), C = D.cards, P = D.plan, T = window.THREE;
  var q = new URLSearchParams(window.location.search);
  var INMAP = q.get('inmap') === '1', ON = INMAP || q.get('labels') === '1';
  var labels = (D.labels = { on: ON, level: null, flashed: [], texts: {}, figures: {}, last: null });
  if (!ON || !C || !P || !T) { labels.init = labels.apply = labels.layout = function () { return null; }; labels.rects = function () { return []; }; return; }

  /* ---------- the numbers of the layout, in one place ---------- */
  var LEVELS = { tiny: 360, middle: 900, near: 2400 };   // width of the base plate on screen, CSS px: below middle = far; below tiny no label (the model is a thumbnail)
  var REACH = [7, 18, 32];                       // leader lengths tried, px from the thing's outline
  var GAP = 3, EDGE = 5, DOT = 5;                // between two labels; from the window's edge; clear zone round a dot
  var FLASH_MAX = 180;                           // clock minutes: the largest playing step
  labels.LEVELS = LEVELS;
  var MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var NS = 'http://www.w3.org/2000/svg';
  var FORMS = { far: ['far'], middle: ['middle', 'short'], near: ['near', 'middle', 'short'] };

  /* ---------- words and figures (as panels.js writes them) ---------- */
  function num(n) { return C.num(n); }
  function plural(n, one, many) { return n === 1 ? one : many; }
  function dayOf(t) { return String(t || '').slice(0, 10); }
  function hm(t, asOf) {
    var m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(String(t || ''));
    if (!m) return '';
    return (dayOf(t) === dayOf(asOf) ? '' : (+m[3]) + ' ' + MON[+m[2] - 1] + ' ') + m[4] + ':' + m[5];
  }
  function t1(v) { return v == null || isNaN(v) ? '' : Number(v).toFixed(1); }
  function cap(s) { s = String(s || ''); return s.charAt(0).toUpperCase() + s.slice(1); }
  function no(id) { return String(id || '').replace(/^.*-/, ''); }
  /* a line of a label = parts; a part is a text, or [class, text]: 'nm' the blue name, 'b' a bold figure,
     'calc' the small grey "(calculated)", 'q' quiet grey */
  function nm(t) { return ['nm', t]; }
  function b(t) { return ['b', String(t)]; }
  function g(t) { return ['q', t]; }
  var CALC = ['calc', '(calculated)'];
  function calcIf(basis) { return basis === 'calculated' ? [' ', CALC] : []; }
  var CLS = { nm: 1, b: 1, calc: 1, q: 1 };
  function isPart(a) { return typeof a === 'string' || (Array.isArray(a) && a.length === 2 && typeof a[0] === 'string' && typeof a[1] === 'string' && CLS[a[0]] === 1); }
  /* line(part or list of parts, ...): one flat list of parts; null and '' are left out */
  function line() {
    var out = [];
    (function add(list) { for (var i = 0; i < list.length; i++) { var a = list[i]; if (a == null || a === '') continue; if (isPart(a)) out.push(a); else if (Array.isArray(a)) add(a); else out.push(String(a)); } })(arguments);
    return out;
  }
  function textOf(ln) { return ln.map(function (p) { return typeof p === 'string' ? p : p[1]; }).join(''); }

  /* ---------- what each label says at the clock ---------- */
  function build(s) {
    var A = s.as_of, o = {}, fig = {}, rec = (D.data && D.data.rec) || {}, dairy = rec.dairy || {};
    function put(id, name, forms, figures) { o[id] = { name: name, forms: forms }; fig[id] = figures || {}; }

    /* vats */
    var vats = s.vats || [], making = vats.filter(function (v) { return v.state === 'making'; }).length;
    vats.forEach(function (v) {
      var n = 'Vat ' + no(v.vat_id), r = v.row, l = v.last;
      if (r) {
        var fill = r.litres != null ? line(b(num(r.litres)), ' L') : line('filling');
        put(v.vat_id, n, {
          middle: [line(nm(n)), fill],
          near: [line(nm(n), ' · ' + r.make_lot_id), line('since ' + hm(r.t_start, A)), fill],
          short: [line(nm(n), ' · making')] },
        { state: v.state, make_lot_id: r.make_lot_id, t_start: r.t_start, litres: r.litres });
      } else {
        var nearV = [line(nm(n), g(' · idle'))];
        if (l) { nearV.push(line(g('last ' + l.make_lot_id))); if (l.kg != null) nearV.push(line(b(num(l.kg)), g(' kg'))); nearV.push(line(g('ended ' + hm(l.t_end, A)))); }
        put(v.vat_id, n, { middle: [line(nm(n)), line(g('idle'))], near: nearV, short: [line(nm(n))] },
          { state: v.state, last_make_lot_id: l ? l.make_lot_id : null, last_kg: l ? l.kg : null, last_t_end: l ? l.t_end : null });
      }
    });
    /* the vat hall: how many make, and the day's completed make lots (counted here from the step's make orders) */
    var done = (dairy.make_orders || []).filter(function (r) { return r.t_end && dayOf(r.t_end) === dayOf(A) && String(r.t_end).slice(0, 16) <= A; });
    var doneKg = done.reduce(function (a, r) { return a + (+r.kg || 0); }, 0), hasMakes = !!dairy.make_orders;
    var vh = [line(nm('Cheese vats')), line(b(making), ' of ' + vats.length + ' making')];
    put('vats', 'Cheese vats', { far: vh,
      middle: hasMakes ? vh.concat([line(b(done.length), plural(done.length, ' make lot', ' make lots') + ' completed today'), line(b(num(doneKg)), ' kg recorded at completion')]) : vh,
      near: hasMakes ? vh.concat([line(b(done.length), plural(done.length, ' make lot', ' make lots') + ' completed today'), line(b(num(doneKg)), ' kg recorded at completion')]) : vh,
      short: [line(nm('Cheese vats'), ' · ', b(making), ' of ' + vats.length + ' making')] },
    { making: making, total: vats.length, completed_today: hasMakes ? done.length : null, completed_kg: hasMakes ? doneKg : null });

    /* lines, and their halls */
    var lines = s.lines || [], pt = dairy.packs_today || null;
    lines.forEach(function (x) {
      var n = 'Line ' + no(x.line_id), r = x.row, l = x.last, ps = r && r.packs_so_far, f = { state: x.state, reason: x.reason || null };
      var packs = ps ? line(b(num(ps.qty)), calcIf(ps.basis), ' packs') : null, forms;
      if (x.state === 'running' && r) {
        forms = { middle: [line(nm(n), ' · ' + r.lot_id, packs ? [' · '].concat(packs) : null)],
          near: [line(nm(n), ' · ' + r.lot_id), packs ? line(packs, ' so far') : null, line(b(num(r.rate_per_h)), ' packs an hour'), line(g('since ' + hm(r.t_start, A)))].filter(Boolean),
          short: [line(nm(n), ' · running')] };
        f.lot_id = r.lot_id; f.packs_so_far = ps ? ps.qty : null; f.packs_basis = ps ? ps.basis : null; f.rate_per_h = r.rate_per_h; f.t_start = r.t_start;
      } else if (x.state === 'stopped') {
        var why = x.reason || 'reason not recorded';
        forms = { middle: [line(nm(n), ' · ', b('stopped'), ': ' + why)],
          near: [line(nm(n), ' · ', b('stopped')), line(why), r ? line(r.lot_id, packs ? [' · '].concat(packs) : null) : null, r ? line(b(num(r.rate_per_h)), ' packs an hour') : null].filter(Boolean),
          short: [line(nm(n), ' · ', b('stopped'))] };
        if (r) { f.lot_id = r.lot_id; f.packs_so_far = ps ? ps.qty : null; f.packs_basis = ps ? ps.basis : null; f.rate_per_h = r.rate_per_h; }
      } else {
        var lp = l && l.packs != null ? line(b(num(l.packs)), ' packs') : null;
        forms = { middle: [line(nm(n), g(' · idle'), l ? [g(' · last ' + l.lot_id)] : null, lp ? [g(' · ')].concat(lp) : null)],
          near: [line(nm(n), g(' · idle')), l ? line(g('last lot ' + l.lot_id)) : null, lp, l ? line(g('ended ' + hm(l.t_end, A))) : null].filter(Boolean),
          short: [line(nm(n), g(' · idle'))] };
        f.last_lot_id = l ? l.lot_id : null; f.last_packs = l ? l.packs : null; f.last_t_end = l ? l.t_end : null;
      }
      put(x.line_id, n, forms, f);
    });
    var running = lines.filter(function (x) { return x.state === 'running'; }).length;
    ['A', 'B'].forEach(function (h) {
      var mine = lines.filter(function (x) { return String(x.hall || '').replace(/^HALL-/, '') === h; }), run = mine.filter(function (x) { return x.state === 'running'; }).length;
      var hp = pt && pt.halls && pt.halls[h], n = 'Hall ' + h, runs = line(b(run), plural(run, ' line', ' lines') + ' running');
      var full = [line(nm(n), ' · ', runs)]; if (hp && hp.qty != null) full.push(line(b(num(hp.qty)), calcIf(hp.basis), ' packs today'));
      put('HALL-' + h, n, { middle: full, near: full, short: [line(nm(n), ' · ', runs)] }, { packs_today: hp ? hp.qty : null, packs_basis: hp ? hp.basis : null, lines_running: run, lines: mine.length });
    });
    var ph = [line(nm('Packing halls')), line(b(running), ' of ' + lines.length + ' lines running')];
    put('packing', 'Packing halls', { far: pt && pt.qty != null ? ph.concat([line(b(num(pt.qty)), calcIf(pt.basis), ' packs today')]) : ph },
      { running: running, total: lines.length, packs_today: pt ? pt.qty : null, packs_basis: pt ? pt.basis : null });

    /* silos and their total (levels calculated by the server) */
    var si = s.silos || {}, rows = si.rows || [], holding = rows.filter(function (r) { return +r.level_litres > 0; }).length;
    rows.forEach(function (r) {
      var n = 'Silo ' + no(r.silo_id), rc = (r.receipts || []).length, dr = (r.draws || []).length, lvl = [b(num(r.level_litres)), ' L'].concat(calcIf(r.level_basis || 'calculated'));
      put(r.silo_id, n, {
        middle: [line(nm(n), ' ', lvl)],
        near: [line(nm(n), r.silo_lot_id ? ' · ' + r.silo_lot_id : g(' · empty')), line(lvl), line(g(rc + plural(rc, ' load in', ' loads in') + ' · ' + dr + ' drawn today'))],
        short: [line(nm(n), ' ', b(num(r.level_litres)), ' L')] },
      { level_litres: r.level_litres, silo_lot_id: r.silo_lot_id || null, receipts_today: rc, draws_today: dr });
    });
    var sh = [line(nm('Raw milk silos')), line(b(num(si.total_litres)), ' L ', CALC)];
    put('silos', 'Raw milk silos', { far: sh, middle: sh, near: sh.concat([line(b(holding), ' of ' + rows.length + ' hold milk')]), short: [line(nm('Raw milk silos'))] },
      { total_litres: si.total_litres, holding: holding, total: rows.length });

    /* pasteurisers */
    var pa = s.pasteurisers || [], prun = pa.filter(function (p) { return p.state === 'running'; }).length;
    pa.forEach(function (p) {
      var n = 'Pasteuriser ' + no(p.pasteuriser_id), r = p.row, l = p.last;
      if (r) put(p.pasteuriser_id, n, {
        middle: [line(nm(n), ' · ', b('running'), ' · ' + r.make_lot_id)],
        near: [line(nm(n), ' · ', b('running')), line(r.make_lot_id + (r.vat_id ? ' into ' + r.vat_id : '')), line('since ' + hm(r.t_start, A))],
        short: [line(nm(n))] }, { state: p.state, make_lot_id: r.make_lot_id, vat_id: r.vat_id || null, t_start: r.t_start });
      else {
        var nearP = [line(nm(n), g(' · idle'))];
        if (l) { nearP.push(line(g('last ' + l.make_lot_id + ' ended ' + hm(l.t_end, A)))); if (l.temp_min_c != null) nearP.push(line(g(t1(l.temp_min_c) + '–' + t1(l.temp_max_c) + ' °C · held ' + l.hold_s + ' s'))); }
        put(p.pasteuriser_id, n, { middle: [line(nm(n), g(' · idle'))], near: nearP, short: [line(nm(n))] },
          { state: p.state, last_make_lot_id: l ? l.make_lot_id : null, last_t_end: l ? l.t_end : null, last_temp_min_c: l ? l.temp_min_c : null, last_temp_max_c: l ? l.temp_max_c : null, last_hold_s: l ? l.hold_s : null });
      }
    });
    put('pasteurisers', 'Pasteurisers', { far: [line(nm('Pasteurisers')), line(b(prun), ' of ' + pa.length + ' running')] }, { running: prun, total: pa.length });

    /* tanker bays */
    var rc0 = s.reception || {}, bays = rc0.at_bay || [], today = rc0.received_today || {};
    var on = line(b(bays.length), plural(bays.length, ' tanker', ' tankers') + ' on site');
    var bh = [line(nm('Tanker bays')), on];
    var bfull = bh.concat([line(b(num(today.litres || 0)), ' L of milk in today', calcIf(today.basis || 'calculated')), line(b(today.loads || 0), plural(today.loads || 0, ' load', ' loads') + ' today')]);
    put('bays', 'Tanker bays', { far: bh, middle: bfull, near: bfull, short: [line(nm('Tanker bays'), ' · ', on)] },
      { on_site: bays.length, litres_today: today.litres || 0, loads_today: today.loads || 0 });
    [1, 2].forEach(function (k) {
      var t = bays.filter(function (r) { return +r.bay === k; })[0], n = 'Bay ' + k;
      if (t) { var calc = t.litres == null, lit = calc ? t.litres_collected : t.litres;
        put('BAY-' + k, n, { near: [line(nm(n), ' · ' + t.tanker_id), line(b(num(lit)), ' L on board', calc ? [' ', CALC] : null), line(g('arrived ' + hm(t.t_arrive, A)))], short: [line(nm(n), ' · ' + t.tanker_id)] },
          { run_id: t.run_id, tanker_id: t.tanker_id, litres_on_board: lit, litres_basis: calc ? 'calculated' : 'recorded', t_arrive: t.t_arrive });
      } else put('BAY-' + k, n, { near: [line(nm(n), g(' · no tanker'))] }, { run_id: null });
    });

    /* press and brine: no record */
    put('press', 'Draining and pressing', { middle: [line(nm('Draining and pressing')), line(g('not recorded'))], near: [line(nm('Draining and pressing')), line(g('not recorded'))] }, {});
    put('brine', 'Brine hall', { middle: [line(nm('Brine hall')), line(g('not recorded'))], near: [line(nm('Brine hall')), line(g('not recorded'))] }, {});

    /* ripening */
    var rp = s.ripening || {};
    if (rp.kg == null) put('ripening', 'Ripening store', { far: [line(nm('Ripening store')), line(g('not recorded'))], middle: [line(nm('Ripening store')), line(g('not recorded'))], near: [line(nm('Ripening store')), line(g('not recorded'))] }, { kg: null });
    else {
      var tn = Math.round(rp.kg / 1000), about = line('about ', b(num(tn)), calcIf(rp.basis || 'calculated'), ' t of cheese ripening');
      put('ripening', 'Ripening store', { far: [line(nm('Ripening store')), line('about ', b(num(tn)), calcIf(rp.basis || 'calculated'), ' t')], middle: [line(nm('Ripening store')), about],
        near: [line(nm('Ripening store')), about, line(b(num(rp.make_lots)), ' make lots')], short: [line(nm('Ripening store'))] }, { kg: rp.kg, tonnes: tn, make_lots: rp.make_lots });
    }

    /* cold store */
    var c = s.cold || {}, held = c.held || 0, aisles = Object.keys(c.by_aisle || {}).sort();
    var cl = line(b(num(c.count)), plural(c.count, ' pallet', ' pallets'), held ? [' · ', b(held), ' held'] : null);
    var cn = [line(nm('Cold store')), cl];
    if (c.lots != null) cn.push(line(b(c.lots), plural(c.lots, ' lot', ' lots')));
    if (aisles.length) cn.push(line(g('aisles ' + aisles.map(function (a) { return a + ' ' + c.by_aisle[a]; }).join(' · '))));
    put('cold', 'Cold store', { far: [line(nm('Cold store')), cl], middle: [line(nm('Cold store')), cl], near: cn, short: [line(nm('Cold store'))] },
      { pallets: c.count, held: held, lots: c.lots == null ? null : c.lots, by_aisle: c.by_aisle || {} });

    /* dock */
    var d = s.dock || {}, ld = d.loading || [], dep = d.departed_today || 0;
    var dl = line(b(ld.length), plural(ld.length, ' truck', ' trucks') + ' loading'), dd = line(b(dep), plural(dep, ' departure', ' departures') + ' today');
    var dn = [line(nm('Loading dock')), dl, dd];
    ld.slice(0, 3).forEach(function (t) { dn.push(line(g(t.truck_id + ' · ' + t.channel + ' · since ' + hm(t.t_load_start, A)))); });
    if (ld.length > 3) dn.push(line(g('and ' + (ld.length - 3) + ' more')));
    put('dock', 'Loading dock', { far: [line(nm('Loading dock')), dl], middle: [line(nm('Loading dock')), dl, dd], near: dn, short: [line(nm('Loading dock'))] },
      { loading: ld.length, departed_today: dep, trucks: ld.map(function (t) { return t.truck_id; }) });

    /* the alarm, at its machine */
    var a = s.alarm;
    if (a) {
      var ev = a.evidence || {}, det = ev.detail || {}, what = det.listeria_spp ? 'Listeria ' + det.listeria_spp : cap(ev.value || a.classification || 'alarm'), where = a.equipment || a.lot_id || '';
      var al = [line(nm('Alarm'), where ? ' · ' + where : ''), line(b(what + (where ? ' on ' + where : '')))];
      var full = al.concat([line((a.kind === 'swab_result' ? 'swab ' : 'sample ') + a.sample_id + (a.lot_id ? ' · lot ' + a.lot_id : '')), line(g('recorded ' + C.when(a.t_recorded)))]);
      put('alarm', 'Alarm', { far: al, middle: al, near: full, short: [line(nm('Alarm'), where ? ' · ' + where : '')] }, { sample_id: a.sample_id, equipment: a.equipment || null, lot_id: a.lot_id || null, t_recorded: a.t_recorded });
    }
    return { labels: o, figures: fig };
  }

  /* ---------- tones: amber = followed (as live.js draws it), red = the alarm's machine or a given scope ---------- */
  function has(map, key) { return !!(map && key != null && map[key]); }
  function tones(s) {
    var t = {}, mk = (s.drawn && s.drawn.marked) || null, sc = (D.live && D.live.st && D.live.st.scope) || null, a = s.alarm;
    function amber(id) { if (t[id] !== 'red') t[id] = 'amber'; }
    if (mk) {
      (mk.vats || []).forEach(amber); (mk.lines || []).forEach(amber); (mk.pasteurisers || []).forEach(amber); (mk.silos || []).forEach(amber);
      if ((mk.tankers || []).length) { amber('bays'); ((s.reception || {}).at_bay || []).forEach(function (r) { if (mk.tankers.indexOf(r.run_id) >= 0 && r.bay) amber('BAY-' + r.bay); }); }
      if (mk.pallets > 0) amber('cold');
      if ((mk.trucks || []).length) amber('dock');
    }
    if (sc) {
      (s.lines || []).forEach(function (x) { var r = x.row || x.last; if (r && has(sc.lots, r.lot_id)) t[x.line_id] = has(sc.uncertain, r.lot_id) ? 'red-outline' : 'red'; });
      /* (fixer) the followed lot's pallets stay amber (live.js draws a followed pallet amber before red), so the cold store's
         label stays amber while they are drawn, also when the alarm's scope (wave 4: always given) has pallets there too */
      if (t.cold !== 'amber' && ((s.cold || {}).pallets || []).some(function (p) { return has(sc.pallets, p.pallet_id) || has(sc.lots, p.lot_id); })) t.cold = 'red';
    }
    /* (wave 4) the reads' answer (state.alarm_view): a line whose lot at the clock is affected is red, uncertain a red outline */
    var av = s.alarm_view && s.alarm_view.lots;
    if (a && av) {
      (s.lines || []).forEach(function (x) {
        var r = x.row || x.last; if (!r) return;
        if (av.affected.indexOf(r.lot_id) >= 0 || av.suspect.indexOf(r.lot_id) >= 0) t[x.line_id] = 'red';
        else if (av.uncertain.indexOf(r.lot_id) >= 0 && t[x.line_id] !== 'red') t[x.line_id] = 'red-outline';
      });
    }
    if (a) {
      t.alarm = 'red';
      (s.lines || []).forEach(function (x) { if (a.equipment && (x.machine_id === a.equipment || x.line_id === a.equipment)) t[x.line_id] = 'red'; });
      if (a.equipment && items[a.equipment]) t[a.equipment] = 'red';
    }
    return t;
  }

  /* ---------- where each thing stands (plan.js): its dot(s), its outline to keep clear, the sides to try ---------- */
  var ALL = ['N', 'S', 'E', 'W', 'NE', 'NW', 'SE', 'SW'];
  function sides(first) { return first.concat(ALL.filter(function (x) { return first.indexOf(x) < 0; })); }
  function boxOf(m) { return { x0: m.x - m.w / 2, x1: m.x + m.w / 2, y0: m.y || 0, y1: (m.y || 0) + (m.h || 0), z0: m.z - m.d / 2, z1: m.z + m.d / 2 }; }
  function hallBox(h, y) { return { x0: h.x0, x1: h.x1, y0: 0, y1: y == null ? 0 : y, z0: h.z0, z1: h.z1 }; }
  function mid(h, y, fx, fz) { return [h.x0 + (h.x1 - h.x0) * (fx == null ? 0.5 : fx), y || 0, h.z0 + (h.z1 - h.z0) * (fz == null ? 0.5 : fz)]; }
  var items = {}, ORDER = [];
  /* a thing's tries, in order: [which of its dots, which side]. Unless it names them: its best side at any of its dots before its next side */
  function item(id, o) {
    o.id = id; items[id] = o; ORDER.push(id);
    if (!o.tries && typeof o.anchors !== 'function') { o.tries = []; o.sides.forEach(function (sd) { o.anchors.forEach(function (a, i) { o.tries.push([i, sd]); }); }); }
    else if (!o.tries) o.tries = o.sides.map(function (sd) { return [0, sd]; });
  }
  function things() {
    var i, m, h;
    /* the order labels are placed in: the alarm, the stations' totals, then the things; the first placed keeps its best side */
    item('alarm', { head: true, anchors: function (s) { var a = s && s.alarm, p = a && a.equipment ? P.anchor(a.equipment) : null; if (!p && a && a.equipment) { try { var hh = P.hall(a.equipment); if (hh) p = mid(hh, 0); } catch (e) { p = null; } } return [p || P.anchor('LN-3')]; },
      body: function (s) { var a = s && s.alarm, mm = a && a.equipment ? P.machine(a.equipment) : null; return mm ? boxOf(mm) : null; }, sides: sides(['NE', 'N', 'NW', 'E']) });
    h = P.hall('reception'); item('bays', { head: true, anchors: [[-47, 0, 32.5]], body: { x0: -60, x1: -34, y0: 0, y1: 0, z0: 26.5, z1: 38.5 }, sides: sides(['S', 'SW', 'SE', 'W']) });
    var s1 = P.machine('SILO-1'), s6 = P.machine('SILO-6');
    item('silos', { head: true, plain: true, noLeader: true, anchors: [[s6.x - 4, s6.h, s6.z - 4], [s6.x, s6.h, s6.z - 4.5], [s1.x - 2, s1.h, s1.z + 5]],
      tries: [[0, 'NW'], [0, 'W'], [0, 'N'], [1, 'N'], [0, 'on'], [2, 'SW'], [2, 'S'], [2, 'on']] });
    h = P.hall('vats'); item('vats', { head: true, anchors: [mid(h, h.h, 0, 0.45), mid(h, h.h, 0.5, 0), mid(h, h.h, 0.2, 0), mid(h, h.h, 0.8, 0)],
      tries: [[0, 'W'], [0, 'NW'], [0, 'SW'], [1, 'N'], [2, 'N'], [3, 'N'], [1, 'NE'], [1, 'NW'], [0, 'N'], [1, 'S']] });
    item('pasteurisers', { head: true, anchors: [P.anchor('PAST-2')], body: boxOf(P.machine('PAST-2')), sides: sides(['E', 'NE', 'SE']) });
    h = P.hall('ripening'); item('ripening', { head: true, plain: true, anchors: [mid(h, h.h, 0.5, 0.45), mid(h, h.h, 0.5, 0.15), mid(h, h.h, 0.5, 0.8)], sides: ['on', 'N', 'S', 'E', 'NE'] });
    var ha = P.hall('HALL-A'), hb = P.hall('HALL-B');
    item('packing', { head: true, plain: true, anchors: [[(ha.x0 + hb.x1) / 2, 0, (ha.z0 + ha.z1) / 2]], sides: ['on', 'N', 'S', 'E', 'W'] });
    item('HALL-A', { head: true, plain: true, anchors: [mid(ha, 0, 0.5, 0.97), mid(ha, 0, 0.5, 1.3), mid(ha, 0, 0.5, 0.03)], tries: [[0, 'on'], [1, 'on'], [2, 'on'], [0, 'S'], [2, 'N'], [0, 'SW']] });
    item('HALL-B', { head: true, plain: true, anchors: [mid(hb, 0, 0.5, 0.97), mid(hb, 0, 0.5, 1.3), mid(hb, 0, 0.5, 0.03)], tries: [[0, 'on'], [1, 'on'], [2, 'on'], [0, 'S'], [2, 'N'], [0, 'SE']] });
    h = P.hall('cold'); item('cold', { head: true, plain: true, anchors: [mid(h, 0, 0.5, 0.28), mid(h, 0, 0.5, 0.6), mid(h, 0, 0.3, 0.8)], sides: ['on', 'S', 'N', 'W'] });
    h = P.hall('dock'); item('dock', { head: true, anchors: [mid(h, 0, 1, 0.5), mid(h, 0, 1, 0.8), mid(h, 0, 1, 0.2)], sides: sides(['E', 'SE', 'NE', 'S']) });
    for (i = 1; i <= 5; i++) { m = P.machine('LN-' + i); if (m) item('LN-' + i, { anchors: [0.22, 0.42, 0.62, 0.82, 0.06].map(function (f) { return [m.x, m.y + m.h, m.z - m.d / 2 + f * m.d]; }), body: boxOf(m), sides: i <= 2 ? ['W', 'E', 'NW', 'NE', 'SW', 'SE'] : ['E', 'W', 'NE', 'NW', 'SE', 'SW'] }); }
    for (i = 1; i <= 8; i++) { m = P.machine('VAT-' + i); if (m) item('VAT-' + i, { anchors: [P.anchor('VAT-' + i)], body: boxOf(m), sides: sides(i <= 4 ? ['N', 'NE', 'NW', 'S'] : ['S', 'N', 'SE', 'SW']) }); }
    for (i = 1; i <= 3; i++) { m = P.machine('PAST-' + i); if (m) item('PAST-' + i, { anchors: [P.anchor('PAST-' + i)], body: boxOf(m), sides: sides(['E', 'NE', 'SE', 'W']) }); }
    for (i = 6; i >= 1; i--) { m = P.machine('SILO-' + i); if (m) item('SILO-' + i, { anchors: [P.anchor('SILO-' + i)], body: { x0: m.x - m.w / 2, x1: m.x + m.w / 2, y0: m.h, y1: m.h, z0: m.z - m.d / 2, z1: m.z + m.d / 2 }, sides: sides(['W', 'NW', 'SW', 'E']) }); }
    for (i = 1; i <= 2; i++) { m = P.machine('BAY-' + i); if (m) item('BAY-' + i, { anchors: [[m.x + 8.5, 1.5, m.z], [m.x - 8.5, 1.5, m.z]], tries: [[0, 'E'], [0, 'NE'], [0, 'SE'], [1, 'W'], [1, 'NW'], [1, 'SW'], [0, 'on']] }); }
    h = P.hall('press'); item('press', { plain: true, quiet: true, anchors: [mid(h, 0, 0.5, 0.5), mid(h, 0, 0.5, 0.85)], sides: ['on', 'S', 'N'] });
    h = P.hall('brine'); item('brine', { plain: true, quiet: true, anchors: [mid(h, 0, 0.5, 0.5), mid(h, 0, 0.5, 0.85)], sides: ['on', 'S', 'N'] });
  }

  /* ---------- the page elements ---------- */
  var ctx = null, layer = null, svg = null, els = {}, state = null, built = null, prev = null, tone = {}, cam = null, cv = null, markSig = '';
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = String(text); return e; }
  function make(id) {
    var it = items[id], e = el('div', 'dairy-label' + (it.head ? ' is-head' : '') + (it.quiet ? ' is-quiet' : '')); e.setAttribute('data-id', id); e.style.display = 'none'; layer.appendChild(e);
    var gr = document.createElementNS(NS, 'g'); gr.appendChild(document.createElementNS(NS, 'line')); gr.appendChild(document.createElementNS(NS, 'circle')); gr.style.display = 'none'; svg.appendChild(gr);
    return { el: e, leader: gr, forms: {}, shown: null, box: null };
  }
  /* write the forms whose text changed, then measure them all in one pass */
  function fill(id, lab) {
    var it = els[id] || (els[id] = make(id)), dirty = false;
    Object.keys(it.forms).forEach(function (k) { if (!lab || !lab.forms[k]) { it.forms[k].el.remove(); delete it.forms[k]; } });
    if (!lab) return false;
    Object.keys(lab.forms).forEach(function (k) {
      var lines = lab.forms[k], sig = JSON.stringify(lines), f = it.forms[k];
      if (f && f.sig === sig) return;
      if (!f) { f = it.forms[k] = { el: el('div', 'f'), w: 0, h: 0 }; f.el.setAttribute('data-form', k); it.el.appendChild(f.el); }
      f.sig = sig; f.text = lines.map(textOf); f.dirty = true; dirty = true;
      while (f.el.firstChild) f.el.removeChild(f.el.firstChild);
      lines.forEach(function (ln) {
        var row = el('div', 'l');
        ln.forEach(function (p) { if (typeof p === 'string') row.appendChild(document.createTextNode(p)); else row.appendChild(el(p[0] === 'b' ? 'b' : 'span', p[0] === 'b' ? '' : p[0], p[1])); });
        f.el.appendChild(row);
      });
    });
    return dirty;
  }
  function measure() {
    Object.keys(els).forEach(function (id) { var it = els[id]; if (Object.keys(it.forms).some(function (k) { return it.forms[k].dirty; })) it.el.style.display = ''; });
    Object.keys(els).forEach(function (id) { var it = els[id]; Object.keys(it.forms).forEach(function (k) { var f = it.forms[k]; if (f.dirty) { f.w = f.el.offsetWidth; f.h = f.el.offsetHeight; f.dirty = false; } }); });
  }
  function paint() {
    Object.keys(els).forEach(function (id) {
      var it = els[id], t = tone[id] || null;
      it.el.classList.toggle('is-amber', t === 'amber'); it.el.classList.toggle('is-red', t === 'red'); it.el.classList.toggle('is-red-outline', t === 'red-outline');
      it.leader.setAttribute('class', t === 'amber' ? 'is-amber' : t === 'red' || t === 'red-outline' ? 'is-red' : '');
    });
  }

  /* ---------- the camera: points on the screen, the plate's width, the level ---------- */
  var v3 = new T.Vector3(), R = null;
  function proj(p) {
    v3.set(p[0], p[1], p[2]).project(cam);
    return { x: R.left + (v3.x + 1) / 2 * R.width, y: R.top + (1 - v3.y) / 2 * R.height, ok: v3.z > -1 && v3.z < 1 };
  }
  /* px per metre on the ground under the middle of the picture (on the plate), for a camera with or without perspective */
  function scale() {
    var pl = P.site.plate, a = new T.Vector3(0, 0, -1).unproject(cam), bb = new T.Vector3(0, 0, 1).unproject(cam), dir = bb.sub(a).normalize();
    var p = dir.y < -1e-4 ? a.add(dir.multiplyScalar(-a.y / dir.y)) : new T.Vector3((pl.x0 + pl.x1) / 2, 0, (pl.z0 + pl.z1) / 2);
    p.x = Math.min(pl.x1, Math.max(pl.x0, p.x)); p.z = Math.min(pl.z1, Math.max(pl.z0, p.z)); p.y = 0;
    var right = new T.Vector3().setFromMatrixColumn(cam.matrixWorld, 0).normalize();
    var s0 = proj([p.x, 0, p.z]), s1 = proj([p.x + right.x, right.y, p.z + right.z]);
    return s0.ok && s1.ok ? Math.hypot(s1.x - s0.x, s1.y - s0.y) : 0;
  }
  /* a 3D box as a rectangle on the screen (null when a corner is behind the camera) */
  function outline(bx) {
    var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity, xs = [bx.x0, bx.x1], ys = bx.y0 === bx.y1 ? [bx.y0] : [bx.y0, bx.y1], zs = [bx.z0, bx.z1];
    for (var i = 0; i < 2; i++) for (var j = 0; j < ys.length; j++) for (var k = 0; k < 2; k++) {
      var p = proj([xs[i], ys[j], zs[k]]); if (!p.ok) return null;
      x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y);
    }
    return { x0: x0, y0: y0, x1: x1, y1: y1 };
  }
  function hit(a, c, gap) { return a.x < c.x + c.w + gap && c.x < a.x + a.w + gap && a.y < c.y + c.h + gap && c.y < a.y + a.h + gap; }
  function covers(r, p, m) { return p.x > r.x - m && p.x < r.x + r.w + m && p.y > r.y - m && p.y < r.y + r.h + m; }
  function pageBox(e) { if (!e || !e.isConnected || e.hidden) return null; var r = e.getBoundingClientRect(); return r.width && r.height && getComputedStyle(e).display !== 'none' && getComputedStyle(e).visibility !== 'hidden' ? { x: r.left, y: r.top, w: r.width, h: r.height } : null; }
  var OTHERS = '.dairy-clock, .dairy-bar, .dairy-standing, .dairy-card, #dairy-status, .dairy-headline, .dairy-follow, .dairy-journey-btn, .dairy-ribbon, .dairy-calendar';
  function place(side, a, B, w, h, d) {
    var k = d * 0.7;
    switch (side) {
      case 'on': return { x: a.x - w / 2, y: a.y - h / 2 };
      case 'N': return { x: a.x - w / 2, y: B.y0 - d - h };
      case 'S': return { x: a.x - w / 2, y: B.y1 + d };
      case 'E': return { x: B.x1 + d, y: a.y - h / 2 };
      case 'W': return { x: B.x0 - d - w, y: a.y - h / 2 };
      case 'NE': return { x: B.x1 + k, y: B.y0 - k - h };
      case 'NW': return { x: B.x0 - k - w, y: B.y0 - k - h };
      case 'SE': return { x: B.x1 + k, y: B.y1 + k };
      default: return { x: B.x0 - k - w, y: B.y1 + k };
    }
  }
  function away() { Object.keys(els).forEach(function (id) { var it = els[id]; it.el.style.display = 'none'; it.leader.style.display = 'none'; it.box = null; it.shown = null; }); publish(); }

  function layout(camera, canvas) {
    if (!ctx) return;
    if (camera && camera.isCamera) { cam = camera; cv = canvas || cv; }
    cam = cam || ctx.camera; cv = cv || ctx.canvas;
    if (!built || !state) return;
    if ((D.stops && D.stops.current) || document.body.classList.contains('dairy-journey-on') || (!INMAP && document.body.classList.contains('bare'))) { away(); return; }
    cam.updateMatrixWorld(); R = cv.getBoundingClientRect();
    var W = window.innerWidth, H = window.innerHeight, pl = P.site.plate;
    var plateW = scale() * (pl.x1 - pl.x0), level = plateW >= LEVELS.near ? 'near' : plateW >= LEVELS.middle ? 'middle' : 'far';
    labels.level = level; labels.plate = Math.round(plateW);
    if (plateW < LEVELS.tiny) { away(); return; }
    var taken = [].map.call(document.querySelectorAll(OTHERS), pageBox).filter(Boolean), dots = [], want = [];
    /* (wave 4) the alarm's labels win: no label under them, none over their dots; this file's own alarm label gives way to label 1 */
    var AL = D.alarm && D.alarm.rects ? D.alarm : null;
    if (AL) {
      AL.rects().forEach(function (r) { taken.push({ x: r.x, y: r.y, w: r.w, h: r.h }); }); AL.dots().forEach(function (p) { dots.push({ x: p.x, y: p.y }); });
      if (AL.keepClear) AL.keepClear().forEach(function (r) { taken.push(r); });      // never over the alarm's machine nor the red pallets
    }
    var alarmAway = !!(AL && AL.shown('A1'));
    /* who is asked at this level, with its dots on the screen */
    ORDER.forEach(function (id) {
      var lab = built.labels[id], it = els[id], def = items[id];
      if (!it) return;
      it.box = null; it.shown = null;
      if (!lab || (id === 'alarm' && alarmAway)) return;
      var forms = FORMS[level].filter(function (k) { return lab.forms[k] && it.forms[k]; });
      if (!forms.length) return;
      var pts = (typeof def.anchors === 'function' ? def.anchors(state) : def.anchors).map(function (a) { var p = a ? proj(a) : { ok: false }; p.in = p.ok && p.x > EDGE && p.x < W - EDGE && p.y > EDGE && p.y < H - EDGE; return p; });
      if (!pts.some(function (p) { return p.in; })) return;      // the thing is outside the window: no label
      var bx = typeof def.body === 'function' ? def.body(state) : def.body, B = bx ? outline(bx) : null;
      want.push({ id: id, it: it, def: def, forms: forms, pts: pts, B: B });
    });
    var firsts = want.map(function (w) { return { id: w.id, p: w.pts.filter(function (p) { return p.in; })[0] }; });
    want.forEach(function (w) {
      var it = w.it, def = w.def, found = null;
      /* strict first (also clear of the other things' dots), then without that rule */
      for (var pass = 0; pass < 2 && !found; pass++) for (var fi = 0; fi < w.forms.length && !found; fi++) {
        var f = it.forms[w.forms[fi]];
        /* a short leader before a long one; the thing's tries in their order */
        for (var di = 0; di < REACH.length && !found; di++) for (var ti = 0; ti < def.tries.length && !found; ti++) {
          var a = w.pts[def.tries[ti][0]], side = def.tries[ti][1];
          if (!a || !a.in || (side === 'on' && di > 0)) continue;
          var B = w.B && def.body ? w.B : { x0: a.x, y0: a.y, x1: a.x, y1: a.y }, ok = true, j;
          for (j = 0; ok && j < taken.length; j++) if (covers(taken[j], a, 1)) ok = false;      // its dot would lie under another label
          if (!ok) continue;
          var p = place(side, a, B, f.w, f.h, REACH[di]), r = { x: Math.round(p.x), y: Math.round(p.y), w: f.w, h: f.h };
          ok = r.x >= EDGE && r.y >= EDGE && r.x + r.w <= W - EDGE && r.y + r.h <= H - EDGE;
          for (j = 0; ok && j < taken.length; j++) if (hit(r, taken[j], GAP)) ok = false;
          for (j = 0; ok && j < dots.length; j++) if (covers(r, dots[j], DOT)) ok = false;
          if (ok && pass === 0) for (j = 0; ok && j < firsts.length; j++) if (firsts[j].id !== w.id && covers(r, firsts[j].p, DOT)) ok = false;
          if (ok) found = { r: r, a: a, form: w.forms[fi], on: side === 'on' };
        }
      }
      if (!found) return;
      taken.push(found.r); if (!found.on && !def.noLeader) dots.push(found.a);
      it.box = found.r; it.shown = found.form; it.at = found.a; it.onIt = found.on || !!def.noLeader;
    });
    /* write */
    Object.keys(els).forEach(function (id) {
      var it = els[id], e = it.el, ln = it.leader.firstChild, dot = it.leader.lastChild;
      if (!it.box) { e.style.display = 'none'; it.leader.style.display = 'none'; return; }
      e.style.display = ''; e.style.transform = 'translate(' + it.box.x + 'px,' + it.box.y + 'px)';
      Object.keys(it.forms).forEach(function (k) { it.forms[k].el.classList.toggle('on', k === it.shown); });
      var a = it.at, r = it.box, nx = Math.min(Math.max(a.x, r.x), r.x + r.w), ny = Math.min(Math.max(a.y, r.y), r.y + r.h);
      if (it.onIt || Math.hypot(nx - a.x, ny - a.y) < 4) { it.leader.style.display = 'none'; return; }
      ln.setAttribute('x1', a.x); ln.setAttribute('y1', a.y); ln.setAttribute('x2', nx); ln.setAttribute('y2', ny);
      dot.setAttribute('cx', a.x); dot.setAttribute('cy', a.y); dot.setAttribute('r', 2.6); it.leader.style.display = '';
    });
    publish();
  }

  /* window.__state.labels: the texts exactly as shown (of a label that is not shown: its form at this level) */
  function publish() {
    if (!built) return;
    var out = labels.last || (labels.last = {}), level = labels.level;
    Object.keys(out).forEach(function (id) { if (!built.labels[id]) delete out[id]; });
    Object.keys(built.labels).forEach(function (id) {
      var lab = built.labels[id], it = els[id], form = it && it.shown ? it.shown : (FORMS[level || 'middle'].filter(function (k) { return lab.forms[k]; })[0] || null);
      var o = out[id] || (out[id] = {});
      o.name = lab.name; o.lines = form && it && it.forms[form] ? it.forms[form].text.slice() : []; o.level = level; o.shown = !!(it && it.shown); o.form = form; o.tone = tone[id] || null;
    });
    if (state) state.labels = out;
  }

  /* ---------- the doors ---------- */
  labels.init = function (c) {
    if (ctx) return labels;
    ctx = c; things();
    document.body.classList.add('dairy-labels-on'); if (!INMAP) document.body.classList.add('dairy-labels-alone');
    layer = el('div', 'dairy-labels');
    svg = document.createElementNS(NS, 'svg'); svg.setAttribute('class', 'dairy-label-leaders'); layer.appendChild(svg);
    var after = c.canvas && c.canvas.parentNode === document.body ? c.canvas.nextSibling : document.body.firstChild;
    document.body.insertBefore(layer, after);
    window.addEventListener('resize', function () { layout(); });
    /* Follow and the journey change the amber and red sets between clock steps without a signal: look, cheaply */
    window.setInterval(function () {
      if (!state) return;
      var sig = marksSig(state), stop = !!(D.stops && D.stops.current) + '|' + document.body.className;
      if (sig !== markSig) { markSig = sig; tone = tones(state); paint(); publish(); }
      if (stop !== labels._page) { labels._page = stop; layout(); }
    }, 250);
    return labels;
  };
  function marksSig(s) { var sc = D.live && D.live.st && D.live.st.scope; return JSON.stringify((s.drawn && s.drawn.marked) || null) + '|' + JSON.stringify(sc || null) + '|' + (s.alarm ? s.alarm.sample_id : ''); }

  labels.apply = function (s) {
    if (!ctx || !s) return null;
    state = s; built = build(s);
    var dirty = false, sigs = {};
    ORDER.forEach(function (id) { if (fill(id, built.labels[id])) dirty = true; });
    if (dirty) measure();
    labels.texts = {}; labels.figures = built.figures;
    Object.keys(built.labels).forEach(function (id) {
      var f = built.labels[id].forms, tx = labels.texts[id] = {};
      Object.keys(f).forEach(function (k) { tx[k] = f[k].map(textOf); });
      sigs[id] = JSON.stringify(tx);
    });
    markSig = marksSig(s); tone = tones(s); paint();
    layout();
    /* the flash rule (see the head of this file) */
    var key = s.run + '|' + s.db, d = prev && prev.key === key ? s.minute - prev.minute : null;
    if (!(prev && prev.key === key && prev.minute === s.minute)) {
      labels.flashed = [];
      if (d != null && d > 0 && d <= FLASH_MAX) Object.keys(sigs).forEach(function (id) {
        if (prev.sigs[id] != null && sigs[id] !== prev.sigs[id]) { labels.flashed.push(id); var e = els[id].el; e.classList.remove('flash'); void e.offsetWidth; e.classList.add('flash'); }
      });
      prev = { minute: s.minute, key: key, sigs: sigs };
    }
    return labels.last;
  };
  labels.layout = layout;
  /* the rectangles of the labels on the screen now, for a checker */
  labels.rects = function () { return Object.keys(els).filter(function (id) { return els[id].box; }).map(function (id) { var r = els[id].box; return { id: id, form: els[id].shown, x: r.x, y: r.y, w: r.w, h: r.h }; }); };

  /* ---------- wired in from here: after page.js has made its ctx and subscribed (so live.js has drawn first) ---------- */
  var tries = 0;
  function boot() {
    if (D.page && D.page.ctx && D.data) {
      labels.init(D.page.ctx);
      D.data.on(function (s) { labels.apply(s); });
      C.onUpdate(layout);
      if (D.data.state) labels.apply(D.data.state);
      return;
    }
    if (tries++ < 2000 && !window.__error) window.setTimeout(boot, 30);
  }
  boot();
})();
