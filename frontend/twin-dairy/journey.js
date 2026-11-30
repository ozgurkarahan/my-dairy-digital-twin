/* The live 3D dairy (wave 2, task 2C, issue 229): the engine of the guided journey of one batch (plan, section 5.1).
   Classic script, sets DAIRY.journey (and window.__journey for a checker).

   FROM THE RECORDS: every figure and every clock time of steps 1 to 12 comes from the fixed story pack
   frontend/data/dairy-story-L263053A.json (made from the reads by tools/dairy_story_pack.py, task 1F), read once by its own
   small loader below. The clock is jumped to each step's time (DAIRY.data.go), so the station panels and the model show the
   records at that time.
   WAVE 4 (task 4A-J, issues 265 to 268): the alarm steps A1 to A4 take nothing from the pack's alarm part. The alarm: one read
   `alarms` at the run's cursor when the journey opens, the newest row with classification 'alarm' (none: the alarm steps
   are not offered; inside the twin on db= there is no cursor, the page's clock is used). After the clock jump to the alarm's
   time: state.alarm_view, state.scope and state.notice (data.js, 4A-M) when there, else one read `scope?trigger=&brief=1`
   and one read `notice?lots=` (every lot the scope names) at that minute, into the same shape. The page counts and joins
   what the reads name (the cold store's pallets of those lots, per aisle); it decides no lot, window or customer. A read
   that failed is said on the card, never replaced by a figure of the pack. window.__journey.alarm = { source: 'reads', trigger, as_of }.
   CALCULATED: the days between two recorded times (ripening, the calendar's jumps); the scope and the notice are the rule's.
   DRAWN, NO RECORD: press, brine and the place in the ripening store; the amber; the camera's views; the dissolve.

   WAVE 3 (task 3-0, issue 249): the journey's doors. Each is used only if its module is there, so with none of them
   the journey is wave 2's: every step a raised view of the model.
   - scene: a step with an eye-level scene (4 reception, 6 pasteuriser, 7 vats, 9, A1 and A2 slicer). The camera glides
     to the step's raised view of the model, then DAIRY.stops dissolves the scene of the step's machine in over it; the
     card's line then ends on the scene's own point. Leaving the step dissolves it out. &eye=0 or &fast=1: never.
   - cold: steps 10, 11 and A3 call DAIRY.tourCold.show(step, S, extra) after the clock jump (it may answer { view }, a
     camera stop that replaces the step's) and DAIRY.tourCold.hide() when the journey leaves these steps or ends.
   - map: steps 1, 2, 12 and A4, and the way in at step 3, call DAIRY.tourMap.show(step, S, extra) -> a promise of true
     while the map shows the step; DAIRY.tourMap.hide() when the journey goes to a step that is not on the map, or ends.
     Without the module (or when it answers false) these steps are shown on the model with the line "On the map in the full tour".
   - window.__journey.where = 'model' | 'stop:<name>' | 'cold' | 'map': what the picture shows now.

   Keys while the journey runs (they win over the page's keys, also inside the twin): Space or ArrowRight next, ArrowLeft
   back, Escape leaves (back to live at the time shown before, opening view). Each key cancels the running step cleanly:
   a step token makes every late promise of an older step do nothing. Next at the last step does nothing.
   Doors: DAIRY.journey.start() / .stop() / .next() / .back() / .go(i) -> promises (true when the step has fully arrived,
   false when a newer step cancelled it); .steps (the table), .at, .running; address ?journey=1 (and &step=N, 1-based). */
(function () {
  'use strict';
  var D = (window.DAIRY = window.DAIRY || {});
  var q = new URLSearchParams(window.location.search);
  var PACK_URL = 'data/dairy-story-L263053A.json';
  var HERO = { run: 'T-1031/2026-09-19/1', make: 'M2665-55' };   // the plan names this tanker run; the make lot made in VAT-7
  var EYE = q.get('eye') !== '0' && q.get('fast') !== '1';         // wave 3: go down to the eye-level scenes (eye=0 or fast=1: wave 2's raised views only)
  var GLIDE = 2.2;                                                 // seconds of a camera move
  var MAP = 'On the map in the full tour';
  var RIBBON = ['Farm', 'Tanker', 'Silo', 'Pasteuriser', 'Vat', 'Press and brine', 'Ripening', 'Line', 'Pallets', 'Truck', 'Customer'];
  var DASHED = [5, 6];                                             // no record: "drawn, no record"

  /* ---------- helpers for the table (S is the story, made from the pack by story() below) ---------- */
  function num(n) { return D.cards ? D.cards.num(n) : String(n); }
  function hm(t) { return String(t || '').slice(11, 16); }
  function dm(t) { var m = /^\d{4}-(\d{2})-(\d{2})/.exec(String(t || '')); return m ? (+m[2]) + ' ' + ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][+m[1] - 1] : ''; }
  function at(t) { return dm(t) + ', ' + hm(t); }
  function anchorOf(id) { return D.plan && D.plan.anchor(id); }
  /* wave 4: words for the alarm steps, each from what the read names */
  function kindOf(id) { var m = D.plan && D.plan.machine && D.plan.machine(id); return m && m.kind ? m.kind + ' ' : ''; }                  // 'slicer ' (plan.js names the kind of the recorded machine)
  function detected(a) { return a.listeria_spp ? 'Listeria ' + a.listeria_spp : a.value ? String(a.value).replace(/_/g, ' ') : 'result recorded'; }   // the record's own words (evidence.detail)
  function basis(b) { return String(b).split(/ completed | \(|, /)[0]; }                                                                      // the first words of the window's own from_basis
  function heroOf(ex, lot) { return ((ex && ex.notice && ex.notice.lots) || []).filter(function (l) { return l.lot_id === lot; })[0] || null; }
  function failed(kicker, what, S) {                                                                                                          // a read that failed: said, no figure
    return { tone: 'red', kicker: kicker, value: 'Not shown', sub: 'The read "' + what + '" could not be read at ' + at(S.alarm.t_recorded) + '; no figure is shown in its place.',
      record: 'read ' + what, time: S.alarm.t_recorded };
  }

  /* ---------- THE STEPS: one row per step of plan 5.1 (1 to 12, then the alarm A1 to A5) ----------
     id; rib = ribbon positions (RIBBON above); title; at(S) = the clock time, from the pack; stop = the camera stop of the plan
     for wave 3 (a name of plan.stops, 'opening', or {machine: id} = plan.stopFor(id)); view = the raised view of wave 2 on the
     model ('opening', or {on: machine id | hall id | [x, y, z], az: degrees from the south, el, dist in metres, and
     optionally left, down: where the thing stands, see around() below}): the thing is put in the free middle of the
     picture, the card stands on the right; while the journey runs the station panels are put away (dairy.css); map = on the map in the full tour; panel = the station panel to
     open (panels.js names); card(S) = the card (DAIRY.cards.card fields); mark(S) = what turns amber (tone 'red': in scope);
     jump = the words of a jump of days on the calendar; dates(S) = the ribbon's date of a position, when not the step's. */
  var ALL = [
    { id: '1', rib: [0], title: 'A farm', map: true, stop: 'opening', view: 'opening', panel: null,
      at: function (S) { return S.stop1.t_pickup; },
      card: function (S) { return { kicker: 'Farm · ' + S.farm.farm_id, value: num(S.stop1.litres), unit: 'L', sub: S.farm.name + ', ' + S.farm.village + ': first pickup of tanker ' + S.run.tanker_id,
        rows: [['Picked up', at(S.stop1.t_pickup)], ['Milk temperature', S.stop1.temp_c + ' °C'], ['Tanker run', S.run.run_id]], record: S.run.run_id + '/' + S.stop1.stop_no, time: S.stop1.t_pickup }; },
      mark: function (S) { return { tanker_runs: [S.run.run_id] }; } },
    { id: '2', rib: [1], title: 'The tanker’s round', map: true, stop: 'opening', view: 'opening', panel: null,
      at: function (S) { return S.stopN.t_pickup; },
      card: function (S) { return { kicker: 'Tanker · ' + S.run.tanker_id + ' · round ' + S.run.route, value: num(S.onBoard), unit: 'L on board', source: 'calculated',
        sub: S.run.stops.length + ' farms: ' + S.run.stops.map(function (x) { return x.farm_id + ' ' + num(x.litres) + ' L'; }).join(', '),
        rows: [['Left the dairy', at(S.run.t_depart)], ['Last pickup', at(S.stopN.t_pickup)]], record: S.run.run_id, time: S.stopN.t_pickup,
        note: 'Litres: the sum of the recorded pickups. The road between the farms is drawn on the map, not recorded.' }; },
      mark: function (S) { return { tanker_runs: [S.run.run_id] }; } },
    { id: '3', rib: [1], title: 'At the dairy', stop: 'reception', view: { on: function (S) { return 'BAY-' + S.run.bay; }, az: 20, el: 42, dist: 75 }, panel: 'reception',
      at: function (S) { return S.run.t_arrive; },
      card: function (S) { return { kicker: 'Reception · bay ' + S.run.bay + ' · tanker ' + S.run.tanker_id, value: num(S.onBoard), unit: 'L on board', source: 'calculated',
        sub: 'Arrived ' + at(S.run.t_arrive) + ' from ' + S.run.stops.length + ' farms', record: S.run.run_id, time: S.run.t_arrive, anchor: anchorOf('BAY-' + S.run.bay),
        note: 'Litres: the sum of the recorded pickups. The tanker’s path on the site is drawn.' }; },
      mark: function (S) { return { tanker_runs: [S.run.run_id] }; } },
    { id: '4', rib: [1], title: 'Intake tests', stop: 'reception', view: { on: function (S) { return 'BAY-' + S.run.bay; }, az: 35, el: 38, dist: 50 }, panel: 'reception',
      at: function (S) { return S.testsDone; },
      card: function (S) { return { kicker: 'Intake tests · tanker ' + S.run.tanker_id, value: S.run.intake_tests.length + ' tests', pass: S.run.intake_tests_all_passed === true,
        sub: 'In their recorded order; they release the unloading.',
        rows: S.run.intake_tests.map(function (x) { return [x.test + ' · ' + hm(x.t_tested), (x.value != null ? x.value + (x.unit ? ' ' + x.unit : '') + ' · ' : '') + x.result]; }),
        record: S.run.run_id, time: S.testsDone, anchor: anchorOf('BAY-' + S.run.bay) }; },
      mark: function (S) { return { tanker_runs: [S.run.run_id] }; } },
    { id: '5', rib: [2], title: 'Into the silo', stop: 'silos', view: { on: function (S) { return S.silo.silo_id; }, az: -35, el: 32, dist: 85 }, panel: 'silos',
      at: function (S) { return S.siloFull; },
      card: function (S) { return { kicker: 'Silo ' + S.silo.silo_id + ' · lot ' + S.silo.silo_lot_id, value: num(S.receipt.litres), unit: 'L of ' + num(S.silo.receipts_litres_sum) + ' L',
        sub: 'This tanker’s milk, mixed with ' + (S.silo.receipts_from_trace.length - 1) + ' other loads: from here, the batch containing this milk.',
        rows: [['Unloaded', at(S.receipt.t_event) + ' to ' + hm(S.receipt.t_recorded)], ['Loads in the silo lot', String(S.silo.receipts_from_trace.length)]],
        record: S.receipt.run_id, time: S.receipt.t_recorded, anchor: anchorOf(S.silo.silo_id) }; },
      mark: function (S) { return { silo_lots: [S.silo.silo_lot_id], tanker_runs: S.silo.receipts_from_trace.map(function (x) { return x.run_id; }) }; } },
    { id: '6', rib: [3], title: 'Pasteurised', stop: { machine: function (S) { return S.past.pasteuriser_id; } }, view: { on: function (S) { return S.past.pasteuriser_id; }, az: 25, el: 42, dist: 42 }, panel: 'pasteurisers',
      at: function (S) { return S.past.t_end; },
      card: function (S) { var p = S.past; return { kicker: 'Pasteuriser ' + p.pasteuriser_id + ' · make lot ' + S.make.make_lot_id, value: p.temp_min_c + ' to ' + p.temp_max_c, unit: '°C', pass: p.result === 'passed',
        sub: 'Limit ' + p.temp_limit_c + ' °C; held ' + p.hold_s + ' s (limit ' + p.hold_limit_s + ' s)',
        rows: [['Litres', num(p.litres) + ' L, drawn from ' + S.silo.silo_lot_id], ['Run', at(p.t_start) + ' to ' + hm(p.t_end)], ['Flow diversions', String(p.flow_diversions)]],
        record: p.record_id, time: p.t_end, anchor: anchorOf(p.pasteuriser_id) }; },
      mark: function (S) { return { make_lots: S.makeIds, silo_lots: [S.silo.silo_lot_id] }; } },
    { id: '7', rib: [4], title: 'In the vat', stop: { machine: function (S) { return S.make.vat_id; } }, view: { on: function (S) { return S.make.vat_id; }, az: 30, el: 42, dist: 48 }, panel: 'vats',
      at: function (S) { return S.make.t_end; },
      card: function (S) { var m = S.make; return { kicker: 'Cheese vat ' + m.vat_id + ' · make lot ' + m.make_lot_id, value: num(m.kg), unit: 'kg of cheese', sub: 'From ' + num(m.litres) + ' L of milk',
        rows: [['Make', at(m.t_start) + ' to ' + hm(m.t_end)], ['Cut into the same lot later', S.makes.filter(function (x) { return x !== m; }).map(function (x) { return x.make_lot_id + ' (' + x.vat_id + ')'; }).join(', ')]],
        record: 'MAKE/' + m.make_lot_id, time: m.t_end, anchor: anchorOf(m.vat_id) }; },
      mark: function (S) { return { make_lots: S.makeIds, silo_lots: [S.silo.silo_lot_id] }; } },
    { id: '8', rib: [5, 6], title: 'Press, brine, ripening', stop: null, view: { on: [14, 0, -25], az: 12, el: 46, dist: 125, down: 0.05 }, panel: 'ripening', jump: 'ripening',
      at: function (S) { return S.pack.t_start; },
      dates: function (S) { return { 5: dm(S.make.t_end), 6: dm(S.make.t_end) + ' to ' + dm(S.pack.t_start) }; },
      card: function (S) { return { kicker: 'Ripening · make lot ' + S.make.make_lot_id, value: String(S.ripeDays), unit: 'days', source: 'calculated',
        sub: 'From the end of the make (' + at(S.make.t_end) + ') to the slicing run (' + at(S.pack.t_start) + ')',
        rows: [['Press and brine', 'drawn, no record'], ['Place in the store', 'drawn, no record']], record: S.pack.lot_id, time: S.pack.t_start,
        note: 'Brine bath, ripening room and the weight lost while ripening are not recorded.' }; },
      mark: function (S) { return { make_lots: S.makeIds }; } },
    { id: '9', rib: [7], title: 'Sliced and packed', stop: { machine: function (S) { return S.pack.slicer_id; } }, view: { on: function (S) { return S.pack.slicer_id; }, az: 30, el: 44, dist: 48 }, panel: 'lines',
      at: function (S) { return S.pack.t_end; },
      card: function (S) { var p = S.pack, sw = S.swab, dc = S.sheet.last_deep_clean_before_swab, known = dc.verified && (!dc.verification_known_at || dc.verification_known_at <= p.t_end);
        return { kicker: 'Line ' + p.line_id + ' · slicer ' + p.slicer_id + ' · lot ' + p.lot_id, value: num(p.packs), unit: 'packs',
        sub: 'Cut from ' + p.make_lots_scanned.map(function (x) { return x.make_lot_id; }).join(', ') + '; no stop recorded',
        rows: [['Run', at(p.t_start) + ' to ' + hm(p.t_end) + ', ' + num(p.rate_per_h) + ' an hour'], ['Last deep clean', at(dc.t_end) + (known ? ', verified' : ', not verified by this time')],
          ['Swab ' + sw.sample_id + ', ' + sw.site, 'taken ' + hm(sw.t_taken) + ', result awaited']], record: p.lot_id, time: p.t_end, anchor: anchorOf(p.slicer_id) }; },
      mark: function (S) { return { lots: [S.lot], make_lots: S.makeIds }; } },
    { id: '10', rib: [8], title: 'In the cold store', stop: 'cold', view: { on: [33, 2, 26], az: 30, el: 42, dist: 82, left: 0.05, down: -0.05 }, panel: 'cold',
      at: function (S) { return S.cold.pallets_as_of; },
      card: function (S) { var p = S.cold.pallets[0]; return { kicker: 'Cold store · lot ' + S.lot, value: String(S.cold.pallets.length), unit: 'pallets', sub: 'Aisle ' + uniq(S.cold.pallets.map(function (x) { return x.aisle; })).join(', ') + ', put away ' + at(p.t_put_away),
        rows: [['Packs', num(S.cold.pallets.reduce(function (a, x) { return a + x.packs; }, 0))], ['Best before', S.cold.best_before], ['First pallet', p.pallet_id + ' · ' + p.bin]],
        record: p.pallet_id, time: p.t_put_away }; },
      mark: function (S) { return { lots: [S.lot], pallets: S.palletIds }; } },
    { id: '11', rib: [9], title: 'Loaded on trucks', stop: 'dock', view: { on: [62, 1, 27], az: 75, el: 40, dist: 80, left: 0.3 }, panel: 'dock',
      at: function (S) { return S.dockAt; },
      card: function (S) { var T = S.dockAt, gone = S.trucksByLoad.filter(function (t) { return t.t_depart <= T; }), rest = S.trucksByLoad.filter(function (t) { return !(t.t_depart <= T); });
        return { kicker: 'Dock · lot ' + S.lot, value: String(gone.length), unit: 'trucks left', sub: (S.palletIds.length - S.inStoreAtDock) + ' of ' + S.palletIds.length + ' pallets gone, ' + S.inStoreAtDock + ' still in the store',
        rows: gone.map(function (t) { return [t.truck_id + ' · ' + t.hero_lot_pallets + ' pallets', 'loaded ' + hm(t.t_load_start) + ', left ' + hm(t.t_depart)]; })
          .concat(rest.map(function (t) { return [t.truck_id, 'loading since ' + hm(t.t_load_start)]; })),
        record: gone.length ? gone[gone.length - 1].truck_id : S.lot, time: T, note: 'A truck’s pallets and lots are recorded when it leaves. Which door: drawn, the records name none.' }; },
      mark: function (S) { return { lots: [S.lot], pallets: S.palletIds, trucks: S.truckIds }; } },
    { id: '12', rib: [10], title: 'At the customers', map: true, stop: 'opening', view: 'opening', panel: null,
      at: function (S) { return S.lastUnload; },
      card: function (S) { return { kicker: 'Customers · lot ' + S.lot, value: String(S.customers.length), unit: 'customers', sub: num(S.pack.packs) + ' packs on ' + S.palletIds.length + ' pallets',
        rows: S.customers.map(function (c) { return [(c.town ? c.town : 'Export') + ' · ' + c.pallets + ' pallets', c.pallets_arrived ? 'arrived ' + at(c.t_first_arrive) : 'due ' + dm(c.t_first_arrive) + ' (planned)']; }),
        record: 'notice ' + S.lot, time: S.lastUnload, note: 'Unloaded by ' + hm(S.lastUnload) + '; the export truck’s arrival is planned, not recorded.' }; },
      mark: function (S) { return { lots: [S.lot], pallets: S.palletIds, trucks: S.truckIds }; } },
    /* ---- the alarm: the thread backwards. Wave 4: every figure from the reads (S.alarm: the `alarms` row found when the
       journey opened; ex.alarm: the alarm view of the step's minute, see alarmView() below). Nothing from the pack's alarm part. ---- */
    { id: 'A1', rib: [7], alarm: true, title: 'The alarm', stop: { machine: function (S) { return S.alarm.equipment; } }, view: { on: function (S) { return S.alarm.equipment; }, az: 35, el: 42, dist: 48 }, panel: 'alarm',
      at: function (S) { return S.alarm.t_recorded; },
      card: function (S) { var a = S.alarm; return { tone: 'red', kicker: 'Alarm · ' + kindOf(a.equipment) + a.equipment + ' · swab ' + a.sample_id, value: detected(a), pass: false,
        sub: 'On the ' + a.site + ', zone ' + a.zone + (a.product_contact ? ': product contact' : ''), rows: [['Swab taken', at(a.t_swab_taken)], ['Result recorded', at(a.t_recorded)], ['Lot on the line then', a.lot_id]],
        record: a.report_id, time: a.t_recorded, anchor: anchorOf(a.equipment), note: a.result_text || null }; },
      mark: function (S) { return { lots: [S.alarm.lot_id], tone: 'red' }; } },
    { id: 'A2', rib: [7], alarm: true, title: 'The rule’s window', stop: { machine: function (S) { return S.alarm.equipment; } }, view: { on: function (S) { return S.alarm.equipment; }, az: 20, el: 48, dist: 70 }, panel: 'alarm',
      at: function (S) { return S.alarm.t_recorded; },
      card: function (S, ex) { var v = ex && ex.alarm; if (!v || v.failed === 'scope') return failed('Scope by the rule', 'scope', S);
        var w = v.window || {}, n = v.counts || {}, cut = ((ex.scope && ex.scope.windows) || [])[0], mc = v.machines || {};
        return { tone: 'red', source: 'calculated', kicker: 'Scope by the rule · ' + w.machine, value: String(n.affected), unit: 'lots affected',
        sub: n.uncertain + ' uncertain, ' + (n.suspect ? n.suspect + ' suspect, ' : '') + n.clear + ' clear. The page decides no lot.',
        rows: [['Lines', v.lines && v.lines.length ? v.lines.join(', ') : v.failed === 'notice' ? 'the notice could not be read' : 'none named'],
          ['Affected on', (mc.affected || []).join(', ')]].concat((mc.uncertain || []).length ? [['Uncertain on', mc.uncertain.join(', ')]] : []).concat([
          ['From', at(w.from) + (w.from_basis ? ', ' + basis(w.from_basis) : '')], ['Swab', cut && cut.cutoff ? at(cut.cutoff) : at(S.alarm.t_swab_taken)], ['To', at(w.to) + (w.running ? ', still running' : '')]]),
        record: 'scope ' + v.trigger, time: v.as_of, anchor: anchorOf(w.machine) }; },
      mark: function (S, ex) { var v = ex && ex.alarm; return v && v.lots ? { lots: v.lots.all, uncertain: v.lots.uncertain, tone: 'red' } : null; } },
    { id: 'A3', rib: [8], alarm: true, title: 'Still in the store', stop: 'cold', view: { on: [33, 2, 27], az: 50, el: 42, dist: 84, left: 0.2, down: 0 }, panel: 'cold',
      at: function (S) { return S.alarm.t_recorded; },
      card: function (S, ex) { var v = ex && ex.alarm; if (!v || v.failed) return failed('Cold store · in scope, still here', v && v.failed === 'notice' ? 'notice' : 'scope', S);
        var a = v.in_store, lot = heroOf(ex, S.lot), byA = {}, rows;
        a.rows.forEach(function (p) { var k = p.aisle || '?'; (byA[k] = byA[k] || { n: 0, lots: [] }).n += 1; if (byA[k].lots.indexOf(p.lot_id) < 0) byA[k].lots.push(p.lot_id); });
        rows = Object.keys(byA).sort().map(function (k) { return ['Aisle ' + k, byA[k].n + (byA[k].n === 1 ? ' pallet of ' : ' pallets of ') + byA[k].lots.sort().join(', ')]; });
        if (lot) rows.push(['Lot ' + S.lot, lot.pallets_in_cold_store + ' here' + (lot.pallets_in_cold_store === 0 && lot.packs_despatched > 0 ? ': all had left' : '')]);
        var held = a.held, all = a.rows.length;
        return { tone: 'red', source: 'calculated', kicker: 'Cold store · in scope, still here', value: String(a.pallets), unit: a.pallets === 1 ? 'pallet' : 'pallets',
          sub: !all ? 'None of the lots in scope is in the store' : held === all ? 'All ' + held + ' also on ' + (a.hold_types.join(', ') || 'hold') + ', as recorded' : held + ' of ' + all + ' on hold, as recorded',
          rows: rows, record: 'notice ' + v.trigger, time: v.as_of,
          note: a.mismatch ? 'The notice counts ' + a.pallets + ' pallets; the cold store read shows ' + all + ' of these lots. The notice’s figure is shown.' : 'In scope by the rule; on hold as recorded: two facts, not mixed.' }; },
      mark: function (S, ex) { var v = ex && ex.alarm; return v && v.lots ? { lots: v.lots.all, uncertain: v.lots.uncertain, tone: 'red' } : null; } },
    { id: 'A4', rib: [10], alarm: true, title: 'Already left', map: true, stop: 'dock', view: { on: [62, 1, 27], az: 75, el: 40, dist: 80, left: 0.3 }, panel: 'dock',
      at: function (S) { return S.alarm.t_recorded; },
      card: function (S, ex) { var v = ex && ex.alarm; if (!v || v.failed) return failed('Already left', v && v.failed === 'notice' ? 'notice' : 'scope', S);
        var L = v.left, cs = L.list.slice().sort(function (a, b) { return (b.pallets || 0) - (a.pallets || 0) || (a.name < b.name ? -1 : 1); }), MAX = 9;
        var rows = cs.slice(0, MAX).map(function (c) { var away = (c.pallets || 0) - (c.pallets_arrived || 0);
          return [(c.town ? c.town : c.name) + ' · ' + c.channel, num(c.pallets) + (c.pallets === 1 ? ' pallet' : ' pallets') + (away > 0 ? ', ' + num(away) + ' not arrived yet' : '')]; });
        if (cs.length > MAX) rows.push(['and ' + (cs.length - MAX) + ' more', '']);
        return { tone: 'red', source: 'calculated', kicker: 'Already left · ' + v.lots.all.length + ' lots in scope', value: num(L.pallets), unit: 'pallets to ' + L.customers + (L.customers === 1 ? ' customer' : ' customers'),
          sub: L.on_road.pallets ? num(L.on_road.pallets) + ' pallets still on the road, on ' + L.on_road.trucks + (L.on_road.trucks === 1 ? ' truck' : ' trucks') : 'None on the road',
          rows: rows, record: 'notice ' + v.trigger, time: v.as_of, note: 'Read notice: calculated by the rule from the records; nothing is sent.' }; },
      mark: function (S, ex) { var v = ex && ex.alarm; return v && v.lots ? { lots: v.lots.all, uncertain: v.lots.uncertain, tone: 'red' } : null; } },
    { id: 'A5', rib: [0, 1, 2], alarm: true, optional: true, title: 'The milk behind it', stop: 'silos', view: { on: function (S) { return S.silo.silo_id; }, az: -35, el: 32, dist: 85 }, panel: 'silos',
      at: function (S) { return S.alarm.t_recorded; },
      card: function (S) { return { tone: 'plain', kicker: 'Trace · lot ' + S.lot + ' upstream', value: String(S.farms.length), unit: 'farms', sub: 'Known, not in scope: the alarm is a swab on a machine.',
        rows: [['Silo lot', S.silo.silo_lot_id + ' (' + S.silo.silo_id + ')'], ['Tanker runs', String(S.silo.receipts_from_trace.length)], ['Make lots', S.makeIds.join(', ')]],
        record: S.lot, time: S.alarm.t_recorded, note: 'The records can answer it; the farms are not suspected.' }; },
      mark: function () { return null; } }
  ];

  /* wave 3: which step uses which door (see the head of this file). machine(S): the record decides the machine of a scene */
  var DOORS = {
    '3': { mapIn: true },
    '4': { scene: 'reception', machine: function (S) { return 'BAY-' + S.run.bay; } },
    '6': { scene: 'pasteuriser', machine: function (S) { return S.past.pasteuriser_id; } },
    '7': { scene: 'vats', machine: function (S) { return S.make.vat_id; } },
    '9': { scene: 'slicer', machine: function (S) { return S.pack.slicer_id; } },
    '10': { cold: true }, '11': { cold: true },
    'A1': { scene: 'slicer', machine: function (S) { return S.alarm.equipment; } },
    'A2': { scene: 'slicer', machine: function (S) { return S.alarm.equipment; } },
    'A3': { cold: true }
  };
  ALL.forEach(function (st) { var d = DOORS[st.id], k; if (d) for (k in d) st[k] = d[k]; });
  var STEPS = ALL;              // the steps offered: all of them, or without the alarm steps when the run holds no alarm (load() below)

  function uniq(a) { var o = []; (a || []).forEach(function (x) { if (o.indexOf(x) < 0) o.push(x); }); return o; }
  function must(x, what) { if (x == null) throw new Error('The story pack has no ' + what); return x; }

  /* ---------- the story: the pack's parts the steps use ---------- */
  function story(p) {
    var J = p.journey, ft = J['1_2_farms_and_tankers'], S = { pack0: p, lot: p.lot_id };
    S.run = must(ft.tanker_runs.filter(function (r) { return r.run_id === HERO.run; })[0], 'tanker run ' + HERO.run);
    S.stop1 = S.run.stops[0]; S.stopN = S.run.stops[S.run.stops.length - 1];
    S.onBoard = S.run.stops.reduce(function (a, x) { return a + (+x.litres || 0); }, 0);
    S.farms = ft.farms;
    S.farm = must(ft.farms.filter(function (f) { return f.farm_id === S.stop1.farm_id; })[0], 'farm ' + S.stop1.farm_id);
    S.testsDone = S.run.intake_tests.map(function (x) { return x.t_tested; }).sort().pop();
    S.silo = J['5_silo'];
    S.receipt = must(S.silo.receipts_from_trace.filter(function (r) { return r.run_id === HERO.run; })[0], 'silo receipt of ' + HERO.run);
    S.siloFull = S.silo.receipts_from_trace.map(function (r) { return r.t_recorded; }).sort().pop();
    S.makes = J['6_7_pasteurisation_and_vats'].make_lots;
    S.makeIds = S.makes.map(function (m) { return m.make_lot_id; });
    S.make = must(S.makes.filter(function (m) { return m.make_lot_id === HERO.make; })[0], 'make lot ' + HERO.make);
    S.past = S.make.pasteurisation;
    var rd = J['8_ripening'].days_make_end_to_pack_start.filter(function (x) { return x.make_lot_id === HERO.make; })[0];
    S.ripeDays = rd ? rd.days : null;
    S.pack = J['9_pack_run'].pack_run; S.sheet = J['9_pack_run'].cleaning_sheet; S.swab = J['9_pack_run'].swab;
    S.cold = J['10_cold_store']; S.palletIds = S.cold.pallets.map(function (x) { return x.pallet_id; });
    var tc = J['11_12_trucks_and_customers'];
    S.trucks = tc.trucks; S.truckIds = S.trucks.map(function (t) { return t.truck_id; });
    S.trucksByLoad = S.trucks.slice().sort(function (a, b) { return a.t_load_start < b.t_load_start ? -1 : 1; });
    S.customers = tc.customers.slice().sort(function (a, b) { return b.pallets - a.pallets; });
    /* the dock: the pack's cold-store count taken while the last truck loads (pallets still in store > 0, after the first loading) */
    var firstLoad = S.trucksByLoad[0].t_load_start, during = S.cold.counts_over_time.filter(function (c) { return c.as_of > firstLoad && c.pallets_in_store > 0 && c.pallets_loaded > 0; });
    var dk = during[during.length - 1] || S.cold.counts_over_time[0];
    S.dockAt = dk.as_of; S.inStoreAtDock = dk.pallets_in_store;
    S.lastUnload = S.trucks.map(function (t) { return t.t_unload_end; }).filter(Boolean).sort().pop();
    /* wave 4: the pack's alarm part is not used. S.alarm (the alarms row, in the shape the slicer scene reads) is set by
       findAlarm(); S.scope (windows, counts, the lots by group) by the alarm view of the step's minute */
    S.alarm = null; S.scope = null;
    return S;
  }
  var packPromise = null, S = null;
  function loadPack() {
    if (!packPromise) packPromise = fetch(PACK_URL, { headers: { Accept: 'application/json' } }).then(function (r) {
      if (!r.ok) throw new Error('The story pack could not be read (' + r.status + ')');
      return r.json();
    }).then(function (p) { S = story(p); return S; });
    return packPromise;
  }

  /* ---------- wave 4: the alarm, from the reads ---------- */
  var AL = { source: 'reads', trigger: null, as_of: null, cursor: null, row: null, error: null }, alarmPromise = null, views = {};
  function cmp(a, b) { return a < b ? -1 : a > b ? 1 : 0; }
  /* the alarms row in the shape the slicer scene (stop-slicer.js) and the cards read: the record's own fields, unchanged */
  function alarmOf(r) {
    var ev = r.evidence || {}, de = ev.detail || {};
    return { equipment: r.equipment, sample_id: r.sample_id, report_id: r.report_id, lot_id: r.lot_id, t_recorded: r.t_recorded, t_swab_taken: ev.t_event || null,
      site: de.site || null, zone: r.zone, product_contact: r.product_contact === true, result_text: de.result_text || null, listeria_spp: de.listeria_spp || null, value: ev.value || null };
  }
  /* the run's cursor: the page's own when it knows it, else told by the envelope of one empty read; on db= there is none */
  function cursorOf() {
    if (D.data && D.data.cursor) return Promise.resolve(D.data.cursor);
    return D.reads.envelope('alarms', { as_of: '1970-01-01T00:00' }).then(function (b) { return b.cursor || null; }, function () { return null; });
  }
  function findAlarm() {
    if (alarmPromise) return alarmPromise;
    alarmPromise = cursorOf().then(function (c) {
      var s = D.data && D.data.state, t = String(c || (s && s.as_of) || '').slice(0, 16);
      AL.cursor = c || null; AL.as_of = t || null;
      if (!t) throw new Error('no time to read the alarms at');
      return D.reads.get('alarms', { as_of: t });
    }).then(function (rows) {
      var a = null;
      (rows || []).forEach(function (r) { if (r.classification === 'alarm' && r.t_recorded && (!a || cmp(r.t_recorded, a.t_recorded) > 0 || (r.t_recorded === a.t_recorded && cmp(r.sample_id, a.sample_id) > 0))) a = r; });
      AL.row = a; AL.trigger = a ? a.sample_id : null; AL.error = null;
      return a;
    }, function (e) {
      console.warn('3D dairy journey: the alarms could not be read: ' + ((e && e.message) || e));
      AL.row = null; AL.trigger = null; AL.error = String((e && e.message) || e); alarmPromise = null;      // asked again at the next start
      return null;
    });
    return alarmPromise;
  }
  function load() {
    return Promise.all([loadPack(), findAlarm()]).then(function (r) {
      var s = r[0], a = r[1];
      s.alarm = a ? alarmOf(a) : null;
      STEPS = a ? ALL : ALL.filter(function (x) { return !x.alarm; });       // no alarm in the run: the alarm steps are not offered
      journey.steps = STEPS;
      publish();
      return s;
    });
  }

  /* the alarm view of the page's minute: state's (data.js, 4A-M) when it is there and of this alarm; else the two reads at
     that minute, into the same shape. Lots, windows and customers are the reads'; here they are only listed, counted, joined. */
  function uniqSorted(a) { return uniq(a.filter(Boolean)).sort(); }
  function viewFrom(s, trig, sc, n, fail) {
    var g = (sc && sc.groups) || {}, ids = function (k) { return (g[k] || []).map(function (x) { return x.lot; }); };
    var v = { trigger: trig, as_of: s.as_of, failed: fail || null, source: 'journey' };
    if (!sc) return v;
    var lots = { affected: ids('affected'), uncertain: ids('uncertain'), suspect: ids('suspect') }, w = (sc.windows || [])[0] || {};
    lots.all = lots.affected.concat(lots.uncertain, lots.suspect);
    v.counts = sc.counts; v.lots = lots;
    v.window = { machine: w.machine, from: w.from, to: w.to, from_basis: w.from_basis, running: w.running };
    v.machines = { affected: uniq((sc.windows || []).concat(sc.grater_windows || []).map(function (x) { return x.machine; }).filter(Boolean)),
      uncertain: uniq((sc.uncertainty_windows || []).map(function (x) { return x.machine; }).filter(Boolean)) };
    v.lines = [];
    if (!n) return v;
    var t = n.totals || {}, inAll = {}, unc = {};
    lots.all.forEach(function (l) { inAll[l] = true; }); lots.uncertain.forEach(function (l) { unc[l] = true; });
    v.lines = uniqSorted((n.lots || []).map(function (l) { return l.line_id; }));
    var rows = ((s.cold && s.cold.pallets) || []).filter(function (p) { return inAll[p.lot_id]; }), by = {};
    rows.forEach(function (p) { if (p.aisle) by[p.aisle] = (by[p.aisle] || 0) + 1; });
    var held = rows.filter(function (p) { return p.stock_type && p.stock_type !== 'unrestricted'; });
    v.in_store = { pallets: t.pallets_in_cold_store, by_aisle: by, rows: rows, held: held.length, hold_types: uniqSorted(held.map(function (p) { return p.stock_type; })),
      uncertain: rows.filter(function (p) { return unc[p.lot_id]; }).length, mismatch: t.pallets_in_cold_store !== rows.length };
    v.left = { pallets: t.pallets_despatched, customers: t.customers, on_road: { pallets: t.pallets_on_trucks, trucks: t.trucks_on_road },
      list: (n.customers || []).map(function (c) { return { name: c.name, town: c.town, channel: c.channel, pallets: c.pallets, pallets_arrived: c.pallets_arrived }; }) };
    return v;
  }
  function alarmView(s) {
    var trig = AL.trigger;
    if (!s || !trig) return Promise.resolve({ alarm: null, scope: null, notice: null });
    var sv = s.alarm_view;
    if (sv && sv.trigger === trig && (!sv.as_of || String(sv.as_of).slice(0, 16) === s.as_of)) {
      /* state's view as it is; the hold types (a word on the A3 card) and a held count are taken from its own rows when it has none */
      var v = Object.assign({}, sv);
      if (sv.in_store) {
        var hr = (sv.in_store.rows || []).filter(function (p) { return p.stock_type && p.stock_type !== 'unrestricted'; });
        v.in_store = Object.assign({ hold_types: uniqSorted(hr.map(function (p) { return p.stock_type; })) }, sv.in_store);
        if (typeof v.in_store.held !== 'number') v.in_store.held = hr.length;
        v.in_store.rows = v.in_store.rows || [];
      }
      return Promise.resolve({ alarm: v, scope: s.scope || null, notice: s.notice || null, from: 'state' });
    }
    var k = s.as_of + '|' + trig + '|' + (((s.cold && s.cold.pallets) || []).length);
    if (views[k]) return views[k];
    var R = D.reads, warn = function (what, e) { console.warn('3D dairy journey: the read "' + what + '" failed: ' + ((e && e.message) || e)); };
    views[k] = R.get('scope', { as_of: s.as_of, trigger: trig, brief: 1 }).then(function (sc) {
      var v0 = viewFrom(s, trig, sc, null, null);
      return R.get('notice', { as_of: s.as_of, lots: v0.lots.all.join(',') }).then(function (n) {
        return { alarm: viewFrom(s, trig, sc, n, null), scope: sc, notice: n, from: 'reads' };
      }, function (e) { warn('notice', e); return { alarm: viewFrom(s, trig, sc, null, 'notice'), scope: sc, notice: null, from: 'reads' }; });
    }, function (e) { warn('scope', e); return { alarm: viewFrom(s, trig, null, null, 'scope'), scope: null, notice: null, from: 'reads' }; });
    return views[k];
  }
  /* the scope in the shape the slicer scene reads (S.scope: as_of, trigger, windows, counts; and the lots by group) */
  function sceneScope(ex) {
    var sc = ex && ex.scope, v = ex && ex.alarm;
    if (!sc || !v || !v.lots) return null;
    return { as_of: v.as_of, trigger: v.trigger, counts: sc.counts, affected: v.lots.affected, uncertain: v.lots.uncertain, suspect: v.lots.suspect,
      windows: (sc.windows || []).map(function (w) { return Object.assign({}, w, { from_clean_id: w.from_clean_id || (w.clean && w.clean.clean_id) || null }); }) };
  }

  /* ---------- the camera views of wave 2: raised views of the model, the thing left of the centre (the card is on the right) ---------- */
  /* where the thing stands in the picture: the calendar is top left, the card top right, the ribbon along the bottom, so
     the free part is the middle, a little left of and below the centre. LEFT and DOWN are shares of the half-width and
     the half-height; a view may give its own (left, down). */
  var LEFT = 0.12, DOWN = 0.14;
  function deg(x) { return x * Math.PI / 180; }
  function around(t, o) {
    var az = deg(o.az), el = deg(o.el), d = o.dist, fov = o.fov || 30, aspect = Math.max(16 / 9, (window.innerWidth || 16) / (window.innerHeight || 9));
    var halfH = d * Math.tan(deg(fov) / 2), half = halfH * aspect, rx = Math.cos(az), rz = -Math.sin(az);   // the camera's right, on the ground
    var left = o.left == null ? LEFT : o.left, down = o.down == null ? DOWN : o.down;
    var g = down * halfH / Math.max(0.25, Math.sin(el)), fx = -Math.sin(az), fz = -Math.cos(az);            // forward on the ground: the thing comes down the picture
    var c = [t[0] + rx * half * left + fx * g, t[1], t[2] + rz * half * left + fz * g];
    return { pos: [c[0] + d * Math.sin(az) * Math.cos(el), c[1] + d * Math.sin(el), c[2] + d * Math.cos(az) * Math.cos(el)], target: c, fov: fov };
  }
  function pointOf(on) {
    var P = D.plan, x = typeof on === 'function' ? on(S) : on, m, h;
    if (Array.isArray(x)) return x;
    if ((m = P.machine(x))) return [m.x, (m.y || 0) + m.h / 2, m.z];
    if ((h = P.hall(x))) return [(h.x0 + h.x1) / 2, 0, (h.z0 + h.z1) / 2];
    return null;
  }
  function viewOf(st) {
    var P = D.plan, v = st.view;
    if (!P || !v || v === 'opening') return 'opening';
    var t = pointOf(v.on);
    return t ? around(t, v) : 'opening';
  }

  /* ---------- page elements: the button, the ribbon, the calendar ---------- */
  var ui = {};
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = String(text); return e; }
  function buildUi() {
    if (ui.button) return;
    ui.button = el('button', 'dairy-journey-btn', 'Guided journey'); ui.button.type = 'button';
    ui.button.addEventListener('click', function () { ui.button.blur(); if (journey.running) journey.stop(); else journey.start(); });
    ui.ribbon = el('div', 'dairy-ribbon'); ui.ribbon.setAttribute('aria-label', 'The thread of the batch'); ui.ribbon.hidden = true;
    ui.items = RIBBON.map(function (name, i) {
      var dashed = DASHED.indexOf(i) >= 0, it = el('div', 'dairy-ribbon-i' + (dashed ? ' is-dashed' : '')), n = el('div', 'n', name), d = el('div', 'd', dashed ? 'drawn, no record' : '');
      it.appendChild(n); it.appendChild(d);
      var x = dashed ? el('div', 'x', '') : null; if (x) it.appendChild(x);
      ui.ribbon.appendChild(it); return { el: it, date: dashed ? x : d };
    });
    ui.cal = el('div', 'dairy-calendar'); ui.cal.hidden = true;
    ui.calStep = el('div', 'st', ''); ui.calDate = el('div', 'dt', ''); ui.calTime = el('div', 'tm', ''); ui.calJump = el('div', 'jp', ''); ui.calMap = el('div', 'mp', MAP); ui.calKeys = el('div', 'ky', '');
    [ui.calStep, ui.calDate, ui.calTime, ui.calJump, ui.calMap, ui.calKeys].forEach(function (x) { ui.cal.appendChild(x); });
    document.body.appendChild(ui.button); document.body.appendChild(ui.ribbon); document.body.appendChild(ui.cal);
  }
  var DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  function minute(t) { return D.data ? D.data.minute(t) : Date.parse(String(t).slice(0, 16) + 'Z') / 60000; }
  function jumpWords(from, to, why) {
    if (!from || from === to) return '';
    var d = minute(to) - minute(from), a = Math.abs(d), days = Math.round(a / 1440);
    if (from.slice(0, 10) === to.slice(0, 10)) { var h = Math.floor(a / 60), mn = Math.round(a % 60); return 'Same day, ' + (h ? h + ' h ' : '') + (mn ? mn + ' min ' : '') + (d < 0 ? 'back' : 'later'); }
    if (a <= 1440 * 1.5) return dm(from) + ' → ' + dm(to) + ': ' + (d < 0 ? 'the day before' : 'the next day');
    return dm(from) + ' → ' + dm(to) + ': ' + days + ' days ' + (d < 0 ? 'back' : (why || 'later'));
  }
  function showUi(i, from) {
    var st = STEPS[i], t = st.at(S), dates = {};
    /* the date of each ribbon position: the date of the last forward step at it (passed and current only) */
    var maxPos = st.alarm ? RIBBON.length : Math.max.apply(null, st.rib);
    STEPS.forEach(function (x) { if (x.alarm) return; var dd = x.dates ? x.dates(S) : {}; x.rib.forEach(function (r) { dates[r] = dd[r] || dm(x.at(S)); }); });
    ui.items.forEach(function (it, r) {
      var cur = st.rib.indexOf(r) >= 0, passed = !cur && (st.alarm ? true : r < maxPos);
      it.el.className = 'dairy-ribbon-i' + (DASHED.indexOf(r) >= 0 ? ' is-dashed' : '') + (cur ? ' is-current' : '') + (passed ? ' is-passed' : '') + (cur && st.alarm && !st.optional ? ' is-red' : '');      // A5 (the milk behind it) is known, not in scope: its cells stay plain
      var shown = cur || passed;
      it.date.textContent = shown ? dates[r] || '' : '';
    });
    ui.ribbon.hidden = false; ui.cal.hidden = false;
    var dd = new Date(Date.parse(t.slice(0, 16) + 'Z'));
    ui.calStep.textContent = (st.alarm ? 'The alarm, step ' + st.id : 'Step ' + st.id + ' of 12') + ' · ' + st.title;
    ui.calDate.textContent = DAYS[dd.getUTCDay()] + ' ' + dm(t) + ' ' + t.slice(0, 4);
    ui.calTime.textContent = hm(t);
    var jw = jumpWords(from, t, st.jump); ui.calJump.textContent = jw; ui.calJump.hidden = !jw;
    ui.cal.classList.toggle('is-red', !!st.alarm);
    ui.calMap.hidden = !st.map || (q.get('embed') === '1' && !!D.tourMap);   // the note is for the page alone; inside the twin it comes back only if the map could not show the step
    ui.calKeys.textContent = i === STEPS.length - 1 ? 'The end. ← back · Esc leaves' : 'Space or → next · ← back · Esc leaves';
  }
  function hideUi() { if (!ui.button) return; ui.ribbon.hidden = true; ui.cal.hidden = true; }

  /* ---------- the engine ---------- */
  var journey = { steps: STEPS, at: -1, running: false, arrived: false, error: null };
  var ctx = null, tok = 0, goChain = Promise.resolve(), before = null, shownAt = null, extras = {}, orbitWas = true;
  var where = 'model', coldOn = false, mapOn = false;             // wave 3: what the picture shows; which doors are open
  function publish() {
    journey.where = where;
    journey.alarm = { source: 'reads', trigger: AL.trigger, as_of: AL.as_of, cursor: AL.cursor, offered: STEPS !== ALL ? false : !!AL.trigger, error: AL.error, step: AL.shown || null };
    window.__journey = { at: journey.at, step_id: journey.at >= 0 ? STEPS[journey.at].id : null, arrived: journey.arrived, steps: STEPS.length, running: journey.running, error: journey.error, where: where, alarm: journey.alarm };
  }
  /* the eye-level scene of a step, if its module is there: { name, machine } or null */
  function sceneOf(st) {
    if (!st || !EYE || !st.scene || !D.stops || !D.stops.has(st.scene)) return null;
    var m = guard(function () { return st.machine(S); });
    return m ? { name: st.scene, machine: m } : null;
  }
  function atStop() { return !!(D.stops && D.stops.current); }
  /* the ONE card; at an eye-level scene its line ends on the scene's own point */
  function showCard(o, hd) {
    if (!o) return;
    o.side = o.side || 'right'; if (hd && hd.anchor) o.anchor = hd.anchor;
    var c = D.cards.card(o); if (c) { c.classList.add('is-live'); c.classList.add('is-journey'); }
    if (hd && D.stops.canvas) D.cards.update(hd.camera, D.stops.canvas);
  }
  function closeDoors() {
    if (D.stops) guard(function () { D.stops.leave(); });
    if (coldOn) { coldOn = false; guard(function () { if (D.tourCold) D.tourCold.hide(); }); }
    if (mapOn) { mapOn = false; guard(function () { if (D.tourMap) D.tourMap.hide(); }); }
    where = 'model';
  }
  function orbit(on) { var c = ctx && ctx.controls; if (c) c.enabled = on ? orbitWas : false; }
  /* amber through live.mark; red (in scope) only if live.js has a door for it (wave 4: live.scope(set)); never red drawn as amber */
  /* (wave 4 picture pass) when alarm.js is there it alone hands live.scope the red set (D.alarm.steps(n) at A1 to A4, its full
     set when the journey ends); the journey then never calls live.scope, so neither wipes the other */
  function markStep(set) {
    var L = D.live; if (!L) return;
    var red = set && set.tone === 'red', own = !(D.alarm && D.alarm.steps && D.alarm.init);
    if (L.scope && own) L.scope(red ? set : null);
    if (L.mark) L.mark(red ? null : set);
    journey.red = red ? (L.scope ? 'model' : 'card and panel only') : null;
  }
  function guard(fn) { try { return fn(); } catch (e) { console.error(e); return null; } }
  function clockTo(iso, my) {
    var p = goChain.then(function () {
      if (my !== tok) return null;
      var s = D.data && D.data.state;
      if (s && s.as_of === iso.slice(0, 16)) return s;           // already there (the alarm steps share one time)
      return D.data.go(iso);
    });
    goChain = p.catch(function () {});
    return p;
  }
  /* what a step reads after its clock jump: the alarm steps A1 to A4 their alarm view (state's, or the two reads); the
     others nothing. extras = { alarm, scope, notice } of the step on screen: handed to the cards and the doors (extra.notice at A4) */
  function readExtra(st, s) {
    if (!st.alarm || st.optional) return Promise.resolve(extras = {});
    return alarmView(s).then(function (x) {
      extras = x; S.scope = sceneScope(x);
      AL.shown = x.alarm ? { as_of: x.alarm.as_of, from: x.from, failed: x.alarm.failed || null } : null;
      return extras;
    });
  }
  /* the four numbered labels on the model (alarm.js, 4A-M): 1 to n at step A<n>, compact; all back (null) when the journey leaves them */
  var alarmN = null;
  function alarmLabels(st) {
    var m = st ? /^A([1-4])$/.exec(st.id) : null, n = m ? +m[1] : null;
    if (n === alarmN) return;
    alarmN = n;
    guard(function () { if (D.alarm && D.alarm.steps) { if (n) D.alarm.steps(n, { compact: true }); else D.alarm.steps(null); } });
  }
  function go(i) {
    if (!journey.running) return Promise.resolve(false);
    i = Math.max(0, Math.min(STEPS.length - 1, i | 0));
    var my = ++tok, st = STEPS[i], t = st.at(S), from = shownAt, sc = sceneOf(st), cardO = null;
    if (D.page && D.page.camera) D.page.camera.cancel();
    orbit(false);
    /* a key press in the middle of a step, also of a dissolve: the scene on screen is let go at once, unless the new step stays in it */
    var stay = !!sc && D.stops.is(sc.name, sc.machine);
    if (!stay) { if (D.stops) guard(function () { D.stops.leave(); }); where = 'model'; }
    if (sc && !stay) D.stops.prepare(sc.name, { machine: sc.machine, S: S }).catch(function (e) { console.error(e); });   // built under the clock jump, shown after the glide
    journey.at = i; journey.arrived = false; publish();
    shownAt = t; showUi(i, from);
    return clockTo(t, my).then(function (s) {
      if (my !== tok || !s) return false;
      return readExtra(st, s);
    }).then(function (ex) {
      if (my !== tok || ex === false) return false;
      if (sc && sc.name === 'slicer' && st.id === 'A2' && !S.scope) { sc = null; guard(function () { D.stops.leave(); }); where = 'model'; }   // the scope could not be read: the window is not shown at eye level either
      guard(function () { if (D.follow && D.follow.current) D.follow.clear(); D.page.mode = 'journey'; });
      guard(function () { markStep(st.mark(S, ex)); });
      alarmLabels(st);
      guard(function () { if (D.panels && D.panels.focus) D.panels.focus(st.panel || null); });
      /* the station of the step: amber (the panels' alarm panel is red by itself; red on a station panel is not a door of panels.js) */
      guard(function () { if (D.panels && D.panels.tone) { (journey.toned || []).forEach(function (p) { D.panels.tone(p, null); }); journey.toned = st.panel && !st.alarm ? [st.panel] : []; journey.toned.forEach(function (p) { D.panels.tone(p, 'amber'); }); } });
      var v = viewOf(st), onMap = Promise.resolve(false);
      /* the cold store's own tour (steps 10, 11, A3) */
      if (st.cold && D.tourCold) { coldOn = true; var r = guard(function () { return D.tourCold.show(st, S, ex); }); if (r && r.view) v = r.view; }
      else if (coldOn) { coldOn = false; guard(function () { if (D.tourCold) D.tourCold.hide(); }); }
      cardO = guard(function () { return st.card(S, ex); });
      guard(function () { showCard(cardO, stay ? D.stops.handle : null); });
      /* the map (steps 1, 2, 12, A4 and the way in at step 3) */
      if ((st.map || st.mapIn) && D.tourMap) { mapOn = true; onMap = Promise.resolve(guard(function () { return D.tourMap.show(st, S, ex); })).then(function (x) { return x === true; }, function (e) { console.error(e); return false; }); }
      else if (mapOn) { mapOn = false; guard(function () { if (D.tourMap) D.tourMap.hide(); }); }
      if (ctx && ctx.redraw) ctx.redraw();
      return Promise.all([D.page.camera.to(v, GLIDE).catch(function (e) { console.error(e); return true; }), onMap]);
    }).then(function (r) {
      if (my !== tok || r === false) return false;                  // a glide stopped by anything but a newer step (r[0] false) does not strand the step
      if (r[1]) { where = 'map'; ui.calMap.hidden = true; publish(); return true; }
      if (st.map) ui.calMap.hidden = false;
      if (st.cold && coldOn) { where = 'cold'; publish(); }
      if (!sc) return true;
      /* down to eye level: the scene dissolves in over the raised view; the card's line moves to the scene's own point */
      return D.stops.enter(sc.name, { machine: sc.machine, step: st, S: S, extra: extras, shown: function (hd) {
        if (my !== tok) return;
        where = 'stop:' + sc.name; publish(); showCard(cardO, hd);
      } }).then(function (inside) {
        if (my !== tok) return false;
        if (!inside && !atStop()) { where = 'model'; publish(); }        // the scene could not be shown: the step stays on the model
        return true;
      });
    }).then(function (ok) {
      if (my !== tok || ok === false) return false;
      journey.arrived = true; orbit(true); publish();
      if (D.cards && D.page.camera.object && ctx && !atStop()) D.cards.update(D.page.camera.object, ctx.canvas);
      /* the next step's scene is built now, while this step is read (only when no scene is on screen: one scene at a time) */
      var nx = sceneOf(STEPS[i + 1]);
      if (nx && !atStop()) D.stops.prepare(nx.name, { machine: nx.machine, S: S }).catch(function (e) { console.error(e); });
      return true;
    }, function (e) {
      if (my !== tok) return false;
      journey.error = String((e && e.message) || e); publish(); console.error(e);
      return false;
    });
  }
  journey.go = go;
  journey.next = function () { return journey.at >= STEPS.length - 1 ? Promise.resolve(journey.arrived) : go(journey.at + 1); };
  journey.back = function () { return go(Math.max(0, journey.at - 1)); };
  journey.start = function (i) {
    buildUi();
    if (!journey.running) { alarmPromise = null; views = {}; AL.shown = null; }          // the alarm is read again at the cursor each time the journey opens
    return load().then(function () {
      if (!journey.running) {
        var s = D.data && D.data.state;
        before = s ? s.as_of : null; shownAt = before; extras = {};
        if (D.data && D.data.play) guard(function () { D.data.play(false); });
        guard(function () { if (D.follow && D.follow.current) D.follow.clear(); });
        orbitWas = !(ctx && ctx.controls) || ctx.controls.enabled !== false;
        journey.running = true; D.page.mode = 'journey';
        document.body.classList.add('dairy-journey-on');
        ui.button.textContent = 'Leave the journey';
      }
      return go(i == null ? 0 : i);
    }).catch(function (e) { journey.error = String((e && e.message) || e); publish(); console.error(e); throw e; });
  };
  journey.stop = function () {
    if (!journey.running) return Promise.resolve(false);
    var my = ++tok;
    if (D.page && D.page.camera) D.page.camera.cancel();
    closeDoors();
    journey.running = false; journey.at = -1; journey.arrived = false; publish();
    hideUi(); document.body.classList.remove('dairy-journey-on'); ui.button.textContent = 'Guided journey';
    guard(function () { markStep(null); });
    alarmN = -1; alarmLabels(null);            // always, after the class went: alarm.js hands its full set again at once (the alarm holds at this clock)
    guard(function () { if (D.panels && D.panels.focus) D.panels.focus(null); });
    guard(function () { if (D.panels && D.panels.tone) (journey.toned || []).forEach(function (p) { D.panels.tone(p, null); }); journey.toned = []; });
    guard(function () { if (D.panels && D.panels.card) D.panels.card(null); else D.cards.clearCard(); });
    D.page.mode = 'live';
    var back = before ? clockTo(before, my) : Promise.resolve(null);
    return back.then(function () { orbit(true); return D.page.camera.to('opening', GLIDE); }).then(function () { return true; }, function (e) { console.error(e); return false; });
  };

  /* keys: while the journey runs they are the journey's (capture, before the page's own listener; inside the twin too) */
  function onKey(e) {
    if (!journey.running) return;
    if (e.target && /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
    var k = e.key, f = null;
    if (k === ' ' || k === 'Spacebar' || k === 'ArrowRight') f = journey.next;
    else if (k === 'ArrowLeft') f = journey.back;
    else if (k === 'Escape') f = journey.stop;
    if (!f) return;
    e.preventDefault(); e.stopImmediatePropagation();
    f().catch(function (err) { console.error(err); });
  }

  journey.init = function (c) {
    ctx = c; buildUi();
    window.addEventListener('keydown', onKey, true);
    if (q.get('journey') === '1') {
      var n = parseInt(q.get('step') || '1', 10);
      (function wait() { if (window.__ready) journey.start(isNaN(n) ? 0 : Math.max(0, n - 1)).catch(function () {}); else setTimeout(wait, 100); })();
    }
  };
  journey.load = load;
  journey.view = viewOf;
  journey.frame = function (on, o) { var t = pointOf(on); return t ? around(t, o) : null; };   // for trying a view: camera.to(journey.frame('SL-3', {az, el, dist}), 0)
  publish();
  D.journey = journey;
})();
