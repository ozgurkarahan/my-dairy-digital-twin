/* Checks of frontend/twin-dairy/plan.js (the 3D dairy's one file of sizes and positions).

     node tools/dairy3d_plan_check.js

   Reads plan.js only: no browser, no server, nothing written. Exit 0 when every check passes, 1 otherwise.
   What is checked: every record id has exactly one machine; the 960 bins of the cold store exist once each;
   the halls answer to the names the records use; a known bin stands where wave 1 put it; every hall has a
   door or an opening; the waiting places and the stop in front of each pasteuriser exist. */
'use strict';
const path = require('path');
const P = require(path.join(__dirname, '..', 'frontend', 'twin-dairy', 'plan.js'));
let bad = 0;
function check(ok, text) { console.log((ok ? 'ok    ' : 'FAIL  ') + text); if (!ok) bad += 1; }
const range = (prefix, a, b) => { const out = []; for (let i = a; i <= b; i++) out.push(prefix + i); return out; };

/* 1. record ids: exactly one machine each */
const ids = [].concat(range('SILO-', 1, 6), range('PAST-', 1, 3), range('VAT-', 1, 8), range('LN-', 1, 5), range('SL-', 1, 4), ['GR-5'], range('BAY-', 1, 2));
const wrong = ids.filter((id) => P.machines.filter((m) => m.id === id).length !== 1 || !P.machine(id) || P.machine(id).record !== true);
check(wrong.length === 0, ids.length + ' record ids, one machine each' + (wrong.length ? ' (wrong: ' + wrong.join(', ') + ')' : ''));
check(new Set(P.machines.map((m) => m.id)).size === P.machines.length, 'no machine id twice (' + P.machines.length + ' machines)');

/* 2. the cold store: 6 aisles x 40 bays x 4 levels = 960 bins, each at its own place */
const seen = new Set(), places = new Set();
let n = 0;
P.cold.aisles.forEach((a) => { for (let b = 1; b <= P.cold.bays; b++) for (let l = 1; l <= P.cold.levels; l++) {
  const p = P.binPosition(a, b, l); if (!p) return; n += 1; seen.add(p.bin); places.add([p.x, p.y, p.z].join('|'));
  const back = P.parseBin(p.bin); if (!back || back.aisle !== a || back.bay !== b || back.level !== l) bad += 1;
} });
check(n === 960 && seen.size === 960 && places.size === 960, 'cold store: ' + n + ' bins, ' + seen.size + ' ids, ' + places.size + ' places (960 expected)');
const f = P.binPosition('F', 32, 1);
check(f && f.bin === 'COLD-F-32-1' && f.x === 22.65 && f.y === 0.775 && f.z === 15, 'COLD-F-32-1 stands where wave 1 put it (22.65, 0.775, 15): ' + JSON.stringify(f));
check(P.binPosition('G', 1, 1) === null && P.binPosition('A', 41, 1) === null && P.parseBin('COLD-A-01-5') === null, 'a bin that does not exist gives null');

/* 3. the halls answer to the records' names */
check(P.hall('A') && P.hall('A') === P.hall('HALL-A') && P.hall('B') && P.hall('B') === P.hall('HALL-B'), "plan.hall('A') and plan.hall('B') answer, the same halls as 'HALL-A' and 'HALL-B'");
check(Object.keys(P.lines).every((id) => P.hall(P.lines[id].hall)), 'every line stands in a hall that exists');

/* 4. a door, a hatch or an open wall on every hall (reception is an open canopy, the office has its own door) */
const openings = [].concat(P.doors, P.hatches, P.partitions.filter((p) => p.kind === 'open').map((p) => ({ id: p.id, x: p.x0, z: (p.z0 + p.z1) / 2, w: p.z1 - p.z0, axis: 'z' })));
const onEdge = (h, o) => (o.axis === 'z' ? (Math.abs(o.x - h.x0) < 0.01 || Math.abs(o.x - h.x1) < 0.01) && o.z > h.z0 && o.z < h.z1 : (Math.abs(o.z - h.z0) < 0.01 || Math.abs(o.z - h.z1) < 0.01) && o.x > h.x0 && o.x < h.x1);
const closed = P.halls.filter((h) => !h.canopy).filter((h) => !openings.some((o) => onEdge(h, o))).map((h) => h.id);
check(closed.length === 0, 'every hall has a door, a hatch or an open wall' + (closed.length ? ' (none: ' + closed.join(', ') + ')' : ''));
const bench = P.changing.bench, din = P.door('door-changing-in'), dout = P.door('door-changing-out');
check(din && dout && (din.z - bench.z) * (dout.z - bench.z) < 0, 'changing room: the way in and the way out are on opposite sides of the step-over bench');
check(P.hatches.filter((h) => /^hatch-blocks/.test(h.id)).every((h) => Object.keys(P.lines).some((id) => P.lines[id].x === h.x)), 'every block hatch is in line with a line');

/* 5. what the live page needs */
check([1, 2].every((b) => P.bayPosition(b) && P.bayPosition(b).bay === b) && P.bayPosition(3) === null, 'a tanker place at bay 1 and bay 2, none at a bay 3');
check([0, 1, 2].every((i) => P.queuePosition(i)) && P.queuePosition(3) === null, 'three waiting places for tankers (plan.queuePosition)');
check([1, 2, 3, 4, 5].every((d) => P.dockDoor(d) && P.dockDoor(d).trailer) && P.dockDoor(6) === null, 'a trailer place at each of the five dock doors');
check([0, 1, 2].every((i) => P.yardPosition(i)) && P.yardPosition(3) === null, 'three waiting places for trailers (plan.yardPosition)');
const apart = (a, b) => Math.abs(a.x - b.x) >= 2.7 || Math.abs(a.z - b.z) >= 16.6;
const waits = P.tankerQueue.concat(P.trailerYard.waiting);
check(waits.every((a, i) => waits.every((b, j) => i === j || apart(a, b))), 'no two waiting places overlap');
const stops = ['PAST-1', 'PAST-2', 'PAST-3'].map((id) => P.stopFor(id)), h = P.hall('process');
check(stops.every((s, i) => s && s.focus === 'PAST-' + (i + 1) && s.pos[0] > h.x0 && s.pos[0] < h.x1 && s.pos[2] > h.z0 && s.pos[2] < h.z1), 'plan.stopFor gives a stop inside the process hall for PAST-1, PAST-2, PAST-3');
check(JSON.stringify(P.stopFor('PAST-2').pos) === JSON.stringify(P.stops.pasteuriser.pos), "plan.stopFor('PAST-2') is the stop 'pasteuriser'");

/* 6. the ripening store still holds what the records hold, with room to drive at both ends */
const R = P.ripening, rh = P.hall('ripening');
check(R.places >= 2494 && P.ripeningPosition(R.places - 1) && !P.ripeningPosition(R.places), 'ripening: ' + R.places + ' pallet places (1,870 t at ' + R.kgPerPallet + ' kg need 2,494)');
check(R.z0 - rh.z0 >= 2.7 && rh.z1 - R.z1 >= 3.5, 'ripening headlands: ' + (R.z0 - rh.z0).toFixed(1) + ' m north, ' + (rh.z1 - R.z1).toFixed(1) + ' m south');
/* 7. the tankers' turns: no corner sharper than 20 degrees between two pieces of a path */
let sharp = 0;
[P.paths.tankerIn[1], P.paths.tankerIn[2], P.paths.tankerOut[1], P.paths.tankerOut[2]].forEach((p) => { for (let i = 1; i < p.length - 1; i++) {
  const a = Math.atan2(p[i][1] - p[i - 1][1], p[i][0] - p[i - 1][0]), b = Math.atan2(p[i + 1][1] - p[i][1], p[i + 1][0] - p[i][0]);
  let d = Math.abs(a - b) * 180 / Math.PI; if (d > 180) d = 360 - d; if (d > 20) sharp += 1; } });
check(sharp === 0, 'tanker paths: no corner over 20 degrees (' + sharp + ' found)');
/* 8. the whey tanks stand against the north wall */
check(P.machines.filter((m) => m.kind === 'wheytank').every((m) => Math.abs((P.site.building.z0 - m.z) - m.d / 2) < 0.8), 'whey tanks: less than 0.8 m between the tank and the north wall');

console.log(bad ? bad + ' check(s) failed' : 'all checks passed');
process.exit(bad ? 1 : 0);
