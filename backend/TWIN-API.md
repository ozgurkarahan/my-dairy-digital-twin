# Twin records API and MCP reads (through stage 9, the security review and stage 2b)

All records are **synthetic**. The HTTP API uses Python's standard library;
the stage-6 stdio MCP server uses the already-installed Python `mcp` package.
Start the HTTP API from the
repository root:

```powershell
python -B backend/twin/twin_server.py --port 8766
```

The server binds only to `127.0.0.1`. Open
`http://127.0.0.1:8766/twin.html`. Static URLs are relative to `frontend/`,
not the repository root (the one exception: `/procedures/…` is served from `procedures/`). Stop with Ctrl+C. Stage 5 adds explicit run copies,
lab intake, case snapshots and automatic own-stock lot holds. It does not run
agents. Stage 8 advances the production engine on run copies only.

## Parity build: customers, vehicle trips, plant window (15 November 2026)

Additions only; every
earlier key and answer is unchanged.

**Customers as data.** The engine reads its customers from
`backend/twin/twin_assumptions.json` key `customers` (list): nine customers, four
of them the earlier ones with their GLNs and names unchanged.

| place_id | channel | town | share in channel | GLN |
|---|---|---|---|---|
| `dc` | retailer | Køge | 0.40 | 9521002000108 |
| `dc2` | retailer | Hasselager | 0.25 | 9521002000115 |
| `dc3` | retailer | Ringsted | 0.20 | 9521002000122 |
| `dc4` | retailer | Horsens | 0.15 | 9521002000139 |
| `wh` | wholesaler | Ishøj | 0.60 | 9521003000107 |
| `wh2` | wholesaler | Aalborg | 0.40 | 9521003000114 |
| `cg` | manufacturer | Odense | 0.60 | 9521004000106 |
| `cg2` | manufacturer | Herning | 0.40 | 9521004000113 |
| `importer` | export | (no town recorded) | 1.00 | 9521005000105 |

Channel shares of a lot are unchanged. At put-away, a lot's whole part for a
channel goes to the customer of that channel that is furthest below its share
of the channel's packs so far (first in list order on a tie): deterministic,
shares hold within a few points over a week. One truck serves one customer;
truck IDs keep `TR-<yyddd>-<code>-<nn>` with code `r`, `w`, `m`, `e` for the
first customer of a channel and `r2`, `r3`, `r4`, `w2`, `m2` for the others.

### `customers` (and its alias `parties`) — plus place data

Each row keeps every earlier key and adds `place_id`, `lat`, `lon` (null for
the importer) and `channel` (= `kind`). `parties` stays an exact alias.
`twin_reads.parties()` (the Python function, defined in `twin_reads.py` and re-exported as
`twin_server.parties`, used by MCP door (a) counts) is
unchanged.
The place data comes from `twin_assumptions.json` `customers`, matched by
GLN: it is master data of the delivery addresses, not a record. A GLN not in
that list (fixtures A/C, older runs) gets nulls.

### `moves` — vehicle trips by recorded times

`GET /api/moves?as_of=<iso>[&days=<n>]` (`db` or `run` as usual; `days`
1–999, default 2). Trips whose departure day is one of the last `days` days up
to and including the day of `as_of`, **as the records stood at `as_of`**
(lane w1, 16 November 2026): on the published history as on a run copy, the
answer is built only from what was recorded at or before `as_of`. Until
16 November the history returned the `as_of` day whole, also trips whose
records did not exist yet; that exception is removed. `moves` on the history
at a moment equals `moves` on a fresh run created at that moment (proved for
fifteen moments over three days, group `movesasof`).

How each table is read at `as_of`:

| Table | A row exists from | Fields null until their own recorded time |
|---|---|---|
| `mc_tanker_runs` | `t_recorded_start` (the arrival) | `litres`, `t_unload_end` (`t_recorded_end`) |
| `mc_farm_pickups` | `t_recorded` (the pickup) | none |
| `tms_shipments` | `t_recorded_plan` (the load start) | `t_depart` (`t_recorded_depart`) |
| `tms_stops` | `t_recorded_plan` | `t_arrive` (`t_recorded_arrive`), `t_unload_end` (`t_recorded_end`) |
| `wms_pallets` | `t_recorded` (the truck's departure) | none |
| `trk_deliveries`, `mc_farms` | `t_recorded` | none |

What is recorded, what is planned, what is calculated:

- A truck is known from its recorded plan, written when loading starts.
  Until the departure is recorded, `t_depart` is the planned departure, and
  the truck has no pallets, packs or lots yet (they are recorded at
  departure). Until the arrival is recorded, `t_arrive` is the planned
  arrival. `planned` lists which of the two are still the plan (the key is
  absent when both are recorded). Every truck has a recorded plan, so no
  truck time is calculated.
- A tanker run is known from its first recorded pickup: its own record is
  written when it arrives. Until then it is returned with `open: true` and
  `t_depart` and `t_arrive` **calculated**; from the arrival to the end of
  unloading it has `t_unload_end_calculated`. `calculated` names the fields
  and the basis (see lane s2 below). A tanker that has left with no pickup
  recorded yet is not in the answer.
- Any time in the answer later than `as_of` is named in `calculated.fields`
  or in `planned`. Nothing else is later than `as_of`.

```json
{"as_of":"2026-10-27T10:00","data":{
 "tanker_runs":[{"run_id":"T-1031/2026-10-27/1","tanker_id":"T-1031","route":"R01","run_date":"2026-10-27",
   "run_no":1,"bay":2,"litres":25040,"t_depart":"2026-10-27T03:00","t_arrive":"2026-10-27T04:53",
   "t_unload_end":"2026-10-27T05:31","source_table":"mc_tanker_runs","source_record_id":"T-1031/2026-10-27/1",
   "stops":[{"farm_id":"F-0113","stop_no":1,"t_pickup":"2026-10-27T03:24","litres":6885,
     "source_table":"mc_farm_pickups","source_record_id":"T-1031/2026-10-27/1/1"}]}],
 "trucks":[{"truck_id":"TR-26300-w-01","channel":"wholesaler","customer_gln":"9521003000107","place_id":"wh",
   "exit":null,"t_load_start":"2026-10-27T04:45","t_depart":"2026-10-27T05:25","t_arrive":"2026-10-27T08:00",
   "t_unload_end":"2026-10-27T08:48","pallets":30,"packs":36000,"source_table":"tms_shipments",
   "source_record_id":"TR-26300-w-01","lots":[{"lot_id":"L262991A","packs":1200}]}]
}}
```

- Tanker runs: `mc_tanker_runs` with their `mc_farm_pickups` in `stop_no`
  order. Trucks: `tms_shipments` with stop 1 of `tms_stops`; `pallets`,
  `packs` and `lots` from `wms_pallets` (what was loaded); `channel` from
  `trk_deliveries`. `t_depart` is the recorded departure, else the planned one;
  `t_arrive` the recorded arrival, else the planned one; `planned` names the
  ones that are the plan.
- Export trucks: `place_id` `importer`; `exit` is always null: the records do
  not say which way out of Denmark a truck leaves.
- Read through a fixed query on its own read-only, query-only connection
  with an authorizer that allows reading only the seven tables of the table
  above (`mc_farms` since lane s2). There is still no free SQL.
  Each item carries `source_table` and `source_record_id`.
- Positions between the recorded times are not recorded (no GPS). A page
  that draws a vehicle between them estimates its position.
- Lab build (15 November 2026): each stop also carries `temp_c`, the milk
  temperature recorded at the pickup (`mc_farm_pickups.temp_c`, may be null).
  Nothing else in the answer changed.
- Lane s2 (16 November 2026): tanker runs the records hold only in part. The
  tanker-run record is written when the tanker arrives (its departure time
  with it) and completed when unloading ends. A run copy holds nothing later
  than its clock, so a tanker on the road had no row there and was not drawn.
  The read now also allows `mc_farms` (seven tables) and returns:
  - a run known only by its pickups (no `mc_tanker_runs` row; pickups with
    `t_recorded <= as_of`): one item with `open: true`, `tanker_id`,
    `run_date` and `run_no` from the run id, `route` from the farm master,
    the recorded `stops`, `bay`, `litres` and `t_unload_end` null,
    `litres_collected` (sum of the recorded pickups), and `t_depart` and
    `t_arrive` **calculated** from the latest finished run of the same round
    (same lead time to the first pickup, same trip time; the arrival never
    before `as_of`). `calculated` names the fields and the run used.
    `source_table` is `mc_farm_pickups`. A round with no earlier finished run
    is not returned; a tanker that has left with no pickup recorded yet is
    not in the records.
  - a row with `t_arrive` and no `t_unload_end`: both stay as recorded, and
    the item gets `t_unload_end_calculated`, `litres_collected` and
    `calculated`.
  On the published history the same items are returned (lane w1): at 3 Nov
  05:30 the history gives ten open runs and two unloading ones, as a run
  copy at that clock does.

### `cold-pallets` — every pallet in our cold store (lane s2, 16 November 2026)

`GET /api/cold-pallets?as_of=<iso>` (`db` or `run` as usual; no other
parameter). The whole store, one item per pallet; `cold-store` answers for one
lot and stays as it is.

- A pallet is in the store from its recorded put-away
  (`wms_handling_units`, `t_recorded <= as_of`, `t_put_away <= as_of`) until
  its loading is recorded (`wms_pallets`, `t_recorded <= as_of`,
  `t_load_start <= as_of`): the same rule as `cold-store`.
- `pallets[]`: `pallet_id`, `sscc`, `lot_id`, `packs`, `cases`,
  `customer_gln`, `channel`, `bin` and its parts `aisle`, `bay`, `level`,
  `t_put_away`, `line_id` and `hall` (the lot's packing run,
  `mes_pack_runs`), `stock_type` (`unrestricted`, `quality hold`, `blocked`:
  the lot's latest `erp_stock_status` record effective and recorded by
  `as_of`; a hold is by lot), `stock_status_id` (that record, when held),
  `source_table`, `source_record_id`. Ordered by bin.
- `count`, `packs`, `held` (pallets not `unrestricted`),
  `pallets_by_stock_type`, `lots`, `gaps` (a missing table gives empty lists
  and a line here).
- Read through a fixed query on its own read-only, query-only connection with
  an authorizer that allows only `wms_handling_units`, `wms_pallets`,
  `erp_stock_status` and `mes_pack_runs`.
- Measured on the history: 0 pallets at 1 Nov 10:00, 120 (132,440 packs) at
  1 Nov 15:00, 197 at 3 Nov 05:30, 238 at 3 Nov 22:45.
- MCP door (a): `twin_cold_pallets`.

### `silos` — the raw-milk silos, their lots, receipts and draws (24 November 2026)

`GET /api/silos?as_of=<iso>[&days=<n>][&silo_lot=<id>]` (`db` or `run` as usual;
`days` 1–999, default 2). For the 3D page's figures on the silos. **Every row
has `t_recorded` at or before `as_of`**; a silo lot's emptying fields
(`t_emptied`, `litres_in`, `litres_out`, `clean_cycle_id`) are null until its
end is recorded (`mes_silo_lots.t_recorded_end`).

```json
{"as_of":"2026-11-03T15:00","data":{
 "from":"2026-11-02","to":"2026-11-03T15:00","days":2,"silo_lot":null,
 "silos":[{"silo_id":"SILO-4","level_litres":170080,"level_basis":"calculated","silo_lot_id":"RM-261103-S4",
   "receipts_in_window":6,"draws_in_window":11}],
 "silo_lots":[{"silo_lot_id":"RM-261101-S4","silo_id":"SILO-4","collection_date":"2026-11-01",
   "t_first_in":"2026-11-01T05:03","t_emptied":"2026-11-02T11:22","litres_in":199841,"litres_out":199841,
   "clean_cycle_id":"SILO-CIP/RM-261101-S4","t_recorded":"2026-11-02T11:22",
   "source_table":"mes_silo_lots","source_record_id":"RM-261101-S4"}],
 "receipts":[{"receipt_id":"T-1034/2026-11-02/1","run_id":"T-1034/2026-11-02/1","tanker_id":"T-1034",
   "silo_id":"SILO-1","silo_lot_id":"RM-261102-S1","litres":26249,"t_start":"2026-11-02T04:43",
   "t_end":"2026-11-02T05:23","t_recorded":"2026-11-02T05:23",
   "source_table":"mc_silo_receipts","source_record_id":"T-1034/2026-11-02/1"}],
 "draws":[{"draw_id":"M2676-25/1","silo_lot_id":"RM-261101-S4","silo_id":"SILO-4","make_lot_id":"M2676-25",
   "order_no":"MAKE/M2676-25","litres":18477,"t_start":"2026-11-02T07:00","t_end":"2026-11-02T07:28",
   "t_recorded":"2026-11-02T07:28","source_table":"mes_silo_draws","source_record_id":"M2676-25/1"}],
 "level_reason":"The silo's current lot is its latest mes_silo_lots row ...",
 "gaps":["no record or master holds a silo's capacity: it is not given (...)"]
}}
```

- `silos[]`: one per silo, `SILO-1` to `SILO-6`, all of them even when empty
  (the count is `silos.count` of `backend/twin/twin_assumptions.json`, as the
  engine uses it; no master record lists the silos; a silo found in
  `mes_silo_lots` is added). `level_litres` (`level_basis: "calculated"`),
  `silo_lot_id` (the lot in the silo at `as_of`, or null), and the number of
  listed receipts and draws of that silo (`receipts_in_window`,
  `draws_in_window`).
- **The level rule** (also in `level_reason`): the silo's current lot is its
  latest `mes_silo_lots` row with `t_recorded_start <= as_of`, if its emptying
  is not recorded at `as_of`; otherwise the silo is empty (0 L, no lot). The
  level is the litres of that lot's `mc_silo_receipts` recorded at or before
  `as_of` less the litres of its `mes_silo_draws` recorded at or before
  `as_of`. Over the current lot and not over everything up to `as_of`: in
  these tables a silo holds one lot from its clean to its emptying, the lot
  before it was drawn to 0 (`litres_out` = `litres_in` on every emptied lot),
  so the two give the same figure, and the lots of the history's last day,
  never drawn, cannot carry over. **The level does not depend on `days`.**
- **The level steps.** A receipt is written when the unloading ends
  (`t_recorded` = `t_end`) and a draw when it ends: the level rises by a
  whole tanker load at the end of its unloading and falls by a whole draw at
  its end. A load being unloaded, or a draw under way, is not in the level.
- `silo_lots[]`: the silo lots that a listed receipt or draw names, and the
  lot in each silo at `as_of`. `t_recorded` is the end's recording once the
  lot is emptied, else its start's.
- `receipts[]` (`mc_silo_receipts`, one whole tanker load into one silo):
  `receipt_id` (= the tanker run, `run_id`), `tanker_id` (first part of
  `run_id`), `silo_id`, `silo_lot_id`, `litres`, `t_start`, `t_end`
  (unloading), `t_recorded`.
- `draws[]` (`mes_silo_draws`, milk drawn from a silo lot into a make-lot's
  vat through the pasteuriser): `draw_id`, `silo_lot_id`, `silo_id`,
  `make_lot_id`, `order_no` (the make order), `litres`, `t_start`, `t_end`,
  `t_recorded`. The pasteurisation record it went through is in `dairy`
  (`pasteurisation[].make_lot_id`); this read does not join it.
- `days`: the receipts and draws whose `t_start` falls in the last `days`
  days up to the `as_of` day (as `dairy`); `from` is the first day.
- `silo_lot=<id>`: only that lot's receipts and draws, whatever their day,
  and that lot in `silo_lots` (`from` and `days` are then null; `silos[]` is
  unchanged, its counts are of the listed rows). A lot with no record at
  `as_of` gives empty lists and a line in `gaps`. Example: silo lot
  `RM-260919-S1`, filled on 19 September 2026 by 7 receipts (195,364 L, the
  last ending at 07:32), drawn on the 20th by 11 draws (07:26 to 11:34).
- `gaps`: a missing table gives empty lists, null levels and a line here
  (the old fixtures A and C have none of the three). Always one line on the
  capacity: no record or master holds it, so it is not given; the engine's
  figure (200,000 L, an assumption) is `silos.capacity_litres` in
  `assumptions`.
- Read through fixed queries on its own read-only, query-only connection with
  an authorizer that allows only `mc_silo_receipts`, `mes_silo_lots` and
  `mes_silo_draws`.
- Measured on the history: SILO-1 holds 195,364 L at 19 Sep 12:00 (= its 7
  receipts); about 29 kB and 0.02 s at 3 Nov 15:00 with `days=2` (32 receipts,
  44 draws, 9 lots).
- MCP door (a): `twin_silos` (every read of the API is a tool of the door); it
  is not in `harness.DOOR_A_TOOLS`: no agent is given it.

### `lab` — samples, dispatch, lab results, intake tests (lab build, 15 November 2026)

`GET /api/lab?as_of=<iso>[&days=<n>]` (`db` or `run` as usual; `days` 1–999,
default 3). As in `moves`, **every row has `t_recorded` at or before
`as_of`**: a sample sent at 16:00 appears from 16:00, its lab receipt time only
once a result for it is recorded.

```json
{"as_of":"2026-11-03T16:20","data":{
 "lab":{"lab_id":"CL-1","name":"Contract laboratory","town":"Vejen","lat":55.477,"lon":9.138,
   "tests":["listeria swabs","product tests","farm milk quality samples"],
   "source":"deck/sim/map_info_assumptions.json labs (map assumption, not a record)"},
 "samples":[{"sample_id":"S-26-1193","kind":"product","sample_type":"product","programme":"routine",
   "equipment_id":null,"site":null,"zone":null,"lot_id":"L263073A","context":null,
   "t_taken":"2026-11-03T13:30","t_recorded":"2026-11-03T13:40","lab_id":"CL-1","submission_id":"SUB/S-26-1193",
   "t_sent":"2026-11-03T16:00","sent_how":"courier, chilled","priority":"routine","t_lab_received":null,
   "source_table":"lims_samples","source_record_id":"S-26-1193"}],
 "results":[{"result_id":"REP/S-26-1156/v1","report_id":"REP/S-26-1156","version":1,"sample_id":"S-26-1156",
   "stage":"screen","result":"not_detected","listeria_spp":null,"result_text":"Listeria monocytogenes: not detected",
   "t_received":"2026-10-31T16:45","t_issued":"2026-11-03T09:16","t_recorded":"2026-11-03T09:16","supersedes":null,
   "source_table":"lims_results","source_record_id":"REP/S-26-1156/v1"}],
 "intake_tests":[{"test_id":"T-1031/2026-11-01/1/2","run_id":"T-1031/2026-11-01/1","tanker_id":"T-1031",
   "test":"temperature","method":"milk temperature at intake","value":4.6,"unit":"C","result":"passed",
   "t_tested":"2026-11-01T05:07","t_recorded":"2026-11-01T05:07","source_table":"mc_intake_tests",
   "source_record_id":"T-1031/2026-11-01/1/2"}],
 "gaps":[]
}}
```

- `samples`: `lims_samples` taken in the last `days` days up to the `as_of`
  day, plus the samples of the listed results, plus samples with no result
  recorded yet (taken within 30 days). What was sampled: `equipment_id` and
  `site` (swab point, e.g. `SL-3` / `blade`), `lot_id` (product), `kind`
  (`swab`, `product` or `other`, from `sample_type`). Dispatch from
  `lims_submissions` (the first one recorded): `t_sent`, `sent_how`,
  `priority`, `lab_id`; null when not recorded yet. `t_lab_received`: the
  earliest `lims_results.t_received` of a result recorded at `as_of`, else null
  (the records hold the lab's receipt only on its result).
- `results`: `lims_results` recorded by the dairy (`t_recorded`) in the last
  `days` days. `t_received` = received by the lab, `t_issued` = reported by the
  lab, `t_recorded` = received by the dairy.
- `intake_tests`: `mc_intake_tests` (milk intake tests of the tanker runs:
  temperature, acidity, sensory, antibiotic) tested in the last `days` days;
  `tanker_id` is the first part of `run_id`.
- `lab`: the records hold only the lab's id (`lims_submissions.lab_id`). Name,
  town, position and tests come from `deck/sim/map_info_assumptions.json`; null (with a `gaps`
  line) if that file has no lab.
- There is no courier table: no departure or arrival of the sample courier is
  recorded beyond `t_sent` and the lab's `t_received`. A page that draws the
  courier estimates it from those times.
- `gaps`: one line per missing source table (an older run copy); the lists of
  a missing table are empty.
- Read through a fixed query on its own read-only, query-only connection with
  an authorizer that allows reading only `lims_samples`, `lims_submissions`,
  `lims_results` and `mc_intake_tests`. Each item carries `source_table` and
  `source_record_id`. At 3 Nov 16:20 (`days=3`): 85 samples, 50 results, 192
  intake tests, about 130 kB, about 0.05 s.

### `dairy` — inside the dairy, from the production records (screen lane S1, 16 November 2026)

`GET /api/dairy?as_of=<iso>[&days=<n>]` (`db` or `run` as usual; `days` 1–999,
default 2). What the MES holds of the vats, the pasteurisers and the packing
lines at `as_of`. A row is listed once its start is recorded
(`t_recorded_start` at or before `as_of`); **what the record only holds at the
end of the span is null until the end is recorded** (`t_recorded_end`): a make
order's `t_end` and `kg`; a pasteurisation's `t_end`, `litres`, temperatures,
`hold_s`, `flow_diversions`, `result`, `checked_by_role`; a pack run's `t_end`
and `packs`; a stop's `t_end`. A value worked out from recorded facts carries
`"basis":"calculated"` and its `reason`.

```json
{"as_of":"2026-10-27T10:00","data":{
 "vats":["VAT-1","VAT-2","VAT-3","VAT-4","VAT-5","VAT-6","VAT-7","VAT-8"],
 "make_usual":{"minutes":150,"basis":"calculated","orders":3219,
   "reason":"Median length (t_start to t_end) of the make orders completed at as_of."},
 "make_orders":[{"make_lot_id":"M2674-76","vat_id":"VAT-4","product":"Semi-hard cheese",
   "t_start":"2026-10-27T07:45","t_end":null,"kg":null,"litres":19712,
   "t_milk_start":"2026-10-27T07:45","t_milk_end":"2026-10-27T08:15","t_recorded":"2026-10-27T07:45",
   "source_table":"mes_make_orders","source_record_id":"MAKE/M2674-76"}],
 "pasteurisers":["PAST-1","PAST-2","PAST-3"],
 "pasteurisation":[{"record_id":"PAST-2/M2674-80","pasteuriser_id":"PAST-2","make_lot_id":"M2674-80",
   "vat_id":"VAT-8","litres":18309,"t_start":"2026-10-27T08:45","t_end":"2026-10-27T09:13",
   "temp_min_c":72.5,"temp_max_c":73.0,"temp_limit_c":72.0,"hold_s":16.0,"hold_limit_s":15.0,
   "flow_diversions":0,"result":"passed","checked_by_role":"process operator",
   "t_recorded":"2026-10-27T09:13","source_table":"mes_pasteurisation","source_record_id":"PAST-2/M2674-80"}],
 "pack_runs":[{"lot_id":"L263001A","line_id":"LN-1","hall":"A","slicer_id":"SL-1","shift":"A",
   "t_start":"2026-10-27T06:00","t_end":null,"packs":null,"rate_per_h":4080,
   "packs_so_far":{"qty":15232,"basis":"calculated","rate_per_h":4080,"minutes_since_start":240,
     "minutes_stopped":16,"minutes_run":224,"reason":"rate_per_h x minutes_run / 60, rounded down; ..."},
   "stops":[{"stop_id":"L263001A/STOP1","t_start":"2026-10-27T06:35","t_end":"2026-10-27T06:47",
     "reason":"film change or line check","source_table":"mes_stops","source_record_id":"L263001A/STOP1"}],
   "make_lots":[{"make_lot_id":"M2664-25","qty_kg":1940.4,"t_scanned":"2026-10-27T06:00",
     "source_table":"mes_consumption","source_record_id":"L263001A|M2664-25"}],
   "offcut_sources":[],"offcut_feeders":[],"t_recorded":"2026-10-27T06:00",
   "source_table":"mes_pack_runs","source_record_id":"L263001A"}],
 "packs_today":{"date":"2026-10-27","basis":"calculated","qty":63696,
   "halls":{"A":{"qty":29862,"basis":"calculated"},"B":{"qty":33834,"basis":"calculated"}},"reason":"..."},
 "ripening":{"kg":1868680,"make_lots":999,"basis":"calculated","reason":"..."},
 "gaps":[]
}}
```

- `vats`, `pasteurisers`: the distinct `vat_id` of `mes_make_orders` and
  `pasteuriser_id` of `mes_pasteurisation` recorded at `as_of` (8 and 3).
- `make_orders`, `pasteurisation`, `pack_runs`: the rows started (`t_start`) in
  the last `days` days up to the `as_of` day. A make order with `t_end` null is
  running in its vat. `litres`, `t_milk_start`, `t_milk_end` of a make order
  are its pasteurisation row's (the milk going into the vat).
- `make_usual`: the median length of the completed make orders (150 min in
  every completed order of the history). Calculated; a page uses it for the
  length of a vat's fill bar, because a running order has no recorded end.
- `packs_so_far`: `basis` `recorded` (the run has ended: `mes_pack_runs.packs`)
  or `calculated`: `rate_per_h` x `minutes_run` / 60, rounded down, where
  `minutes_run` = minutes from `t_start` to `as_of` less the recorded stops (a
  stop still open counts up to `as_of`). The rate is recorded at the run's
  start; the counted packs only at its end (L263001A: calculated 30,464 at its
  end, recorded 30,460). No planned quantity is recorded, so no share of the
  lot. `packs_today`: the sum over the runs started on the `as_of` day, whole
  and by hall; `calculated` as soon as one of them is still running.
- `make_lots`: `mes_consumption` scans of the run (`input_type` `make_lot`).
  `offcut_sources`: `forms_offcut_sheets` of a grated lot; the sheet is
  recorded the next morning (and is missing on some days), so a running grated
  lot has none: `offcut_feeders` (`mes_equipment.offcut_feeders`) names the
  lines whose offcuts feed its line.
- `ripening`: `kg` and `make_lots` of the make orders completed at `as_of` with
  no `mes_consumption` scan yet: made and not yet sliced. Calculated. Brine
  bath or ripening room is not recorded, nor the weight lost while ripening.
- Not here: production stops decided by a person (`mes_production_holds`) are
  the `production_hold` events of `plant`; held stock is `plant` `stock`
  (`hold`, `release`) and `cold-store`.
- `gaps`: one line per missing source table or a table without recording times
  (an older fixture); its lists are then empty and its calculated values null.
- Read through fixed queries on its own read-only, query-only connection with
  an authorizer that allows reading only `mes_make_orders`,
  `mes_pasteurisation`, `mes_pack_runs`, `mes_stops`, `mes_consumption`,
  `forms_offcut_sheets` and `mes_equipment`. Each item carries `source_table`
  and `source_record_id`. At 27 Oct 10:00 (`days=2`): 32 make orders, 32
  pasteurisation rows, 15 pack runs, about 45 kB, about 0.06 s.

### `plant` — optional `window_days`

`/api/plant?as_of=<iso>&window_days=<n>` (1–999). Without the parameter the
answer is exactly as before. With it, `events`, `shipments`, `deliveries`,
`tankers.runs` and `tankers.pickups` only hold rows with `t_event` at or after
`as_of` minus `n` days; `lots` and `make_lots` only hold lot groups whose lot
row or one of whose run events has such a `t_event` (the group is kept whole).
`stock` and `equipment` stay whole. At 27 Oct 10:00, `window_days=9` answers
about 2.1 MB in about 0.2–0.3 s (whole answer: 19 MB, about 1.5 s). The rebuilt
history has an index on `t_event` of each tracking table for this.

### `assumptions` — the figures the plant engine was built with (screen lane S3, 16 November 2026)

`GET /api/assumptions?as_of=<iso>` (`db` or `run` as usual; no other input).
Stated assumptions, **not records**: no database is read, and the answer is the
same at every `as_of` (which is still required, as for `dictionary`). The page's
"Assumptions" panel is built from it, so the panel cannot drift from the files
the engine reads. The two files are read again at every call.

```json
{"as_of":"2026-11-02T10:00","data":{
 "rows":[{"group":"The plant","label":"Shifts","value":"A 06:00 to 14:00; B 14:30 to 22:30",
   "plain":"Two shifts a day, every day. One lot is one line in one shift.",
   "source":"deck/sim/assumptions.json plant.shifts","url":null,
   "raw":[{"id":"A","start":"06:00","end":"14:00"},{"id":"B","start":"14:30","end":"22:30"}],
   "source_table":"deck/sim/assumptions.json","source_record_id":"plant.shifts"}, "..."],
 "files":[{"file":"backend/twin/twin_assumptions.json","version":1},{"file":"deck/sim/assumptions.json","version":13}],
 "not_listed":["..."],"gaps":[]}}
```

- `rows`: 64 today, in the groups The plant, Milk collection, Movement rules,
  Laboratory, Cleaning and The customers (one row per customer of
  `twin_assumptions.json` `customers`). `value` and `plain` are text for the
  page; `raw` is the keyed entry of the file itself (for a row that shows part
  of a section, only the keys it shows); `source` is the entry's own `source`
  text when it has one (with its `url`), else the file and key.
- `source_table` and `source_record_id` name the **file** and the dotted **key**
  the row was read from (the two files are not database tables).
- Only keys the engine uses are listed: `backend/twin/twin_assumptions.json`,
  and of the frozen `deck/sim/assumptions.json` the parts the engine loads
  (`plant`, `products`, `upstream`, `movement`). Nothing of the simulator's
  prepared alarms, recall clock, notice, selling beyond the customer's door or
  its own tanker rounds.
- **Left out on purpose**: the entries that plant single events in the history
  (`cleaning.deviations`, `offcut_sheets.kept_pattern`,
  `sampling_findings.false_screen`). This read is also a tool of the agents'
  door, and those are what the agents have to find in the records.
  `not_listed` says in words what the answer does not hold.
- `gaps`: a file that cannot be read, or a key that is not as expected, gives no
  row and one line here.

## Stage 2b: realism of the history (15 November 2026)

The built history was rebuilt by the stage 2b engine. What a reader of this API
sees differently (all figures synthetic; parameters and sources in
`backend/twin/twin_assumptions.json`):

- **Two files.** The records are `data/twin/twin.sqlite`. The plant's own
  future (work queue, counters, clock) is `data/twin/twin-plant-state.sqlite`
  beside it. A run copies both (`runs/<run>/run.sqlite` and
  `runs/<run>/run-plant-state.sqlite`). The API, door (a) and door (b) never
  open the plant state; the static server refuses it (403) like any database.
  A run folder without its plant state is "incomplete" (409).
- **Farms from their cows.** New tracking master `trk_farms` (from the milk
  collection system's `mc_farms`): farm number, invented name, herd size, real
  village with coordinates, collection round, every second day. Read it with
  `farms` (below). About 66 farms, 32 rounds, 16 tanker loads a day.
- **Raw-milk silos.** New link types: `unloaded_into` (a whole tanker load into a
  silo lot) and `drawn_from` (milk drawn from a silo lot into a make-lot), and
  lot type `silo_lot`. `trace` follows them: the farms behind a make-lot are the
  farms whose milk was in its silo since the silo was last emptied and cleaned.
  `trace` adds the list `silo_lots`. The two old fixtures keep their direct
  tanker-to-make-lot links.
- **Pallets from put-away.** New tracking table `trk_pallets`: number
  (`P` + 6 digits), SSCC, cold-store bin, customer order, put-away time. A pallet
  keeps its number and SSCC when it is loaded (the `loaded` event and the
  `loaded_on` link are unchanged). `trace` therefore lists a lot's pallets from
  put-away, also those still in the cold store. Read them with `cold-store`.
- **ERP stock.** A goods receipt per batch at put-away (event `goods_receipt`,
  stock type unrestricted); the batch status event carries the quantity. An
  own-stock hold is still **one stock record per lot**, now from stock type
  `unrestricted` to `quality hold` (a block: to `blocked`), and it names the
  pallets it covered (`pallets` in the record and in the hold event's `detail`).
- **Sample numbers** are given at registration, in time order. The prepared
  samples changed: A is now `S-26-1159` (SL-3 blade, taken 2026-11-01T10:30),
  C is now `S-26-1164` (pack of `L263051A`, taken 2026-11-01T13:30). Both are
  still waiting for their result at 2026-11-03T15:00. Older examples below
  that show `S-26-1162` and `S-26-1157` mean these two samples.
- **Lab, deliveries, cleaning.** Reports are issued on working days in office
  hours; deliveries arrive in the customers' opening hours (first departures
  about 05:25, not 04:00); the deep clean lasts longer than the daily full clean;
  the weekly deep-clean calendar is one machine a night. Drain findings and the one
  cleared presumptive come from seeded sampling (five drain findings, one zone 2
  screen cleared by its confirmation).
- Scopes of alarms A and C at 2026-11-03T15:00 are unchanged (A 20 affected,
  4 uncertain; C 1 affected, 7 suspect).

### `farms` — effective farm master (stage 2b)

No extra input. Supports `db` and `run`. Each row: `farm_id`, `name`
(invented, made from the village), `herd_size` (cows in the herd), `village`,
`municipality`, `lat`, `lon`, `round_id`, `collection_every_days`,
`first_collection`, `valid_from`, `valid_to`, provenance and time fields, `gap`.
Recorded time, supersession and validity apply at `as_of`.

`/api/farms?as_of=2026-11-03T15:00`

```json
[{"farm_id":"F-0101","herd_size":245,"village":"Egtved","municipality":"Vejle Kommune",
  "lat":55.62,"lon":9.30,"round_id":"R07","collection_every_days":2,"gap":null}]
```

(Excerpt; values illustrative of the shape.) On fixtures A/C, which have no
farm master, the rows are the farm IDs on collection links with null herd size
and place and `gap` "No farm master in these records".

### `cold-store` — one lot's pallets in our cold store (stage 2b)

Required `lot`. Exact `twin_rules.cold_store(lot, as_of)`. Returns
`pallets_in_cold_store` (each `pallet_id`, `sscc`, `bin`, `packs`, `cases`,
`customer_gln`, `t_put_away`, `stock_type`), `pallets_loaded` (with `truck_id`
and `t_load_start`), `packs_in_cold_store`, `stock_by_type` (`unrestricted`,
`quality hold`, `blocked`), `goods_receipts`, `latest_stock_record` (the latest
hold or release, with the pallets it named) and `basis`. Recorded facts, not a
verdict. On the old fixtures pallets are known only at loading: the answer is
empty with a `gap` that says so.

`/api/cold-store?as_of=2026-11-03T15:00&lot=L263053A`

```json
{"lot_id":"L263053A","packs_in_cold_store":0,"pallets_in_cold_store":[],
 "stock_by_type":{"blocked":0,"quality hold":0,"unrestricted":0}}
```

MCP door (a) exposes both as `twin_farms` and `twin_cold_store`, with the same
inputs. Door (b) sees `trk_farms` (validity applied like equipment and parties)
and `trk_pallets` as tracking tables.

## Shared contract

Reads support `GET` and `HEAD`. Each `/api/` call requires `as_of` (except `agent-jobs`,
`procedure-docs`, `procedure-doc` and `procedure`, which take none or, for `procedure`, `run` and `as_of` together),
a valid minute story time in `YYYY-MM-DDTHH:MM` format, without a timezone.
There is no wall-clock default. Optional `db` accepts **only** these
case-sensitive labels:

| Label | File, relative to the repository |
|---|---|
| `twin` (default) | `data/twin/twin.sqlite` |
| `A` | `deck/data/records/records.sqlite` |
| `C` | `deck/data/records/records-C.sqlite` |

Alternatively, `run` selects an explicitly created run. **Never send both
`db` and `run`.** Names contain 1–48 ASCII letters/digits/underscores/hyphens,
start with a letter/digit, and cannot be Windows device names. Paths and links
are rejected. An unknown run returns 404; GET never creates it.
No SQL, table name, repeated parameter, empty value or unknown parameter is
accepted. URL-encode query values (including pallet IDs with `/`).
All calls return this envelope; `data` is the underlying answer:

```json
{"as_of":"2026-11-03T15:00","data":[],"db":"twin","synthetic":true}
```

For a run, the envelope contains `"run":"demo-A"` and the run's write
`"cursor"` instead of `"db":"twin"` (see "The cursor rule" below).

POST is accepted **only** on these six calls, with exactly these JSON fields
(no others, no `db`, nothing in the URL query):

| POST call | Fields | Does |
|---|---|---|
| `runs` | `run`, `as_of` | Creates a run copy and its ledger at `as_of` |
| `intake` | `run`, `as_of`, `email` | Registers a lab e-mail result in the run (three labelled lines, no person: the stage 5 stand-in, kept as it is) |
| `inbox` | `run`, `as_of`, `email` | Keeps a free-text lab e-mail as received; registers nothing (lane G1, see "Lane G1: the laboratory e-mail inbox") |
| `advance` | `run`, `as_of` | Steps the run's plant to `as_of` and refreshes cases |
| `actions` | `run`, `as_of`, `request_id`, `action`, `target`, `name`, `role`, optional `proposal_id`; for `confirm_match` also `sample` and `verdict` (and no `proposal_id`); for `sign_scope` also `step` and `scope_version` (and no `proposal_id`) | Writes one named-person decision record (stage 9; `confirm_match`: lane G1; `sign_scope`: a signed scope version) |
| `agent-runs` | `run`, `as_of`, `agent_run` | Stores the record of one agent run in the ledger (stage 7, see "Stage 7: agent runs") |

All read routes reject POST with 405, except `inbox`, which is both a read (GET) and a write (POST). There is no free SQL or source-table
API (the named, fixed readings of source tables are `moves`, seven tables; `lab`, four; `clean-sheets`, five; `dairy`, seven; `cold-pallets`, four; `silos`, three; `notice`, ten), notify, recall or deletion operation (in particular no call deletes a
run); stops, holds, blocks, releases and new swabs exist only as named-person
`actions` on a run.

Replies use JSON, deterministic key ordering and `Cache-Control: no-store`.
Tracking visibility is `t_recorded <= as_of`, with rows superseded by that
time removed. A time inside a record (for example a planned arrival or a
pending lab result's due time) can be later than `as_of`: it is a plan known
at that clock, not a future observation. No pagination or display-window
truncation hides records.

The sole exception to temporal row filtering is `dictionary`: it is schema
metadata, explicitly without an as-of dimension (stage 1 decision 3).
It still requires `as_of`. Reading before a lot, pallet, shipment or result
is known returns the module's empty/unknown factual state, not a clean verdict.

Errors are `{"error":"..."}`: 400 for invalid parameters (and for a static
path holding a NUL or other control character); 403 for a wrong `Host`
header or a cross-origin POST; 404 for an unknown API/run; 405 for a refused
method; 408 for a request body not received in time; 409 for conflicting run
creation/intake, a read later than the run's cursor, an incomplete run or the
run limit; 411 for missing body length; 413 for a body above 65536 bytes
(4 MB on `POST agent-runs` only); 415
for non-JSON POST; 500 for a tracking/database failure or any unexpected error.
A 500 carries a generic message only, never a file path or traceback; the
traceback goes to the server's stderr log. Errors are never replaced with an
empty answer. Static traversal, hidden or working directories, directory
listings and database downloads are denied.

Security review (15 November 2026), for every request:

- **Host check (DNS rebinding).** The `Host` header must be exactly
  `127.0.0.1:<port>` or `localhost:<port>` (case-insensitive) for the port the
  server listens on; anything else, including a missing `Host`, gets 403.
- **Cross-site API requests (16 November 2026, review L2).** A request under `/api/`
  whose `Sec-Fetch-Site` header is present and is neither `same-origin` nor `none`
  gets 403, whatever its method. Clients without the header are unchanged.
- **Frame and type headers (review L5).** Every answer, static files and errors
  included, carries `X-Frame-Options: DENY` and `X-Content-Type-Options: nosniff`.
  One exception: the file `twin-dairy.html` (the dairy in 3D) is
  answered with `X-Frame-Options: SAMEORIGIN`, because the twin page shows it
  inside its own frame. Only a page of this same origin can frame it; its
  scripts, its styles, every other file and every API answer stay `DENY`
  (group `pagedairy` checks both). The old page `twin-3d.html`, the first to
  have this exception, was deleted on 26 November 2026.
- **Socket timeout.** Every connection has a 10-second socket timeout, so one
  silent or slow client cannot hold a thread of the server for longer. The 5-second
  body-read timeout of POST still applies.
The query layer also enforces SQLite URI `mode=ro`, `query_only`, and its
tracking-table authorizer. The database work of requests is serialized (one lock,
`WORK`, around every read and every write, the encoding of the answer included)
because the existing query module keeps one process-global connection; connections
close after each call. Since 16 November 2026 each HTTP connection has its own
thread for what touches no database (waiting for the request, sending the answer,
static files), so a connection that says nothing no longer makes the others wait
(`tests/twin/stage-3/test_parallel.py`). `TWIN_TIMING=1` logs, per API request,
the milliseconds spent reading the request, waiting for the lock, working,
encoding and sending.
This is a local development server, not a production hosting service.

## Stage 5 writes and ledger

POST requests use `Content-Type: application/json`, a bounded Content-Length,
UTF-8 and unique JSON keys. Browser writes must come from this loopback origin.
Only story time is persisted. Each run has:

```text
data\runs\<run>\run.sqlite
data\runs\<run>\ledger.sqlite
```

The first is copied from the frozen normal history, then reconstructed at
the requested start clock by the same deterministic engine. Later actuals
are absent, not merely hidden by the API. The second starts with **no cases, snapshots or
holds**; its only initial data is the creation clock and write cursor.
Reads remain read-only, including `GET cases`, `scope`, `plant` and `HEAD`.

### `POST runs` — explicitly create a run

```json
{"run":"demo-A","as_of":"2026-11-03T15:00"}
```

Example `data`: `{"created":true,"cursor":"2026-11-03T15:00"}`.
Repeating the same name and creation time returns `created:false` without
writing; a different creation time returns 409. It never resets an existing run.

The start must be within the engine's first day and history end
(`2026-11-06T18:00`). Cutback is **replay, not timestamp deletion**:
validate the copied database's engine signature, clear its tables on the run
copy only, and replay normal operations to `as_of`, inclusively. This restores
unfinished source rows, the sample allocator and unconsumed event queue as well
as tracking. Deleting later tracking rows alone would leave completed source
fields and an already-consumed queue. Creation replays the warm-up history,
so it is slower than advancing an existing run. No extra checkpoint/cache is used.

New ledgers carry `plant:live-v8`. Older stage-5 run copies remain readable,
but new intake or forward advancement returns 409 and requires a fresh run; they are not silently
rewound or migrated. The frozen history and existing runs are never reset.

**Atomic creation.** A run is built in a temporary folder inside the runs
folder (`.creating-<run>`, which no run name can match), then renamed into
place. A crash therefore never leaves a run folder without its ledger. A
leftover temporary folder is reported on reads of that run as 409 "Run is
incomplete: its creation did not finish"; `POST runs` with the same name
replaces it and builds the run again. A run folder that lacks `run.sqlite` or
`ledger.sqlite`, or whose ledger has no cursor (a hand-made or pre-review
leftover), is reported as 409 "Run is incomplete" on every call, never as
"does not exist"; delete that folder by hand.

**Run limit.** At most **20** run folders may exist. Creating one more returns
409 "Run limit reached: … Delete old run folders by hand
(data/runs), then create the run again." There is deliberately
no delete call. Reopening an existing run with its creation clock still works.

### The cursor rule (every read on a run)

A run holds records only up to its persisted cursor: the clock it was created
at, or the latest clock reached by `advance` or `intake`. Run GET/HEAD never
steps the plant. Every answer on a run, read or write, carries the run's
`"cursor"` in its envelope. A read with `as_of` **later** than the cursor is
refused with **409** "This run has only been generated up to <cursor>. Advance
it first (POST advance), or read at or before that time." (before the review,
such a read returned partial data that looked complete). Reads at or before
the cursor (rewind) are answered as before. MCP door (a) and door (b) apply
the same rule to `run` (tool error with `"status":409`). The twin's screen and
the helper POST `advance` to their clock before reading, so they are not
refused.

### `samples` — pending samples

No extra input. Supports history/fixture `db` reads as well as `run`.
Returns visible taken samples with **no visible result**, not future samples
or samples whose visible result is negative. Fields use the existing named
LIMS sample reading:

```json
{"sample_id":"S-26-1162","sample_type":"environmental swab","equipment":"SL-3","lot_id":"L263053A","site":"blade","zone":1,"programme":"routine","t_taken":"2026-11-01T10:30","t_registered":"2026-11-01T10:40","results":[],"latest_result":null,"result_recorded":false}
```

Other fields include source provenance, context, linked cleaning and the
visible sample submission under `sent`.

### `POST intake` — strict labelled e-mail stand-in

```json
{"run":"demo-A","as_of":"2026-11-03T15:00","email":"Sample: S-26-1162\nResult: detected\nReport: Synthetic lab report: Listeria monocytogenes detected."}
```

Exactly three case-sensitive labelled lines: `Sample: S-YY-NNNN`, `Result:
detected` or `Result: not_detected`, and `Report: nonempty single-line text`.
LF and CRLF, and one optional trailing newline, are accepted. Additional
labels, duplicate labels, control characters, empty report text and e-mails
above 16000 characters are rejected. The result label controls the structured
result; the report is preserved as supplied text, not semantically interpreted.
This is a deterministic parser, **not an agent**.

The plant first steps to `as_of`; the sample must still be pending there and
intake cannot precede the run write cursor. Equipment, site, zone and lot are matched from its visible sample
record, never trusted from the e-mail. The inbox in the run stores the raw
e-mail, parsed result, report text and story receipt time. The lab source and
tracking evidence receive the result with that clock as `t_recorded`.
Every ordinary report version for this sample is removed from this run's lab
source and tracking, and queued lab-result writes for the sample are removed.
Thus its later normal negative never replaces the helper's report. Other
samples, other runs and every frozen database are unchanged.

A positive product-contact/pack result opens a ledger case; a drain positive
is a finding without a case/hold; a negative opens nothing. A case stores the
computed scope and full trace. The union of affected, uncertain and suspect
lots is checked for **recorded own cold-store stock**: visible put-away packs
minus recorded loading/stock-out. Unknown/open-run quantities are not invented.
For each eligible **lot**, exactly one `erp_stock_status` hold is written per
run, with its tracking projections and ledger provenance, marked
`awaiting confirmation by a person`. It is not one action per pallet.
The server writes these two kinds of record (the lab result, the hold) as source
rows only; their tracking rows are the engine's projection of them, made in the
same transaction (`twin_run._project`). The hold's event is therefore an
ordinary stock-status event (`status:"done"`, no `location_id`; `detail` holds
the pallets) and its evidence carries `set_by` and the `reason` text above; the
case, the confirmation state and the stock basis are in the ledger (`cases`),
not in tracking. Since 16 November 2026 a read at the clock of an intake gives
the same answer before and after the run advances
(`tests/twin/asof/test_asof_stable.py`).
The same lot shared by multiple cases does not get duplicate ERP holds.
In stage 8 the plant respects these holds at loading and dispatch.
Nothing else is acted on: no production stop, release, confirmation or notice.

Example `data` excerpt:

```json
{"classification":"alarm","sample_id":"S-26-1162","duplicate":false,"cursor":"2026-11-03T15:00","advanced":true,"cases":[],"holds":[]}
```

The arrays above are schema placeholders; a real positive alarm response
includes its case and eligible holds. Identical sample/e-mail/receipt-clock
retry returns `duplicate:true` without any write. Any changed report for an
already reported sample returns 409; this stage has no correction operation.

Prepared A uses `S-26-1162` (SL-3, blade, zone 1); prepared C uses `S-26-1157`
(since stage 2b: `S-26-1159` and `S-26-1164`; see the stage 2b section)
(finished pack, `L263051A`). Both are pending at `2026-11-03T15:00`.

### `POST advance` — step the plant, then refresh case scope and holds

```json
{"run":"demo-A","as_of":"2026-11-03T15:02"}
```

For a forward clock, runs the engine through all due operations, inclusively,
on the run copy, then recomputes open run-intake cases through the normal
as-of rule, attaches a new full scope/trace snapshot, and adds a hold for any
newly eligible cold-store lot. Existing lot holds are neither duplicated nor
released. Returns `data:{advanced:true,cursor,cases,holds}`.
At or before the persisted cursor, returns `advanced:false`, the current
cursor, and ledger readings as of the requested clock **without any write**.
This makes clock rewind and repeat replay safe. Source operations, queue,
tracking, case snapshots, holds and cursor commit atomically across the run
and attached ledger; failure rolls them all back. The target must not exceed
the history end. No-action live advancement reproduces the built history
row for row (apart from the empty run-only inbox table).

Stage 9: while a run has a case, a forward advance also stops at every
cold-store put-away and every new day inside the jump, and refreshes the case
there. A lot the rule lists is therefore held the moment it enters the cold
store, whatever the step size (before stage 9, a lot finishing inside a long
jump could ship before the refresh). Without a case, the plant is stepped in
one go as before. Already-held lots remain blocked regardless of step size.
No hold is applied retroactively to pallets that departed before it was recorded.

Dispatch checks visible mock-ERP holds at loading and again at departure,
including holds entered after the day's work was scheduled. Blocked lot rows
are removed from the planned cargo, without repacking the remaining pallets:
their pallet, trip and delivery-line identifiers and scheduled times remain
the normal-history ones. Mixed trips carry only the remaining lots; delivery
quantities and POD case counts reflect that cargo. A trip with no remaining
cargo does not depart or create a delivery/POD. Booked mixed-trip arrival and
unloading times are retained; this stage does not optimize routes or reload
held stock later. The hold is lot-level: individual pallet records still
appear only at dispatch, not while stock waits in the cold store.

At **15:00→15:02** A has 20 affected + 4 uncertain lots at both clocks:
there is no new lot start. A legitimate pending-sample **14:54→14:56** intake
and advance grows the scope from 23 to 24 nonclear lots (19 + 4 to 20 + 4),
adding affected `L263075B`, whose run starts at 14:55 (uncertain before the
review fixes; figures rerun on 15 November 2026 after them). These are distinct checks; growth is
not fabricated from quantity estimates.

### `cases` — persisted as-of ledger, requires `run`

`/api/cases?run=demo-A&as_of=2026-11-03T15:02`

Returns `data:{cases:[...],holds:[...]}`. Each case contains:
`case_id`, `sample_id`, `trigger_id` (alias), `opened_at`, `t_recorded`
(alias), `snapshot_at`, `scope`, `trace`, `holds`.
The snapshot is the latest **persisted** snapshot at or before the requested
clock. GET never recomputes/persists a snapshot or places a hold; use explicit
POST advance before forward replay reads. Before a case opens it is absent.
Each hold contains `lot_id`, `hold_id`, `case_id`, `packs`, `placed_at`,
`t_recorded` (alias), `status:"hold"`, and
`confirmation:"awaiting confirmation by a person"`.
Top-level `holds` is the run's as-of hold ledger; a case's holds are those
attached to that snapshot's scoped lots.

### `parties` / `customers` — effective customer master

Returns the visible `trk_parties` customer master. `customers` is an alias.
Each row has `gln`, `name`, `kind`, `town`, `country`, `valid_from`,
`valid_to`, the usual source/provenance and time fields, and `gap`.
Recorded time, source-scoped supersession and inclusive/exclusive validity
all apply at `as_of`. Overlapping visible versions are an error.

The engine projects this table from the mock ERP customer master. The
source has no country; that field remains null rather than being inferred.
The importer has no recorded town. Names and the three recorded towns
are shown; the screen explicitly says "town not recorded" for the importer.

Supports `db` and `run`. On fixtures A/C, which have no `trk_parties`,
returns the visible delivery customer numbers with null metadata and an
explicit "name is not in these records" explanation. The source
`erp_customers` remains blocked by the query authorizer in all databases.

## Calls

The following paths all start with `/api/`. Inputs below are in addition to
`as_of` and optional `db` or `run`. Examples of large answers are **excerpts** of the
`data` member, with the shown keys unchanged, not complete response schemas.
Full unabridged examples are saved by the stage 3 checks (group `reads`) in
`tests/_out/reads/examples.json`.

### `results` — lab evidence

Optional `sample`: sample ID or report ID. With it, delegates to
`query_records.lims_results`; without it, returns all visible swab and product
result evidence through `_visible`. Negative results are included. Submitted
samples without a result are not result rows.

`/api/results?as_of=2026-11-03T15:00&sample=S-26-1157`

Example `data`: `[]` (this sample is still waiting in the normal history).

### `alarms` — alarms and findings

No extra input. `twin_rules.alarms_read(as_of)`: the exact `twin_rules.detect(as_of)` answer, including the evidence,
and on each finding a `follow_up` (21 November 2026).
Includes drain findings, not just alarms. Negative results are omitted.
A cleared presumptive stops appearing once its clearing result is visible.

A finding's `follow_up`: `proposal` ("? Proposed by rule: re-clean the site and take a new swab of it and of the
sites around it. A person decides. No case and no hold."), `state` (`open`; `re-swabbed: not detected`;
`re-swabbed: detected again; raise it to the QA manager`), and `reswab` (the latest swab of the same machine and
site taken after the finding: sample, taken, recorded, stage; or null). From the records only: no case, hold,
scope or decision is made for a finding (EM-01 §2.3).

`/api/alarms?db=A&as_of=2026-11-03T15:35`

Example item excerpt:

```json
{"classification":"alarm","equipment":"SL-3","kind":"swab_result",
 "product_contact":true,"zone":1,"zone_missing":false,
 "contact_basis":["zone 1","equipment master: SL-3 is a slicer machine, site blade"],"notes":[]}
```

Review fixes (15 November 2026): product contact is decided from the zone
(normalised, so `1` and `"1"` are equal) and from the equipment master (a
slicer or grater) with the site (frame, control panel, underside of infeed
belt and motor housing do not touch the product). A product-contact machine
site with no zone recorded is an alarm (safe side): `zone_missing` is true and
`notes` says so in plain words. A recorded zone that conflicts with the master
is also an alarm, with a note.

### `scope` — deterministic scope for one trigger

Required `trigger`: sample ID or report ID returned by `alarms`. Exact
`twin_rules.scope(trigger, as_of)` answer. The rule revalidates the trigger
at the requested clock; unknown, invisible or cleared triggers give an empty
scope. No automatic choice of alarm and no action is taken.

`/api/scope?db=A&as_of=2026-11-03T15:35&trigger=S-26-1153`

Example `data` excerpt for this fixture and clock:

```json
{"counts":{"affected":20,"clear":976,"suspect":0,"uncertain":4},"phase":"machine",
 "layout_source":"assumptions.json fallback: this old fixture has no equipment master; only the plant layout is read from it",
 "narrowing_available":[],"clearance_available":[]}
```

Affected, uncertain, suspect and clear remain separate. Accepted stage 1
differences from the frozen simulator are retained, not patched in the API.

Review fixes (15 November 2026; before them this example read 16 affected
and 8 uncertain). Fields added to the answer, none removed:

| Field | Meaning |
|---|---|
| `windows[].from` | End of the last verified deep clean completed before the sample was taken (swab) or before the named pack lot's run started (pack); `cutoff` is that moment, `from_basis` says it in words. Verification is fixed as known at the trigger's first report time. |
| `windows[].to` | `as_of`, or the earliest production hold on the machine, its line or its hall that is effective at or after the first report and not lifted. A hold is lifted when its tracking row is superseded with a status other than `stopped`, when its `detail.t_lifted` is visible, or by a visible `production_hold_lifted` / `production_resumed` event whose `ref_id` is the hold. Old fixtures keep their run-end bound. |
| `grater_windows` | Per grater line: from the first grated lot whose offcut sheet names an affected lot, to the grater's next verified clean (or open to `as_of`). Every lot grated on it in that span is affected, whatever its own sheet says. A clean verified only after the first report ends the window when its verification became known; ending it at the clean is offered in `narrowing_available`. |
| `uncertainty_windows` | Grated lots with a missing offcut sheet made at or after the affected window start. Upper bound: open to `as_of`, or the window end plus `offcut_max_keep_hours` when the equipment master records it (optional column). `basis` says which. |
| `named_pack_offcut_bound` | For a positive grated pack with no offcut sheet: the feeding lines and the period whose lots are uncertain (lower bound open unless a keeping time is recorded). With a sheet, the named source lots are suspect. |
| `narrowing_available` | Narrowing that later evidence would allow (a clean verified after the first report): the clean, its evidence, the lots that would be cleared or regrouped. Never applied; a person decides. |
| `clearance_available` | Pack alarm: suspect lots whose every linked follow-up sample (their machines, lines or the lot) is back negative. Never applied; the lots stay suspect until a person clears them. |
| `under_review` | Clear lots made on an alarm-window machine before the window, that is before its last verified deep clean (21 November 2026). Counted with the clear lots and not signed; their `why` says "under review by the QA manager": not tied by the records, not cleared by evidence (SC-01 §5.4). |
| `layout_source` | `trk_equipment` (equipment master) or the `assumptions.json` fallback of the two old fixtures. |

A verified clean is tested exactly: clean type `deep`, completed, signed, all
steps signed; pre-start checks with the exact recorded values covering both the
visual check and the surface hygiene test; check swabs taken after the clean at
every required site (slicer: blade, infeed belt, outfeed chute; grater: drum,
infeed belt, outfeed chute), each an exact negative with an explicit
`listeria_spp` of `not_detected` (a missing field is not a negative). An
equipment master that exists but has no row visible at `as_of` is an error.

### `trace` — whole chain for selected lots

Required `lots`: one lot or comma-separated lot IDs. Exact
`twin_rules.trace(lots, as_of)` answer; duplicates and input order do not change
it. Upstream farms and downstream customers and pallets are separate lists.
This is a trace, not an instruction to recall linked lots.

`/api/trace?as_of=2026-11-03T15:00&lots=L263051A`

Since stage 2b the answer also has `silo_lots`; `pallets` lists pallets from
put-away; farms come through the silo records (`drawn_from`, `unloaded_into`).

Example `data` excerpt:

```json
{"as_of":"2026-11-03T15:00","lots":["L263051A"]}
```

### `lot-status` — factual stored status

Required `lot`. Exact `query_records.lot_status(lot, as_of)` answer: batch
status, stock, recorded decisions and downstream lines. This is not the
rule's affected/uncertain classification and writes no hold.

`/api/lot-status?as_of=2026-11-03T15:00&lot=L263051A`

Example `data` excerpt:

```json
{"as_of":"2026-11-03T15:00","lot_id":"L263051A"}
```

### `events` — visible events in an inclusive story-time interval

Required `from`, `to`: valid minute story times, `from <= to`.
Optional `subject`: exact subject ID. Reads `_visible("trk_events", ...)`,
filtered by `t_event` inclusively; `as_of` independently limits recorded
knowledge. Sorting uses canonical row content, not database row order.

`/api/events?as_of=2026-11-01T10:00&from=2026-11-02T00:00&to=2026-11-02T23:59`

Example `data`: `[]` (no later observations are revealed).

### `pallet` — last recorded chain for a pallet

Required `pallet`: exact pallet ID. Returns `pallet_id`, `as_of`, `pallets`,
`transport`, `deliveries`. Visible `on_pallet` links identify the lot, then
`wms_pallets`, `tms_shipment` and matching `erp_deliveries` provide evidence.
No inferred GPS, route interpolation or position beyond the customer's door.
Pallets are not individually recorded before despatch in the existing model.

`/api/pallet?as_of=2026-11-01T10:00&pallet=TR-26306-e-01%2FP01`

Example `data`:

```json
{"as_of":"2026-11-01T10:00","deliveries":[],"pallet_id":"TR-26306-e-01/P01","pallets":[],"transport":[]}
```

### `truck` — recorded shipment state

Required `truck`: trip/shipment ID (for example `TR-26306-e-01`), **not**
a reusable vehicle registration. Exact `query_records.tms_shipment` answer:
departure, arrival, unloading, POD, temperatures and their source events.
This model has no truck GPS table. The answer is the trip's recorded state
and timestamps, not a measured physical coordinate.

`/api/truck?as_of=2026-11-01T10:00&truck=TR-26306-e-01`

Example `data` excerpt:

```json
{"shipment_id":"TR-26306-e-01","state":"not departed","t_arrive":null,"t_depart":null}
```

### `dictionary` — tracking schema metadata

No extra input. Sorted, unmodified `trk_dictionary` rows read through the
query layer's authorized, read-only connection. No source-system schema is
exposed. `as_of` is required but does not filter metadata.

`/api/dictionary?as_of=2026-11-03T15:00`

Example item:

```json
{"column_name":"row_id","example":"1","filled_from":"assigned by the sync, in recorded-time order","meaning":"Surrogate key","table_name":"trk_lots","value":null}
```

### `plant` — visible plant facts for the stage 4 screen

No extra input. `/api/plant?db=twin&as_of=2026-11-03T15:00`
uses the same envelope, validation and read-only database selection as the
nine original calls. It adds no selector, write, scope, simulation or display
window. All history visible at the requested clock is returned.

The `data` object has this shape (empty arrays below illustrate the schema,
not the answer at the example clock):

```json
{
  "lots": [],
  "equipment": [],
  "tankers": {"runs": [], "pickups": []},
  "make_lots": [],
  "stock": [],
  "shipments": [],
  "deliveries": [],
  "events": [],
  "gaps": []
}
```

- `lots` groups visible pack-lot records and run events by `lot_id`. A run
  start makes the group visible even before the finished lot record exists.
  `make_lots` uses exactly the same shape for make lots:

  ```json
  {
    "lot_id": "L263071B",
    "lot": null,
    "run_start": [],
    "run_end": [],
    "stops": [],
    "progress": {
      "qty": null,
      "unit": null,
      "basis": "unknown",
      "reason": "No completed quantity or production rate is recorded at this clock."
    }
  }
  ```

  `lot` is the latest visible `trk_lots` row for that ID, or `null`.
  `run_start`, `run_end` and `stops` contain unmodified visible `trk_events`
  rows, including source IDs, event/recorded times, status and detail. Stop
  start/end observations are separate rows; a later stop end is not exposed
  on rewind. `progress` reports a visible, already-ended `run_end` quantity
  with `basis: "recorded"` and its recorded unit. Otherwise it stays null
  with `basis: "unknown"`. The current tracking contract records **no
  production rate**, so no in-flight quantity, percentage or inferred rate
  is returned, even after a later request has seen the completion.
- `equipment` contains effective visible `trk_equipment` rows. The
  `offcut_feeders` field retains its recorded JSON string. This newer table
  is read through the authorized query-layer connection with the same
  supersession rule, plus `valid_from <= as_of < valid_to` (null end is open).
  Fixtures A/C have no such table: they return `[]` and an explicit gap,
  never a generator/assumptions fallback.
- `tankers.runs` contains visible `trk_lots` rows of type `tanker_run`.
  `tankers.pickups` contains visible `collected_from` `trk_links` rows:
  `from_id` is the farm, `to_id` the collection run, `qty` the recorded
  pickup volume. A pickup may be visible before the run's intake record;
  it remains present even when no corresponding run row is visible yet.
  Intake totals are not known before recording. There is no route, GPS,
  scheduled return, vehicle registration or progress invented from IDs.
- `stock` contains visible `stock_in`, `stock_out`, `hold` and `release`
  event rows, **not** a precomputed current balance.
- `shipments` contains visible events with `subject_type: "shipment"`
  (departed, arrived, unloaded, POD). `deliveries` contains raw visible
  `trk_deliveries` lines, including customer GLN, channel, packs and trip ID.
  Delivery/despatch observations are also available in `events`.
- `events` contains visible `trk_events` rows with subject type `pack_lot`,
  `delivery` or `shipment`, plus any `production_hold` event. Pack run and
  stock events are retained here as well as in their grouped lists so the
  adapter can join operational facts directly. Make-run events remain in
  `make_lots`. Other evidence, genealogy and individual pallet records are
  deliberately omitted to avoid sending the whole database on every clock
  tick; use the existing named `results`, `scope`, `trace`, `pallet`, `truck`
  and `events` readings on demand. These are fixed named fact categories,
  not a display-window filter: no older lot or nonclear lot is hidden.
- `gaps` is a list of plain-English limitations. It includes unknown running
  quantities, missing collection position/route, and no observations beyond
  the customer's door.

Raw rows follow the query layer's representation: `row_id` is omitted,
`detail` JSON is decoded, other fields and provenance are preserved. Lists
are deterministic. Planned future timestamps inside a visible row remain
plans, not measured events. No customer coordinate or name, farm coordinate,
barcode, shelf-life, selling rule or inferred end-consumer position is added.
The screen must not turn a missing quantity into zero or a missing equipment
master into a factual equipment record.

## Stage 6: local stdio MCP, two reading doors

`backend\twin\twin_mcp.py` uses the installed **mcp 1.26.0** SDK. Nothing was
installed. It opens no HTTP port and makes no HTTP requests. It calls
`twin_server.answer` directly for named reads; that dispatcher calls the
same `twin_rules`, `query_records` and named screen readers described above.
Do not run the HTTP server just to use MCP.

Register it in an MCP client's stdio-server configuration. For clients using
the common `mcpServers` container, merge this entry into their configuration
(do not replace other servers):

```json
{
  "mcpServers": {
    "dairy-twin": {
      "command": "<path-to-python>\\python.exe",
      "args": [
        "-B",
        "<repository>\\backend\\twin\\twin_mcp.py"
      ]
    }
  }
}
```

Use the Python executable where `mcp` is already installed. No keys,
environment variables, working-directory setting or cloud resource is
needed. Clients with a different configuration container use the same
command/arguments and **stdio** transport. This is a registration example,
not a change to any client configuration. Closing stdin stops the server.
Stdout contains MCP JSON-RPC only; diagnostics go to stderr.

Every tool but `twin_procedure` (the controlled documents, which are not records of a run: it takes no `run`, `db` or `as_of`) requires `as_of` and accepts either `db` (`twin`, `A`, `C`;
default `twin`) or an existing `run`, never both. Tool input schemas reject
unknown fields and wrong types. The API's clock/run/path checks also apply.
Calls are serialized around the query layer's process-global connection.
No intake, advance, run-creation, confirmation or other write tool exists.

### Door (a): named readings

The original 14 tools are `twin_results`, `twin_alarms`, `twin_scope`, `twin_trace`,
`twin_lot_status`, `twin_events`, `twin_pallet`, `twin_truck`,
`twin_dictionary`, `twin_plant`, `twin_samples`, `twin_cases`,
`twin_parties` and its alias `twin_customers`. Each takes exactly its API
read's fields (including string `lots` and `from`/`to`, not renamed fields).
`twin_cases` requires `run`.

Door (a) has one tool for every read in the API's allow-list
(`twin_server.INPUTS`); the door's test compares the two lists:

| Tool | API read | Own inputs (besides `as_of` and `db` or `run`) |
|---|---|---|
| `twin_results` | `results` | optional `sample` |
| `twin_alarms` | `alarms` | |
| `twin_scope` | `scope` | `trigger`; optional `brief` (`"1"`) |
| `twin_trace` | `trace` | `lots` |
| `twin_lot_status` | `lot-status` | `lot` |
| `twin_events` | `events` | `from`, `to`; optional `subject` |
| `twin_cleans` | `cleans` | `equipment`, `from`, `to` |
| `twin_pallet` | `pallet` | `pallet` |
| `twin_truck` | `truck` | `truck` |
| `twin_dictionary` | `dictionary` | |
| `twin_plant` | `plant` | optional `window_days` |
| `twin_moves` | `moves` | optional `days` |
| `twin_lab` | `lab` | optional `days` |
| `twin_clean_sheets` | `clean-sheets` | optional `days` (at most `"31"`) |
| `twin_dairy` | `dairy` | optional `days` |
| `twin_assumptions` | `assumptions` | |
| `twin_samples` | `samples` | |
| `twin_cases` | `cases` | `run` required |
| `twin_customers`, `twin_parties` | `customers`, `parties` | |
| `twin_farms` | `farms` | |
| `twin_cold_store` | `cold-store` | `lot` |
| `twin_cold_pallets` | `cold-pallets` | |
| `twin_silos` | `silos` | optional `days`, `silo_lot` (not given to the agents) |
| `twin_proposals`, `twin_decisions` | `proposals`, `decisions` | `run` required |
| `twin_notice` | `notice` | optional `lots` (at most 400 lot IDs) |
| `twin_inbox` | `inbox` | `run` required (lane G1) |
| `twin_procedure` | none: not a read of the server | `doc`, `section` (optional, `section` only with `doc`); no `as_of`, `db` or `run` |

`days` and `window_days` are text, as in the API's query string (`"2"`, not
`2`), a whole number from 1 to 999. `twin_moves` and `twin_lab` (added 16
November 2026, after the merge of the page work) answer exactly as `moves` and
`lab` do. Both hold only what was recorded at or before `as_of`, on the built
history (`db`) as on a run (`twin_moves` since lane w1, 16 November 2026: until
then it returned the `as_of` day whole). In `twin_moves` a time later than
`as_of` is always named: `planned` on a truck, `calculated` on a tanker run
(see the `moves` section). The record of agent runs
(`agent-runs`) is not a tool.

The door's tool `twin_procedure` is not a read of the server: a document is not
a record of a run, so it takes **no `run`, `db` or `as_of`** and always reads the current master through
`twin_procedures`. Its answer carries the document's version and hash, and the harness keeps the answer in the agent
run's record, so a replay shows which text applied. Never a whole document.

Refusals (`isError: true`, `{"synthetic": true, "error": <sentence>}`), checked before anything is opened; a refused value
is never repeated:

- `twin_procedure takes only doc and section, no run, db or as_of: a document is not a record of the run.`
- `doc must be a document number: two capital letters, a hyphen and two digits, for example RP-01. twin_procedure with no argument lists the documents.`
- `section must be a section number, for example 4 or 4.3. twin_procedure with doc alone lists that document's sections.`
- `section needs doc: give the document number too, for example doc RP-01.`
- `There is no document XX-99. The documents are AP-01, EM-01, HR-01, IM-01, NT-01, RP-01, SC-01, TR-01.`
- `RP-01 has no section 4.12; its sections under 4 are 4, 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 4.9.` (or `…; its sections are 1, 2, 3, 4, 5, 6, 7.` for an unknown top section)
- `The cooperative's procedures cannot be read now.` (folder missing or a master that does not parse; the detail goes to the door's log once)

**Who has it:** it is in `harness.DOOR_A_TOOLS`, but **only the chat agent's tool list** (`agents/twin_agents/chat.py`
`TOOLS`) has it; Lot Scoping, Root-Cause, Quality Signal, Regulatory Notification and Recall Coordination do not.

Successful results contain the **identical API envelope**, in both MCP
`structuredContent` and JSON text `content`. For example:

```json
{"name":"twin_scope","arguments":{"db":"A","as_of":"2026-11-03T15:35","trigger":"S-26-1153"}}
```

`twin_scope` accepts only a recorded trigger ID and computes membership
itself. There is no input for a proposed lot list, SQL result or action.
Its rule revalidates the trigger against visible lab evidence.

### Door (b): exploratory SELECT and its described model

`twin_model` returns actual tracking tables and column types, with the
unmodified descriptions/examples/source mappings from `trk_dictionary`
attached to each table and column. Empty descriptions explicitly mean
undocumented, not guessed. It also describes time filtering, allowed SQL
functions and limits. Fixtures lack the newer equipment/parties tables;
the model does not invent them. Dictionary metadata is timeless, as above.

`twin_select` takes `sql` and optional integer `limit` (default **100**,
range **1-1000**), in addition to the shared selector and clock:

```json
{"name":"twin_select","arguments":{"db":"A","as_of":"2026-11-03T15:35","sql":"SELECT customer_gln,sum(packs) AS packs FROM trk_deliveries GROUP BY customer_gln ORDER BY customer_gln","limit":10}}
```

Both tools wrap **every success and tool error** with `"mark":"not checked"`.
SELECT results use `data:{columns,rows,limit,truncated,values_cut,answer_cut}`;
rows are arrays in column order. This avoids silently losing duplicate column
names. A bounded extra row determines `truncated`; there is no invented total
count. `values_cut` counts text values cut to 4 KB; `answer_cut` is null, or a
plain message when the answer stopped at its byte limit (then `truncated` is
true too). On a `run`, the envelope also carries the run's `cursor`.

The server first copies visible tracking rows through the query layer's
read-only connection into a disposable in-memory SQLite database. It applies
`t_recorded <= as_of`, source-scoped supersession, and effective validity
for equipment/parties **before** executing caller SQL. Future observations,
source tables, ledger tables, filesystem data and SQLite schema tables
are absent or denied. Planned future fields inside already-visible rows
remain known plans. Dictionary metadata is the timeless exception.
Unlike named readers, raw SQL retains `row_id` and JSON text fields.

Only one statement starting with `SELECT` is supported: joins, subqueries,
aggregations and unions work.

**Accepted:** one `SELECT` over `trk_` tables, with joins, subqueries,
aggregates, `UNION`, `ORDER BY`, `LIMIT`, literal values and the allowlisted
functions. Quoted text may contain any character (`'--;?'` is plain data).

**Refused** (tool error, nothing executed): anything not starting with
`SELECT` (`WITH`, `EXPLAIN`, a leading comment); comments `--` and `/* */`
anywhere outside quoted text; parameter markers `?`, `?1`, `:name`, `@name`,
`$name` (and `#`) outside quoted text; semicolons anywhere outside quoted text,
**including a trailing one** (accepted before the review); unclosed quotes;
PRAGMAs, ATTACH, writes, extensions, non-tracking or schema tables and
functions outside the allowlist (SQLite authorizer); `query_only` is on.

The caller's statement runs **as sent**, never wrapped in server SQL: the row
limit is enforced by fetching at most `limit + 1` rows and stopping, so
`LIMIT -1` or an attempt to close a wrapper cannot lift it.

**Limits** (security review, 15 November 2026):

| Bound | Value | When exceeded |
|---|---|---|
| Input SQL | 16000 characters | refused (input schema) |
| Result columns | 50 | refused before any row is built |
| Any value SQLite builds | 100000 bytes | refused: "A value is too long" |
| Each output text value | 4096 bytes (UTF-8) | cut, ending `[value cut: 4096 of N bytes shown]` |
| Whole answer (rows) | 262144 bytes (256 KB) | rows stop; `answer_cut` says so |
| Rows | `limit` (default 100, at most 1000) | `truncated: true` |
| Work | 10 million VM instructions | refused: "Query stopped: over the instruction budget…" |
| Time | 10 seconds wall clock (progress handler) | refused: "…or the 10-second time limit" |
| SQLite heap during the query | 512 MB | refused: "over the memory limit" |
| Expression depth | 100 | refused |

BLOB and non-finite output values fail explicitly; use `hex()` for binary
output. Use an explicit `ORDER BY` to choose a meaningful limited subset.

An unchecked wrapper or `lots` override sent to `twin_scope` is refused.
There is no action tool to receive it. A caller can still copy an identifier
out of any text; MCP cannot prove the provenance of retyped strings.
Even then, scope re-reads recorded evidence and never accepts caller verdicts.
These are deterministic interface boundaries, not a claim of model safety
or a prompt-injection evaluation. No model or twin agent runs in stage 6.

Tool failures set MCP `isError:true` and return `{"synthetic":true,"error":"..."}`,
plus the door-(b) mark where applicable, and `"status"` (the HTTP status the
API would give, for example 404 or 409) for API refusals. The message is short
(at most 300 characters) and never contains a file path: refusals keep their
own text, SQLite errors become "SQL failed: <reason>" with any path replaced by
`<path>`, and unexpected errors become "Read failed; see the server log."
Details and tracebacks go to the MCP server's stderr. Failures are not
replaced with empty or success-shaped records. Named payloads remain unpaginated,
matching the API; this local interface is not a production multi-user service.

Run the dependency-free subprocess client from the repository root:

```powershell
python -B tests\twin\stage-6\mcp_client.py
python -B tests\twin\stage-6\test_mcp.py
```

The client uses only Python's standard library. It starts the MCP server,
initializes JSON-RPC, lists/calls tools and closes stdin; it runs no model,
agent or HTTP server.

## Stage 9: named human decisions (no agents)

`POST /api/actions` is available on an existing live **run only**. It accepts
JSON with exactly `run`, `as_of`, `request_id`, `action`, `target`, `name`,
`role`, and optionally `proposal_id`. `as_of` must equal the current run
cursor: rewind is read-only, and action calls do not advance the clock.
Names and roles must be nonempty text. They are entered declarations, not
authenticated identities. All records and people in this demo are synthetic.

```json
{
  "run": "demo-stage9",
  "as_of": "2026-11-03T15:00",
  "request_id": "confirm-stop-1",
  "action": "stop",
  "target": "HALL-A",
  "name": "Alex Example",
  "role": "QA director"
}
```

| Action | Target | Exactly one new system record |
|---|---|---|
| `confirm-hold` | Lot with a current own-stock hold | `erp_stock_status`, `hold` |
| `lift-hold` | Lot with a current hold | `erp_stock_status`, `released` |
| `block` | Visible packing lot | `erp_stock_status`, `blocked` |
| `stop` | Recorded `LN-N` or `HALL-A` / `HALL-B` | `mes_production_holds` |
| `release` | Visible packing lot | `erp_stock_status`, `released` |
| `swab` | Recorded packing machine (`SL-N` / `GR-5`) | `lims_samples`, follow-up, waiting |

Each source record carries the person's name and role together in its existing
person/role field, plus the story time. A ledger decision retains the separate
name and role, action, target, time and exact source reference. The normal sync
projects the source record into tracking. Engine state, queue maintenance and
the rule's case refresh are not additional human action records.
Automatic own-stock holds remain stage 5's explicit exception.

The response envelope contains `data.duplicate` and `data.decision`, including
`request_id`, `proposal_id`, `action`, `target`, `name`, `role`, `decided_at`,
`source_table` and `source_record_id`. A byte-equivalent semantic retry with
the same request ID returns the original decision and writes nothing. A retry
of a proposal with a different request ID also returns its original decision
when all other inputs match. Conflicting reuse returns 409. Invalid, stale,
future or rewound confirmations are refused. Run and ledger writes are atomic.

Both `release` and `lift-hold` are refused with 409 when **any current case's**
rule scope lists that lot as affected, or a visible sample that has not fully
come back (no result yet, or only a presumptive screen still waiting for its
confirmation test) is linked to the lot. Linked means (decided at the
security review, 15 November 2026):

- the sample was taken **from the lot itself** (its lot ID), whatever its time; or
- it was taken on a **machine or line the lot ran on** (its slicer or grater,
  its line) **within the lot's cleaning cycle**: at or after the end of the
  last verified clean of that machine before the lot's run started, and at or
  before the end of the next verified clean after the run ended. The cycle is
  open-ended while there is no such clean yet, or while the run is still going.
  A line's cycle is that of its machine. "Verified" is `twin_rules`' exact
  test (deep clean, both pre-start checks, negative check swabs at every
  required site), as visible at the decision clock.

A waiting swab taken after the next verified clean (for example a new
follow-up swab of the same slicer days later) no longer blocks older lots;
before the review, any waiting sample on the lot's machine or line blocked it
with no time limit. The 409 message lists the blocking sample IDs.
A negative product result alone never
changes the scope rule. A new swab has no invented result or automatic result
queue; it appears in the helper's existing waiting list and can be reported
through the same intake endpoint.

### Proposals and decisions: read-only ledger calls

`GET /api/proposals?run=...&as_of=...` returns current, unconfirmed proposals:
`proposal_id`, `case_id`, `action`, `target`, `proposed_at`, `retired_at`,
`reason`. `retired_at` is always `null` in this answer: a proposal retired at or
before the clock is not listed, and a retirement written later is a later fact,
not shown at an earlier clock (as-of rule, 16 November 2026). Case refresh proposes a stop of the alarm machine's line (the
smallest stop that ends the affected window; a hall stop stays available as a
separate decision), blocking
nonclear lots not already held, confirmation of automatic holds, and a
follow-up swab. Superseded proposals retire; confirmed proposals disappear
from the waiting list. A proposal is **not a system record** and has no plant
effect. It is labelled **proposed by rule**, never by an agent.

`GET /api/decisions?run=...&as_of=...` returns named decisions visible at that
clock. Rewinding hides later proposals/decisions; GET and HEAD never write.
Every row also has `step`, `scope_version` and `in_force`: null except for
`sign_scope` rows, which also carry `lots_signed` and, when not in force,
`not_in_force_because` (see "`POST actions`, action `sign_scope`" below).
Every row also has `channel` and `signed_in_as`: through which door it came, `page` and null for the page and for
every row of before (wave 5b, at the end of this file).
These reads require `run`, reject `db` selection without a run, and are also
available as `twin_proposals` and `twin_decisions` through MCP door (a).
MCP remains entirely read-only: there is no confirmation or other write tool.

The screen's alarm panel has a Confirm button per proposal. A dialog requires
the person's name and role before POST. It also exposes the six explicit
actions for decisions not in the proposal list. The persistent legend uses
three different borders and symbols, distinguishable without colour:
`= Calculated by rule`, `? Proposed by rule now; by an agent later`,
`! Decided by a person`. Times are displayed as `3 Nov 15:00`.

The plant reads confirmed stops and latest stock status. A stopped line/hall
does not pack after the stop time; its running lots end there. Held or blocked
stock does not load or depart. Released, previously held stock is eligible
for the next ordinary departure, without duplicating already dispatched
pallets. Production does not restart on a stock release. No customer,
authority, withdrawal or public recall action is implemented here.

## Stage 7: agent runs

AI agents judge around the rule, but an agent never writes. The Supervisor
(plain code, outside the server) sends the whole record of one agent run, and
the server stores it in the run's ledger. The record's shape is fixed in
`agents/README.md`, section "The record of one agent run".

### `POST agent-runs` — store the record of one agent run

The body has exactly `run`, `as_of` and `agent_run`. The body may be up to
4 MB on this route only (a run carries its tools' whole answers); every other
POST keeps 65536 bytes. Content type, origin, Host and query checks are those
of the other POST calls.

```json
{"run":"demo-A","as_of":"2026-11-03T15:00","agent_run":{
 "agent_run_id":"AR-lot-scoping-CASE/S-26-1159-1","agent":"lot-scoping",
 "case_id":"CASE/S-26-1159","status":"completed",
 "runner":"github-copilot-sdk 1.0.31","provider":"github-copilot","model":"claude-sonnet-5.5",
 "system":"...","prompt":"...","answer":"...","input_tokens":15000,"output_tokens":900,
 "cost":null,"cost_note":"Copilot subscription: no price per call is reported.",
 "wall_started":"2026-11-15T22:10:03Z","wall_seconds":41.2,
 "tool_calls":[{"seq":1,"tool":"twin_scope","args":{"trigger":"S-26-1159"},"answer":"..."}],
 "refused":[],
 "findings":[{"kind":"finding","title":"one line","text":"two to five sentences",
  "lots":["L263053A"],"evidence":[{"seq":1,"record":"affected: L263053A"}],
  "proposed_change":null}]}}
```

Example `data`:
`{"created":true,"agent_run_id":"AR-lot-scoping-CASE/S-26-1159-1","recorded_at":"2026-11-03T15:00","finding_ids":["AR-lot-scoping-CASE/S-26-1159-1/F01"]}`.

Rules:

- The run must exist and be complete. `as_of` must equal the run's cursor.
  The record is stamped with that story time (`recorded_at`); it does not
  step the plant. A different `as_of` returns 409.
- `case_id` must be a case open in that ledger at that clock (409 otherwise).
  Case IDs look like `CASE/S-26-1159`. For `agent` = `quality-signal` it holds the
  inbox message the run is about instead (`MAIL-0001`), and the finding carries a
  `match`: see "Lane G1" below.
- Every field of the record is required; an unknown field returns 400.
  `agent` is `lot-scoping`, `quality-signal`, `root-cause`, `chat`,
  `regulatory-notification` or `recall-coordination`. `status` is
  `completed` or `failed`. A failed run has no findings.
- One run's ledger keeps at most 200 agent runs (`AGENT_RUNS_LIMIT`); a new record
  above that returns 409 (an identical retry of a recorded one still answers).
- `agent_run_id`: 1-160 letters, digits, `_ . : / -`, starting with a letter
  or digit. `runner`, `provider`, `model`: one line, at most 200 characters.
  `system` and `prompt`: at most 100000 characters; `answer`: at most 300000
  (may be empty).
- `input_tokens` and `output_tokens`: whole numbers or null. `cost`: a number
  of euros or null; when it is null, `cost_note` must say why.
  `wall_started`: ISO 8601 real time with a time zone. `wall_seconds`: a number.
  NaN and infinity are refused.
- `tool_calls`: at most 60, each exactly `seq`, `tool`, `args` (a JSON object),
  `answer` (text, at most 300000 characters). `seq` is 1, 2, 3 ... in order.
  These two limits and the 4 MB of the body are the constants
  `AGENT_TOOL_CALLS_LIMIT`, `AGENT_TOOL_ANSWER_LIMIT` (in `twin_agent_runs.py`) and `AGENT_BODY_LIMIT`,
  read through `twin_server.py`. The agents' harness reads them there and withholds a tool
  answer that would not fit, so that every run can be recorded
  (`agents/README.md`, "Every run fits the ledger"). The server cuts nothing.
- `refused`: a list of at most 60 items, kept as given. Each item carries `kind` and `what` (wave 5); since wave 6
  an item of kind `second` records the agent's one second chance (what it was asked, its raw second answer,
  and per statement what came back: `agents/README.md`). The server does not read the items: no field of the record
  changed.
- `findings`: at most 30, each exactly `kind`, `title` (one line, at most 200),
  `text` (at most 2000), `lots` (a list of lot IDs), `evidence`,
  `proposed_change`. `kind` is `finding` or `proposal`. A proposal needs
  `proposed_change` (one line, at most 1000); a finding has it null.
- Every finding has at least one evidence item, and each `evidence[].seq`
  is the `seq` of a tool call in the same record.
- The same `agent_run_id` with the identical body returns `created:false`
  and writes nothing (also after the clock has moved on). A different body
  under the same id returns 409.

Everything is written in one transaction. A refused record writes nothing,
not even the tables. Nothing else changes: no scope, hold, proposal,
decision, cursor or plant record. The server adds `recorded_at` and a
`finding_id` per finding (`<agent_run_id>/F01`, `/F02` ...).

The ledger tables are created on the first record: `agent_runs` (one row per
run: the scalar fields, `system`, `prompt`, `answer`, `refused` as JSON,
`recorded_at`, and the raw request), `agent_tool_calls` (`agent_run_id`,
`seq`, `tool`, `args` as JSON, `answer`, `answer_chars`) and `agent_findings`
(`finding_id`, `agent_run_id`, `case_id`, `kind`, `title`, `text`, `lots` and
`evidence` as JSON, `proposed_change`, `recorded_at`). An older ledger without
these tables reads as having no agent runs.

### `GET agent-runs` — the recorded agent runs

`GET /api/agent-runs?run=...&as_of=...` requires `run` (like `cases`) and
follows the cursor rule. It returns the agent runs with `recorded_at <= as_of`,
ordered by `recorded_at`, then the order they were recorded in. Each has its scalar fields,
`refused`, its findings whole, and its tool calls as `seq`, `tool`, `args`,
`answer_chars`. It leaves out `system`, `prompt`, `answer` and the tool
answers, to stay small. A read before a run was recorded does not show it.

With `&id=<agent_run_id>` (URL-encoded) it returns that one run whole, as an
object: the same fields plus `system`, `prompt`, `answer` and each tool call's
`answer`. An id not recorded at that clock returns 404.

These calls are not MCP tools: an agent does not read the record of agent runs.

### `POST agent-jobs` — the page starts one agent run (16 November 2026)

```json
{"run":"demo-A","as_of":"2026-11-03T15:00","agent":"chat","case_id":"CASE/S-26-1159","question":"Which lots ran after the last clean?"}
```

Exactly `run`, `as_of`, `agent`, `case_id`, plus `question` (1 to 1000 characters after
trimming) when and only when `agent` is `chat`. `agent` is `lot-scoping`, `root-cause`,
`chat`, `regulatory-notification` or `recall-coordination` (not `quality-signal`).
Checked in this order, each refusal starting nothing: the guards of every POST; `Origin`
**required** and equal to the server's own origin (403; a missing Origin is refused here,
unlike the other writes); `Sec-Fetch-Site`, when sent, `same-origin` (403); the field set
(400); the run exists (404); `as_of` equals the run cursor (409); `case_id` is a case of the
run (404) open at the cursor (409) and of the form `CASE/S-26-1159` (400); no job runs on
this server, on any run (409, naming the busy run and agent); the agent command exists
(503 "The agents are not installed on this server."). More than one `Origin` header on any
POST: 403. A chat `question` that is not valid text (a lone surrogate such as JSON
`"\ud800"`): 400. A launch that fails after these checks records the ended job (reason "The
agent could not be started.") and answers **500** with that sentence.

The answer is immediate: **202** `{"job": <job>}` (shape below). The server starts the
Supervisor (`TWIN_AGENT_COMMAND`, a JSON list read at server start; default
`.venv\Scripts\python.exe -B -m agents.twin_agents.supervisor`) with `--base` (this server),
`--run`, `--agent`, `--case`, `--again`, `--timeout 300`, `--out agents/_out`, and for the chat
`--question-file` (a temporary file, deleted when the job ends; the question is never on the
command line). Its output goes to `agents/_out/_jobs/<run>-<time>.log`, never into an answer.
The agent's record arrives through `POST agent-runs` as before. A job running longer than
660 s is stopped with its process tree; when the Supervisor ends by itself, what it started
(tool server, model runtime) is ended too (Windows: a job object; elsewhere: its session).
While a job runs on a run, every write that would move that run's clock returns 409 "An
agent is reading this run's records; the clock waits until it has finished.": `POST advance`
(always), `POST intake` and `POST inbox` later than the cursor. Decisions (`actions`,
`sign_scope` and `confirm_match` included) are made at the cursor and never move it: they
are unchanged, as are the other writes. Code: `backend/twin/twin_jobs.py`; tests: group `agentjobs`.

**`mail-check`: the check of the laboratory mail (task 4A, 18 November 2026).** A job without a
case. Body exactly `{"run", "as_of", "agent": "mail-check"}`: no `case_id`, no `question`; any
other field set is 400 "Use exactly agent, as_of, run.". The Origin and Sec-Fetch rules are the
same. Checked in this order: the field set (400); the run exists (404); `as_of` equals the run
cursor (409); an interrupted chain is closed; at least one inbox e-mail is in state `waiting` at
the cursor, else **409** "No laboratory e-mail waits for a match at the run's clock."; then the
busy (409), not installed (503) and not started (500) refusals above. A refusal starts nothing
and takes no slot. The job takes the e-mails in state `waiting` at the cursor, ordered by their
failed readings (`failed_attempts` in `inbox`), then `received_at`, then `message_id`, at most
five (`MAIL_LIMIT`): an e-mail never tried always goes before one that failed (review 4D, F1).
The list is fixed at the start: an e-mail that arrives later waits for the next check. An e-mail
that has a proposal, a "no match", a person's decision, or the state `unreadable` (two failed
readings, `MAIL_TRIES`) is never read again by this job; when only `unreadable` e-mails are left
the start is the same 409. For each e-mail in turn the server starts
one Supervisor with `--agent quality-signal --message <message_id>` (no `--case`, no `--again`),
the same `--base`, `--run`, `--timeout` and `--out`, the same 660 s limit and the same kill of the
process tree. Its output goes to `agents/_out/_jobs/<run>-<time>-mail-<message_id>.log`. Right
before each launch the server reads the e-mail's state again: if it is no longer `waiting` it is
not started (outcome `skipped`). Right after each process ends it reads the state again: the
outcome is `proposed` or `no_match` when the state is now that, `decided` when a person decided
it meanwhile, else by the exit: `failed` (exit 1), `too_long` (killed at the limit), `stopped` (a
stop was asked), `no_record` (anything else, exit 0 included). A failed e-mail does not stop the
next one. The clock waits while the job runs, as for any job. The job writes nothing to the
Supervisor's log. Its records are the agent runs the Supervisor posts and, for each reading that
ended `failed`, `too_long` or `no_record`, one row of the ledger table `mail_attempts`
(`message_id`, `outcome`, `agent_run_id`, `recorded_at` = the run's clock, `launched` = the real
time the process started). The row names the quality-signal run that reading left (the latest one
about the e-mail without a finding, started at or after the launch, not named by an earlier row),
or null when it left none. An e-mail's failed readings are counted from the ledger alone, so the
count survives a restart: its quality-signal runs without a finding (a failed record, or a
completed one with no match, also runs made by hand) plus its `mail_attempts` rows that name no
run. A stopped reading is not counted. `POST
agent-jobs/stop` with `{"run"}` stops it as it stops a chain (200 or 202, the same sentences):
the running e-mail's process tree is killed and the remaining e-mails are not started.

### `GET agent-jobs` — the latest job of a run

`GET /api/agent-jobs?run=...` (exactly `run`; no `as_of`: this is not a record read, not in
`INPUTS` and not an MCP tool) returns `{"job": null, "busy": false}` or

```json
{"busy":false,"job":{"agent":"lot-scoping","case_id":"CASE/S-26-1159","ended_wall":"2026-11-16T15:34:09Z","ok":true,"reason":"The agent run is recorded.","run":"j01","seconds":0.4,"started_wall":"2026-11-16T15:34:08Z","state":"ended"}}
```

`job` is the run's latest job since the server started (memory only). `state` is `running` or
`ended`; `ok` is null while running, then true when the Supervisor exited 0; `reason` is null
or, by the Supervisor's exit code: 0 "The agent run is recorded." (`ok` true); 1 "The agent run
failed; the failed run is recorded." (a model or check failure, recorded with status `failed`);
2 or any other code "The agent run failed and is not in the ledger." (post refused, clock moved,
any error before or at the post); a kill "The agent took too long and was stopped."; a launch
failure "The agent could not be started." (`ok` false for all but 0); `seconds` counts
while running. `busy` says whether a job runs on this server, on any run.

A `mail-check` job has the same nine keys (`agent` `"mail-check"`, `case_id` null) plus
`emails`: in order, one `{"message_id", "state", "seconds"}` an e-mail. `state` is `next`,
`running`, then one outcome: `proposed`, `no_match`, `skipped`, `decided`, `failed`, `too_long`,
`stopped`, `no_record`, or `not_started` (left when a stop ended the job, or not launched).
`seconds` is null until the e-mail's process has ended. `ok` is true only when every e-mail
ended `proposed`, `no_match`, `skipped` or `decided`. `reason` is "The laboratory mail was
checked: N e-mail(s) read." when ok, "The laboratory mail was checked: K of N e-mail(s) gave no
proposal. Run it again." when none of the K reached its second failed reading, "The laboratory
mail was checked: K of N e-mail(s) gave no proposal. L e-mail(s) are left for a person to match
by hand." when all K are now `unreadable`, the same followed by " Run it again for the other M."
when L of the K are, and "The check of the laboratory mail was stopped." after a stop.

## Lane G1: the laboratory e-mail inbox, the proposed match and the person's confirmation (16 November 2026)

My choice 2 (`docs/decision-twin-agents-runtime.md`): the Quality Signal agent
**proposes** which waiting sample a laboratory e-mail is about and what it says; a
**person** confirms or corrects it; only then is the result a record. `POST intake`
(three labelled lines, registered at once, no person) is unchanged and stays for the
tests and the helper's first way to send.

**What this costs, said plainly.** Between the arrival of a positive e-mail and a
person's confirmation **no case is opened, no scope is calculated and no stock is
held**. With `intake` the own-stock hold is placed in the same minute as the e-mail;
on this path it is placed in the minute of the confirmation. The delay is the time a
person takes to look, and the line keeps packing during it. To keep that time short
the positive is shown at once (safeguard (a) below). Measured on six e-mails: the
agent's proposal was recorded about 10 s (real time) after the Supervisor was started.

### `POST inbox` — keep one e-mail as received

```json
{"run":"demo-A","as_of":"2026-11-03T15:00","email":"Subject: Laboratory report LR-2026-48219\n\nHello, ... sampling point: blade, slicer 3 ... Listeria monocytogenes was detected."}
```

Exactly `run`, `as_of`, `email`; optional `source`, the mail's own id (wave 5b, at the end of this file). `email` is free text, nonempty, at most 16000
characters; line breaks and tabs are the only control characters accepted. Text that
cannot be written as UTF-8 (a lone surrogate such as JSON `"\ud800"`) is 400 "email must
be text that can be written as UTF-8." (review 4D, F5). `as_of`
may not precede the run cursor; the plant steps to `as_of` as for `advance` and the
cursor moves there. The e-mail is stored in the run copy, table `lab_inbox`
(`message_id` `MAIL-0001`, `MAIL-0002` ..., `received_at`, `email`), created on the
first e-mail. **Nothing else is written: no lab result, no intake row, no case, no hold.**
The same text at the same minute again returns the same message with
`duplicate:true` and writes nothing.

`data`: `{"message_id":"MAIL-0001","received_at":"2026-11-03T15:00","duplicate":false,"registered":null,"note":"..."}`.

### `inbox` — the run's e-mails with their state (GET; requires `run`)

`GET /api/inbox?run=...&as_of=...` returns the e-mails with `received_at <= as_of`,
oldest first. It follows the cursor rule and never writes. Also the MCP tool
`twin_inbox` of door (a). Each item:

| Field | Content |
|---|---|
| `message_id`, `received_at`, `email` | The e-mail as received |
| `state` | `waiting` (no match yet), `unreadable` (no match yet, and agents read it twice with no proposal: left for a person, never picked by `mail-check`; a person's `confirm_match` works on it as on a waiting e-mail), `proposed` (an agent proposed a sample), `no_match` (an agent found no waiting sample that fits), `confirmed` (a person confirmed, or matched by hand), `corrected` (a person chose another sample or verdict than the agent) |
| `state_text` | The same in words, with who and when; for `unreadable` "The agent could not read this e-mail. Match it by hand." |
| `failed_attempts` | Readings of this e-mail by an agent that left no proposal, at `as_of` (see `mail-check`: quality-signal runs without a finding, plus readings of the mail check that left no record) |
| `proposal` | null, or the latest proposal visible at `as_of` (for a decided e-mail: the one the person had before them): `by` (`agent quality-signal`), `mark` (`proposed by an agent`), `agent_run_id`, `finding_id`, `proposed_at`, `sample_id` (null for no match), `verdict`, `sample_quote`, `verdict_quote`, `confidence`, `reason`, `conflicts`, `candidates` |
| `decision` | null, or `mark` (`decided by a person`), `name`, `role`, `decided_at`, `sample_id`, `verdict`, `outcome` (`confirmed`, `corrected`, or `matched by a person` when no agent had proposed anything), `request_id`, `source_table` (`lims_results`), `source_record_id` |
| `unconfirmed_positive` | Safeguard (a). null, or `verdict` (the agent's), `sample_id`, `received_at`, `proposed_at`, `raised_by` (`agent`, `e-mail text`, or `agent and e-mail text`) and a `text`, when no person has decided and either an agent's proposal reads `detected` or `presumptive` (also for a no-match) or the e-mail's own words report a positive. With a proposal the `text` holds the words "not yet confirmed by a person". With no proposal (`waiting` or `unreadable`, review 4D, F3) `verdict`, `sample_id` and `proposed_at` are null, `raised_by` is `e-mail text` and `text` is "This e-mail's own words report a positive result. No agent has matched it and no person has confirmed it. No case is opened and no stock is held until a person confirms." The e-mail's words are read after NFKC normalisation with Unicode format characters (category Cf, such as a zero-width space) dropped, in any case: a positive word (detected, positive, presumptive, isolated, found, present, pos) with no negation word (not, no, non, none, never, nothing, without, neither, nor; "n't" counts as not) among the three words before it in the same clause (clauses end at `. , ; : ! ?` and line breaks), or a "+" beside a Listeria word ("Listeria +", "(+) Listeria"). "not detected", "not found", "absent" raise nothing. It errs towards the alert ("confirmed" in another sense raises it); look-alike letters of other alphabets and other languages are not read. Security review M2: words in the e-mail can steer the agent to "not detected" |

`verdict` is one of `detected`, `not_detected`, `presumptive`.

### The agent's proposal — through `POST agent-runs`

The Supervisor records a Quality Signal run like any agent run. Differences, for
`agent` = `quality-signal` only:

- `case_id` holds the **inbox message id** (`MAIL-0001`): the run is about an e-mail,
  no case exists yet. It must be an e-mail of this run received at or before the
  clock (409 otherwise), and one no person has decided yet (409).
- At most one finding. It carries one more field, `match`, with exactly
  `message_id` (equal to `case_id`), `sample_id` (a sample ID, or null), `verdict`,
  `sample_quote` (null when there is no sample), `verdict_quote`, `confidence`
  (`high`, `medium`, `low`), `reason`, `conflicts` (list of texts), `candidates`
  (list of `sample_id`, `why_not`). `kind` is `proposal` when a sample is named and
  `finding` for "no match". Any other agent's finding with `match` is refused (400).
- The server checks again that both quoted passages are in the e-mail, letter for
  letter (only line breaks and runs of spaces count as one space): 400 otherwise.
- The proposed sample must be **waiting** for a result at that clock (listed by
  `samples`, and not given through the old `intake`): 409 "match.sample_id S-26-… is
  not waiting for a result at this clock." otherwise (before, only the
  Supervisor checked it).
- The quotes must also **say what the match says** (review 4D, F2), or the
  record is refused with 400 "The match is not tied to the e-mail: <reason>." The rules
  are one copy, `_match_tie_problems` in `twin_agent_runs.py`, which the Supervisor's
  `quality_signal.to_findings` applies too (it drops the finding with the same reason).
  The texts are read after NFKC, with Unicode format characters dropped, in any case.
  - (a) When the e-mail gives one or more of the dairy's sample numbers (ASCII
    `S-NN-NNNN…`, standing alone), the proposed sample must be one of them. Reason:
    "the e-mail gives one or more sample numbers and the proposed sample is not one of them".
  - (b) When it gives none, `sample_quote` must hold at least one value of the proposed
    sample's record: its equipment code (`SL-3`, `SL 3`, `SL3`) or name (`slicer 3`,
    `grater 5`, `line 4`, `hall A`), its lot (`L263053A`), or its sampling date as a
    laboratory writes it (`2026-11-01`, `01.11.2026`, `1/11/26`, `1 November 2026`,
    `1st of November`, `Nov 1, 2026`; a year, when written, must be the right one). The
    site alone (`blade`, `drum`) does not count: the same word names a place on many
    machines. This ties the quote to the sample, not to one sample only ("slicer 3" fits
    every swab of slicer 3); the person decides. Reason: "the words quoted for the sample
    hold no value of the proposed sample's record (its equipment code or name, its lot or
    its sampling date)".
  - (c) `verdict_quote` must agree with `verdict`. `detected` or `presumptive`: it reads
    positive by the rule of the text alert (`_reads_positive`). `not_detected`: it does
    not read positive, and it holds a negative wording (`negative`, `absent`,
    `undetected`, or a negated `detected`, `found`, `isolated`, `present`…). This holds
    for "no match" too, whose finding still states the result. Reasons: "the words quoted
    for the verdict do not read as a positive result"; "the words quoted for the verdict
    do not read as not detected (a negative wording, and no positive one)".
- A finding the Supervisor drops leaves a completed run with no finding; a record the
  server refuses leaves no run, and the mail check notes the reading. Either way it is a
  failed reading of the e-mail (`failed_attempts`): the e-mail stays `waiting`, and after
  two failed readings it is `unreadable`, for a person to match by hand. No proposal is
  shown that fails these rules, so the page has none to mark.

The match is stored in the ledger table `inbox_matches` (`finding_id`,
`agent_run_id`, `agent`, `message_id`, `match` as JSON, `recorded_at`) and comes back
in `GET agent-runs` as the finding's `match`. **It is a proposal: no lab result, no
intake row, no case, no hold, and the rule's own `proposals` are not touched.**

### `POST actions`, action `confirm_match` — the person's step

```json
{"run":"demo-A","as_of":"2026-11-03T15:00","request_id":"confirm-mail-1","action":"confirm_match",
 "target":"MAIL-0001","sample":"S-26-1159","verdict":"detected","name":"Alex Example","role":"Quality manager"}
```

Exactly these fields (`target` is the inbox message; no `proposal_id`). `as_of` must
equal the run cursor. Name and role are typed-in declarations, as for every action. A
field that cannot be written as UTF-8 (a lone surrogate in `name`, `role` or any other)
is 400 "Every field of confirm_match must be text that can be written as UTF-8." (review
4D, F5). An `unreadable` e-mail is confirmed or matched by hand exactly as a waiting one.

- The sample must be **waiting** (listed by `samples`) at that clock: 409 otherwise,
  and nothing is written. The e-mail must be in the inbox at that clock: 404 otherwise.
- **Exactly one lab result is written**, by the same function `intake` uses
  (`_register_result`): `lims_results` row `INTAKE/<sample>/v1` with its tracking
  evidence, recorded at the story clock. Its report text is the e-mail (one line, at
  most 600 characters) followed by the message id and who confirmed or corrected.
  `detected` and `not_detected` are registered as `intake` does (stage `screen`);
  `presumptive` is registered as stage `presumptive` with result `detected`, so the
  rule treats it as a positive (safe side) and the sample no longer waits.
- Then **the rule runs as after `intake`**: alarm or finding, case, scope, trace,
  own-stock holds, the rule's proposals. Measured: confirming the slicer 3 blade swab
  `S-26-1159` at 3 Nov 15:00 gives the same case as the direct intake, lot for lot
  (20 affected, 4 uncertain, the same held lots).
- The ledger decision (`decisions`) has `action` `confirm_match`, `target` the
  message, name, role, `decided_at`, `source_table` `lims_results`, the result's id,
  and `proposal_id` = the agent's `finding_id` when there was a proposal.
- **Confirm or correct.** When sample and verdict equal the agent's proposal the
  outcome is `confirmed`; when either differs it is `corrected`, and the agent's
  proposal stays readable beside the person's decision (`inbox`, `agent-runs`). With
  no proposal at all a person can still match the e-mail by hand.
- **A double confirmation writes one record.** The same request, or a second
  confirmation of the same e-mail with the same sample and verdict (by anyone, at any
  later clock), returns the first decision with `duplicate:true`. A different sample
  or verdict for an e-mail already decided returns 409: a confirmed match is not
  changed here.

`data`: `duplicate`, `decision` (as in `inbox`), `proposal`, `sample_id`, `verdict`,
`classification` (`alarm`, `finding` or null), `cases`, `holds`.

### `POST actions`, action `sign_scope` — a named person signs a scope version

A real dairy sends nothing to customers without a signed decision. The Regulatory
Notification and Recall Coordination agents draft customer or consumer texts only from
a signature in force (they read it with `decisions` / `twin_decisions`).

```json
{"run":"demo-A","as_of":"2026-11-03T15:00","request_id":"sign-1","action":"sign_scope",
 "target":"CASE/S-26-1159","step":"withdrawal","scope_version":"2026-11-03T15:00",
 "name":"Alex Example","role":"QA manager"}
```

Exactly these fields (`target` is the case; no `proposal_id`). `as_of` must equal the run
cursor. `scope_version` is the case's `snapshot_at` as read from `cases` at that clock.
`step`: `hold` (keep the stock on hold, nothing asked of customers), `withdrawal`
(customers are asked to block and return), `recall` (consumers are told too).

- 409, nothing written: the case is not open at the cursor; `step` is not one of the
  three; `scope_version` is not the case's current `snapshot_at` ("The scope changed at
  <time>; read it again and sign the new version.").
- **It changes nothing else**: one `ledger.decisions` row and, since wave 5,
  one row `stage` of the Supervisor's log (see "Wave 5" below). No lot list, hold, clock,
  proposal, source or tracking row; the rule alone sets the lot list. It does not move the
  clock, so it is accepted while an agent job runs on the run. It starts no agent.
- **Every signature is kept.** A later signature may change the step on the same version
  (hold → withdrawal → recall, or back). The same `request_id` with the same body
  returns the first decision with `duplicate:true`; with another body, 409.
- The row: `action` `sign_scope`, `target` the case, `step`, `scope_version` (the time of
  the list the person read; for display), `name`, `role`, `decided_at`, `request_id`,
  `proposal_id` null, `source_table` `ledger.snapshots`, `source_record_id`
  `<case>@<snapshot_at>#<mark>` (the mark is a hash of the lot ids of each group:
  affected, uncertain, suspect), `lots_signed` `{"affected":n,"uncertain":n,"suspect":n}`
  (the counts at signing).
- **A signature is on a list of lots, not on a clock.** **`in_force`** (in the `decisions`
  read at `as_of`): true when the row is the latest signature of its case at `as_of` (by
  `decided_at`, then the order written) **and** the case's lot lists at `as_of` have the
  mark stored with it. A lot joining, leaving or moving from one group to another changes
  the mark; the clock, a new snapshot with the same lots, pack counts, holds and the trace
  do not. So a signature made at 15:00 stays in force at 16:00 when no lot changed.
- **`not_in_force_because`** (only on a `sign_scope` row not in force): `"a later
  signature replaces it"`, or `"the list of lots changed at <time>"` (the first snapshot
  of the case, from `scope_version` to `as_of`, whose mark differs; a result registered at
  the same clock that replaces the snapshot gives that same time). Before its
  `decided_at` a signature is hidden, like every decision.
- The agents (Recall Coordination, Regulatory Notification) take the `sign_scope` row
  with `in_force:true` as the one signature that counts; they never compare
  `scope_version` with `snapshot_at` themselves.
- Mark on the screen: the existing "decided by a person". A ledger made before this
  action gains the three columns (`step`, `scope_version`, `lots_signed`) on its next
  write; reads of it give null (`lots_signed` null for a signature written before it).

### The two safeguards (rules of the server, tested in group `qualitysignal`)

- **(a) A positive not yet confirmed is shown at once.** From the minute the agent's
  proposal is recorded, `inbox` carries `unconfirmed_positive` with the time and the
  words "not yet confirmed by a person"; the page shows it in the case panel area.
  Since review 4D (F3) an e-mail whose own words report a positive carries it from the
  minute it arrives, before any agent reads it, with its own sentence (see `inbox`).
  No case is opened and no hold is placed before the confirmation (see the cost above).
- **(b) A negative not yet confirmed releases nothing.** A proposed `not_detected`
  writes no result: the sample stays in `samples`, and `release` and `lift-hold` of a
  lot linked to it stay refused (409, the sample is named) until a person confirms.

Not built: the confirmation e-mail that follows a
presumptive result (the sample is no longer waiting, so it cannot be matched yet);
changing a confirmed match; an e-mail that reports several samples.

### `cleans` — one machine's hand cleans (stage 7, for agents and people)

Required `equipment` (machine ID, for example `SL-3`), `from`, `to` (story
minutes, `from <= to`, at most 14 days apart; otherwise 400). Door (a) tool
`twin_cleans`, same inputs. Reads `query_records.cip_cleans` (tracking
evidence only, no source table) and keeps the cleans whose **start** lies in
`[from, to]`, as visible at `as_of`: a clean not yet recorded is absent; a
clean started but not ended has `t_end` and `actual_minutes` null.

Each clean: `clean_id`, `equipment`, `clean_type` (`short`, `daily_full`,
`deep`), `t_start`, `t_end`, `t_recorded_start`, `t_recorded_end`,
`planned_minutes`, `actual_minutes`, `signed_by`, `reason`, `steps` (each
`step`, `done`, `signed_by`, `t_done`), `steps_not_signed`, `pre_start_checks`
(`value`, `t_event`, `t_recorded`, `record`), `check_swabs` (linked swab
results visible at `as_of`: `sample`, `site`, `result`, `listeria_spp`,
`stage`, `report_id`, `t_taken`, `t_recorded`) and `verification`
(`verified`, `reasons`, `known_at`, `by`). `verification` is **calculated by
rule**: the scope's own exact clean test (`twin_rules.clean_verification`) at
`as_of`, not fixed at a first report as inside a scope.

`/api/cleans?as_of=2026-11-03T15:00&equipment=SL-3&from=2026-10-28T00:00&to=2026-11-01T10:30`
gives eight cleans in the frozen history (about 10 KB).

### `clean-sheets` — every machine's hand cleans as the paper sheet holds them (screen lane S5, 16 November 2026)

Optional `days` (1 to 31, default 14; more gives 400). Door (a) tool
`twin_clean_sheets`, same inputs. For the page's cleaning badges, cards, paper
sheets and slider marks in one call; `cleans` is unchanged. A fixed reading of
`cip_manual_cleans`, `cip_clean_steps`, `lims_samples`, `lims_submissions` and
`lims_results` only (own authorizer, read-only, query-only): the hand cleans
whose **start** lies in the last `days` days before `as_of`, grouped by machine.
Only rows recorded at or before `as_of`: a clean not yet ended has `t_end`,
`actual_minutes`, `signed_by` null and no steps; a swab not yet taken is
absent; a result not yet recorded leaves `result` and `t_result_recorded`
null. A missing table gives empty lists and a `gaps` line.

Answer: `from`, `to`, `days`, `calculated`, `machines`, `gaps`. Each machine:
`equipment` and `cleans`, ordered by start. Each clean: `clean_id`,
`equipment`, `clean_type` (`short`, `daily_full`, `deep`, `re_clean`),
`t_start`, `t_end`, `t_recorded_start`, `t_recorded_end`, `planned_minutes`,
`signed_by`, `site`, `reason`, `steps` (each `step_no`, `step`, `chemical`,
`done`, `signed_by`, `t_done`, `t_recorded`), `pre_start_check` (`value`,
`t_check`, `t_recorded`, or null), `check_swabs` (the samples linked to the
clean: `sample_id`, `site`, `programme`, `t_taken`, `t_recorded`, `t_sent` of
the first dispatch, and of the latest result version `result`,
`listeria_spp`, `stage`, `report_id`, `t_result_recorded`), and
`source_table` / `source_record_id` on every clean, step and swab.

**Calculated, not recorded** (named in `calculated`): `actual_minutes`
(`t_end` less `t_start`), `cut_short` (ended before its planned minutes) and
`verification` (`verified`, `reasons`, `known_at`, `by`): for a deep clean the
rule's exact test at `as_of`, the same call as in `cleans`
(`twin_rules.clean_verification`); any other kind is `not a deep clean`.

`/api/clean-sheets?as_of=2026-11-02T09:00` gives 141 cleans of six places
(five machines and one hall re-clean) in the frozen history, about 270 KB.

### `scope&brief=1` — the short form of the scope

Optional `brief` on `scope` (and `twin_scope`); the only accepted value is `1`
(400 otherwise). Without it the full scope is unchanged. With it: `brief`,
`note`, `as_of`, `phase`, `counts`, `layout_source`, `trigger` (sample,
report, equipment, lot, site, zone, contact basis, `t_taken`, `t_recorded`,
`result`), `assumptions` (the rule's assumptions in five sentences),
`windows` (machine, from, to, cutoff, from_basis, running, stop_basis and the
clean that sets the start: id, type, times, signer, unsigned steps,
`verified_known_at`, `verification_evidence`), `grater_windows`,
`uncertainty_windows`, `named_pack_offcut_bound`, `narrowing_available`,
`clearance_available`, `confirmation`, and `groups` with `affected`,
`uncertain` and `suspect`, each a list of `{lot, why}` in the full scope's
order. No per-lot evidence and no clear lots. Alarm A: about 6 KB instead of
140 KB.

## Lane S6: `notice` — what a notice for given lots would hold (16 November 2026)

`GET /api/notice?as_of=<iso>&lots=<lot>,<lot>,...` (`db` or `run` as usual;
`lots` optional, at most 400, same form as `trace`). MCP tool `twin_notice`.

**Calculated by rule from the records; nothing is sent and nothing is
written.** The records hold no notice (`qms_notices` has no row) and this read
creates none. It does not decide which lots are listed: the caller gives the
lots (the page gives the non-clear lots of the calculated scope). Without
`lots` the answer is empty with a `gaps` line.

Every row used has its recorded time at or before `as_of` (`t_recorded`, or
`t_recorded_start` / `_end` / `_depart` / `_arrive` of the fact in question).
Read through a fixed query on its own read-only, query-only connection with an
authorizer that allows only `mes_pack_runs`, `erp_materials`, `erp_batches`,
`wms_handling_units`, `wms_pallets`, `erp_deliveries`, `erp_delivery_lines`,
`tms_shipments`, `tms_stops`, `erp_customers`. A table the records lack gives
empty lists and a `gaps` line. Place ids come from the customer place list
(`twin_assumptions.json`), as in `customers`.

```json
{"calculated":true,"sent":false,"basis":"Calculated from the records visible at as_of. ...","gaps":[],
 "lots":[{"lot_id":"L263023A","material_no":"30000150","line_id":"LN-3","product":"Sliced semi-hard cheese, 150 g pack",
   "pack_g":150,"barcode":"9521001100151","best_before":"2026-12-09","best_before_batch":"2026-12-09",
   "t_start":"2026-10-29T06:05","t_end":"2026-10-29T14:00","state":"packed","packs_made":31520,
   "packs_put_away":31520,"packs_in_cold_store":0,"pallets_in_cold_store":0,"packs_despatched":31520,
   "source_table":"mes_pack_runs","source_record_id":"L263023A"}],
 "products":[{"material_no":"30000150","product":"Sliced semi-hard cheese, 150 g pack","pack_g":150,
   "barcode":"9521001100151","packs_per_case":20,"lots":[{"lot_id":"L263023A","best_before":"2026-12-09"}],
   "source_table":"erp_materials","source_record_id":"30000150"}],
 "customers":[{"customer_gln":"9521002000108","name":"Retailer distribution centre","channel":"retailer",
   "town":"Køge","place_id":"dc","lots":["L263023A"],"deliveries":5,"packs":60720,"cases":3036,"pallets":54,
   "packs_arrived":60720,"pallets_arrived":54,"on_road":{"trucks":0,"packs":0,"pallets":0},
   "t_first_arrive":"2026-10-30T08:00","t_last_arrive":"2026-11-03T08:00",
   "trucks":[{"truck_id":"TR-26303-r-01","delivery_id":"DEL-TR-26303-r-01","t_depart":"2026-10-30T05:40",
     "t_arrive":"2026-10-30T08:00","t_planned_arrive":"2026-10-30T07:55","arrived":true,"packs":18920,"pallets":16,
     "lines":[{"lot_id":"L263023A","packs":18920,"cases":946,"pallets":16,"pallet_first":"P122286",
       "pallet_last":"P122301","pallet_ids":["P122286","..."],
       "source_table":"erp_delivery_lines","source_record_id":"DEL-TR-26303-r-01/1"}],
     "source_table":"tms_shipments","source_record_id":"TR-26303-r-01"}],
   "source_table":"erp_customers","source_record_id":"9521002000108"}],
 "totals":{"lots":24,"lots_packing":2,"packs_made":417140,"packs_put_away":417140,"packs_in_cold_store":37860,
   "pallets_in_cold_store":34,"packs_on_trucks":18800,"pallets_on_trucks":18,"trucks_on_road":3,
   "packs_at_customers":360480,"packs_at_customers_by_channel":{"export":12420,"manufacturer":80440,
   "retailer":204020,"wholesaler":63600},"packs_despatched":379280,"pallets_despatched":347,"customers":9,
   "difference":0,"difference_basis":"packs made less cold store, on our trucks and at customers; 0 when the records add up"}}
```

- `lots`: one per packing run visible at `as_of`. `best_before` is the packing
  run's (`mes_pack_runs`), known from the run's start; `best_before_batch` is
  the ERP batch's, null until the batch is posted at the run's end. `barcode`
  is the product master's GTIN (`erp_materials.gtin`): it names the product,
  not the lot. `packs_made` is null while the run is open (`state` `packing`):
  the records hold no counter for an open run.
- `customers`: one per customer on a despatch line of the lots. `packs`,
  `cases`, `deliveries` (despatch documents) from `erp_delivery_lines`;
  `pallets` are the lots' pallets loaded on those trucks (`wms_pallets`).
  A truck has `arrived` when its stop's arrival is recorded at or before
  `as_of` (`tms_stops`); otherwise it counts in `on_road`. `t_first_arrive`
  and `t_last_arrive` use the recorded arrival, else the planned one.
- `totals.difference` = `packs_made` − `packs_in_cold_store` −
  `packs_on_trucks` − `packs_at_customers`. Measured on fresh runs at
  3 Nov 15:00: alarm A (24 lots) and alarm C (8 lots) both 0. Alarm A, 24
  lots: about 52 kB, about 0.05 s. The example above is that answer, cut to
  one item per list (the dev run of 16 November; the lot's other fields as read).
- Not in the answer because the records do not hold it: which way out of
  Denmark an export truck takes; anything beyond the customer's door.

## Wave 2a and 2b of the Incident Supervisor: the procedures and the start of the investigation (17 November 2026)

### The dairy's controlled documents: `procedure-docs` and `procedure-doc`

The cooperative's eight controlled documents live in `procedures/` (Markdown masters, with a PDF and a Word copy of each
in `procedures/pdf/` and `procedures/word/`). Two reads give them to the page:

- **They are not record reads.** They take **no `run`, `as_of` or `db`** (any of the three answers 400), they are not
  in `twin_server.INPUTS` (so they are **not tools of the agents' door**; the agents have their own tool
  `twin_procedure`, see Stage 6), and they are not in `AGENT_READS`.
- **They are read at each call.** Every call reads and parses the folder again through `backend/twin/twin_procedures.py`
  (eight small files), so a master changed while the server runs is served at once, and the `hash` of an answer is
  always the hash of the text of that same answer. They never take the server's work lock (a long run creation does not
  delay them).
- Parameters are checked **before anything is opened**. No path is ever built from the address: the document is found by
  listing the folder.
- The cross-site rule of the API holds: a `Sec-Fetch-Site` other than `same-origin` or `none` answers 403
  ("Cross-site API requests are not accepted."); a foreign `Host` answers 403. HEAD answers as GET without a body.

#### `GET /api/procedure-docs` — the list

No parameter. `data`: one row per document, **sorted by number** (8 rows today):

| Field | What |
|---|---|
| `number` | `RP-01`, `AP-01`, … (two capitals, hyphen, two digits) |
| `title`, `version` (whole number), `status`, `owner`, `approver`, `effective_date`, `review_date` | the master's header table, as written |
| `hash` | SHA-256 (hex) of the master's text, line ends written as `\n` (`twin_procedures.doc_hash`) |
| `markdown`, `pdf`, `word` | the address of each form under `/procedures/…` (see the files section below), or **null** when that file does not exist, or is a link or not a regular file inside the folder |

The list says only whether a copy's FILE exists; whether a copy is stale against the master is checked by
`backend/tools/export_procedures.py --check` and by the group `procedures` (see Test groups below), not by the server.

```json
{"synthetic": true, "data": [
 {"number": "AP-01", "title": "Approval matrix", "version": 1, "status": "In force", "owner": "Quality assurance manager",
  "approver": "Managing director", "effective_date": "2026-11-17", "review_date": "2027-11-17",
  "hash": "f4ab749fd11baeaed0832110e0f17177dd83da28766ba551c5914296660ad8d9",
  "markdown": "/procedures/AP-01-approval-matrix.md", "pdf": "/procedures/pdf/AP-01-approval-matrix.pdf",
  "word": "/procedures/word/AP-01-approval-matrix.docx"},
 …7 more rows]}
```

#### `GET /api/procedure-doc?doc=RP-01` — one document

`doc` required. `data`: the same fields as a row of the list, plus

- `sections`: `[{id, level, title}]` in the document's order; `id` is `"4"` or `"4.3"`, `level` 1 (a section `## N.`) or 2
  (a subsection `### N.M`). The `## Change log` is not a section (it stays in the text).
- `text`: the master's whole text, exactly as in the file.

```json
{"synthetic": true, "data": {"number": "HR-01", "title": "Hold and release of stock", "version": 1, "status": "In force",
 "owner": "Quality assurance manager", "approver": "Managing director", "effective_date": "2026-11-17",
 "review_date": "2027-11-17", "hash": "4fdba8181967b696c2f05c79873e9991c88db439c89ee97c41ec77be88eadf26",
 "markdown": "/procedures/HR-01-hold-and-release-of-stock.md", "pdf": "/procedures/pdf/HR-01-hold-and-release-of-stock.pdf",
 "word": "/procedures/word/HR-01-hold-and-release-of-stock.docx",
 "sections": [{"id": "1", "level": 1, "title": "Purpose and scope"}, {"id": "2", "level": 1, "title": "What a hold is"},
              {"id": "2.1", "level": 2, "title": "Own stock is held at once"}, …16 more],
 "text": "# HR-01 Hold and release of stock\n\n| Field | Value |\n|---|---|\n| Number | HR-01 |\n…"}}
```

#### `GET /api/procedure-doc?doc=RP-01&section=4.3` — one section

`data`: `number`, `title`, `version`, `hash` (of the whole master), `section`, `section_title`, `text`. The text is the
exact substring of the master from the section's heading line to just before the next heading of the same or a higher
level (so `"4"` holds its subsections, `"4.3"` is that subsection alone), trailing blank lines left out, line ends `\n`.

```json
{"synthetic": true, "data": {"number": "HR-01", "title": "Hold and release of stock", "version": 1,
 "hash": "4fdba8181967b696c2f05c79873e9991c88db439c89ee97c41ec77be88eadf26", "section": "3.1",
 "section_title": "The proposals",
 "text": "### 3.1 The proposals\n\nAt the alarm, and at every refresh of the case, the rule proposes the following to a person. A pr…"}}
```
(that section's text is 1,033 characters.)

#### Errors of the two reads

| Status | Sentence | When |
|---|---|---|
| 400 | `Unknown parameter.` | a parameter other than `doc` and `section` (none at all for `procedure-docs`) |
| 400 | `Missing or empty parameter.` | `doc` missing (also `section` alone) or any value empty |
| 400 | `Each parameter must appear once.` | a parameter repeated |
| 400 | `procedure-docs takes no run, as_of or db: the procedures are read as they are now, not at a story time.` (or `procedure-doc …`) | `run`, `as_of` or `db` given |
| 400 | `doc must be a document number: two capital letters, a hyphen and two digits (for example RP-01).` | `doc` is not `^[A-Z]{2}-[0-9]{2}$` |
| 400 | `section must be a section number such as 4 or 4.3, at most three digits a part.` | `section` is not `^[0-9]{1,3}(\.[0-9]{1,3})?$` (ASCII digits) |
| 404 | `There is no document RP-99 in the dairy's procedures.` | a well-formed number no master carries |
| 404 | `Document RP-01 has no section 9.` | a well-formed section the document does not have |
| 503 | `The dairy's procedures cannot be read now; the server's log says which file and why.` | the folder is missing, or a master does not parse, or a master is a link (see the files section below); the rest of the twin is served |

A malformed value is never repeated in an answer; a 404 repeats only a value that matched the pattern (at most 7
characters). A 503 is logged once with the file and the reason ("The procedures cannot be served: SC-01-…md: The header
table lacks the field 'Version'."), and once more ("The procedures can be read again.") when the folder reads again.

### The files under `/procedures/…` — the folder served to the page, read-only

**24 addresses**, three per document (`<stem>` is the master's file name without `.md`, for example
`RP-01-withdrawal-and-recall-procedure`):

| Address | Media type | `Content-Disposition` | `ETag` |
|---|---|---|---|
| `/procedures/<stem>.md` | `text/markdown; charset=utf-8` | `inline; filename="<stem>.md"` | `"<doc_hash of the text served>"` |
| `/procedures/pdf/<stem>.pdf` | `application/pdf` | `inline; filename="<stem>.pdf"` | none |
| `/procedures/word/<stem>.docx` | `application/vnd.openxmlformats-officedocument.wordprocessingml.document` | `attachment; filename="<stem>.docx"` | none |

Every answer also carries `Cache-Control: no-store`, `X-Frame-Options: DENY` and `X-Content-Type-Options: nosniff`
(the frame and sniff headers are those of every answer of the server; the PDF therefore cannot be shown inside a frame of
the page: it opens in its own tab). No `Content-Security-Policy` (the server's other static answers carry none either).

- **The `ETag` of a master** is the hash of the bytes actually served, quoted. A master can change between
  `procedure-docs` and the download: the page compares the `ETag` with the listed `hash`. The PDF and Word copies claim
  no hash; they carry the master's stamp inside (see the modules section below).

```
HTTP/1.0 200 OK
Content-Type: text/markdown; charset=utf-8
Content-Length: 8572
Content-Disposition: inline; filename="RP-01-withdrawal-and-recall-procedure.md"
Cache-Control: no-store
ETag: "62273748b06ef70d85807f60e079b54576897fdcf7363675d08fdbe7e2c69de6"
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
```

- **The lookup is by exact name** against the list built from the folder (an allow-list), compared with the request
  target exactly as sent on the request line: it is never decoded nor joined to a path.
- **Methods:** GET and HEAD (HEAD: the same headers, no body). POST, PUT, PATCH, DELETE, OPTIONS, TRACE, CONNECT answer
  405 `Method not allowed on this route.` Nothing is ever written.
- **404** `{"error": "There is no such file among the dairy's procedures."}` for everything else under `/procedures` and
  `/procedures/` in any case or slash spelling: the folder itself or a sub-folder (no listing), any other file of the
  folder, another extension, another case, `..` or `%2e%2e`, a backslash, a doubled slash, a drive letter, a trailing dot
  or space, an alternate data stream (`::$DATA`), any query or fragment, an encoded character.
- **A link leaving the folder is treated as missing.** A copy whose real path is not the folder's real path plus
  `pdf/<stem>.pdf` (or `word/<stem>.docx`), or that is not a regular file (a symbolic link, a file reached through a
  junction that replaces `pdf/` or `word/`), is absent: its address answers 404 and the list gives null for that form. A
  **master** that is a link or not a regular file inside the folder makes the folder unreadable (503 for the two reads
  and every file; the log names the file, never the link's target).
- **503** `{"error": "The dairy's procedures cannot be read now; the server's log says which file and why."}` for every
  file address while the folder is missing or a master does not parse (as for the reads).
- **Cross-site:** a `Sec-Fetch-Site` other than `same-origin` or `none` answers 403, as on the API. A page file whose name
  only starts with `procedures` (for example `/procedures.html`) is not captured by this route.
- **The folder's place:** `backend/twin/twin_paths.py`, `PROCEDURES = _place("TWIN_PROCEDURES", ROOT / "procedures")`.
  The environment variable `TWIN_PROCEDURES` replaces it; the server, `twin_procedures.FOLDER`, the playbook's loader and
  the door's tool all use it. (The Supervisor's `door_env` passes it to the door.)

### The two modules behind the documents

**`backend/twin/twin_procedures.py`** — reads, checks and quotes the controlled documents; standard library only.
`list_docs`, `read_doc`, `read_section`, `doc_hash`, `cross_refs`, `contained_file`, `ProcedureError`. It reads the fixed
form strictly (first line `# <Number> <Title>`, a header table of eight fields, `## N. Title` / `### N.M Title`, a last
`## Change log`) and refuses anything else with a plain sentence; a number or section is checked against its pattern
before any file is touched, and no value can reach a file outside the folder.

**`backend/tools/export_procedures.py`** — makes the PDF and the Word copy of each master, each page stamped
`Copy of <Number> version <Version> · master SHA-256 <hash>` (the Word copy also ends with that line).
`python -B backend/tools/export_procedures.py` makes the copies that are missing or stale; `--force` rewrites every copy;
`--check` writes nothing and exits 1 if a copy is missing or stale (it reads the PDF's stamp with pypdf); `--folder PATH`
works on another folder of masters (for tests). A master that does not parse is named with its fault, nothing is written
for it, and the script exits 1.

### The proposal `start-investigation` — "Start the investigation"

When a case opens (by `POST intake` of a structured report, or by a `confirm_match` of a laboratory e-mail), the rule
proposes **once per case** that a person confirm the start of the investigation (RP-01 §4.3). It is a row of the
`proposals` read like the others, made by the same refresh that makes the stop, block, confirm-hold and swab proposals:

| Field | Value |
|---|---|
| `action` | `start-investigation` |
| `target`, `case_id` | the case, e.g. `CASE/S-26-1164` |
| `proposal_id` | `<case>/start-investigation/<case>/<proposed_at>/1` |
| `proposed_at` | the clock of the refresh that opened the case |
| `retired_at` | null (as for every listed proposal) |
| `reason` | the fixed sentence `Start the investigation (RP-01 §4.3): the case is open; nothing of the investigation is due until a person confirms its start.` |

```json
{"action": "start-investigation", "case_id": "CASE/S-26-1164",
 "proposal_id": "CASE/S-26-1164/start-investigation/CASE/S-26-1164/2026-11-03T15:00/1",
 "proposed_at": "2026-11-03T15:00",
 "reason": "Start the investigation (RP-01 §4.3): the case is open; nothing of the investigation is due until a person confirms its start.",
 "retired_at": null, "target": "CASE/S-26-1164"}
```

- Counts on a fresh run at 3 Nov 15:00: alarm A 28 open proposals (22 `block`, 2 `confirm-hold`, 2 `stop`, 1 `swab`, 1
  `start-investigation`); alarm C 11.
- Hidden before its time, like every proposal. Once a person has decided it (see the action below) it is no longer listed; the next
  refresh retires it, and it is **never proposed again** for that case.
- A case opened by a confirmed e-mail also gets it (two decisions today: the match, then the start).
- **Only a case with a pinned procedure (see the pin below) gets it.** A case opened before this change (an older run), or opened
  while the definition could not be read, gets **no** proposal, at any clock, also after later refreshes.
- Its fields come from the rule and the clock only; nothing from an agent, an e-mail's text or a person.

### `POST actions`, action `start-investigation` — a person confirms the start

```json
{"run":"demo-A","as_of":"2026-11-03T15:00","request_id":"start-1","action":"start-investigation",
 "target":"CASE/S-26-1159","name":"Alex Example","role":"QA manager"}
```

Exactly these fields, plus an optional `proposal_id` (the open proposal's id; when given it must be that one). `as_of`
must equal the run cursor. Name and role are typed-in declarations, as for every action. Origin, Content-Type, Host and
body checks are those of every `POST`.

- **It records one `ledger.decisions` row and nothing else**: no hold, no stop, no stock record, no clock move, no
  tracking row, no agent started; the lot list (`cases`, `scope`) is byte-identical before and after. The row: `action`
  `start-investigation`, `target` the case, `name`, `role`, `decided_at`, `request_id`, `proposal_id` = the proposal's id,
  `source_table` `ledger.proposals`, `source_record_id` = the proposal's id. The `decisions` read shows it like any
  decision (`step`, `scope_version`, `in_force` null).
- Starting agents is a separate call (wave 3); nothing in this action starts one.

```json
{"synthetic": true, "run": "m2-G", "cursor": "2026-11-03T15:00", "as_of": "2026-11-03T15:00",
 "data": {"duplicate": false, "decision": {"action": "start-investigation", "target": "CASE/S-26-1164",
  "name": "Alex Example", "role": "QA manager", "decided_at": "2026-11-03T15:00", "request_id": "g-start-1",
  "proposal_id": "CASE/S-26-1164/start-investigation/CASE/S-26-1164/2026-11-03T15:00/1",
  "source_table": "ledger.proposals",
  "source_record_id": "CASE/S-26-1164/start-investigation/CASE/S-26-1164/2026-11-03T15:00/1",
  "step": null, "scope_version": null, "in_force": null}}}
```

- **Idempotent on `request_id`:** the same `request_id` with the same body returns the first decision with
  `duplicate: true` and writes nothing; with another body, 409.

| Status | Sentence | When |
|---|---|---|
| 400 | `start-investigation uses exactly run, as_of, request_id, action, target (the case), name and role; optional proposal_id.` | a field missing or extra, a value empty, longer than 240 characters or with a control character |
| 400 | `request_id must be 1-48 letters, digits, _ or -.` | |
| 400 | `Time must be a valid YYYY-MM-DDTHH:MM story time.` | |
| 404 / 409 | the run sentences of every action (no such run; incomplete run) | |
| 409 | `This confirmation was already used for a different decision.` | the `request_id` was used with another body |
| 409 | `Decide at the current run clock. Refresh records first.` | `as_of` is not the cursor |
| 409 | `No case of this run with this id is open at this clock; there is no investigation to start.` | |
| 409 | `The start of the investigation of this case was already confirmed by <name> (<role>) at <time>.` | a second confirmation with a new `request_id` |
| 409 | `There is no proposal to start the investigation of this case: no procedure was pinned when the case opened.` | an older case, or one opened while the definition could not be read |
| 409 | `Proposal is no longer current or does not match the action.` | a `proposal_id` that is not the case's open start proposal |
| 503 | `The recall procedure cannot be read now; the server's log says why. The rest of the twin is served.` | the definition did not load |

No refusal repeats the `target` sent.

### What the ledger now holds: the pin and `write_order`

#### `procedure_pins` — the procedure that applied to a case

A table of the run's ledger, created with the other ledger tables on the first write (an older ledger gains it on its
next write): `case_id` (primary key), `pinned_at`, `procedure`, `definition_hash`, `pin` (JSON text).

- **Written once, when the case opens**, in the same transaction, at the case's story time (`pinned_at` = the case's
  `opened_at`). **Never rewritten**: if the documents change later, the pin still says what applied.
- **Made from a fresh load at that moment**: `twin_playbook.load()` reads the definition and the eight masters again,
  and `twin_playbook.pin()` keeps `{procedure, definition_hash, documents: [{number, version, hash}]}` (7 documents
  today: RP-01, AP-01, NT-01, SC-01, EM-01, HR-01, IM-01). So the pin holds what is in force when the case opens, not
  what was loaded when the server started. A definition that loads then becomes the server's definition in use.
- **If the load fails**: no pin, no proposal for that case, and the log line "Case <id> opened while the recall procedure
  cannot be read (<reason>): no procedure is pinned and no proposal 'Start the investigation' is made for it."
- It obeys the as-of rule: hidden before its time, identical after any later write and after a restart. A ledger made
  before this change has no pin: its cases read as "no procedure pinned"; nothing fails.

#### `write_order` — the order in which the ledger wrote a row

A whole-number column on `decisions` and `agent_runs`: 1 + the largest value in either table, given to every new
decision (every action, `confirm_match` and `sign_scope` included) and every new agent run. It is needed because a
signature and the end of an agent step can carry the same story time. Rows written before this change have none and
are ordered by time, then rowid, before the numbered rows. An older ledger gains the column on its next write.
**No read shows it** (not `decisions`, not `agent-runs`, not the duplicate answer of an action). The Supervisor's log
rows (wave 3) will join the same count.

### `GET /api/procedure` — the Supervisor's procedure, and each case's steps

Not a door tool (not in `INPUTS`, not in `AGENT_READS`): the Supervisor's own state is not evidence an agent should
quote. It reads under the work lock, like the record reads. One call takes about 15 ms (median, alarm A).

#### Without a run: `GET /api/procedure` — the definition in use

No parameter. `{"synthetic": true, "data": {...}}`:

| Field | What |
|---|---|
| `procedure` | `RP-01` |
| `title` | `Withdrawal and recall procedure, as the Incident Supervisor runs it` |
| `file` | `recall_procedure.json` |
| `definition_hash` | SHA-256 of the definition file's text (`499faac4…` today) |
| `documents` | `[{number, title, version, hash}]` — what a case opened now pins (7 rows) |
| `steps` | the 9 steps in the file's order: `{id, mark, who, title, kind, doc, section, also: [{doc, section}], agent (or null), approval: null or {action, roles, doc, section}}`; the step of kind `investigation` also has `investigation: [...]`, its three agent steps in their order (`4.4a` regulatory-notification, `4.4b` lot-scoping, `4.4c` root-cause) |
| `actions` | `{doc, section, kinds: [{kind, title, drafted_by, wording: {doc, section}, approval: {action, roles, doc, section}}] (5 kinds), after_signature: {hold: [...], withdrawal: [...], recall: [...]}}` |
| `limits` | `{steps_per_chain: 6, chains_per_run: 12, doc: "RP-01", section: "5"}` |

`mark` is one of `=` `?` `~` `!`; `who` one of `rule`, `agent`, `person`, `code`; `kind` one of `mail_check`,
`confirm_match`, `propose_start`, `investigation`, `approve_action`, `sign_scope`, `plan_actions`, `close` (and
`agent_run` for the investigation's steps). Example of one step:

```json
{"id": "4.3", "kind": "propose_start", "mark": "?", "who": "rule", "title": "Start the investigation",
 "doc": "RP-01", "section": "4.3", "also": [{"doc": "HR-01", "section": "2.1"}], "agent": null,
 "approval": {"action": "Start the investigation", "roles": ["qa_manager"], "doc": "AP-01", "section": "3"}}
```

"The definition in use" is the latest definition that loaded: at the server's start, or at the latest case-open (see the pin above).

#### With a run: `GET /api/procedure?run=<run>&as_of=<time>`

The same `data`, the run envelope of every record read (`synthetic`, `run`, `cursor`, `as_of`), and
`cases: [...]`, one item per case open at that clock (sorted by case id; empty before the first case):

| Field | What |
|---|---|
| `case_id`, `opened_at` | from the ledger |
| `opened_by` | `"mail"` (a `confirm_match` decision opened it) or `"report"` (the laboratory's structured report did) |
| `left_dairy` | true when a despatch line with packs of a lot of the case's list is recorded at or before the clock (the notice's "packs at customers + on our trucks > 0") |
| `pin` | `{procedure, definition_hash, documents: [{number, version, hash}], pinned_at}`, or null for a case with no pin |
| `steps` | `twin_playbook.steps()`: every step in the file's order (the investigation as its three steps), each `{id, mark, who, title, doc, section, state, note, basis}`; null with no pin or when the records do not give a state |
| `next` | `twin_playbook.next_step()` (below); null likewise |
| `note` | null, or one of three fixed sentences (below) |

**`state`** of a step, closed list: `done`, `running`, `next`, `waits_for_you`, `skipped`, `failed`, `no_draft`, `later`.
`note` of a step is a fixed sentence or null (e.g. "skipped: the case opened from the laboratory's structured report",
"skipped: no lot of the list has left the dairy", "waits for a person to confirm the start",
"you may sign before the agents have finished", "no draft: a person writes it").

**`basis`** (on every step and every planned action): what the state rests on, closed list:

| `basis` | The state rests on |
|---|---|
| `decision` | a person's recorded decision (a `confirm_match`, the start, a signature) |
| `agent` | a recorded run of an agent whose purpose is fixed by its name (lot-scoping, root-cause) |
| `title` | a recorded run of a draft agent (regulatory-notification, recall-coordination) whose purpose and signature come from its drafts' fixed title words, or with no draft from when it was recorded: words a run's poster can write |
| `log` | a row of the Supervisor's own log (wave 3; never given today) |
| `records` | the run's records (whether a lot has left the dairy) |
| `none` | nothing recorded yet (`later`, `next`, or waiting for a first decision) |

Wave 5 must not let a person approve drafts whose kind rests on `title` alone.

**`next`**:

| Field | What |
|---|---|
| `due` | `[{step, agent, signature, purpose, title, doc, section}]` the agent steps that may start now, in the file's order (`purpose`: `investigation`, `first_notice`, `after_signature`) |
| `waits` | `[{kind, step, action, signature, roles, doc, section}]` what waits for a person; `kind`: `start_investigation`, `sign_scope`, `approve_action` |
| `planned` | `[{kind, title, signature, signed_step, state, drafted_by, drafts, roles, doc, section, approved, basis}]`; `state`: `being_drafted`, `drafts_ready`, `approved`, `earlier_draft_approved`, `no_longer_in_force`, `no_draft`; `approved` null (approvals come with wave 5) |
| `done` | true when nothing is due, nothing waits and nothing runs |
| `reason` | a fixed sentence, e.g. "Nothing is due: the investigation starts when a person confirms it (RP-01 §4.3)." or "Steps are due; the chain starts them one after the other, in the order of the procedure." |
| `failed` | `[{step, agent, signature}]` |
| `skipped` | `[{step, condition, note}]`; `condition`: `opened_by_report`, `no_lot_left_dairy`, `signed_before_first_notice` |
| `signed_before` | null, or `{signature, steps}`: the investigation steps that had not ended when the scope was signed |
| `chain` | `{open, running, steps_started, steps_limit, chains_in_run, chains_limit}` (no chain exists yet: `open` false, `chains_in_run` 0) |
| `limit_reached` | null, `"steps_per_chain"` or `"chains_per_run"` |

**The three `note` sentences of a case:**

- `No procedure was pinned when this case opened: it opened before the recall procedure was in force in this twin, or while the procedure could not be read. Its steps are not shown.` (`pin`, `steps`, `next` null)
- `The procedure has changed since this case opened; its steps are shown with the procedure in use now.` (the pin differs from the definition in use; `steps` and `next` are given)
- `The steps of this case cannot be worked out from its records.` (`steps` and `next` null, `pin` kept; the server's log names the case and the fault once; the other cases of the answer are whole)

How a step turns "done" in this wave: there is no log yet, so an investigation step is done when a completed run of
its agent is recorded for the case (runs started by hand with today's buttons count).

Example (alarm C, after the start, with one hand-made lot-scoping run and one first-notice draft; trimmed):

```json
{"synthetic": true, "run": "m2-C", "cursor": "2026-11-03T15:00", "as_of": "2026-11-03T15:00", "data": {…the definition…,
 "cases": [{"case_id": "CASE/S-26-1164", "opened_at": "2026-11-03T15:00", "opened_by": "report", "left_dairy": true,
  "pin": {"procedure": "RP-01", "definition_hash": "499faac4…", "documents": [{"number": "RP-01", "version": 1, "hash": "62273748…"}, …6 more], "pinned_at": "2026-11-03T15:00"},
  "note": null,
  "steps": [{"id": "4.1", "mark": "~", "who": "agent", "title": "Check the laboratory mail", "doc": "RP-01", "section": "4.1", "state": "skipped", "note": "skipped: the case opened from the laboratory's structured report", "basis": "decision"},
            {"id": "4.3", "mark": "?", "who": "rule", "title": "Start the investigation", "doc": "RP-01", "section": "4.3", "state": "done", "note": null, "basis": "decision"},
            {"id": "4.4a", "mark": "~", "who": "agent", "title": "First notice to the authority (draft, not released)", "doc": "RP-01", "section": "4.4", "state": "done", "note": null, "basis": "title"},
            {"id": "4.4b", "mark": "~", "who": "agent", "title": "Lot Scoping: challenges the rule's list", "doc": "RP-01", "section": "4.4", "state": "done", "note": null, "basis": "agent"},
            …7 more (11 rows)],
  "next": {"due": [{"step": "4.4c", "agent": "root-cause", "signature": null, "purpose": "investigation", "title": "Root-Cause: likely causes", "doc": "RP-01", "section": "4.4"}],
           "waits": [{"kind": "approve_action", "step": "4.5", "action": "first_notice", "signature": null, "roles": ["qa_manager", "on_call_duty_manager"], "doc": "AP-01", "section": "3"},
                     {"kind": "sign_scope", "step": "4.6", "action": null, "signature": null, "roles": ["qa_manager"], "doc": "AP-01", "section": "3"}],
           "planned": [{"kind": "first_notice", "title": "First notice to the authority", "signature": null, "signed_step": null, "state": "drafts_ready", "drafted_by": "regulatory-notification", "drafts": ["AR-regulatory-notification-CASE/S-26-1164-hand/F01"], "roles": ["qa_manager", "on_call_duty_manager"], "doc": "AP-01", "section": "3", "approved": null, "basis": "title"}],
           "done": false, "reason": "Steps are due; the chain starts them one after the other, in the order of the procedure.",
           "failed": [], "skipped": [{"step": "4.1", "condition": "opened_by_report", "note": "skipped: the case opened from the laboratory's structured report"}, …1 more],
           "signed_before": null, "chain": {"open": false, "running": false, "steps_started": 0, "steps_limit": 6, "chains_in_run": 0, "chains_limit": 12},
           "limit_reached": null}}]}}
```

On a fresh run before the confirmation: `next.due` is empty, `next.waits` starts with `start_investigation`, and the
reason is "Nothing is due: the investigation starts when a person confirms it (RP-01 §4.3)." After the confirmation, on
alarm A and on alarm C (lots of both have left the dairy at 15:00): `due` = 4.4a (first notice), 4.4b, 4.4c; `waits` =
`sign_scope`.

**As-of rule:** at a clock before the case, `cases` is empty; an answer at a clock is identical after any later write
and after a restart (it is built from the ledger and the records at that clock only).

**Errors:**

| Status | Sentence |
|---|---|
| 400 | `procedure takes run and as_of together, or neither.` |
| 400 | `Unknown parameter.` · `Missing or empty parameter.` · `Each parameter must appear once.` |
| 400 | `Time must be a valid YYYY-MM-DDTHH:MM story time.` · `run must be a safe name: 1-48 letters, digits, _ or -.` |
| 404 | `Run does not exist. Create it explicitly first.` |
| 409 | `This run has only been generated up to <cursor>. Advance it first (POST advance), or read at or before that time.` |
| 503 | `The recall procedure cannot be read now; the server's log says why. The rest of the twin is served.` |

### The executable procedure and the two modules that read it

**`backend/twin/recall_procedure.json`** — the recall procedure as the Supervisor runs it, written by a person from
RP-01 and AP-01 and reviewed: the steps in order, who acts, which approval each needs, the investigation's three agent
steps in their order, the actions planned after each kind of signature, the limits. Every step and action cites a
document and a section of `procedures/`.

**`backend/twin/twin_playbook.py`** — loads the definition (`load`: refuses a file it cannot read whole, checks every
citation and every listed version against the masters, one plain sentence), `pin`, `draft_kind`, and the two pure
functions `steps(procedure, state)` and `next_step(procedure, state)`. No model, no clock, no network.
**The hard rule: no model derives the steps from the documents.** The order, the gates and the lots come from this file
and from the rule; documents explain and give wording only.

**`backend/twin/twin_incident.py`** — builds the playbook's `state` for one case from the ledger's rows at a clock (the
decisions with `in_force`, the agent runs with their purpose, `opened_by`, `left_dairy`, `write_order`), the
definition's view for the read, the `basis` of each row, the proposal's fixed reason and the read's fixed notes. Pure
given the rows.

**The known limit (until wave 3):** what a recorded run of Regulatory Notification was for (the first notice, or the
notices after a signature) and which signature it belongs to are read from its drafts' fixed title words; any local
process can post an agent run with any title. Wave 3 records what the chain asked for when the job starts (the log's
step rows carry the agent and the signature); titles then stay only a fallback for runs made by hand. Until then such
rows carry `basis: "title"`, and nothing acts on the state: no job is started from it, and the only proposal made from
it is the start.

### Test groups

| Group | Count | What |
|---|---|---|
| `procedures` | 31 | `tests/twin/procedures/test_procedures.py`: the eight masters' form, the reader, containment, the copies' stamps |
| `procedurereads` | 14/14 | `tests/twin/procedures/test_procedure_reads.py`: the reads `procedure-docs` and `procedure-doc` and the files, on servers of their own |
| `playbook` | 76 | `tests/twin/agents/test_playbook.py`: the definition's loader and the pure functions |
| `incident` | 22/22 | `tests/twin/agents/test_incident.py`: the pin, the proposal, the action, the read `procedure`, the as-of rule, an old run |
| `agentmodules` | 17 + 52 + 41 + 15 | the 15 are `tests/twin/agents/test_procedure_grounding.py`: what a document reading may back |

**Not built yet:** nothing starts the investigation's agents after the confirmation; each is still started by today's
button (`POST agent-jobs`), and `next.due` says what would be due, but nothing acts on it. The Supervisor's log (chain
started, step started or ended, stage) has no table and no rows: `log` is empty, `chains_in_run` is 0 and no `basis` is
`log`. Stop of a chain, "confirmed, not started" with Start, and "Run again" are not built. "Check the laboratory mail"
is not run by the Supervisor (path row 1), and "Confirm the match and start the investigation" in one click is not built:
today a mail-opened case needs the match, then the start, as two decisions. (Waves 3 to 5 have since built the log, the
chain, the mail check and the approvals: see their sections.) The page's parts (the list of documents and the reader, the steps, the status line, the proposal's
card label) are page tasks (2I, 2O and later), built separately. The fixed wording read from NT-01 by code, the second
chance for an agent, and the Foundry version are not built.

## Wave 5 of the Incident Supervisor: the planned actions after the signature, one approval per kind (18 November 2026)

Tasks 5A, 5B and 5C. Tests: group `agentjobs`
(`tests/twin/agents/test_planned_actions.py`, 7 tests, with the stub Supervisor) and group `actions` (the rewritten
test of `sign_scope`).

**The planned actions (5A).** A signature in force makes the rule plan the next actions of its signed step
(`recall_procedure.json`, `actions.after_signature`): hold → the update to the authority; withdrawal → the update,
the customer notices, the customer instructions; recall → the same and the consumer notice. Each is tied to that
signature (`signature`: its `request_id`). They are not rows of `ledger.proposals`: the read `procedure` gives them in
`cases[].next.planned`, worked out by `twin_playbook.next_step` from the ledger at `as_of`, so they obey the as-of rule.
When the list of lots changes or a later signature replaces the first, its actions read `no_longer_in_force` (an
approval they had stays shown in `approved`). Each row: `kind`, `title`, `signature`, `signed_step`, `state`
(`being_drafted`, `drafts_ready`, `approved`, `earlier_draft_approved`, `no_longer_in_force`, `no_draft`),
`drafted_by`, `drafts` (the finding ids of the latest completed run of the step that drafts it), `roles` (AP-01),
`doc`, `section`, `basis`, `approved` (null or `{name, role, at, drafts}`). The first notice is a planned action of
its own, without a signature. The drafts after a signature are written by the chain (`POST agent-jobs`,
`agent: "incident-run"`, step 4.7, one step per drafting agent); a signature only records, the page starts the chain
with "Start the drafts".

**The stage, a row of the Supervisor's log.** At each change of a case's stage after a signature, the server writes one
row `event: "stage"` (`step`, `agent` null; `signature` the signature that counts; `by` "Incident Supervisor"; `at` the
run's clock), with one of two fixed sentences in `state`:
- "Stage: the scope is signed for a <hold|withdrawal|recall>; the rule plans the actions of this step (RP-01 §4.7)."
  (written with the signature, in its transaction)
- "Stage: the signature is no longer in force (<the read's reason>); its planned actions are withdrawn." (written by
  the next refresh of the case, `advance` or `intake`, that finds the list changed)

A stage row is written only when the signature or the sentence differs from the case's last stage row; a case with
no signature or with no pinned procedure has none.

**`POST actions`, action `approve_action` (5B)** — a named person approves ONE kind of planned action, on the exact
drafts shown.

```json
{"run":"demo-A","as_of":"2026-11-03T15:01","request_id":"ok-1","action":"approve_action",
 "target":"CASE/S-26-1159","kind":"customer_notices","signature":"sign-1",
 "drafts":["AR-…/F02","AR-…/F03"],"name":"Alex Example","role":"QA manager"}
```

Exactly these fields; `signature` for every kind but `first_notice`, which has none. `drafts`: the ids the page
showed, every recipient's (1 to 60, any order). `as_of` must equal the run cursor. It records one `ledger.decisions`
row and nothing else: nothing is sent, no agent is started, the clock does not move. Refusals, nothing written:
- 400: "approve_action uses exactly run, as_of, request_id, action, target (the case), kind, drafts (the ids of the
  drafts shown), name and role, and signature for every kind but the first notice."; an unknown `kind`.
- 409, fixed sentences: "The approval matrix (AP-01 §3) lets only the <roles> approve this action." (the role is
  compared without case with AP-01's words for the kind); "This action is not planned for this case and this
  signature at this clock."; "This action is no longer in force: its signature was replaced or the list of lots
  changed. Read the new list and sign it again."; "There is no draft of this action to approve: a person writes
  it."; "The drafts of this action are being written; approve them when they are ready."; "This action is already
  approved by <name> (<role>) at <time>."; "These drafts were not asked for by the Incident Supervisor (they were
  recorded by hand); they cannot be approved here." (the row's `basis` is `title`, review 2Q); "The drafts have
  changed since they were shown; read them again and approve what is shown."
- The same `request_id` with the same body returns the first decision with `duplicate:true`; with another body, 409.

The row in the `decisions` read: `action` `approve_action`, `target` the case, `name`, `role`, `decided_at`,
`source_table` `ledger.agent_findings`, `source_record_id` the hash, and `kind`, `signature`, `drafts` (sorted),
`drafts_hash` (SHA-256 of the JSON `[[finding id, title, text], …]` of the drafts in the order of their ids, as the
server writes JSON: sorted keys, ASCII). `in_force`: true while the signature it belongs to is in force (always true
for the first notice); false with `not_in_force_because` "its signature is no longer in force". A ledger made before
it gains the column `approval` on its next write. After a run again of a draft agent, the action reads
`earlier_draft_approved` ("an earlier draft is approved; the newer draft is not") until a person approves the newer
drafts.


## Wave 5b of the Incident Supervisor: the other doors (Teams, Copilot) (18 November 2026)

Tasks 5H, 5I and 5J, for the Teams door (`doors/README.md`). Tests: group `actions` (`test_door_mark_is_true_and_needs_the_door`,
`test_door_mark_on_a_ledger_made_before_it`), group `hardening` (`test_7_door_token`), group `qualitysignal`
(`test_20_the_same_mail_twice_is_refused_once`, `test_21_an_inbox_made_before_the_source_takes_one`).

**The door token.** The server reads `TWIN_DOOR_TOKEN` once, when it is made (`make_server`), and takes it out of its
own environment, so no agent process it starts inherits it. None set: the twin has **no door**. A token shorter than
32 characters is not taken either: the log says "The door token in TWIN_DOOR_TOKEN is shorter than 32 characters: the
twin has no door." A token taken is logged as "A door token is set: Teams and Copilot may write decisions through
it." The token itself is never logged, never put in an answer, never written to a run.

A door sends it on any POST as one header `Authorization: Bearer <token>`. The server compares it with
`hmac.compare_digest` (the time does not depend on where the first wrong character is; it can depend on the length).
Checked after the guards of every POST (Host, Content-Length, Content-Type, the JSON body, a foreign `Origin`), before
the route's own work. Refusals, all 403, nothing written or started:
- a header while the twin has no token: "This twin has no door token: only the page can write here."
- two headers, or a scheme other than `Bearer`: "Send the door token once, as Authorization: Bearer followed by the
  token."
- any other token (an empty one included): "The door token is not accepted."

No `Authorization` header: the request is what it was before wave 5b.

**`POST actions`: through which door (5H).** Every action (`confirm_match`, `sign_scope`, `start-investigation`,
`approve_action` and the six explicit actions) takes two optional fields besides its own:
- `channel`: `page`, `teams` or `copilot`. Absent: `page`. Another value: 400 "channel must be page, teams or copilot."
- `signed_in_as`: who was signed in at that door (the door's own word, for example the user principal name). Required
  with `teams` or `copilot`, refused with `page`; text of at most 240 characters, no control character: otherwise 400
  "signed_in_as is required with a channel other than page and refused with page: text of at most 240 characters."
- `teams` or `copilot` without the right token: 403 "A decision through Teams or Copilot needs the door token."

The two fields are taken out of the body before the action's own checks, so each action's field set and sentences
are unchanged, and the stored `request` holds the body without them. The row keeps them in two columns of
`ledger.decisions`, `channel` and `signed_in_as`, added to an older ledger on its next write. The same `request_id`
given again is the same decision only through the same door, signed in as the same person; otherwise 409 "This
confirmation was already used for a different decision." (an e-mail already confirmed under another `request_id` is
given back as before, with the door it was decided through).

**The `decisions` read.** Every row has `channel` and `signed_in_as`. A row written before wave 5b (no column, or a
null) reads `channel: "page"`, `signed_in_as: null`; so does every decision of the page. The inbox's `decision` (read
`inbox`, and the answer of `confirm_match`) carries the same two fields. The page prints "through Teams, signed in as
<signed_in_as>" (or "through Copilot, …") beside "! Decided by a person" (`frontend/twin-decisions.js`, and the
layout's decision line in `frontend/twin-page.js`); nothing for the page.

**`POST agent-jobs`.** The right token stands in for the page's `Origin`: a start without `Origin` is accepted with it
(then checked as before: fields, run, cursor, case, one job at a time). A foreign `Origin` stays refused, token or not,
and a browser's `Sec-Fetch-Site` other than `same-origin` too. `POST agent-jobs/stop` is unchanged: it still needs the
page's own `Origin` (the doors need the start only).

**`POST inbox`: the mail's own id (`source`).** Optional `source` beside `run`, `as_of`, `email`: the mail's id in the
door that forwarded it (for example an Internet message id), 1 to 512 visible characters, no spaces; otherwise 400
"source must be the mail's id: 1 to 512 visible characters, no spaces." A `source` already kept in the run's inbox is
refused, whatever the text and the time: 409 "This mail was already received as MAIL-0001; the same source is not
kept twice." Nothing is written and the clock does not move. Without `source` the rule of before holds (the same text
at the same minute is the same message, `duplicate:true`). Stored in `lab_inbox.source` (unique; added to an older
inbox on its next write); the answer's `data` has `source` (null without one); the read `inbox` does not show it.
`source` needs no token.

**What the token protects, and what a local program can still do.** The token protects one thing: the truth of the
mark "through Teams" (or Copilot). Without it no decision reads as made through a door. It is not an access control
of the twin:
- Any program on this machine can still write to the twin without a token, as the page does: decide any action at
  the cursor with any typed name and role (`channel` page), sign a scope, approve an action, post an e-mail, move the
  clock, record an agent run; it can send the page's `Origin` header too, so the `Origin` rule of `POST agent-jobs`
  only stops browser pages of other sites, not local programs.
- Names, roles and `signed_in_as` are what the sender says. The twin does not check `signed_in_as` against any
  directory: the mark is as true as the door's own check of who is signed in. A holder of the token can write any
  `signed_in_as`.
- Whoever can read the server's environment or memory, or the door's configuration, has the token: on this machine
  that is the user account that runs them. The traffic is plain HTTP on 127.0.0.1, not encrypted.
- A wrong token is refused every time, without a limit on tries; a token of 32 characters or more, random, makes
  guessing useless.

## Review 5F: roles of the person's decisions, and what the approval form shows (18 November 2026)

- **Roles.** `confirm_match`, `start-investigation` and `sign_scope` take only a role their step of the procedure
  allows (`recall_procedure.json`, which repeats AP-01 §3: the QA manager for all three), with the check
  `approve_action` already had (compared without case or outer spaces; stored as typed, trimmed). Otherwise 409, nothing
  written, one of these sentences:
  - `The approval matrix (AP-01 §3) lets only the QA manager confirm the match of a laboratory e-mail.`
  - `The approval matrix (AP-01 §3) lets only the QA manager start the investigation.`
  - `The approval matrix (AP-01 §3) lets only the QA manager sign the scope.`

  The check comes after the replay of a decision already recorded, so a decision recorded before it, with another role,
  is still given back, read and in force as it was: nothing is migrated. When the procedure cannot be read, the
  confirmation of a match still takes the QA manager; the start and the signature answer 503 as before. The page offers
  these roles as a list (the mail dialog, the dialog and the layout's Approve for the start, the sign form).
- **The approval form (page only).** In the notice tab, each kind's approval form draws the full text of exactly
  the drafts it approves, found by their finding id in any run of the case (not only the agent's latest run). A draft
  whose text the page has not read yet is named by its id with "The text of this draft is not read yet; it can be
  approved once it is shown." and the form is not drawn. The server's check of the approval is unchanged.

## Known limits of this proof of concept

My decision of 18 November 2026: this is a proof of concept; review 5F's other findings
are not fixed. What a local program can still do, as review 5F listed it:

- **Write any decision under any name.** `POST /api/actions` needs no Origin; a program can confirm a match, confirm the start, sign a scope and approve an action, with a role AP-01 allows typed in. There is no sign-in: the name and role on a decision are what was typed.
- **Post agent runs.** `POST /api/agent-runs` needs no Origin. A run posted without the step's token is recorded as made by hand: its drafts cannot be approved, but today it can still block the chain's drafts and stand in for an investigation step.
- **Start and stop agents.** The start and stop routes need the page's `Origin`, which a non-browser client sets itself. A program can hold the single job slot (and so the run's clock) for up to 660 s a step, stop the chain at any moment, and use up a run's chains.
- **Read the step's secret.** The token is in the child process's environment, readable by any process of the same Windows user; with it, a post during the step is taken as the step's run.
- **Read and change the files.** The runs folder (`data/runs/…`: run copy, plant state, ledger) and the procedure file are plain files of the user: a program can rewrite the ledger, the decisions and the log directly. Every check above holds only for writes that go through the server.
- **Fill the run.** Decisions, e-mails and signatures have no per-run bound except the 200 agent runs and the 1000 log rows (4D F7).

What a page of another origin cannot do: any write, start or stop (Origin, Sec-Fetch-Site, `application/json`, Host checks). What an e-mail sender can do was the subject of review 4D, which is not part of this repository; waves 3 to 5 add nothing reachable from an e-mail beyond the match the person confirms: the drafting agents read the records, and their drafts are approved only by a person on the exact text.
