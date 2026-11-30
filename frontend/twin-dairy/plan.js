/* The new 3D dairy: the one file that holds every size and position (plan of 24 November 2026, section 4.1).
   Classic script: sets window.DAIRY.plan. Pure data and small pure functions; needs no THREE, so Node and
   Python tests can read it too (module.exports at the end).

   COORDINATES. Metres. x grows to the EAST, z grows to the SOUTH (so north is -z, as on a three.js ground
   plane seen from above with north up), y is up. The origin is the centre of the building's 120 m x 80 m
   footprint, at floor level: the building is x -60..60, z -40..40. The public road runs along the south.

   ROTATION. Every machine has x, z (centre of its footprint), w (size along world x), d (size along world z),
   h (height) and rot. w and d are already the sizes on the ground as placed, so a flat drawing needs no
   trigonometry. rot is the value for a three.js object's rotation.y when that object was modelled with its
   length, or its direction of flow, along its own +x: 0 = flows east, -PI/2 = flows south, PI/2 = flows north,
   PI = flows west.

   WHAT COMES FROM THE RECORDS (run demo-A, read on 24 November 2026 over ten dates from 19 September to
   3 November): the ids SILO-1..6, PAST-1..3, VAT-1..8, LN-1..5, SL-1..4 and GR-5, two reception bays, the
   halls of the lines, the bins COLD-<aisle>-<bay>-<level>. Sizes and positions are drawn, not recorded. */
(function (root) {
  'use strict';
  var PI = Math.PI;

  /* ---------- site ---------- */
  var site = {
    plate: { x0: -100, x1: 96, z0: -58, z1: 78 },            // the base plate of the model: 196 m x 136 m
    building: { x0: -60, x1: 60, z0: -40, z1: 40 },          // 120 m x 80 m
    /* the U seen from above, clockwise from the north-west corner; the courtyard opens to the south */
    outline: [[-60, -40], [60, -40], [60, 40], [14, 40], [14, -10], [-34, -10], [-34, 40], [-60, 40]],
    courtyard: { x0: -34, x1: 14, z0: -10, z1: 40 },
    road: { x0: -100, x1: 96, z0: 64, z1: 73, label: 'Public road' },   // one public road, along the south
    north: [0, -1]                                            // unit vector (x, z) pointing north
  };

  /* ---------- halls: named rectangles ----------
     zone: raw | cheese | highcare | cold | dock | office | outside.
     h = wall height. outside = which sides are outside walls (n, e, s, w).
     window: 'none' = no window to the outside (every process room); 'inside' = only windows onto another
     room or the gallery; 'outside' = may have outside windows (office, laboratory). */
  var halls = [
    { id: 'process', label: 'Process hall', zone: 'raw', x0: -60, x1: -34, z0: -10, z1: 18, h: 9, outside: ['w', 'e'], window: 'inside' },
    { id: 'lab', label: 'Laboratory', zone: 'raw', x0: -60, x1: -34, z0: 18, z1: 25, h: 4.5, outside: ['w', 'e', 's'], window: 'outside' },
    { id: 'reception', label: 'Reception', zone: 'raw', x0: -60, x1: -34, z0: 25, z1: 40, h: 6.5, outside: [], window: 'outside', canopy: true },
    { id: 'vats', label: 'Cheese vats', zone: 'cheese', x0: -60, x1: -26, z0: -40, z1: -10, h: 9, outside: ['w', 'n'], window: 'none' },
    { id: 'press', label: 'Draining and pressing', zone: 'cheese', x0: -26, x1: 2, z0: -40, z1: -10, h: 10, outside: ['n', 's'], window: 'none' },
    { id: 'brine', label: 'Brine hall', zone: 'cheese', x0: 2, x1: 20, z0: -40, z1: -10, h: 7, outside: ['n', 's'], window: 'none' },
    { id: 'ripening', label: 'Ripening store', zone: 'cheese', x0: 20, x1: 60, z0: -40, z1: -10, h: 12, outside: ['n', 'e'], window: 'none' },
    { id: 'changing', label: 'Changing room', zone: 'highcare', x0: 14, x1: 20, z0: -10, z1: 8, h: 4, outside: ['w'], window: 'none' },
    { id: 'HALL-A', label: 'High care, hall A', zone: 'highcare', x0: 20, x1: 36, z0: -10, z1: 8, h: 5.5, outside: [], window: 'inside' },
    { id: 'HALL-B', label: 'High care, hall B', zone: 'highcare', x0: 36, x1: 60, z0: -10, z1: 8, h: 5.5, outside: ['e'], window: 'inside' },
    { id: 'carton', label: 'Cartons and pallets', zone: 'dock', x0: 14, x1: 60, z0: 8, z1: 14, h: 5.5, outside: ['w', 'e'], window: 'none' },
    { id: 'cold', label: 'Cold store', zone: 'cold', x0: 14, x1: 52, z0: 14, z1: 40, h: 9, outside: ['w', 's'], window: 'none' },
    { id: 'dock', label: 'Dock', zone: 'dock', x0: 52, x1: 60, z0: 14, z1: 40, h: 6.5, outside: ['e', 's'], window: 'none' },
    { id: 'office', label: 'Office and visitors', zone: 'office', x0: -16, x1: 8, z0: 7, z1: 21, h: 7.6, outside: ['n', 'e', 's', 'w'], window: 'outside', storeys: 2, glazed: true }
  ];
  /* the wall between the cold store and the dock (x = 52) is open: strip curtains only, so each aisle's lane
     runs on into the dock. The wall between hall A and hall B (x = 36) is glass. */
  var partitions = [
    { id: 'cold-dock', x0: 52, z0: 14, x1: 52, z1: 40, kind: 'open' },
    { id: 'hallA-hallB', x0: 36, z0: -10, x1: 36, z1: 8, kind: 'glass', door: { x: 36, z: 6.5, w: 1.6 } }
  ];

  /* ---------- outside: yards, roads on the site, pipe bridges ----------
     Tankers use the west gate and the west yard; finished-goods trailers the east gate and the east yard.
     The two never share a yard. */
  var yards = [
    { id: 'tanker-yard', label: 'Tanker yard', zone: 'outside', x0: -96, x1: -60, z0: 20, z1: 62 },
    { id: 'tanker-exit', label: 'Tanker exit lane', zone: 'outside', x0: -34, x1: -24, z0: 25, z1: 62 },
    { id: 'trailer-yard', label: 'Trailer yard', zone: 'outside', x0: 60, x1: 92, z0: 8, z1: 62 },
    { id: 'forecourt', label: 'Visitors', zone: 'outside', x0: -20, x1: 12, z0: 21, z1: 62 }
  ];
  var gates = [
    { id: 'gate-tankers', x: -84, z: 63, w: 10 },
    { id: 'gate-tanker-exit', x: -29, z: 63, w: 8 },
    { id: 'gate-visitors', x: -4, z: 63, w: 7 },
    { id: 'gate-trailers', x: 78, z: 63, w: 12 }
  ];
  /* centre lines a vehicle follows (x, z). Bays are driven through from west to east. */
  /* a quarter turn as a row of points: centre (cx, cz), radius r, from angle a0 to a1 in degrees
     (0 = east of the centre, 90 = south of it, 270 = north of it) */
  function arc(cx, cz, r, a0, a1) {
    var out = [], n = 6;
    for (var i = 0; i <= n; i++) { var a = (a0 + (a1 - a0) * i / n) * PI / 180; out.push([Math.round((cx + r * Math.cos(a)) * 100) / 100, Math.round((cz + r * Math.sin(a)) * 100) / 100]); }
    return out;
  }
  /* A tanker with its trailer needs a wide turn: 12 m of radius into bay 1, 9 m into bay 2 (the weighbridge
     ends 7 m south of that lane, so no more fits), 7 m out of the canopy into the exit lane. */
  var paths = {
    tankerIn: { 1: [[-84, 68]].concat(arc(-72, 41, 12, 180, 270), [[-47, 29]]), 2: [[-84, 68]].concat(arc(-75, 45, 9, 180, 270), [[-47, 36]]) },
    tankerOut: { 1: [[-47, 29]].concat(arc(-35, 36, 7, 270, 360), [[-28, 68]]), 2: [[-47, 36]].concat(arc(-35, 43, 7, 270, 360), [[-28, 68]]) },
    trailerIn: [[78, 68], [78, 50], [84, 44]]                 // then backs west onto its door
  };
  /* where tankers wait in the tanker yard when they are on the site but not at a bay (drawn: the records
     give arrival and unloading times, not a waiting place). The vehicle points north. */
  var tankerQueue = [{ x: -92.3, z: 31, rot: PI / 2 }, { x: -92.3, z: 50, rot: PI / 2 }, { x: -88.4, z: 31, rot: PI / 2 }];
  /* where trailers wait in the trailer yard before a dock door is free (drawn): the three marked places at
     the west end of the row along the south of the yard. The vehicle points north. */
  var trailerYard = { slots: 6, slotX0: 66, slotPitch: 4, z: 52.6, rot: PI / 2,
    waiting: [0, 1, 2].map(function (i) { return { x: 66 + i * 4, z: 52.6, rot: PI / 2 }; }) };
  var weighbridge = { id: 'WEIGH-1', label: 'Weighbridge', x: -84, z: 52, w: 3.4, d: 18, h: 0.3, rot: PI / 2 };
  var parking = { x0: -18, x1: 10, z0: 44, z1: 56, places: 10 };   // visitors' cars
  /* pipes on a bridge, 6.5 m up: from the reception pumps along the row of silos, and the whey line from the
     drainage columns out to the whey tanks */
  var pipeBridges = [
    { id: 'bridge-milk', label: 'Raw milk', y: 6.5, w: 1.4, points: [[-57, 25], [-66, 25], [-66, -10]] }
    /* the whey tanks stand tight against the north wall: their pipe goes straight through it, no bridge */
  ];
  var galleries = [                                           // visitors' gallery, upper floor, glass sides
    { id: 'gallery-west', label: 'Gallery to the process hall', y: 4.2, h: 2.8, x0: -34, x1: -16, z0: 10.5, z1: 13.5 },
    { id: 'gallery-east', label: 'Gallery to high care', y: 4.2, h: 2.8, x0: 8, x1: 14, z0: 10.5, z1: 13.5 },
    { id: 'gallery-highcare', label: 'Gallery over the changing room', y: 4.2, h: 2.8, x0: 14, x1: 20, z0: -9, z1: 13.5 }
  ];
  /* inside windows: the only glass a process room has */
  var insideWindows = [
    { id: 'window-process', hall: 'process', from: 'gallery-west', x0: -34, z0: 8, x1: -34, z1: 16, y0: 4.6, y1: 6.8 },
    { id: 'window-highcare', hall: 'HALL-A', from: 'gallery-highcare', x0: 20, z0: -8, x1: 20, z1: 6, y0: 4.4, y1: 5.4 },
    { id: 'window-lab', hall: 'lab', from: 'reception', x0: -54, z0: 25, x1: -40, z1: 25, y0: 1.0, y1: 2.4 }
  ];
  /* hatches: where goods pass a wall instead of people */
  var hatches = [
    { id: 'hatch-blocks-A', label: 'Blocks in, hall A', x: 31, z: -10, w: 2.4, axis: 'x', line: 'LN-2' },   // each in line with a line's infeed
    { id: 'hatch-blocks-B', label: 'Blocks in, hall B', x: 48, z: -10, w: 2.4, axis: 'x', line: 'LN-4' },
    { id: 'hatch-moulds-brine', label: 'Cheeses out of the moulds, into the brine hall', x: 2, z: -27, w: 1.6, axis: 'z' }
    /* the five pack hatches into the carton room are added below, one per line */
  ];
  /* doors: x, z = centre, w = width, axis = the direction the door leaf runs ('x' = in an east-west wall).
     kind 'people' or 'goods' (a wide door for pallets). Every hall has one on the way of the product and of
     people. People enter the changing room NORTH of the step-over bench and leave it SOUTH of it.
     The first four keep their places in the list (wave 1 reads doors[3]). */
  var doors = [
    { id: 'door-changing-in', label: 'Changing room, from the courtyard', x: 14, z: -5, w: 1.2, axis: 'z', kind: 'people' },
    { id: 'door-changing-out', label: 'Changing room, into hall A', x: 20, z: 3, w: 1.2, axis: 'z', kind: 'people' },
    { id: 'door-lab', label: 'Laboratory', x: -34, z: 21.5, w: 1.2, axis: 'z', kind: 'people' },
    { id: 'door-office', label: 'Office', x: -4, z: 21, w: 2.4, axis: 'x', kind: 'people' },
    { id: 'door-lab-reception', label: 'Laboratory, samples in from reception', x: -37, z: 25, w: 1.2, axis: 'x', kind: 'people' },
    { id: 'door-lab-process', label: 'Laboratory, into the process hall', x: -37, z: 18, w: 1.2, axis: 'x', kind: 'people' },
    { id: 'door-process', label: 'Process hall, from the courtyard', x: -34, z: -4, w: 1.2, axis: 'z', kind: 'people' },
    { id: 'door-process-vats', label: 'Process hall, into the vat hall', x: -44, z: -10, w: 1.4, axis: 'x', kind: 'people' },
    { id: 'door-vats-press', label: 'Vat hall, into draining and pressing', x: -26, z: -16.5, w: 1.4, axis: 'z', kind: 'people' },
    { id: 'door-press-brine', label: 'Pressing, into the brine hall', x: 2, z: -13, w: 1.4, axis: 'z', kind: 'people' },
    { id: 'door-brine-ripening', label: 'Brine hall, into the ripening store', x: 20, z: -11.8, w: 2.2, axis: 'z', kind: 'goods' },
    { id: 'door-hallA-hallB', label: 'Hall A, into hall B', x: 36, z: 6.5, w: 1.6, axis: 'z', kind: 'people' },
    { id: 'door-carton', label: 'Cartons and pallets, from the courtyard', x: 14, z: 11.6, w: 1.2, axis: 'z', kind: 'people' },
    { id: 'door-carton-dock', label: 'Pallets, from the carton room to the dock and the cold store', x: 55.4, z: 14, w: 2.4, axis: 'x', kind: 'goods' }
    /* cold store to dock: no door, the whole wall is open behind strip curtains (partitions) */
  ];
  function door(id) { for (var i = 0; i < doors.length; i++) if (doors[i].id === id) return doors[i]; return null; }
  var changing = { bench: { x: 17, z: 0, w: 5.2, d: 0.5, h: 0.45 } };   // the step-over bench

  /* ---------- machines, by their record ids ---------- */
  var machines = [];
  function M(id, kind, label, hall, x, z, w, d, h, rot, more) {
    var m = { id: id, kind: kind, label: label, hall: hall, x: x, y: 0, z: z, w: w, d: d, h: h, rot: rot || 0, record: false };
    if (more) for (var k in more) m[k] = more[k];
    machines.push(m);
    return m;
  }

  /* reception: two drive-through bays under the canopy (the records name bay 1 and bay 2, never more) */
  var BAY_Z = { 1: 29, 2: 36 };
  var bays = [1, 2].map(function (n) {
    return { bay: n, id: 'BAY-' + n, x: -47, z: BAY_Z[n], lane: { x0: -60, x1: -34, z0: BAY_Z[n] - 2.5, z1: BAY_Z[n] + 2.5 }, rot: 0 };
  });
  M('BAY-1', 'bay', 'Reception bay 1', 'reception', -47, 29, 26, 5, 0, 0, { record: true, bay: 1 });
  M('BAY-2', 'bay', 'Reception bay 2', 'reception', -47, 36, 26, 5, 0, 0, { record: true, bay: 2 });
  /* per bay: hose, air eliminator, pump, strainer, flow meter, sample point, on one small skid */
  M('INTAKE-1', 'intake', 'Intake skid, bay 1', 'reception', -47, 25.8, 4, 1.2, 1.8, 0, { bay: 1 });
  M('INTAKE-2', 'intake', 'Intake skid, bay 2', 'reception', -47, 32.5, 4, 1.2, 1.8, 0, { bay: 2 });

  /* six raw-milk silos in one row tight against the west wall, SILO-1 nearest reception.
     Capacity: 200,000 litres each, from backend/twin/twin_assumptions.json, "silos.capacity_litres"
     (the records give receipts and draws, not a capacity). 4 m across and 18 m high holds that. */
  var SILO = { count: 6, diameter: 4, height: 18, base: 0.8, x: -62.3, z1: 15.5, pitch: 4.6,
    capacityLitres: 200000, capacitySource: 'backend/twin/twin_assumptions.json: silos.capacity_litres (an assumption with its sources there)' };
  for (var s = 1; s <= SILO.count; s++) {
    var sz = SILO.z1 - SILO.pitch * (s - 1);
    M('SILO-' + s, 'silo', 'Raw milk silo ' + s, 'outside', SILO.x, sz, SILO.diameter, SILO.diameter, SILO.height, 0,
      { record: true, capacityLitres: SILO.capacityLitres, alcove: { x0: -60.3, x1: -58.4, z0: sz - 1.3, z1: sz + 1.3, h: 2.8 } });
  }
  var catwalk = { id: 'silo-catwalk', y: 18.2, w: 1.2, x: -62.3, z0: -9.4, z1: 17.4, stair: { x: -62.3, z: 20.4, w: 1.6, d: 4.4 } };   // along the silo tops, stair tower at the south end

  /* process hall: three pasteuriser skids with a separator each, and the cleaning station */
  /* the skids stand in one row, their long sides to the east: from the gallery window and from the stop
     'pasteuriser' each shows its whole length, with the silo alcoves on the wall behind */
  var PAST_Z = [10, 2, -6];
  for (var p = 1; p <= 3; p++) {
    M('PAST-' + p, 'pasteuriser', 'Pasteuriser ' + p, 'process', -50, PAST_Z[p - 1], 3.6, 6, 2.6, PI / 2, { record: true });
    M('SEP-' + p, 'separator', 'Separator ' + p, 'process', -46.5, PAST_Z[p - 1] + 4, 1.6, 1.6, 2.1, 0);
  }
  M('CIP-1', 'cip', 'Cleaning station', 'process', -52, 15.6, 8, 2.4, 3.4, 0, { tanks: 4 });

  /* eight enclosed horizontal vats in two rows; the walkway between the rows is at manhole height.
     25,000 litres nominal (the records show makes of 16,300 to 21,100 litres): 3.4 m across, 5 m long. */
  var VAT = { diameter: 3.4, length: 5, nominalLitres: 25000, xs: [-55, -47.5, -40, -32.5], zNorth: -32.5, zSouth: -21.5 };
  for (var v = 1; v <= 8; v++) {
    var northRow = v <= 4;
    M('VAT-' + v, 'vat', 'Cheese vat ' + v, 'vats', VAT.xs[(v - 1) % 4], northRow ? VAT.zNorth : VAT.zSouth, VAT.diameter, VAT.length, 4.4,
      northRow ? -PI / 2 : PI / 2, { record: true, row: northRow ? 'north' : 'south', nominalLitres: VAT.nominalLitres });
  }
  var vatWalkway = { id: 'vat-walkway', y: 2.6, x0: -58, x1: -29, z0: -28.2, z1: -25.8, stair: { x: -27.6, z: -27, w: 2.8, d: 1.2 } };

  /* draining and pressing: buffer tanks, six drainage columns, the press line with its mould loop */
  M('BUF-1', 'buffer', 'Buffer tank 1', 'press', -22.5, -36, 3, 3, 6, 0);
  M('BUF-2', 'buffer', 'Buffer tank 2', 'press', -22.5, -31.5, 3, 3, 6, 0);
  for (var c = 1; c <= 6; c++) M('DRAIN-' + c, 'drain', 'Drainage column ' + c, 'press', -18 + 2.4 * (c - 1), -35.5, 1.3, 1.3, 7.5, 0);
  for (var q = 1; q <= 3; q++) M('PRESS-' + q, 'press', 'Press ' + q, 'press', -16 + 6 * (q - 1), -27, 4, 2.8, 3.4, 0);
  M('MOULD-WASH-1', 'mouldwasher', 'Mould washer', 'press', -10, -17, 5, 2.2, 2.4, PI);
  /* the moulds go round: filled under the columns, east through the presses, emptied, back west through the washer */
  var mouldLoop = { id: 'mould-loop', y: 0.9, w: 1.1, points: [[-21, -31.5], [-21, -27], [-1, -27], [-1, -17], [-21, -17], [-21, -27]], outfeed: [[-1, -27], [2, -27]] };

  /* brine hall: two basins set into the floor (greenish-yellow brine), cages lowered by a hoist */
  M('BRINE-1', 'brine', 'Brine basin 1', 'brine', 7, -26, 6, 22, 0, -PI / 2, { depth: 1.6 });
  M('BRINE-2', 'brine', 'Brine basin 2', 'brine', 15, -26, 6, 22, 0, -PI / 2, { depth: 1.6 });
  var brineHoist = { id: 'brine-hoist', y: 5.6, rails: [{ x: 4.2, z0: -38, z1: -14 }, { x: 17.8, z0: -38, z1: -14 }], beam: { z: -26, x0: 4.2, x1: 17.8 } };

  /* ripening store: the largest hall. Eight double rows of high racks; bagged blocks in crates on pallets.
     2,496 pallet places; at about 750 kg of cheese a pallet that is the 1,870 tonnes the records hold. */
  /* The racks are 23.4 m long (26 places of 0.9 m): that leaves a headland of 2.8 m at the north end and of
     3.8 m at the south end, where the door from the brine hall and the two block hatches are. */
  var RIPE = { rows: 8, rowX0: 23.8, rowPitch: 4.7, rowWidth: 2.6, z0: -37.2, z1: -13.8, placePitch: 0.9, levels: 6, levelPitch: 1.75,
    levelBase: 0.2, kgPerPallet: 750, pallet: { w: 1.2, d: 0.8, h: 1.3 } };
  RIPE.perRow = Math.round((RIPE.z1 - RIPE.z0) / RIPE.placePitch) * 2 * RIPE.levels;   // 26 places x 2 deep x 6 levels
  RIPE.places = RIPE.rows * RIPE.perRow;
  for (var r = 1; r <= RIPE.rows; r++) M('RIPE-ROW-' + r, 'riperack', 'Ripening racks, row ' + r, 'ripening', RIPE.rowX0 + RIPE.rowPitch * (r - 1), (RIPE.z0 + RIPE.z1) / 2, RIPE.rowWidth, Math.round((RIPE.z1 - RIPE.z0) * 10) / 10, 10.7, -PI / 2);
  /* pallet place number i (0 .. places-1) fills the store row by row from the west, bottom level first */
  function ripeningPosition(i) {
    if (!(i >= 0 && i < RIPE.places) || i !== Math.floor(i)) return null;
    var row = Math.floor(i / RIPE.perRow), k = i % RIPE.perRow;
    var alongN = Math.round((RIPE.z1 - RIPE.z0) / RIPE.placePitch), perLevel = alongN * 2;
    var level = Math.floor(k / perLevel), j = k % perLevel, side = j % 2, along = Math.floor(j / 2);
    var r2 = function (n) { return Math.round(n * 100) / 100; };
    return { x: r2(RIPE.rowX0 + RIPE.rowPitch * row + (side ? 0.65 : -0.65)), y: r2(RIPE.levelBase + RIPE.levelPitch * level + RIPE.pallet.h / 2),
      z: r2(RIPE.z0 + RIPE.placePitch * (along + 0.5)), row: row + 1, level: level + 1 };
  }
  /* how many pallet places to show for a weight of cheese (dairy.ripening.kg) */
  function ripeningPalletsFor(kg) { return Math.max(0, Math.min(RIPE.places, Math.round(kg / RIPE.kgPerPallet))); }

  /* high care: five lines running north to south (blocks in from ripening, packs out to the carton room).
     From the records: dairy.pack_runs gives LN-1/SL-1, LN-2/SL-2, LN-3/SL-3, LN-4/SL-4, LN-5/GR-5 (line 5 has
     a grater, not a slicer); pack_runs.hall and cold-pallets.hall give LN-1, LN-2 in hall A and LN-3, LN-4,
     LN-5 in hall B. */
  var LINES = [
    { line: 'LN-1', cutter: 'SL-1', hall: 'HALL-A', x: 25 },
    { line: 'LN-2', cutter: 'SL-2', hall: 'HALL-A', x: 31 },
    { line: 'LN-3', cutter: 'SL-3', hall: 'HALL-B', x: 42 },
    { line: 'LN-4', cutter: 'SL-4', hall: 'HALL-B', x: 48 },
    { line: 'LN-5', cutter: 'GR-5', hall: 'HALL-B', x: 54 }
  ];
  var lines = {};
  LINES.forEach(function (L) {
    var isGrater = L.cutter.indexOf('GR') === 0;
    M(L.line, 'line', 'Line ' + L.line.slice(3), L.hall, L.x, 0.25, 2, 15.5, 1.1, -PI / 2, { record: true, cutter: L.cutter, flow: 'south' });
    M(L.cutter, isGrater ? 'grater' : 'slicer', (isGrater ? 'Grater ' : 'Slicer ') + L.cutter.slice(3), L.hall, L.x, -4, 2.2, 3, 2.1, -PI / 2,
      { record: true, line: L.line });
    /* the parts of a line from north to south; the cutter is the machine above */
    lines[L.line] = { line: L.line, cutter: L.cutter, hall: L.hall, x: L.x, z0: -7.5, z1: 8, parts: [
      { kind: 'infeed', label: 'Blocks in, bags off', x: L.x, z: -6.8, w: 1.2, d: 1.4, h: 1.0 },
      { kind: isGrater ? 'grater' : 'slicer', id: L.cutter, x: L.x, z: -4, w: 2.2, d: 3, h: 2.1 },
      { kind: 'belt', label: 'Belt', x: L.x, z: -1.6, w: 0.8, d: 1.8, h: 0.95 },
      { kind: 'packer', label: 'Pack machine', x: L.x, z: 2.2, w: 1.6, d: 5.8, h: 1.9 },
      { kind: 'check', label: 'Check weigher and metal detector', x: L.x, z: 6.1, w: 1.0, d: 1.8, h: 1.5 },
      { kind: 'outfeed', label: 'Packs out through the wall hatch', x: L.x, z: 7.5, w: 0.8, d: 1.0, h: 0.95 }
    ] };
    hatches.push({ id: 'hatch-packs-' + L.line, label: 'Packs out, ' + L.line, x: L.x, z: 8, w: 1.2, axis: 'x', line: L.line });
    /* in the carton room: case packer and the pallet place of the line (cartons and wood stay outside high care) */
    M('CASE-' + L.line.slice(3), 'casepacker', 'Case packer, ' + L.line, 'carton', L.x, 10.2, 2.4, 2.2, 1.9, -PI / 2, { line: L.line });
    M('PAL-' + L.line.slice(3), 'palletiser', 'Pallet place, ' + L.line, 'carton', L.x, 12.6, 1.4, 1.2, 0.15, -PI / 2, { line: L.line });
  });

  /* ---------- cold store: aisles A to F, bays 1 to 40, levels 1 to 4 ----------
     One row of racks per aisle (a bin id has no side). Aisles run east to west; the dock is at the east end.
     Seen from the dock, A is on the left (south) and F on the right (north); the racks of A, B, C stand on the
     south side of their lanes and those of D, E, F on the north side, so from a camera on the centre line every
     lane is clear and every pallet shows its face. Bay 1 is nearest the dock. */
  var COLD = {
    aisles: ['A', 'B', 'C', 'D', 'E', 'F'], bays: 40, levels: 4,
    bayPitch: 0.9, bay1X: 50.55, levelBase: 0.15, levelPitch: 1.7,
    rackDepth: 1.2, laneWidth: 3.0, rackX0: 15, rackX1: 51, rackHeight: 6.9,
    pallet: { along: 0.8, deep: 1.2, h: 1.25 },               // 0.8 m along the aisle, 1.2 m deep, load and pallet 1.25 m
    rackZ: { A: 39.0, B: 34.8, C: 30.6, D: 23.4, E: 19.2, F: 15.0 },
    laneZ: { A: 36.9, B: 32.7, C: 28.5, D: 25.5, E: 21.3, F: 17.1 },
    centreZ: 27, dockSide: 'east'
  };
  var aisles = COLD.aisles.map(function (a) {
    var rz = COLD.rackZ[a], lz = COLD.laneZ[a];
    return { aisle: a, rackSide: rz > lz ? 'south' : 'north',
      rack: { x0: COLD.rackX0, x1: COLD.rackX1, z0: rz - COLD.rackDepth / 2, z1: rz + COLD.rackDepth / 2, h: COLD.rackHeight },
      lane: { x0: 14.5, x1: 52, z0: lz - COLD.laneWidth / 2, z1: lz + COLD.laneWidth / 2 },
      letter: { x: 47.5, y: 0.02, z: lz, size: 2.4, rot: PI / 2 },   // the large floor letter; rot turns look.groundText to read from the dock (stop 'cold')
      counter: { x: 52.5, y: 0.2, z: lz }                     // where the aisle's counter is anchored (dock end of the lane)
    };
  });
  function aisle(a) { for (var i = 0; i < aisles.length; i++) if (aisles[i].aisle === a) return aisles[i]; return null; }
  /* centre of the pallet in a bin; null when the bin does not exist. face = the side that looks onto the lane (+1 south, -1 north). */
  function binPosition(a, bay, level) {
    bay = +bay; level = +level;
    if (!(a in COLD.rackZ) || !(bay >= 1 && bay <= COLD.bays) || !(level >= 1 && level <= COLD.levels) || bay !== Math.floor(bay) || level !== Math.floor(level)) return null;
    var rz = COLD.rackZ[a];
    return { x: Math.round((COLD.bay1X - COLD.bayPitch * (bay - 1)) * 100) / 100, y: Math.round((COLD.levelBase + COLD.levelPitch * (level - 1) + COLD.pallet.h / 2) * 1000) / 1000, z: rz,
      face: COLD.laneZ[a] > rz ? 1 : -1, bin: binId(a, bay, level) };
  }
  function binId(a, bay, level) { return 'COLD-' + a + '-' + (bay < 10 ? '0' : '') + bay + '-' + level; }
  /* 'COLD-B-12-2' -> { aisle: 'B', bay: 12, level: 2 } or null */
  function parseBin(id) {
    var m = /^COLD-([A-F])-(\d{2})-(\d)$/.exec(String(id || ''));
    if (!m) return null;
    var b = { aisle: m[1], bay: +m[2], level: +m[3] };
    return binPosition(b.aisle, b.bay, b.level) ? b : null;
  }

  /* dock: five doors on the east wall, on the trailer yard. The records name no door: which trailer stands
     at which door is drawn. */
  var DOCK = { doors: 5, x: 60, z1: 17, pitch: 5, doorWidth: 3, doorHeight: 3.4, dockHeight: 1.2 };
  var dockDoors = [];
  for (var dd = 1; dd <= DOCK.doors; dd++) {
    var dz = DOCK.z1 + DOCK.pitch * (dd - 1);
    dockDoors.push({ door: dd, id: 'DOCK-' + dd, x: DOCK.x, z: dz, w: DOCK.doorWidth, h: DOCK.doorHeight,
      trailer: { x: DOCK.x + 0.4 + 8.25, z: dz, rot: 0, length: 16.5 },   // cab to the east, backed onto the door
      staging: { x: 56, z: dz } });                            // where pallets wait inside
    M('DOCK-' + dd, 'dockdoor', 'Dock door ' + dd, 'dock', DOCK.x - 0.3, dz, 0.6, DOCK.doorWidth, DOCK.doorHeight, 0, { door: dd });
  }

  /* outside: two whey tanks tight against the north wall of the press hall, piped straight through it
     (a tank standing free in a yard is not how a dairy is built) */
  M('WHEY-1', 'wheytank', 'Whey tank 1', 'outside', -17, -42.6, 4, 4, 10, 0, { pipe: { x: -14, y: 6.8, z: -40 } });
  M('WHEY-2', 'wheytank', 'Whey tank 2', 'outside', -11, -42.6, 4, 4, 10, 0, { pipe: { x: -14, y: 6.8, z: -40 } });

  var byId = {};
  machines.forEach(function (m) { if (byId[m.id]) throw new Error('plan.js: id twice: ' + m.id); byId[m.id] = m; });
  function machine(id) { return byId[id] || null; }
  /* the records name the two high-care halls 'A' and 'B' (pack_runs.hall, cold-pallets.hall): both spellings answer */
  function hall(id) {
    for (var i = 0; i < halls.length; i++) if (halls[i].id === id) return halls[i];
    for (var j = 0; j < halls.length; j++) if (halls[j].id === 'HALL-' + id) return halls[j];
    return null;
  }
  /* where a tanker stands while it unloads at a bay (centre of the vehicle; it points east) */
  function bayPosition(bay) { var b = bays[+bay - 1]; return b ? { x: b.x, z: b.z, rot: 0, bay: b.bay } : null; }
  function dockDoor(n) { return dockDoors[+n - 1] || null; }
  /* waiting place number i (0, 1, 2) of a tanker that is on the site but not at a bay, and of a trailer in
     its yard; null when there is no such place (the page then shows a count, not another vehicle) */
  function queuePosition(i) { var q = tankerQueue[+i]; return q ? { x: q.x, z: q.z, rot: q.rot, place: +i } : null; }
  function yardPosition(i) { var q = trailerYard.waiting[+i]; return q ? { x: q.x, z: q.z, rot: q.rot, place: +i } : null; }
  /* a point to anchor a card on: the top centre of a machine */
  function anchor(id) { var m = machine(id); return m ? [m.x, m.y + m.h, m.z] : null; }

  /* sizes of things that move, for every scene alike */
  var vehicles = {
    tanker: { length: 16.5, width: 2.55, height: 3.6, capacityLitres: 38000, source: 'backend/twin/twin_assumptions.json: tankers.capacity_litres' },
    trailer: { length: 16.5, width: 2.6, height: 4.0, pallets: 33 },
    reachTruck: { length: 2.4, width: 1.3, height: 2.3 }
  };
  var pallet = { w: 1.2, d: 0.8, base: 0.15, cold: COLD.pallet, ripening: RIPE.pallet };

  /* ---------- camera stops ----------
     pos and target in metres, fov = vertical field of view in degrees, for a 16:9 picture.
     kind 'model' = the plant from above (walls facing the camera vanish, roofs off);
     kind 'eye' = a person's view: camera 1.6 to 2.2 m high, 27 to 38 degrees (a 50 to 35 mm lens).
     Checked on 24 November 2026 with a block drawing of this file (deck/_working/3d-dairy-build/). */
  var stops = {
    model: { id: 'model', label: 'The whole plant', kind: 'model', pos: [84, 268, 334], target: [-2, 0, 12], fov: 20.5, near: 20, far: 900 },
    reception: { id: 'reception', label: 'Reception bay', kind: 'eye', pos: [-66, 1.8, 41.5], target: [-50, 2.5, 30], fov: 38, near: 0.2, far: 400, focus: 'BAY-1' },
    silos: { id: 'silos', label: 'Raw milk silos', kind: 'model', pos: [-128, 62, 62], target: [-60, 7, 4], fov: 22, near: 5, far: 600, focus: 'SILO-1' },
    pasteuriser: { id: 'pasteuriser', label: 'Pasteuriser', kind: 'eye', pos: [-36.4, 1.7, 6.4], target: [-50, 1.5, 2], fov: 38, near: 0.1, far: 200, focus: 'PAST-2' },
    vats: { id: 'vats', label: 'Cheese vats', kind: 'eye', pos: [-27.5, 1.9, -11.8], target: [-42, 2.4, -22], fov: 38, near: 0.1, far: 200, focus: 'VAT-7' },
    slicer: { id: 'slicer', label: 'Line 3, slicer SL-3', kind: 'eye', pos: [37.4, 1.7, 0.9], target: [42, 1.25, -4], fov: 36, near: 0.1, far: 200, focus: 'SL-3' },
    cold: { id: 'cold', label: 'Cold store', kind: 'model', pos: [87, 38, 27], target: [33, 0, 27], fov: 27, near: 2, far: 400 },
    dock: { id: 'dock', label: 'Dock', kind: 'model', pos: [122, 44, 66], target: [62, 1, 27], fov: 24, near: 5, far: 600 }
  };

  /* the eye-level stop in front of a machine. The record decides which pasteuriser a batch ran on, so the
     stop 'pasteuriser' (framed on PAST-2) is moved in front of any PAST-n with the same framing. For another
     machine: the stop whose focus it is, or null. */
  function stopFor(machineId) {
    var m = machine(machineId), k, s;
    if (!m) return null;
    if (m.kind === 'pasteuriser') {
      s = stops.pasteuriser; var f = machine(s.focus), dx = m.x - f.x, dz = m.z - f.z;
      return { id: 'pasteuriser', label: 'Pasteuriser ' + m.id.slice(5), kind: s.kind, pos: [s.pos[0] + dx, s.pos[1], s.pos[2] + dz],
        target: [s.target[0] + dx, s.target[1], s.target[2] + dz], fov: s.fov, near: s.near, far: s.far, focus: m.id };
    }
    for (k in stops) if (stops[k].focus === machineId) return stops[k];
    return null;
  }

  var plan = {
    version: 2,
    axes: { east: '+x', south: '+z', up: '+y', origin: 'centre of the 120 m x 80 m building footprint, floor level' },
    site: site, halls: halls, partitions: partitions, yards: yards, gates: gates, paths: paths, weighbridge: weighbridge, parking: parking,
    pipeBridges: pipeBridges, galleries: galleries, insideWindows: insideWindows, hatches: hatches, doors: doors, door: door, changing: changing,
    tankerQueue: tankerQueue, trailerYard: trailerYard, queuePosition: queuePosition, yardPosition: yardPosition, stopFor: stopFor,
    machines: machines, bays: bays, silo: SILO, catwalk: catwalk, vat: VAT, vatWalkway: vatWalkway, mouldLoop: mouldLoop, brineHoist: brineHoist,
    ripening: RIPE, lines: lines, cold: COLD, aisles: aisles, dock: DOCK, dockDoors: dockDoors, vehicles: vehicles, pallet: pallet, stops: stops,
    machine: machine, hall: hall, aisle: aisle, anchor: anchor, bayPosition: bayPosition, dockDoor: dockDoor,
    binPosition: binPosition, binId: binId, parseBin: parseBin, ripeningPosition: ripeningPosition, ripeningPalletsFor: ripeningPalletsFor
  };

  root.DAIRY = root.DAIRY || {};
  root.DAIRY.plan = plan;
  if (typeof module !== 'undefined' && module.exports) module.exports = plan;
})(typeof window !== 'undefined' ? window : globalThis);
