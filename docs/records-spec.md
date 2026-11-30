# Records and tracking database: spec

**Status: Stage 1, revised after my review, 14 Nov 2026. The simulator itself was changed on 14 Nov 2026 by my decision (alarms B and D removed, no borrowed slicer); it is now at data version 11 (the lab testing design was revised the same day, see item 8; version 11 changed only alarm C's first scope) and `python deck/sim/gen_sim.py --check` passes. The generator `deck/sim/gen_records.py` and the query layer `deck/sim/query_records.py` exist and pass their checks against version 13 (15 Nov 2026; version 12 changed only texts, version 13 made the quantities coherent, see item 12). Both alarm worlds are built: `records.sqlite` (alarm A) and `records-C.sqlite` (alarm C), see item 9. The pasteuriser record and the routine findings were added on 15 Nov 2026, see item 10. The quality system (the recall case) and the ERP batch status were added the same day, see item 11.**

**Note of 15 Nov 2026 (later the same day).** The simulator is now at data version 13 and the records were extended in a second build (transport, real identifiers, daily cleans with the cut-short clean, lab receipt times, milk collection and history). **Section 16 at the end describes that second build. Where an earlier section differs from section 16, section 16 is right.** The earlier sections were not rewritten for it: the build was stopped near its end, before the spec was reworked. Checked on the stopped state: `python deck/sim/gen_records.py --check` passes for both alarms and `python deck/sim/query_records.py --check` passes (69 checks). The choices in section 16.10 were made during the build and have not been reviewed.


**What changed in this revision (my decisions of 14 Nov 2026).**

1. Two alarms only: A (positive swab on slicer 3) and C (the dairy's own product test finds a positive pack). Alarms B and D are dropped. Alarm C has its own worked story (section 7.6).
2. New section 9: routine sampling. The lab system holds a regular programme, not only alarm samples. Negative results are the evidence for "not involved".
3. Who analyses is settled: the dairy's QA takes and registers; the contract lab analyses (swabs and product samples). The quality manager (a role) is the contact who receives the report and signs the hold. An assumption, not verified.
4. No borrowed slicer. I chose "no borrowing": slicer 4 is not under repair, and line 4 stays on its own slicer 4 on every day. No lot was removed. Alarm A is now 100 window lots: 32 recalled = 16 affected + 16 uncertain, and 68 clear. In the cold store at the alarm: 4 recalled lots; 28 recalled lots are with customers. There is no slicer repair in this story (section 5.6).
5. The simulator itself was changed (data version 9 then, 10 now: item 8). Lots, trucks, pallets, deliveries and events are unchanged, except the `slicer` field of the 8 line 4 lots of Days −2 to +1 (now 4). Every value of the earlier "to re-read" notes was re-checked against `deck/data/sim-events.js` and is stated in this file.
6. Sections 9 to 14 of the first version are now 10 to 15. Points 2 and 4 of the 14-point table no longer apply.
7. End-to-end review of this revision (14 Nov 2026), with the worked values re-checked against data version 9. Five fixes: one database file per alarm (section 7.6); a `detail` column on `trk_events` so a sample still waiting for its result keeps its context (section 6.3); the worked lot's own routine product test, which is negative, is now in its story (sections 7.3, 7.4, 9.1); all four held hall A lots are named in alarm C's story; the routine swab rate no longer counts the check swab twice (section 9.2).
8. **Lab testing revised after expert research (14 Nov 2026, simulator data version 10).** I asked for a realistic view of lab testing. Two research notes (not in this repository) and a decision note (`docs/decision-lab-testing.md`) changed these things:
   - Zone 1 swabs: each slicer and the grater is swabbed on two days a week, three sites each time (blade or drum, infeed belt, outfeed chute), always at least three hours into the shift A run. The first of the two days is the first production day after the weekly deep clean (the verification swabs). The check swab 20 minutes after a clean is gone (section 9.2).
   - A **verified cleaning** is now: deep clean, a passed pre-start check, and three negative verification swabs. It counts as verified when their report arrives (section 9.2).
   - Zone 2 swabs (next to the lines) and zone 3 swabs (two drains per hall, twice a week) are new. The lab reports *Listeria* (any species) and *Listeria monocytogenes* in one test (section 9.3).
   - Swab reports come 48 hours after sampling, not 24. Alarm C's follow-up result and second scope move from Day +3 to Day +4 (section 7.6). The product test is unchanged and is read as a rolling check on the line: it never clears a lot, and a tested lot is not held for its result.
   - Alarm A: the scope is still signed on Day +2 15:35, but new swabs of the other machines and the shared points of hall B are taken at the alarm. The two held line 4 lots are released on Day +4 15:35, when those swabs are back negative (sections 7.5 and 9.6). A new subsection says how we know the other lots are not involved (section 9.7).
   - Ids are plain counters that rise with time. The pinned worked ids are gone and every worked id in this file is what the generator now produces (section 4). Maintenance jobs start after the last shift (section 5.6).
   - The simulator is at data version 10 (section 3 and `deck/sim/DATA.md`). Version 11 followed the same day; it changed only alarm C's first scope.
9. **Alarm C's world is built (14 Nov 2026, data version 11).** `python deck/sim/gen_records.py` now writes both files with one code path: the alarm is a parameter. Each world reads its own timeline from `sim-events.js` (alarm C: `scenarioLots.C`, `scenarioTrucks.C`, `scenarioEvents.C`). Alarm A's file and `tracking.js` are byte-identical to before. Section 7.6 now holds the generated ids of alarm C, and the checks cover both files (section 15, "Done means", 13). Choices made where this file was silent or wrong are marked in section 7.6 and listed as open point 10 (section 15).
10. **Pasteuriser record, routine findings, a repair (15 Nov 2026, approved by me; simulator data version 12, which changed only texts).** (a) Check 8 failed on alarm C: the simulator's evidence line for the tested lot now reads "The contract lab finds listeria in a finished pack with this lot code". The generator matched the old wording; it now matches stable facts (a product alarm, the lab system, the tested lot) and not the text. (b) New table `mes_pasteurisation`: one pasteuriser record per make-lot, synced into `trk_events` and `trk_evidence` (sections 5.1, 6.3, 6.4, 6.7). (c) The *Listeria* spp. drain swabs of the history are now three fixed routine findings, each closed by a re-clean of that drain and a negative re-swab after it (section 9.8). Every simulator-week id in this file is unchanged; history ids between 2026-07-29 and 2026-10-10 moved (section 9.4).
11. **The recall case and the lot status (15 Nov 2026, decision note `docs/decision-case-system-and-lot-status.md`).** (a) Rule 3 is now "store decisions, never calculated answers" (section 1). (b) A ninth source, the quality system (`qms_`, section 5.9): the recall case of each alarm world, its signed decisions with the lots each names, the notices sent, the replies received, the actions and the three routine findings as non-conformances. (c) The ERP holds a batch master and a batch status, and the holds and releases are stock postings with SAP movement types (section 5.4). (d) Customer master: sold-to and ship-to location numbers in new columns, contacts by role, and the dairy's own location number. (e) The sync writes new event types and evidence kinds (section 6) and the query layer has a `qms` namespace and a computed status block in `trace.lot` (section 11). (f) Worked rows of both alarms in section 7.7. Every existing row of every existing table keeps its content and its id; columns were only added (section 12). Part 2 (transport, pallet codes, material master, milk collection) comes later.
12. **Coherent quantities (15 Nov 2026, simulator data version 13, decision note `docs/decision-coherent-quantities.md`).** Every sliced lot is now cut from 3 make-lots whose kg follow from the lot (packs kg / cheese kg about 0.82); 24 make-lots a day in 8 vats; tankers of 25,500 to 32,000 L, unloaded in 40 minutes. The generator follows the data with three small changes: the older make-lots it adds get their kg by the same rule, the make start window and the number of make-lots a day come from `assumptions.json`, and the vat wash numbers count the make-lots of alarm A's timeline first. What moved: every make-lot code except `M2609-14` (and `M2609-08` to `-10` of `L263051A`), make orders, pasteuriser records, vat washes, tanker runs, farm pickups, the MES order numbers of every pack run and make order (`L263053A` 3273 to 3600) and 38 of the 69 maintenance work orders (a job planned on a vat that is busy that evening moves to a line, and the vats are now busy at other times). What did not move: every sample, submission, report, hand clean, delivery, pallet, stock move, decision, notice, reply and their ids. Worked values below are re-read from the generator. Not done yet (a later task): the history milk before 23 September (each make-lot still gets 2 or 3 tanker runs of its own), the four-week gap, pickup temperatures and farm samples, lab receipt times, cleaning durations, daily cleans.

This file is a design, written before the build. All data is synthetic.

A mark used in every worked example: a value with `*` is **new**: it is not in the simulator today, and was chosen for this spec. A value without `*` was read from `deck/data/sim-events.js` (data version 10; upstream values re-read from version 13) or `deck/sim/assumptions.json` on 14 Nov 2026. A generated id (a sample, a report, a work order and so on) is marked `*` too: it is the number the generator produces.

## 1. Purpose and scope

Today the simulator's seven systems are only labels on evidence lines (`SIM.systems`). The generator `deck/sim/gen_sim.py` (seed 12, `deck/sim/assumptions.json`) knows what happened, but nothing looks like what a dairy's systems would hold. I approved this plan: **mock each source system's records (layer 1), then copy them into one tracking database (layer 2).** The agents, later, read only layer 2. This spec comes first.

| In stage 1 (this spec) | Not in stage 1 |
|---|---|
| Tables, columns, ids, times and the as-of rule | Any code, any generated data |
| Two alarms: A (positive swab on slicer 3, hall B), then C (positive product test on one lot of line 1, hall A). The records plan covers A first, then C | Any other alarm. The food authority alarm (B) and the farm milk alarm (D) are dropped, in the simulator and in the records |
| First-alarm systems in full: MES, cleaning records, lab system, ERP, and (15 Nov 2026) the quality system. Other systems lighter | Customer systems, receiving advice, what a customer does with a lot after its reply (returns, destruction: a later step) |
| A 90-day history, mainly the routine programme (section 9), described in section 12 | Building the history (stage 2) |
| Query layer described in section 11 | Building it (stage 3) |

**Five rules that hold everywhere.**

1. **Synthetic only.** No real company, brand, lab or person. Real standards and regulations may be named.
2. **The dairy's side only.** The records hold only what the dairy sends, receives or holds. The last movement of a lot is the arrival at the customer's door. No records for shelved, sold or used. No receiving advice. What the dairy receives from a customer after a notice (receipt acknowledged, the quantity it says it has on hand) is a record of the dairy's quality system (section 5.9); nothing beyond that.
3. **Store decisions, never calculated answers** (15 Nov 2026; it replaces "no scope label in the database").
   - A decision is a record of a person's act: who signed, when, which lots, which action, on which evidence. The quality system writes it at the signature time, never before. Asked as of a time before the signature, the records show no decision.
   - A decision names only the lots it acts on, each with an action from a fixed list: `hold`, `withdraw`, `recall`, `release`, and a basis that names an existing record (a cleaning record, an offcut sheet, a lab report). No value anywhere says affected, uncertain, suspect or clear.
   - The lots of a decision and its signature time are copied from the simulator's signed scope. The records generator does not work out a scope.
   - What an agent proposes stays outside the database. Only what a person signed becomes a record. Any test of an agent runs before the first signature of its alarm.
   - The label a person sees ("restricted, recall signed v1, 3 of 4 customers acknowledged") is worked out on demand from the records (section 11). It is never stored.
4. **Append-only.** Nothing is edited. A correction is a new row that names the row it replaces.
5. **No future values.** A row never carries a value its source did not yet know.

**What is verified, assumed, not known.**

**Verified:** read from the generator files (values without `*`) or from a source read in this stage (section 13). **From earlier research (not in this repository):** not re-checked in this stage (sections 10 and 13 say so). **Assumed:** numbered in section 15. **Not known:** listed in section 15; nothing is assumed for it.

## 2. Two layers, one file

One SQLite file per alarm world (section 7.6): `deck/data/records/records.sqlite` is alarm A's world and `deck/data/records/records-C.sqlite` is alarm C's world. Both have the same tables and the same two layers. Where this file says `records.sqlite` without more, it means either file.

| | Layer 1: source records | Layer 2: tracking tables |
|---|---|---|
| What | Each source system's own tables, own ids, own clock | `trk_*` tables, the same facts in one shape |
| Prefixes | `mes_`, `cip_`, `lims_`, `erp_`, `wms_`, `cmms_`, `mc_`, `forms_`, `qms_` | `trk_` |
| Written by | The generator, per system, with that system's habits (late, paper, versions) | A **sync step** that copies. It never invents |
| Read by | Only the sync step and the tests | The simulator's extract `tracking.js` (not in this repository), the outbound documents, the query layer and later agents |
| Ids | The system's own (`S-26-1153`, `80090`, `P102152`) | The same ids, plus `source`, `source_table`, `source_record_id` |

Flow: `gen_records.py` (stage 2) writes layer 1; the sync writes layer 2; layer 2 feeds `tracking.js`, the `out_*` documents, the query layer and the agents.

**The sync step copies, never invents.** Every `trk_` row has `source`, `source_table`, `source_record_id`, `t_event`, `t_recorded` and `supersedes`. If a fact is not in a layer 1 row, it is not in layer 2. A test (section 15) checks that every `trk_` row points to a layer 1 row.

**Layer 1 conventions.**

- One primary key per table, in the system's own format.
- A row that spans a period (a run, a stop, a clean, a work order) has `t_start`, `t_end`, and **two recorded times**: `t_recorded_start` and `t_recorded_end`. The row is the system's final state, written once by the generator. The sync reads it in recorded-time order and writes two `trk_` rows, each at its own recorded time. This is the one choice used for every spanning table, so there is no future value in layer 2.
- A layer 1 table never carries a calculated answer. A decision row of the quality system is a person's signed act (rule 3), written at its signature.
- A status that changes over time (a case, an action, a non-conformance, a recall line, a batch) is a new row at each change, with its own recorded time. Nothing is updated in place.
- A correction or a new version is a new row (for example `lims_results` v2). Nothing is overwritten.

## 3. Times, versions and the as-of rule

**Format.** ISO local text, `YYYY-MM-DDTHH:MM`, the plant's wall clock. Text in this format sorts in time order, so `<=` on the text is `<=` in time.

**Simulator minutes.** `m` = minutes since `2026-10-25T00:00` (Day −7 00:00). Day 0 = `2026-11-01`. `m = ((day + 7) * 24 + hour) * 60 + minute`. The reverse: date = `2026-10-25` + `floor(m / 1440)` days; time = `m mod 1440`.

| Moment | ISO | Day | m |
|---|---|---|---|
| Last verified cleaning starts (generator value; a deep clean) | 2026-10-28T22:30 | Day −4 | 5,670 |
| Verification swabs of slicer 3 taken (first run after the clean) | 2026-10-29T09:30* | Day −3 | 6,330 |
| Their reports issued (the clean counts as verified) | 2026-10-31T08:00* | Day −1 | 9,120 |
| Run of L263053A starts | 2026-11-01T06:05 | Day 0 | 10,445 |
| Alarm swab taken | 2026-11-01T10:30* | Day 0 | 10,710 |
| Alarm (lab report v1) | 2026-11-03T15:00 | Day +2 | 13,860 |
| New swabs taken at the alarm | 2026-11-03T15:10* | Day +2 | 13,870 |
| Scope signed | 2026-11-03T15:35 | Day +2 | 13,895 |
| Lab report v2; reports of the new swabs | 2026-11-05T15:00* | Day +4 | 16,740 |
| Held line 4 lots released (simulator time) | 2026-11-05T15:35 | Day +4 | 16,775 |
| End of generated data | 2026-11-06T18:00 | Day +5 | 18,360 |

The times of alarm C are in section 7.6.

**Limits, stated once.** The clock change on 25 Oct 2026 is ignored. All systems share one clock in stage 1: there are no offsets between systems. The earlier proposal's "clock offset on one controller" gap is left out.

**Two times on every row.**

| Time | Meaning |
|---|---|
| `t_event` | When it happened |
| `t_recorded` | When the source system wrote it. Paper: when the sheet was typed in. Lab result: when the report was issued |

Sync is treated as instant in stage 1, so there is no separate "ingested" time. The earlier proposal (§2) wanted `t_ingested`. It can be added later if a sync delay is to be shown (see "Open points").

**When each source writes `t_recorded` in stage 1.**

| Source | Recorded at |
|---|---|
| MES run, stop | Start of the run or stop; the end values at the end |
| Cleaning record | When the sheet is signed, which is the end of the clean (both start and end are recorded then). The pre-start check is recorded at its own time |
| Lab: sample | When the sample is registered, ten minutes after it is taken* |
| Lab: result | When the report is issued. A swab report: 08:00 on the second day after sampling*. A product report: 48 hours after sampling |
| Offcut sheet (paper) | When it is typed in: next day 08:00* (the plant works every day) |
| WMS | At the move; a pallet load is confirmed at departure* |
| ERP | Goods issue at departure*; delivered at arrival* |
| Milk collection | Arrival, unload end |
| Maintenance | Work order opened, closed |
| ERP batch status | At the change: the start of production (unrestricted), the signature of a withdraw or recall decision (restricted) |
| Quality system | At the act: a case opened, a status changed, a decision signed, a notice sent, a reply received, an action opened or done. Stage 1: no lag |

**Append-only and versions.** A row that replaces an earlier row has `supersedes` = the `source_record_id` of the row it replaces (same `source_table`). A lab report v2 supersedes v1 this way.

**The as-of rule.** `as_of(t)` returns the rows with `t_recorded <= t`, **minus** every row R for which some row S exists with `S.supersedes = R.source_record_id`, same `source_table`, and `S.t_recorded <= t`. So v1 is shown until v2 is recorded, and hidden from then on. A correction that exists at the source but is not recorded yet does not hide the old row. A chain (v3 supersedes v2) works the same way. A branch (two rows superseding one row) is an error and is rejected by the tests.

A pack run gives two `trk_events` rows (`run_start` at the start, `run_end` with the packs at the end) with the same `source_record_id`; `event_type` tells them apart.

## 4. Ids

Formats match the simulator. New ids take their formats from a research note on systems of record (not in this repository) or are proposed here.

| Thing | Format | Example | Status |
|---|---|---|---|
| Pack lot | `L` + yy + day of year + line + shift | `L263053A` | In the simulator |
| Make-lot | `M` + yy + block + `-` + sequence | `M2609-14` | In the simulator |
| Tanker | `T-` + 4 digits | `T-1031` | In the simulator |
| Tanker run | tanker + `/` + date + `/` + run number | `T-1031/2026-09-20/1` | New. The simulator has no run id for the make-history tankers |
| Farm | `F-` + 4 digits | `F-0412` | In the simulator |
| Pallet | `P` + 6 digits from `P100001`, numbered at loading | `P102152` | In the simulator |
| Truck | `TR-` + day of year + sequence | `TR-306-2` | In the simulator |
| Customer | 13-digit location number (GLN) | `4012345000030` | In the simulator |
| Equipment, line, hall | `SL-n` slicer, `LN-n` line, `VAT-n` vat, `GR-5` grater, `HALL-A` and `HALL-B` halls (a place, used for drain swabs) | `SL-3`, `LN-3`, `VAT-2`, `GR-5`, `HALL-B` | New. The simulator has plain numbers (slicer 3). The grater of line 5 is new (assumption 29). A zone 2 swab names its line, a zone 3 swab its hall |
| Cleaning | `CIP-` + yy + day of year + equipment code + sequence | `CIP-26301-SL3-1`, `CIP-26302-GR5-1`, `CIP-26211-HALLB-1` (a drain re-clean) | New |
| Pasteuriser | `PAST-n`, three pasteurisers | `PAST-1` | New (15 Nov 2026) |
| Pasteuriser record | pasteuriser + `/` + start time | `PAST-1/2026-09-20T07:30` | New. The historian's run reference. Not a counter: one pasteuriser runs one vat at a time, so the start time names the run |
| Sample | `S-` + yy + a counter, 4 digits at least | `S-26-1153*` | New in the simulator; the format is in the research note. The counter starts at 1 at the start of the history and rises with the time the sample was taken |
| Lab submission | `SUB-` + yy + a counter, 4 digits at least | `SUB-26-1153*` | New. Rises with the time sent |
| Lab report | yy + `-` + a counter, 5 digits, with a version | `26-01159*` v1, v2 | New. Format from the research note. The counter starts at 1 and rises with the time the report is issued |
| Lab result row | report + `/v` + version | `26-01159/v1` | New. This is the `source_record_id` |
| ERP delivery | 5 digits from 80001, one per truck | `80090` | New. Here: 80001 + rank of the truck in dispatch order (load start, then truck id) |
| Stock status | `SS-` + yy + a counter, 4 digits at least | `SS-26-0001*` | New. Rises with the effective time |
| Warehouse move | `MV-` + yy + a counter, 4 digits at least | `MV-26-5020*` | New. Rises with the recorded time |
| Work order | a counter, 4 digits at least | `0064*` | New. Format from the research note. Rises with the open time |
| MES order number | one counter for make orders and pack-run orders, 4 digits at least | `3600*` (the run of `L263053A`), `2886*` (make-lot `M2609-14`) | New. Rises with the start time |
| Material document | `49` + 8 digits | `4900000001*` | New (15 Nov 2026). SAP style, one per stock posting. Rises with the effective time |
| Batch status row | `BS-` + yy + a counter, 4 digits at least | `BS-26-0972*` | New. Rises with the effective time |
| Recall case | `QC-` + yy + a counter | `QC-26-0001*` | New. One case per alarm world |
| Case status, action status, non-conformance status, recall line status | parent id + `/` + sequence | `QC-26-0001/2*`, `RL-26-0073/3*` | New |
| Decision | `QD-` + yy + a counter | `QD-26-0002*` | New. Rises with the signature time |
| Action | `CA-` + yy + a counter | `CA-26-0004*` | New. Rises with the open time |
| Notice | `QN-` + yy + a counter | `QN-26-0003*` | New. Rises with the time sent |
| Reply | `QR-` + yy + a counter | `QR-26-0001*` | New. Rises with the time received |
| Recall line | `RL-` + yy + a counter | `RL-26-0073*` | New. Rises with the time the line is opened (the signature) |
| Non-conformance | `NC-` + yy + a counter | `NC-26-0001*` | New. Rises with the time raised |
| Reference to a record | layer 1 table + `:` + its key | `cip_manual_cleans:CIP-26301-SL3-1` | New. Used for a basis, an evidence list and the records an action names |
| Location number (GLN), real format | GS1 company prefix + location reference + check digit, 13 digits | `9521002000108*` | New columns (section 5.4). The prefixes start with 952, which GS1 keeps for demonstrations and examples |

**Counters, not pinned ids (14 Nov 2026).** Earlier versions of this file pinned the ids of the worked rows (`S-26-0418`, `26-55120`, `5532` and so on) and numbered the others around them, which left gaps and a few numbers out of order. Now there is one plain counter for each kind of id. It starts at 1 with the first record of the history, rises with the time named in the table, and grows past four digits only if it must (nothing here does). A test checks that, for every kind, the time never goes down when the id goes up. Lot, make-lot, pallet, truck, ERP delivery and customer ids still come from the simulator and are not counters of this file.

**The four customers (location numbers are in `meta.locations`).**

| GLN | Customer (generic) | Channel | Town (assumptions.json) |
|---|---|---|---|
| 4012345000030 | Retailer distribution centre | retailer | Køge |
| 4012345100037 | Wholesaler warehouse | wholesaler | Ishøj |
| 4012345200027 | Food manufacturer store | manufacturer | Odense |
| 4012345300024 | Importer | export | none given |

These four numbers are the simulator's location numbers and stay the key of every record (`customer_gln`), because `sim-events.js` and `tracking.js` carry them. They share one company prefix, which a real customer list would not. So the real-format numbers are new columns of `erp_customers` (15 Nov 2026): the company (sold-to) and the delivery place (ship-to) of each customer, each customer with its own company prefix, and the dairy's own number in `erp_plants`. Check digits are valid (GS1 modulo 10).

| `customer_gln` (key) | sold-to (company) | ship-to (delivery place) |
|---|---|---|
| 4012345000030 | 9521002000016* | 9521002000108* |
| 4012345100037 | 9521003000015* | 9521003000107* |
| 4012345200027 | 9521004000014* | 9521004000106* |
| 4012345300024 | 9521005000013* | 9521005000105* |
| The dairy (`DK01*`) | 9521001000017* | |

## 5. Layer 1: tables per system

**Prefix to system.** `SIM.systems` has seven exact strings. The cleaning records are an **eighth source** and the quality system a **ninth** (15 Nov 2026); both are new.

| Prefix / table | `system` string (exact) | Status |
|---|---|---|
| `mes_` | MES (production records) | In `SIM.systems` |
| `lims_` | Lab system | In `SIM.systems` |
| `cmms_` | Maintenance system | In `SIM.systems` |
| `forms_offcut_sheets` | Offcut record (paper) | In `SIM.systems` |
| `wms_` | WMS (warehouse) | In `SIM.systems` |
| `erp_` | ERP (orders and despatch) | In `SIM.systems` |
| `mc_` | Milk collection system | In `SIM.systems` |
| `cip_` | Cleaning records* | New eighth source |
| `qms_` | Quality system* | New ninth source (section 5.9): the recall case, its decisions, notices, replies, actions; non-conformances |

The proposal's §12 named six families (`mes_`, `lims_`, `wms_`, `erp_`, `cmms_`, `forms_`). This spec keeps them and adds two: `cip_` (cleaning, because a hand clean of a slicer is the record the alarm story turns on) and `mc_` (milk collection, as the proposal's catalogue lists it as a source but §12 gave it no family).

Today the generator labels a cleaning fact "Lab system" on its evidence lines. With `cip_`, those lines would be sourced from `cip_` and `lims_` together.

Column types are SQLite types. Each table below shows the columns with the worked value for the story: pack lot `L263053A` (line 3, hall B, slicer 3, Day 0 shift A) unless another is named.

### 5.1 MES (production records)

**`mes_make_orders`**: one row per make-lot (the vat make sheet). Key `order_no`.

| Column | Type | Worked value | Meaning |
|---|---|---|---|
| order_no | TEXT | 2886* | MES order number: one counter for make orders and pack-run orders, rising with the start time (section 4) |
| make_lot_id | TEXT | M2609-14 | Make-lot |
| vat_id | TEXT | VAT-2* (vat 2) | Vat used |
| product | TEXT | semi-hard cheese | Product made |
| kg | INTEGER | 2030 | Cheese made |
| t_start | TEXT | 2026-09-20T07:30* | Made date 2026-09-20 is real; times are new |
| t_end | TEXT | 2026-09-20T10:00* | `make_lot_vat_hours` is 2.5 |
| t_recorded_start / _end | TEXT | same as t_start / t_end* | Stage 1: no lag |

**`mes_pasteurisation`** (new, 15 Nov 2026): one pasteuriser record per make-lot. Key `record_id`. In a real plant the pasteuriser is run by the process control system, whose historian keeps the temperatures, the holding time and any flow diversion. MES keeps the run per make order and refers to it. So the values of this table come from the process control historian; the table is in MES because that is where a trace finds it per batch. Every make-lot of both worlds has exactly one record, and every record says passed.

| Column | Type | Worked value (M2609-14) | Meaning |
|---|---|---|---|
| record_id | TEXT | PAST-1/2026-09-20T07:30* | The historian's run reference: pasteuriser and start time (section 4) |
| order_no | TEXT | 2886* | The make order it belongs to (`mes_make_orders`) |
| make_lot_id | TEXT | M2609-14 | Make-lot |
| pasteuriser_id | TEXT | PAST-1* | One of three HTST pasteurisers, `PAST-1` to `PAST-3` |
| vat_id | TEXT | VAT-2 | The vat it filled (the make order's vat) |
| litres | INTEGER | 20300* | Milk pasteurised: kg of cheese times `litres_milk_per_kg_cheese` (10, `assumptions.json`) |
| t_start | TEXT | 2026-09-20T07:30* | Start of the run, which is the start of the vat fill |
| t_end | TEXT | 2026-09-20T08:01* | litres / 40,000 litres an hour, rounded up to the minute |
| temp_min_c / temp_max_c | REAL | 72.6* / 73.0* | Lowest and highest heating temperature recorded in the run (between 72.5 and 74.0) |
| temp_limit_c | REAL | 72.0* | HTST limit: at least 72 °C |
| hold_s | REAL | 16.0* | Shortest holding time in the run, seconds (15.5 to 17.0) |
| hold_limit_s | REAL | 15.0* | HTST limit: at least 15 seconds |
| flow_diversions | INTEGER | 0* | Times the flow diversion valve sent milk back because it was not hot enough. None in this story |
| result | TEXT | passed* | The run's result |
| checked_by_role | TEXT | process operator* | A role. Checks the record at the end of the run |
| t_recorded_start / _end | TEXT | 2026-09-20T07:30* / 2026-09-20T08:01* | The run is known from its start; the values and the result from its end |

**When it runs.** The pasteurised milk goes straight into the vat, so the run is the vat fill. It starts at the make order's start, which is always after the milk intake (the last tanker of the make-lot unloaded), and it ends before the make order ends. When all three pasteurisers are busy, the vat waits for the first one free: at most 45 minutes (the longest wait in the data is 28 minutes in both files, data version 13). One pasteuriser fills one vat at a time, with 5 minutes to flush between two vats. The make-lots of alarm A's timeline are given their pasteuriser first, so a make-lot has the same record in both worlds. The cleaning records hold no pasteuriser clean (`cip_cycles` holds the vats only), so none is written. M2609-15: `PAST-1/2026-09-20T09:30*`, 09:30 to 10:01, into `VAT-8`, 73.0 to 73.6 °C, 16.5 s, passed. With 24 make-lots a day (data version 13) the three pasteurisers run about 11 to 12.5 hours a day together, and a vat waits for one in about 5% of the make-lots.

**Why it matters in the story.** The pasteuriser record is the proof, per make-lot, that the milk was heated enough to kill *Listeria*. With it, a *Listeria* finding on a finished pack or on a slicer points to a contamination after heating: in the cheese, the ripening or, most often, at slicing and packing. That is why the search can start at slicing and does not need to go back to the farms first. Without a passed record for a make-lot, the milk itself would be in question.

**`mes_pack_runs`**: one row per pack lot (sliced or grated). Key `lot_id`. This is the single-row design (section 2): `packs` and the end time are valid from `t_recorded_end`.

| Column | Type | Worked value | Meaning |
|---|---|---|---|
| lot_id | TEXT | L263053A | Pack lot |
| order_no | TEXT | 3600* | MES order number (the same counter as the make orders) |
| product_code | TEXT | 0000001000016 | Barcode, one per product |
| line_id | TEXT | LN-3* (line 3) | Line |
| hall | TEXT | B | Hall |
| slicer_id | TEXT | SL-3* (slicer 3) | Slicer used. Null for grated |
| shift | TEXT | A | 06:00 to 14:00, or B 14:30 to 22:30 |
| t_start | TEXT | 2026-11-01T06:05 | Run start |
| t_end | TEXT | 2026-11-01T14:00 | Run end |
| packs | INTEGER | 32760 | 1,638 cases of 20 |
| rate_per_h | INTEGER | 4140 | Packs an hour |
| pack_g | INTEGER | 150 | Sliced pack weight |
| best_before | TEXT | 2026-12-12 | Day 0 + 41 days |
| t_recorded_start / _end | TEXT | 2026-11-01T06:05 / 2026-11-01T14:00 | Stage 1: no lag |

The run has one segment (06:05 to 14:00) and no stops. Segments are not stored: they are the gaps between stops.

**`mes_consumption`**: one row per input of a run: a make-lot scanned into a pack run, or a tanker run whose milk went into a make-lot. Key (`lot_id`, `input_lot_id`).

| Column | Type | Worked value | Meaning |
|---|---|---|---|
| lot_id | TEXT | L263053A | Pack lot, or make-lot for a milk input |
| input_lot_id | TEXT | M2609-14 (second and third rows: M2609-15, M2609-16) | Make-lot cut, or tanker run used |
| input_type | TEXT | make_lot | `make_lot` or `tanker_run` (for example lot `M2609-14`, input `T-1031/2026-09-20/1*`) |
| qty_kg | REAL | NULL | Not in the simulator (see section 15) |
| t_scanned | TEXT | 2026-11-01T06:05* | At the infeed; stage 1: at run start |

**`mes_stops`**: one row per short stop. Key `stop_id` = `lot_id/seq`*. **The table is empty for L263053A: it has no stops.** Real rows from another lot, `L263073A` (line 3, Day +2 shift A):

| Column | Type | Worked value (stop 1; stop 2) | Meaning |
|---|---|---|---|
| stop_id | TEXT | L263073A/1*; L263073A/2* | |
| lot_id | TEXT | L263073A | |
| line_id | TEXT | LN-3* | |
| t_start | TEXT | 2026-11-03T08:25; 2026-11-03T12:47 | |
| t_end | TEXT | 2026-11-03T08:33; 2026-11-03T13:03 | |
| reason | TEXT | NULL | Not in the simulator (film change, jam: research note examples only) |
| t_recorded_start / _end | TEXT | same as t_start / t_end* | |

### 5.2 Cleaning records (new eighth source)

**`cip_cycles`**: automatic cleans of vats and lines. The simulator holds no CIP data; the whole row is new. It is not used by alarm A. It is kept because the plan names it.

| Column | Type | Worked value | Meaning |
|---|---|---|---|
| cycle_id | TEXT | CIP-26263-VAT2-1* | |
| equipment_id | TEXT | VAT-2* | |
| circuit | TEXT | vat 6* | Pipe or tank circuit |
| programme | TEXT | caustic wash* | |
| temp_c | REAL | 75* | Illustrative (research note) |
| duration_min | INTEGER | 20* | Illustrative |
| t_start / t_end | TEXT | 2026-09-20T10:15* / 2026-09-20T11:00* | After M2609-14 ended |
| result | TEXT | passed* | |
| t_recorded_start / _end | TEXT | same as t_start / t_end* | Controller writes live |

**`cip_manual_cleans`**: hand cleans that are not CIP (the slicers and the grater). The name is the plan's. Key `clean_id`. Every slicer and the grater has **one deep clean a week**, after the last shift of a day, starting at 22:30. The generator names four of them (`records.verified_cleanings`): slicer 1 Day −2, slicer 2 Day −5, slicer 3 Day −4, slicer 4 Day −6. The grater's day, Day −3, is chosen here*. In the history there is one a week, back from each of these five. The cleans that would follow them (from Day +1) are not written (assumption 22). The worked row is slicer 3.

| Column | Type | Worked value | Meaning |
|---|---|---|---|
| clean_id | TEXT | CIP-26301-SL3-1* | |
| equipment_id | TEXT | SL-3* (slicer 3) | A slicer or `GR-5` |
| clean_type | TEXT | deep* | `deep` (the machine is taken apart), `re_clean` (a drain or floor area cleaned again after a routine finding, section 9.8) or `short` (not written in this stage) |
| t_start | TEXT | 2026-10-28T22:30 | The generator's time: the end of the last shift on line 3 (lot `L263013B` ends 22:30) |
| t_end | TEXT | 2026-10-29T00:10* | Chosen. A clean cannot end when the line stops |
| signed_by_role | TEXT | sanitation* | A role, never a name |
| pre_start_check | TEXT | visual and surface hygiene test: pass* | The check before the next start: a look at the machine and a hygiene test of a surface |
| t_pre_start_check | TEXT | 2026-10-29T05:45* | Before the shift A start at 06:05 |
| t_recorded_start / _end | TEXT | 2026-10-29T00:10* (both) | Sheet signed at the end |
| site | TEXT | NULL | New 15 Nov 2026. A re-clean names its drain or floor area (`drain 1`); NULL for a machine clean |
| reason | TEXT | NULL | New 15 Nov 2026. A re-clean names the report that asked for it (`Listeria spp. detected on drain 1, report 26-00014*`); NULL for a weekly deep clean |

A re-clean row has `equipment_id` the hall (`HALL-B`), no pre-start check (NULL), is signed by the sanitation role and is recorded when it ends. The three re-cleans are in section 9.8. The two new columns are NULL on every older row; no other value of an older row changed.

**Verified cleaning** (the dairy's QA policy, a change of 14 Nov 2026). A deep clean counts as verified when all three of these hold: the machine was taken apart and cleaned (`clean_type` `deep`); the pre-start check says pass; and the three verification swabs taken three hours or more into the first run after the clean are all negative. The clean counts as verified from the time the last of their reports arrives (section 9.2). The earlier rule, one swab 20 minutes after the clean, is gone: guidance warns that a swab taken straight after cleaning can give false comfort (research note, section 1.2), and a swab during production, three hours or more in, can find what the clean left behind. The verification swabs are linked to the clean through `lims_samples.linked_cleaning_id`.

### 5.3 Lab system

**`lims_samples`**: the dairy's own sampling record. Key `sample_id`. **The lot, equipment and cleaning link live here.** The contract lab sees only the sample reference. The table holds every sample of the programme (section 9): the swabs of zones 1, 2 and 3, the verification swabs after a deep clean, the follow-up swabs and the product tests. The worked row is the alarm A swab: the blade swab of slicer 3.

| Column | Type | Worked value | Meaning |
|---|---|---|---|
| sample_id | TEXT | S-26-1153* | A counter that rises with `t_taken` (section 4) |
| programme | TEXT | routine* | Why the sample was taken: `routine`, `check_after_clean` (a verification swab) or `follow_up`. A fact about the plan, never a scope. The alarm swab is the routine blade swab of slicer 3; only its result makes it an alarm |
| sample_type | TEXT | environmental swab* | `environmental swab` or `product`. (`milk` was only for alarm D; dropped) |
| equipment_id | TEXT | SL-3* | The swabbed machine, line or hall: `SL-3`, `LN-3`, `HALL-B`. NULL for a product sample: a pack names its lot, not its machine |
| site | TEXT | blade* | Sampling point. Zone 1: `blade` (grater: `drum`), `infeed belt`, `outfeed chute`. Zone 2: `frame`, `control panel` and others. Zone 3: `drain 1`, `drain 2` |
| zone | INTEGER | 1* | 1 = touches the cheese, 2 = next to the line, 3 = floors and drains. NULL for a product sample |
| context | TEXT | during_production* | `during_production` or `at_alarm*` (swabs taken when an alarm arrives). NULL for a product sample. `after_cleaning` is no longer used: no swab is taken right after a clean |
| lot_id | TEXT | L263053A* | Swab: the shift A lot running when the sampler took it; NULL at an alarm, when the line has stopped. Product sample: the sampled lot, always set |
| linked_cleaning_id | TEXT | NULL | On a verification swab: the deep clean it checks; `missing` for one with no link; NULL on every other sample |
| organism_target | TEXT | Listeria spp. and L. monocytogenes* | A swab is tested for both in one test. A product sample is tested for *L. monocytogenes* only |
| sampler_role | TEXT | QA technician* | A role |
| t_taken | TEXT | 2026-11-01T10:30* | While `L263053A` was running (06:05 to 14:00), 4 hours 25 minutes in |
| t_recorded | TEXT | 2026-11-01T10:40* | Registered in the dairy's lab system |

A zone 1 sampling is three samples, one per site, taken four minutes apart. The alarm set is `S-26-1153*` (blade, 10:30), `S-26-1154*` (infeed belt, 10:34) and `S-26-1155*` (outfeed chute, 10:38). The verification swabs of the slicer 3 deep clean are `S-26-1115*` (blade, 2026-10-29T09:30*), `S-26-1116*` (09:34) and `S-26-1117*` (09:38): programme `check_after_clean`, context `during_production`, `linked_cleaning_id` `CIP-26301-SL3-1`, lot `L263023A` (line 3, Day −3, shift A, run from 06:05). They are taken 3 hours 25 minutes into that run, registered ten minutes later.

**`lims_submissions`**: the form sent with a sample to the contract lab (section 10). Key `submission_id`. One per sample.

| Column | Type | Worked value | Meaning |
|---|---|---|---|
| submission_id | TEXT | SUB-26-1153* | |
| sample_id | TEXT | S-26-1153* | The only sample reference the lab sees |
| lab_id | TEXT | CL-1* | The contract lab, fictional |
| agreement_no | TEXT | AGR-2026-01* | |
| contact_role | TEXT | quality manager* | A role, no name. Receives the report and signs the hold |
| sent_how | TEXT | courier, chilled* | |
| t_sent | TEXT | 2026-11-01T16:00* | Courier collects. Swabs at an alarm go at 15:40* the same day |
| analysis | TEXT | Listeria spp. and L. monocytogenes detection* | A product sample: *Listeria monocytogenes* detection |
| method | TEXT | ISO 11290-1; rapid screen* | Request |
| priority | TEXT | routine* | `routine` or `urgent`. The alarm swab was a routine swab when it was sent (section 9). A follow-up swab, and every swab at an alarm, is urgent |
| instructions | TEXT | none* | |
| t_recorded | TEXT | 2026-11-01T16:00* | |

**`lims_results`**: the lab's reports as received. One row per report version. Key `result_id` = `report_id/vN`. **One test reports two things**: the *Listeria monocytogenes* result in `result`, and the result for *Listeria* of any species in `listeria_spp` (new, 14 Nov 2026). When *L. monocytogenes* is found, `listeria_spp` is `detected` too. A product report has `listeria_spp` NULL: only *L. monocytogenes* is asked for on a product.

| Column | Type | Worked value (v1; v2) | Meaning |
|---|---|---|---|
| result_id | TEXT | 26-01159/v1*; 26-01159/v2* | |
| report_id | TEXT | 26-01159* | A counter that rises with `t_issued` (section 4) |
| version | INTEGER | 1; 2 | |
| sample_id | TEXT | S-26-1153* | |
| stage | TEXT | presumptive; confirmed | `screen`, `presumptive`, `confirmed`, `typed` |
| result | TEXT | detected; detected | The *L. monocytogenes* result: `detected` or `not_detected` |
| listeria_spp | TEXT | detected; detected* | The *Listeria* (any species) result: `detected` or `not_detected`. NULL on a product report |
| method | TEXT | rapid screen*; ISO 11290-1 culture* | |
| t_received | TEXT | 2026-11-02T09:15* | Date of receipt, as an accredited report states it |
| receipt_temp_c | REAL | 4.0* | Condition on arrival |
| t_issued | TEXT | 2026-11-03T15:00; 2026-11-05T15:00* | Also `t_recorded`. v1 time is the simulator's alarm |
| supersedes | TEXT | NULL; 26-01159/v1* | |

The other two samples of the alarm set have reports `26-01151*` (infeed belt) and `26-01152*` (outfeed chute): stage `screen`, both results `not_detected`, issued 2026-11-03T08:00*, which is 08:00 on the second day after sampling. The alarm blade swab keeps the simulator's alarm time, 15:00 the same day, so its number (`26-01159`) is higher than theirs. The verification swabs of the slicer 3 deep clean have reports `26-01114*` to `26-01116*`: `screen`, `not_detected`, issued 2026-10-31T08:00*. Routine product reports have the same shape, and nearly all results of the programme say `not_detected` (section 9.3).

### 5.4 ERP (orders and despatch)

**`erp_customers`**: master data. Key `customer_gln`. One row per customer (section 4). Worked row:

| Column | Type | Worked value |
|---|---|---|
| customer_gln | TEXT | 4012345000030 |
| name | TEXT | Retailer distribution centre |
| channel | TEXT | retailer |
| town | TEXT | Køge |
| t_recorded | TEXT | 2026-07-27T00:00* (start of history) |
| sold_to_gln | TEXT | 9521002000016* (new 15 Nov 2026: the customer's company, which receives a recall notice) |
| ship_to_gln | TEXT | 9521002000108* (new: the distribution centre, where the trucks deliver) |

**`erp_plants`** (new 15 Nov 2026): the dairy itself. One row: `plant_id` DK01*, `name` Cheese slicing and packing dairy*, `gln` 9521001000017*, `t_recorded` the start of history.

**`erp_customer_contacts`** (new): who to tell, by role, no names. Key `contact_id` (customer + `/` + number). Three rows per customer: `quality` (e-mail, receives the recall notice), `goods-in` (e-mail) and `out of hours` (phone). E-mail at an `example` domain (`quality@retailer.example`), phone a placeholder (`+45 0000 0101`; the importer `+00 0000 0401`, its country is not given). Follows the alert contact list that IFS and BRCGS require (research note `recall-case-management.md`, section 3).

**`erp_deliveries`**: one per truck. Key `delivery_id`.

| Column | Type | Worked value | Meaning |
|---|---|---|---|
| delivery_id | TEXT | 80090* | |
| customer_gln | TEXT | 4012345000030 | |
| truck_id | TEXT | TR-306-2 | |
| t_goods_issue | TEXT | 2026-11-02T04:14 | Departure |
| t_eta | TEXT | 2026-11-02T06:34 | Planned arrival, known at despatch. In stage 1 plan and actual are the same |
| t_delivered | TEXT | 2026-11-02T06:34 | Arrival at the door. Valid from its recorded time |
| t_recorded_issue / _delivered | TEXT | 2026-11-02T04:14* / 2026-11-02T06:34* | Stage 1: no posting lag |

**`erp_delivery_lines`**: one per lot per delivery. Key (`delivery_id`, `line_no`).

| Column | Type | Worked value | Meaning |
|---|---|---|---|
| delivery_id | TEXT | 80090* | |
| line_no | INTEGER | 1 | Position in the truck's stored lot order |
| product_code | TEXT | 0000001000016 | |
| lot_id | TEXT | L263053A | |
| packs | INTEGER | 18460 | 923 cases |
| t_recorded | TEXT | 2026-11-02T04:14* | |

**`erp_stock_status`**: a stock block or release. **Hold, withdrawal and recall are three different decisions.** Each is recorded in the quality system (section 5.9) as a signed decision; here the ERP only moves our own stock between stock types. A withdrawal or recall restricts the batch (`erp_batch_status` below); it is not a stock row. Key `status_id`. Worked row: a real held hall B lot from alarm A, `L263073A` (line 3, Day +2 shift A, 31,100 packs). It was in the cold store at the alarm, so the hold blocked it. `L263053A` was not held: all its packs had left on Day +1. (Checked against data version 10: the generator holds six hall B lots at the alarm; `L263073A` is one of the four that stay held. See section 7.5.)

| Column | Type | Worked value | Meaning |
|---|---|---|---|
| status_id | TEXT | SS-26-0001* | A counter that rises with `t_effective` |
| lot_id | TEXT | L263073A | |
| status | TEXT | hold | `hold` or `release` only |
| packs | INTEGER | 31100 | Packs in the cold store |
| reason | TEXT | hall B stock at alarm; report 26-01159 v1* | Free text; not a scope answer |
| set_by_role | TEXT | quality manager* | A role. Signs the hold |
| t_effective | TEXT | 2026-11-03T15:00 | The alarm |
| t_recorded | TEXT | 2026-11-03T15:00* | |
| movement_type | TEXT | 344* | New 15 Nov 2026. SAP transfer posting: `344` unrestricted to blocked (hold), `343` blocked to unrestricted (release) |
| material_doc | TEXT | 4900000001* | The material document of the posting |
| stock_type_from, stock_type_to | TEXT | unrestricted*, blocked* | The two stock types of the posting |
| case_id | TEXT | QC-26-0001* | The recall case |
| decision_id | TEXT | QD-26-0001* | The signed decision the posting carries out (the hold; for a release row, the release decision) |

The two release rows are `SS-26-0007*` for `L263074A` (30,800 packs) and `SS-26-0008*` for `L263074B` (840 packs): status `release`, reason `released; swab reports of 2026-11-05T15:00 reviewed*`, `t_effective` and `t_recorded` 2026-11-05T15:35 (the simulator's time), movement `343*`, material documents `4900000007*` and `4900000008*`, decision `QD-26-0003*`. A release is a person's decision; it does not name the scope. Follows SAP stock types and movement types (research note `lot-status-and-real-data-structures.md`, section A1). The existing columns and values are unchanged; the six columns were added.

**`erp_batches`** (new 15 Nov 2026): the batch master. Key `batch` (= the pack lot id). One row per pack run: `material_no` (`100150*` sliced 150 g, `200200*` grated 200 g; placeholders the material master of part 2 should keep), `product_code`, `plant_id` DK01, `line_id`, `t_produced` (the start of the run: the lot code is printed from the first pack), `best_before`, `t_recorded` the run start. Follows the SAP batch master (MSC1N, table MCHB per batch).

**`erp_batch_status`** (new): the batch status as rows over time. Key `status_id` (`BS-26-0001*` up). Columns `batch`, `status` (`unrestricted` or `restricted` only), `reason`, `case_id`, `decision_id`, `set_by_role`, `t_effective`, `t_recorded`, `supersedes`. Every batch starts `unrestricted` at the start of production (set by `production`). A withdraw or recall decision sets it `restricted` at the signature (set by the quality manager), in a new row that supersedes the unrestricted row, so as of a time a reader sees one batch status. A hold does not change the batch status: it blocks stock (`erp_stock_status`), as in SAP, where blocked stock is independent of the batch status. Follows the SAP batch status (characteristic LOBM_ZUSTD, unrestricted or restricted). No real system has a status called "recalled" on the lot (section 5.9). Worked rows: `L263053A` is `BS-26-0972*` unrestricted from 2026-11-01T06:05, then `BS-26-1021*` restricted at 2026-11-03T15:35 (reason `recall decision QD-26-0002, version 1`), which supersedes it.

### 5.5 Milk collection system

**`mc_tanker_runs`**: one per tanker run. Key `run_id`. The simulator holds only tanker, round, litres and farms for the make-history tankers. Arrival and unload times are new.

| Column | Type | Worked value | Meaning |
|---|---|---|---|
| run_id | TEXT | T-1031/2026-09-20/1* | |
| tanker_id | TEXT | T-1031 | |
| route | TEXT | west | |
| run_date | TEXT | 2026-09-20* | The make-lot's made date; milk arriving today is made today |
| run_no | INTEGER | 1* | |
| litres | INTEGER | 21900 | |
| t_arrive / t_unload_end | TEXT | 2026-09-20T06:10* / 2026-09-20T06:45* | `tanker_unload_minutes` is 35 |
| bay | INTEGER | 1* | |
| t_recorded_start / _end | TEXT | same as t_arrive / t_unload_end* | |

**`mc_farm_pickups`**: one per farm stop. Key `pickup_id`. The simulator holds the farm list of the round, not a stop time or litres per farm.

| Column | Type | Worked value | Meaning |
|---|---|---|---|
| pickup_id | TEXT | T-1031/2026-09-20/1/1* | `run_id` + stop number |
| run_id | TEXT | T-1031/2026-09-20/1* | |
| farm_id | TEXT | F-0412 | First farm of the west round |
| stop_no | INTEGER | 1* | |
| litres | INTEGER | 9434* | An equal split of 28,300 L over 3 farms (9,434 + 9,433 + 9,433). Assumption |
| temp_c, farm_sample_id | REAL, TEXT | NULL, NULL | Not in the simulator (they were for alarm D, which is dropped) |
| t_pickup | TEXT | 2026-09-20T03:50* | |
| t_recorded | TEXT | 2026-09-20T03:50* | Stage 1: device writes live |

### 5.6 Maintenance system

**`cmms_work_orders`**: key `wo_no`. **In this story no repair touches a slicer.** The generator holds no repair: `records.slicer_overrides` in `assumptions.json` is empty, and slicer 4 is not under repair (decision of 14 Nov 2026, "no borrowing"). The table and the `repair` evidence kind stay, because a real maintenance system holds ordinary jobs. The maintenance records matter for alarm A only as "nothing was opened on slicer 3 in the window", a fact a reader can check with `cmms.orders('SL-3', as_of)`. **Rule (14 Nov 2026): every ordinary job starts after the last shift, from 22:45, and none overlaps a run on its line or a make-lot on its vat.** The first version of the generator put jobs in the daytime and one repair on line 3 fell inside a run; that was an error and is fixed. A job on a vat that is busy that evening is given to a line instead. The worked row is an ordinary job on a conveyor, not on a slicer, and it plays no part in the alarm. All its values are new.

| Column | Type | Worked value | Meaning |
|---|---|---|---|
| wo_no | TEXT | 0064* | A counter that rises with `t_opened` |
| equipment_id | TEXT | LN-2* (line 2) | Not a slicer |
| wo_type | TEXT | repair* | |
| note | TEXT | conveyor belt change, line 2* | Free text |
| t_opened | TEXT | 2026-10-29T22:45* | After the last shift of Day −3 (ends 22:30) |
| t_closed | TEXT | 2026-10-30T01:15* | Before the shift A start of Day −2 |
| clearance_role | TEXT | maintenance* | Who signed clearance |
| t_recorded_start / _end | TEXT | same as t_opened / t_closed* | |

### 5.7 Offcut record (paper)

**`forms_offcut_sheets`**: one row per source lot named on a sheet. **A missing sheet is simply no row.** The generator has sheets for Days −1 and 0 only. Key (`grated_lot_id`, `source_lot_id`). Worked rows (real, data version 10): grated lot `L263055A` (line 5, Day 0 shift A, 6,880 packs) took offcuts of `L263053A` and `L263054A` (its `offcutSources`). `L263054A` is line 4, Day 0 shift A, on slicer 4, 30,940 packs, with two stops. It stays, so both rows stay. The sheet names it as a source even though it did not run on slicer 3.

| Column | Type | Worked value | Meaning |
|---|---|---|---|
| grated_lot_id | TEXT | L263055A | |
| source_lot_id | TEXT | L263053A (row 2: L263054A) | |
| qty_kg | REAL | NULL | Not in the simulator |
| t_written | TEXT | 2026-11-01T14:00 | End of shift: sheet filled in (this is `t_event`) |
| t_recorded | TEXT | 2026-11-02T08:00* | Typed in next day 08:00 (proposal default) |

### 5.8 WMS (warehouse)

**`wms_pallets`**: one per pallet. Numbered at loading. Key `pallet_id`. One pallet never mixes two lots (pallet rule in `DATA.md`).

| Column | Type | Worked value | Meaning |
|---|---|---|---|
| pallet_id | TEXT | P102152 | First pallet of truck TR-306-2 |
| lot_id | TEXT | L263053A | |
| packs | INTEGER | 1200 | 1,200 packs a full pallet; P102167 has 460 |
| truck_id | TEXT | TR-306-2 | |
| t_load_start | TEXT | 2026-11-02T03:34 | `t_event`: loading began (per-pallet times are not in the simulator) |
| t_recorded | TEXT | 2026-11-02T04:14* | Load confirmed at departure |

**`wms_stock_moves`**: lot-level moves, before pallets exist. Key `move_id`.

| Column | Type | Worked value | Meaning |
|---|---|---|---|
| move_id | TEXT | MV-26-5020* | A counter that rises with `t_recorded`, from the start of the history (section 4) |
| lot_id | TEXT | L263053A | |
| move_type | TEXT | put_away | `put_away` or `load` |
| from_loc / to_loc | TEXT | LN-3* / COLD* | Cold store |
| qty | INTEGER | 32760 | Packs |
| t_event | TEXT | 2026-11-01T14:00 | The simulator moves packs gradually from 06:05; stage 1 writes one row at run end |
| t_recorded | TEXT | 2026-11-01T14:00* | |

`load` rows are kept in layer 1 only. A check compares them with the pallet rows (section 15).

### 5.9 Quality system (new ninth source, 15 Nov 2026)

**Why.** A recall is run as a case in a quality system. The decision ("these lots are recalled") is made by people and recorded in the case, with who signed, when and on which evidence. The ERP then enforces it on our own stock; the lab system holds the proof. No real system checked has a "recalled" status on the lot (two research notes, not in this repository; decision note `docs/decision-case-system-and-lot-status.md`). Before this source the records stopped at the hold: nothing said what happened to a lot after the scope was signed.

**Shape.** Like an SAP quality notification: a header (the case), items (the lots a decision names), tasks and activities (the actions), each object with its status as rows over time, plus the notices out and the replies in. Real quality systems (SAP QM, TrackWise, ETQ, Safefood 360) publish no field lists, so the columns follow the neutral model of the research note (section 8), cut to what the dairy sends, receives or holds. All tables follow rule 3 (store decisions, never calculated answers) and the conventions of section 2: one key in the system's own format, append-only, `t_recorded` the time of the act.

| Table | Key | Columns (besides the key and `t_recorded`) | Follows |
|---|---|---|---|
| `qms_cases` | `QC-26-0001` | `case_type` (`recall`), `title`, `hazard`, `trigger_ref` (the lab report that is the alarm), `hall`, `opened_by_role`, `t_opened` | SAP notification header (QMEL); recall case of the research note |
| `qms_case_status` | case + `/` + seq | `case_id`, `seq`, `status` (`open`, `contained`, `notified`; later `closed`), `by_role`, `t_effective` | SAP status log; status as rows |
| `qms_decisions` | `QD-26-0001` | `case_id`, `decision_type` (`hold`, `withdraw`, `recall`, `release`), `version`, `signed_by_role`, `t_signed`, `evidence_refs` (JSON list of record references), `note`, `supersedes` (the decision it replaces) | Decision and sign-off of the research note; IFS decision-making process |
| `qms_decision_lots` | (`decision_id`, `lot_id`) | `action` (the fixed list), `basis_ref` (one record reference), `basis_more` (JSON list or NULL), `basis_note`, `supersedes` (`QD-…|lot` of the version it replaces) | SAP notification items (QMFE), with the batch as reference object |
| `qms_actions` | `CA-26-0001` | `parent_type` (`case` or `nonconformance`), `parent_id`, `kind` (`containment`, `correction`, `corrective`, `preventive`), `text`, `owner_role`, `t_opened`, `t_due` | SAP tasks (QMSM) and activities (QMMA); IFS 5.11 |
| `qms_action_status` | action + `/` + seq | `action_id`, `seq`, `status` (`open`, `done`, `verified`), `refs` (the records that show it done or verify it), `by_role`, `t_effective` | SAP task status (outstanding, completed) as rows |
| `qms_notices` | `QN-26-0001` | `case_id`, `decision_id`, `recipient_type` (`authority`, `customer`, `public`), `recipient_gln`, `recipient_name`, `contact_role`, `address`, `channel`, `version`, `previous_notice`, `t_sent`, `document_ref`, `text`, `sent_by_role` | Danish guidance 17.2 to 17.4 and 18.2; GS1 Product Recall Notification |
| `qms_notice_lines` | (`notice_id`, `line_no`) | `lot_id`, `delivery_id`, `delivery_line_no`, `packs`, `pallets`, `t_goods_issue` (customer notices: one per delivery line; authority and public notices: one per lot, no delivery) | Danish distribution list (customer, delivery, date, quantity) |
| `qms_replies` | `QR-26-0001` | `notice_id`, `case_id`, `from_gln`, `reply_type` (`acknowledged`, `stock_report`), `channel`, `t_received`, `text` | GS1 Product Removal Confirmation; the FMI effectiveness check response form |
| `qms_reply_lines` | (`reply_id`, `line_no`) | `lot_id`, `delivery_id`, `delivery_line_no`, `packs_on_hand` (the line of the notice the customer filled in) | Same |
| `qms_recall_lines` | `RL-26-0001` | `case_id`, `decision_id` (the first decision that named the lot), `delivery_id`, `delivery_line_no`, `lot_id`, `customer_gln`, `packs_delivered` | Expert review 4.1; shipment reference of the research note |
| `qms_recall_line_status` | line + `/` + seq | `line_id`, `seq`, `status` (`notified`, `acknowledged`, `stock_reported`), `lot_id`, `customer_gln`, `delivery_id`, `delivery_line_no`, `ref_id` (the notice or reply), `packs_on_hand`, `t_effective` | Status as rows; the notice recipient status of the research note |
| `qms_nonconformances` | `NC-26-0001` | `source_ref` (the finding's lab report), `equipment_id`, `site`, `text`, `raised_by_role`, `t_raised` | SAP Q3 internal problem notification; IFS 5.10 and 5.11 |
| `qms_nc_status` | nc + `/` + seq | `nc_id`, `seq`, `status` (`open`, `closed`), `ref` (the record that opened or closed it), `by_role`, `t_effective` | Status as rows |

**What is copied, what is chosen.** The lots of every decision, the signature times, the held and released lots, and the notice steps (recipients, times, versions, lots) are **copied** from the simulator's scenario in `sim-events.js` (`scopes`, `held`, `notice.steps`, `notice.versions`). The generator does not work out a scope; a check fails if a decision differs from the scenario (section 15, test 23). Chosen here*: the basis of each lot (a record that already exists), the ids, the replies (seeded), the actions and their texts, the contacts.

**The basis of a lot.** Each lot a decision names has one basis record and, when there are more, a list. For a lot that ran on the positive slicer: the slicer's deep clean that starts the window (`cip_manual_cleans:CIP-26301-SL3-1`). For a grated lot with an offcut sheet: the sheet (`forms_offcut_sheets:L263055A|L263053A`). For a grated lot with no sheet: its own pack run, which shows it was grated in hall B (`mes_pack_runs:L262985A`); a missing sheet is no row, so it cannot be the basis. For the tested lot of alarm C in the first version: its product report (`lims_results:26-01159/v1`). A later version also names the positive swab taken at the alarm. For a hold: the alarm report. For a release: the swabs of the lot's own machine taken at the alarm. Each basis record exists and was recorded at or before the signature (test 23).

**Withdraw or recall.** The Danish guidance (research note, section 4.2): product at business customers that has not reached consumers is withdrawn; product that may have reached consumers is recalled (withdrawal from every link, plus information to consumers). The dairy's records stop at the customer's door, so per lot they cannot tell whether product reached consumers. Every customer passes product on towards consumers: the retailer's distribution centre to its shops, the wholesaler to small shops and restaurants, the food manufacturer into other foods, the importer abroad. And the simulator informs the public. So **one action is used for every lot of a scope decision: `recall`**, in both worlds and both versions. This includes the lots still in our own cold store (four in alarm A, two in alarm C), which no customer received: for them the recall works as the sales stop of the guidance, carried out by the stock hold and the batch restriction. `withdraw` stays in the fixed list and is not used. See open point 12 on alarm C.

**Notice to the food authority.** The dairy informs the food authority through the authority's contact form, and out of office hours (assumed Monday to Friday 08:00 to 16:00) also through its duty phone. There is no fixed recall form: the guidance lists what to give (lots, risk and cause, product identification, customers, what was done, a contact also out of hours), and says not to wait for all of it. So the first notice goes at the alarm and names no lot; an update follows with the signed list (version 1) and with each later version. The authority, not the dairy, files the EU alert (RASFF). All notices in this story fall in office hours, so the channel is the contact form alone.

**Notice to each customer.** At each scope version, one notice per customer that received a lot of the decision by the signature, by e-mail to its quality contact (out of office hours, also a phone call to its out of hours contact), listing its delivery lines: lot, delivery, line, packs, pallets, goods issue time. A delivery still on the road is listed too (the importer's trucks); the line shows it as in transit until it arrives. A customer that received none of the lots gets no notice. **Notice to the public**: a press release at the step the simulator names, listing the lots delivered by then to the retailer or the wholesaler, the customers that sell to shops.

**Replies** (seeded*, what the dairy receives). Every customer notice gets an acknowledgement, 5 to 70 minutes after it for a Danish customer and 1.5 to 3 hours for the importer; when that falls outside the customer's office hours (assumed Monday to Friday 08:00 to 17:00) it comes the next working morning. The retailer, the wholesaler and (first version only) the food manufacturer send a stock report the next working day between 09:00 and 11:30: the quantity on hand per line of the notice, in whole cases, never more than delivered. The quantity falls with the days since delivery (the retailer's centre moves stock out fastest). At a second version the customer reports the same quantities, as its stock stays blocked. The importer only acknowledges: its last truck arrives on Day +5 and its count is not in by the end of the data. **Missing at the end of the data (2026-11-06T18:00): alarm A, 1 stock report (the importer); alarm C, 3 (the importer for both versions, the food manufacturer for version 2).** Every acknowledgement is in. No returned or destroyed records (a later step).

**Recall lines.** One per delivery line of a lot acted on, opened at the signature of the first decision that names the lot, with its status over time from what the dairy sent and received: `notified` (the notice that lists it), `acknowledged` (the reply), `stock_reported` (with the packs on hand). Delivered or still on the road is not a status here: it comes from the ERP delivery (section 5.4).

**Actions.** Of the case: two containment actions at the alarm (stop packing in the hall, block its stock in our cold store), each done at once and pointing to the records that show it (the pack runs cut at the alarm, the hold rows); one correction at the alarm (swab the machines and shared points of the hall again), done when the swabs are taken; and, once the positive machine is known (alarm A at the first signature, alarm C at the second), a correction (strip down and deep clean the slicer, then three verification swabs), a corrective action (find the source, with typing of the isolate, due in 14 days) and a preventive action (review the deep clean method and the zone 1 swab plan, due in 30 days). These three are still open at the end of the data: the records hold no clean of the positive slicer after the alarm (assumption 22), and none is invented. Of each non-conformance: one correction (re-clean the drain, then swab it again), done by its re-clean record and verified by the negative re-swab report. These are the only actions linked to a clean or a swab that verifies them, because only there does such a record exist.

**Non-conformances.** The three routine drain findings (section 9.8, `lims.findings`), the same in both worlds: each raised at its report time by the quality manager and closed at the negative re-swab report. A finding on a drain is a non-conformance, not a recall case: it starts no hold and no decision.

**What a reader sees before the first signature.** The case and its first two statuses (open, contained), the hold decision and its lots, the three actions taken at the alarm, and the first notice to the authority, which names no lot. No withdraw or recall decision, no restricted batch, no customer or public notice, no reply and no recall line (test 23).

## 6. Layer 2: the tracking tables

**Common columns** (every `trk_` table):

| Column | Type | Meaning |
|---|---|---|
| row_id | INTEGER | Surrogate key. In recorded-time order; the rows of the sources added on 15 Nov 2026 (quality system, batch status) are numbered after the others, so every earlier row keeps its row_id |
| source | TEXT | One of the nine system strings (section 5) |
| source_table | TEXT | The layer 1 table |
| source_record_id | TEXT | The layer 1 primary key |
| t_event | TEXT | When it happened |
| t_recorded | TEXT | When the source wrote it |
| supersedes | TEXT | `source_record_id` this row replaces, or NULL |

Each table below shows the extra columns, with the worked row.

### 6.1 `trk_lots`: one row per traceable thing

Written when the quantity is known: a pack lot at run end, a make-lot at make end, a tanker run at unload end, a pallet at load confirmation. Before that, the thing is known only through its events and links.

| Column | Type | Meaning | Worked row |
|---|---|---|---|
| lot_id | TEXT | Id in its own format | L263053A |
| lot_type | TEXT | `tanker_run`, `make_lot`, `pack_lot`, `pallet` | pack_lot |
| product | TEXT | Product name or code | 0000001000016 (sliced semi-hard cheese, 150 g) |
| qty | REAL | Amount | 32760 |
| unit | TEXT | `L`, `kg`, `packs` | packs |
| common | | source `MES (production records)`, source_table `mes_pack_runs`, source_record_id `L263053A`, t_event 2026-11-01T06:05, t_recorded 2026-11-01T14:00, supersedes NULL | |

### 6.2 `trk_links`: how things connect

The arrow follows the product flow. The name reads the other way (a tanker run "collected from" a farm).

| Column | Type | Meaning |
|---|---|---|
| from_id, from_type | TEXT | Upstream thing and its type |
| to_id, to_type | TEXT | Downstream thing and its type |
| link_type | TEXT | See below |
| qty | REAL | Amount, or NULL when not known |

| link_type | from, to | Source table | Recorded at |
|---|---|---|---|
| collected_from | farm, tanker run | `mc_farm_pickups` | Pickup |
| made_from | tanker run, make-lot | `mes_consumption` | Make start* |
| cut_from | make-lot, pack lot | `mes_consumption` | Scan at run start |
| offcut_from | pack lot, grated lot | `forms_offcut_sheets` | Typed in |
| on_pallet | pack lot, pallet | `wms_pallets` | Load confirmed |
| loaded_on | pallet, truck | `wms_pallets` | Load confirmed |
| ran_on | lot, equipment | `mes_pack_runs`, `mes_make_orders` | Run start |

Worked row: from `M2609-14` (make_lot) to `L263053A` (pack_lot), `cut_from`, qty NULL, source `mes_consumption`, source_record_id `L263053A|M2609-14`, t_event 2026-11-01T06:05, t_recorded 2026-11-01T06:05*. Qty is NULL because the simulator does not split a pack lot across its make-lots. For `made_from` it is also NULL: a make-lot draws on the silo milk of two tankers, so the tanker litres are not its input.

### 6.3 `trk_events`: GS1 EPCIS shape (what, when, where, why)

| Column | Type | Meaning |
|---|---|---|
| event_type | TEXT | See below |
| subject_type, subject_id | TEXT | **What**: pack_lot, make_lot, pallet, delivery, equipment, sample; from the quality system also case, decision, notice, reply, delivery_line (a recall line), action, nonconformance |
| location_id | TEXT | **Where**: equipment id (`SL-3`, `LN-3`, `VAT-2`, `PAST-1` a pasteuriser), `COLD`, `HALL-B`, a truck, a customer GLN |
| step | TEXT | **Why**: `production`, `cleaning`, `sampling`, `storage`, `loading`, `despatch`, `delivery`, `hold`; from the quality system also `case`, `notice`, `nonconformance` |
| status | TEXT | `started`, `ended`, `done` |
| qty, unit | REAL, TEXT | Amount where the source gives one |
| ref_id | TEXT | A related id (truck, delivery, sample, cleaning, lot, pasteuriser record) |
| detail | TEXT | JSON for the rest, or NULL. For a sample: programme, sample type, site, zone, context, linked cleaning. For a pasteurisation: make order and vat. For a drain re-clean: the site |

When is `t_event`.

A `sample_taken` row has the sample as subject, the swabbed machine as location (NULL for a product sample), the lot in `ref_id`, and the sample's context in `detail`. So a sample that still waits for its result is visible with its context, and a reader can tell "sampled, no result yet" from "not sampled".

| event_type | Meaning | Source |
|---|---|---|
| run_start, run_end | A pack or make run begins, ends (end carries packs or kg) | `mes_pack_runs`, `mes_make_orders` |
| pasteurisation | The pasteuriser run of a make-lot; status `started` then `ended` (the end carries the litres). Subject the make-lot, location the pasteuriser, ref the record | `mes_pasteurisation` |
| stop | A short stop; status `started` then `ended` | `mes_stops` |
| clean_start, clean_end | A clean (hand or CIP, a drain re-clean included) | `cip_manual_cleans`, `cip_cycles` |
| sample_taken, sample_sent | Swab taken and registered; sent to the contract lab | `lims_samples`, `lims_submissions` |
| stock_in | Packed lot put into the cold store | `wms_stock_moves` |
| hold, release | Stock blocked, unblocked | `erp_stock_status` |
| loaded | A pallet loaded on a truck | `wms_pallets` |
| despatched | Truck left (goods issue) | `erp_deliveries` |
| delivered | Truck arrived at the customer's door. **The last movement of the lot.** | `erp_deliveries` |
| batch_unrestricted, batch_restricted | The ERP batch status: unrestricted from the start of production (CBV business step commissioning, disposition active); restricted at the signature of a withdraw or recall decision (CBV holding, disposition recalled). Subject the lot, ref the decision | `erp_batch_status` |
| case_opened, case_status | A recall case opened (ref the lab report that started it); a status of the case (detail.status: open, contained, notified) | `qms_cases`, `qms_case_status` |
| decision_signed | A person signed a decision; detail: type, version, signers, evidence list, note. A later version supersedes the earlier one | `qms_decisions` |
| authority_notified, customer_notified, public_notified | A notice sent: location the customer, ref the decision, detail the channel, version, lots and (customer) delivery lines | `qms_notices`, `qms_notice_lines` |
| customer_acknowledged, stock_reported | A reply received: ref the notice; a stock report carries the packs on hand per line in its detail | `qms_replies`, `qms_reply_lines` |
| recall_line, line_notified, line_acknowledged, line_stock_reported | A recall line opened (qty the packs delivered), then its status over time (qty the packs on hand for a stock report). Subject the line, ref the lot | `qms_recall_lines`, `qms_recall_line_status` |
| action_opened, action_status | An action of the case or of a non-conformance, then its status (detail.status: open, done, verified; detail.refs the records) | `qms_actions`, `qms_action_status` |
| nc_raised, nc_status | A non-conformance raised on a finding (ref its report), then its status (open, closed; ref the record that closed it) | `qms_nonconformances`, `qms_nc_status` |

No row is shelved, sold or used. A reply is what the customer told the dairy; it is not a movement of the lot.

Worked row: `run_end`, subject `L263053A` (pack_lot), location `LN-3`, step `production`, status `ended`, qty 32760, unit packs, t_event 2026-11-01T14:00, t_recorded 2026-11-01T14:00. Its twin `run_start` has qty NULL.

### 6.4 `trk_evidence`: facts a reader may use to bound a scope

Facts, never answers. No column or value says affected, uncertain or clear.

| Column | Type | Meaning |
|---|---|---|
| subject_type, subject_id | TEXT | `equipment` (a machine, a line or a hall) or `lot` (a pack lot, or a make-lot for a pasteurisation) |
| kind | TEXT | `cleaning`, `cleaning_check`, `pasteurisation`, `swab_result`, `product_result`, `repair`, `offcut_sheet`, `hold`; from 15 Nov 2026 also `decision` (a signed decision that names the lot) and `batch_status`. A swab result has an equipment subject; a product result, a pasteurisation, a decision and a batch status have a lot subject |
| value | TEXT | The fact: `deep`, `re_clean`, `visual_and_surface_hygiene_test_pass`, `passed`, `detected`, `not_detected`, `opened`, `closed`, `present`, `hold`, `release`; for a decision its action (`hold`, `withdraw`, `recall`, `release`); for a batch status `unrestricted` or `restricted`. For a swab or product result it is the *L. monocytogenes* result. For a pasteurisation it is the run's result |
| stage | TEXT | `screen`, `presumptive`, `confirmed`, `typed` (lab results only) |
| report_id, version | TEXT, INTEGER | Lab report and its version |
| linked_record | TEXT | The cleaning id a swab is linked to, or the literal `missing`; NULL if not applicable |
| detail | TEXT | JSON for the rest (zone, site, context, programme, signed role, sources). For a swab result it also carries `listeria_spp`, the result for *Listeria* of any species from the same test. For a pasteurisation: the record, make order, pasteuriser, vat, end time, litres, the lowest and highest temperature, the shortest holding time, both limits, the flow diversions and who checked it. For a drain re-clean: the site and the reason |

Worked row: subject `SL-3` (equipment), kind `swab_result`, value `detected`, stage `presumptive`, report `26-01159*`, version 1, linked_record NULL (the swab was taken during production, not as a verification swab), detail `{"sample":"S-26-1153","zone":1,"site":"blade","context":"during_production","programme":"routine","lot":"L263053A","listeria_spp":"detected"}`, source `Lab system`, source_table `lims_results`, source_record_id `26-01159/v1`, t_event 2026-11-01T10:30 (sampling time), t_recorded 2026-11-03T15:00.

**Two results in one row.** `value` is always the *L. monocytogenes* result. When a drain swab reads *Listeria* of another species, `value` is `not_detected` and `detail.listeria_spp` is `detected`. A reader who looks at `value` alone would miss it, so the query layer returns the detail with every result and its summary prints both.

**The pasteurisation row** (new, 15 Nov 2026). One per make-lot, the proof that its milk was heated enough. Worked row: subject `M2609-14` (lot), kind `pasteurisation`, value `passed`, stage, report, version and linked_record NULL, detail `{"record":"PAST-1/2026-09-20T07:30","order_no":"2886","pasteuriser":"PAST-1","vat":"VAT-2","t_end":"2026-09-20T08:01","litres":20300,"temp_min_c":72.6,"temp_max_c":73.0,"temp_limit_c":72.0,"hold_s":16.0,"hold_limit_s":15.0,"flow_diversions":0,"checked_by":"process operator"}`, source `MES (production records)`, source_table `mes_pasteurisation`, source_record_id `PAST-1/2026-09-20T07:30*`, t_event 2026-09-20T07:30*, t_recorded 2026-09-20T08:01*. It is recorded at the end of the run: before that, `trk_events` shows the run started and nothing more.

**Decision and batch status rows** (new, 15 Nov 2026). A `decision` row is one lot of one signed decision: value the action, detail the decision, case, type, version, signers, signed time, basis record, more records and the basis note. A later version supersedes the row of the earlier version for the same lot, so as of a time after it only the later version shows. A `batch_status` row is the batch status of the lot; the restricted row supersedes the unrestricted row. Neither is a scope answer: a decision is a person's act, copied from the scenario; a lot that no decision names has no decision row, and nothing says it is not involved.

A repair (any work order of the maintenance system; none is on a slicer in this story) is two rows from the same work order: `opened` recorded at the open time, `closed` recorded at the close time. The second does not supersede the first: both stay visible, so a reader sees the whole interval.

### 6.5 `trk_deliveries`: one row per lot per delivery

| Column | Type | Meaning | Worked row |
|---|---|---|---|
| delivery_id | TEXT | ERP delivery | 80090* |
| truck_id | TEXT | | TR-306-2 |
| customer_gln | TEXT | | 4012345000030 |
| channel | TEXT | retailer, wholesaler, manufacturer, export | retailer |
| lot_id | TEXT | | L263053A |
| packs | INTEGER | Packs of this lot on this delivery | 18460 |
| t_depart | TEXT | Goods issue | 2026-11-02T04:14 |
| t_eta | TEXT | Planned arrival at the door | 2026-11-02T06:34 |
| common | | source `ERP (orders and despatch)`, source_table `erp_delivery_lines`, source_record_id `80090/1`, t_event 2026-11-02T04:14, t_recorded 2026-11-02T04:14* | |

Actual arrival is the `delivered` event in `trk_events`. The table has no field filled in later, so no row changes.

The ERP knows a delivery by lot, not by pallet. Pallets come from the warehouse system: `trk_links` `on_pallet` (lot to pallet) and `loaded_on` (pallet to truck). A reader joins the two through `truck_id`. This keeps the rule that every `trk_` row points to exactly one layer 1 row.

### 6.6 `trk_dictionary`

The stored copy of the column dictionary in this spec: the "Meaning" column of every table in this section.

| Column | Type | Meaning |
|---|---|---|
| table_name, column_name | TEXT | Which column |
| meaning | TEXT | One line |
| example | TEXT | A real or new example |
| filled_from | TEXT | The layer 1 table and column |

Worked row: `trk_evidence`, `linked_record`, "the cleaning id a swab is linked to, or `missing`", `CIP-26301-SL3-1`, `lims_samples.linked_cleaning_id`.

On 15 Nov 2026 the meanings of nine rows were extended for the pasteuriser record and the drain re-clean (`trk_events` event_type, location_id, ref_id, detail; `trk_evidence` subject_type, subject_id, kind, value, detail).

**Value rows (15 Nov 2026, later the same day).** A column `value` was added. The 73 column rows (one per column) keep their content, with `value` NULL, except the meaning of `source` (its five rows, one per table), which now says nine system strings instead of eight. 34 value rows (`value` not NULL) explain the values the quality system and the batch status add: 18 event types, 3 steps and 7 subject types of `trk_events`, 2 kinds and 4 values of `trk_evidence`. Where a GS1 CBV 2.0 word applies, the meaning names it: business step `commissioning` with disposition `active` for a new batch; business step `holding` with disposition `recalled` for a restricted batch and a recall; `non_sellable_other` for a withdrawal. Few dairies run EPCIS; the words are a neutral vocabulary (research note `lot-status-and-real-data-structures.md`, section A5). The dictionary has 107 rows.

### 6.7 What the sync copies

| Layer 1 table | Layer 2 rows |
|---|---|
| `mes_make_orders` | `trk_lots` (make_lot), `trk_links` ran_on, `trk_events` run_start/run_end |
| `mes_pasteurisation` | `trk_events` pasteurisation (two rows: started, ended); `trk_evidence` pasteurisation (one row at the end of the run). No new trk table |
| `mes_pack_runs` | `trk_lots` (pack_lot), `trk_links` ran_on (slicer, line), `trk_events` run_start/run_end |
| `mes_consumption` | `trk_links` cut_from and made_from |
| `mes_stops` | `trk_events` stop (two rows) |
| `cip_cycles` | `trk_events` clean_start/clean_end |
| `cip_manual_cleans` | `trk_events` clean_start/clean_end; `trk_evidence` cleaning and cleaning_check. A re-clean (`re_clean`) has no cleaning_check; its site is in the detail of all three rows, its reason in the evidence detail |
| `lims_samples` | `trk_events` sample_taken (every sample of the programme, routine or not) |
| `lims_submissions` | `trk_events` sample_sent |
| `lims_results` | `trk_evidence` swab_result (swab samples, with `listeria_spp` in the detail) and product_result (product samples). All results, positive or not, are copied |
| `erp_customers` | nothing (used for `trk_deliveries.customer_gln`) |
| `erp_plants`, `erp_customer_contacts`, `erp_batches` | nothing (master data; a notice copies the contact address it used) |
| `erp_batch_status` | `trk_events` batch_unrestricted or batch_restricted; `trk_evidence` batch_status (the restricted row supersedes the unrestricted one) |
| `qms_cases`, `qms_case_status` | `trk_events` case_opened, case_status |
| `qms_decisions` | `trk_events` decision_signed (supersedes the earlier version) |
| `qms_decision_lots` | `trk_evidence` decision, one per lot (supersedes the row of the earlier version) |
| `qms_notices` (with `qms_notice_lines`) | `trk_events` authority_notified, customer_notified or public_notified; the lots and lines in the detail |
| `qms_replies` (with `qms_reply_lines`) | `trk_events` customer_acknowledged or stock_reported; the lines on hand in the detail |
| `qms_recall_lines`, `qms_recall_line_status` | `trk_events` recall_line, line_notified, line_acknowledged, line_stock_reported |
| `qms_actions`, `qms_action_status` | `trk_events` action_opened, action_status |
| `qms_nonconformances`, `qms_nc_status` | `trk_events` nc_raised, nc_status |
| `erp_deliveries` | `trk_events` despatched, delivered |
| `erp_delivery_lines` | `trk_deliveries` |
| `erp_stock_status` | `trk_events` hold/release; `trk_evidence` hold |
| `mc_tanker_runs` | `trk_lots` (tanker_run) |
| `mc_farm_pickups` | `trk_links` collected_from |
| `cmms_work_orders` | `trk_evidence` repair (opened, closed) |
| `forms_offcut_sheets` | `trk_links` offcut_from; `trk_evidence` offcut_sheet |
| `wms_pallets` | `trk_lots` (pallet), `trk_links` on_pallet and loaded_on, `trk_events` loaded |
| `wms_stock_moves` | `trk_events` stock_in (put_away rows only) |

## 7. The worked lot, end to end

Pack lot `L263053A`: line 3, hall B, slicer 3, Day 0 shift A, run 2026-11-01T06:05 to 14:00, one segment, no stops, 32,760 packs, 4,140 packs an hour, sliced 150 g, barcode 0000001000016, best before 2026-12-12. The `*` rule holds.

### 7.1 Upstream: make-lots and tankers

The simulator holds only the **made date** for these (`makeHistory`): no vat times and no tanker times. All times below are new.

| Make-lot | Made | Vat | kg | Tanker run (tanker, round, litres) | Farms on the round | Times* |
|---|---|---|---|---|---|---|
| M2609-14 | 2026-09-20 | 2 | 2030 | T-1031/2026-09-20/1* west, 28,300 L | F-0412, F-0457, F-0503 | arrive 06:10, unload end 06:50; make 07:30 to 10:00 |
| | | | | T-1053/2026-09-20/1* south, 29,700 L | F-0526, F-0557, F-0579 | arrive 06:30, unload end 07:10 |
| M2609-15 | 2026-09-20 | 8 | 2040 | T-1040/2026-09-20/1* south, 31,900 L | F-0526, F-0557, F-0579 | arrive 08:00, unload end 08:40; make 09:30 to 12:00 |
| | | | | T-1031/2026-09-20/2* west, 29,400 L | F-0412, F-0457, F-0503 | arrive 08:10, unload end 08:50 |
| | | | | T-1061/2026-09-20/1* west, 27,800 L | F-0412, F-0457, F-0503 | arrive 08:50, unload end 09:30 |
| M2609-16 | 2026-09-20 | 2 | 2000 | T-1031/2026-09-20/7* west, 27,600 L | F-0412, F-0457, F-0503 | arrive 21:10, unload end 21:50; make 22:30 to 01:00 the next day |
| | | | | T-1040/2026-09-20/8* south, 29,800 L | F-0526, F-0557, F-0579 | arrive 21:30, unload end 22:10 |
| | | | | T-1058/2026-09-20/7* north, 25,900 L | F-0388, F-0436, F-0488, F-0519 | arrive 21:50, unload end 22:30 |

Data version 13: `L263053A` (32,760 packs = 4,914 kg) is cut from 2,030 + 2,040 + 2,000 = 6,070 kg of cheese, 0.81 kg of packs per kg made. `M2609-16` starts late (22:30) because its vat was busy: the history gives every make-lot 2 or 3 tanker runs of its own, so `T-1031` makes 7 runs that day. That is the history milk the coherence audit flags (finding F4); it is left for a later records task.

Times are chosen so each make-lot starts after its tankers were unloaded (the rule for current make-lots; make-history does not apply it). Litres per farm stop are an equal split (section 15).

**Pasteuriser records** (`mes_pasteurisation`, section 5.1): `M2609-14` on `PAST-1*`, 07:30 to 08:01*, into `VAT-2`, 72.6 to 73.0 °C*, held 16.0 s*, no flow diversion, passed; `M2609-15` on `PAST-1*`, 09:30 to 10:01*, into `VAT-8`, 73.0 to 73.6 °C*, held 16.5 s*, passed; `M2609-16` on `PAST-1*`, 22:30 to 23:00*, into `VAT-2`, 72.8 to 73.7 °C*, held 16.5 s*, passed. Each starts at the make start, after the last tanker of the make-lot was unloaded (07:10, 09:30 and 22:30).

### 7.2 The five deliveries

All loaded on Day +1 = 2026-11-02. `Load` is the load start. ERP delivery numbers are new.

| Truck | ERP delivery* | Customer (GLN) | Pallets | N | Packs | Load | Depart | Arrive |
|---|---|---|---|---|---|---|---|---|
| TR-306-2 | 80090 | Retailer (4012345000030) | P102152 to P102167 | 16 | 18,460 | 03:34 | 04:14 | 06:34 |
| TR-306-1 | 80094 | Retailer (4012345000030) | P102292 | 1 | 1,200 | 04:31 | 05:11 | 07:31 |
| TR-306-8 | 80091 | Food manufacturer (4012345200027) | P102194 to P102198 | 5 | 4,900 | 03:42 | 04:22 | 05:04 |
| TR-306-6 | 80096 | Wholesaler (4012345100037) | P102335 to P102339 | 5 | 4,920 | 04:41 | 05:21 | 07:56 |
| TR-306-10 | 80097 | Importer (4012345300024) | P102365 to P102367 | 3 | 3,280 | 05:12 | 05:52 | 2026-11-05T05:52 (Day +4) |
| **Sum** | | | | **30** | **32,760** | | | |

Checks: 18,460 + 1,200 + 4,900 + 4,920 + 3,280 = 32,760. Pallets of 1,200 packs: TR-306-2 has 15 full and one of 460; TR-306-8 has 4 full and one of 100; TR-306-6 has 4 full and one of 120; TR-306-10 has 2 full and one of 880; TR-306-1 has one full. The pallet ranges follow the pallet rule in `DATA.md`.

Re-checked against `sim-events.js` (data version 10, 14 Nov 2026): the five deliveries, the pack totals, the load, departure and arrival times, the ERP numbers (80001 plus the truck's rank in dispatch order, load start then truck id) and the pallet ranges (pallet 0 of the truck plus the lots before it, 1,200 packs a pallet) are exactly as in the table. Pallets are 30 in all. Version 10 moved some trucks of Day +3 and Day +5 (the released line 4 lots ship two days later) and the pallet numbers after them; the five trucks of `L263053A` are not among them. There are now 129 trucks in the alarm A timeline (128 in version 9), so the ERP numbers of later deliveries may differ from version 9; the five above did not change.

### 7.3 The story in time order

Rows are in `t_recorded` order within each day. `Rec.` = `t_recorded`.

| t_event | Rec. | Table (source) | What |
|---|---|---|---|
| 2026-10-28T22:30 | 2026-10-29T00:10* | `cip_manual_cleans` | Deep clean `CIP-26301-SL3-1*` of slicer 3 starts (the generator's time) |
| 2026-10-29T00:10* | 2026-10-29T00:10* | `cip_manual_cleans` | Clean ends, signed by the sanitation role |
| 2026-10-29T05:45* | 2026-10-29T05:45* | `cip_manual_cleans` | Pre-start check: visual and surface hygiene test, pass |
| 2026-10-29T09:30* to 09:38* | 2026-10-29T09:40* to 09:48* | `lims_samples` | Verification swabs `S-26-1115*`, `S-26-1116*`, `S-26-1117*` (blade, infeed belt, outfeed chute), linked to the clean, 3 hours 25 minutes into the run of `L263023A` |
| 2026-10-29T16:00* | 2026-10-29T16:00* | `lims_submissions` | `SUB-26-1115*` to `SUB-26-1117*` sent to the contract lab |
| 2026-10-29T09:30* | 2026-10-31T08:00* | `lims_results` | Reports `26-01114*` to `26-01116*` v1: screen, not detected, for both organisms. **From here the dairy's QA policy counts the clean as verified** (section 5.2) |
| 2026-11-01T06:05 | 2026-11-01T06:05 | `mes_pack_runs` | `run_start` L263053A on LN-3, SL-3; inputs M2609-14, M2609-15, M2609-16 scanned |
| 2026-11-01T10:30* to 10:38* | 2026-11-01T10:40* to 10:48* | `lims_samples` | Routine set of slicer 3: the alarm swab `S-26-1153*` (blade), `S-26-1154*` (infeed belt), `S-26-1155*` (outfeed chute), zone 1, during production |
| 2026-11-01T11:40* | 2026-11-01T11:50* | `lims_samples` | Routine product sample `S-26-1158*` of L263053A, taken at packing (the line 3 product test of the day, section 9.2) |
| 2026-11-01T14:00 | 2026-11-01T14:00 | `mes_pack_runs`, `wms_stock_moves` | `run_end` 32,760 packs; `stock_in` to cold store. **The lot is not held for the product test: it ships the next morning** |
| 2026-11-01T14:00 | 2026-11-02T08:00* | `forms_offcut_sheets` | Offcut sheet for grated lot L263055A, typed in next morning (names `L263053A` and `L263054A`) |
| 2026-11-01T16:00* | 2026-11-01T16:00* | `lims_submissions` | `SUB-26-1153*` to `SUB-26-1155*` and `SUB-26-1158*` sent to the contract lab by chilled courier |
| 2026-11-02T03:34 to 05:12 | 04:14 to 05:52* | `wms_pallets`, `erp_deliveries` | 30 pallets loaded; five trucks despatched |
| 2026-11-02T05:04 to 07:56 | same | `erp_deliveries` | `delivered` for TR-306-8, TR-306-2, TR-306-1, TR-306-6 |
| 2026-11-01T10:34* and 10:38* | 2026-11-03T08:00* | `lims_results` | Reports `26-01151*` and `26-01152*` v1 on the infeed belt and outfeed chute swabs: screen, **not detected** |
| 2026-11-01T11:40* | 2026-11-03T11:40* | `lims_results` | Report `26-01157*` v1 on the product sample `S-26-1158*`: screen, **not detected**. The lot's own pack tests negative three hours twenty minutes before the alarm (section 9.1) |
| 2026-11-01T10:30* | 2026-11-03T15:00 | `lims_results`; `erp_stock_status` | Report `26-01159*` v1 on the blade swab: rapid screen, presumptive; *L. monocytogenes* detected, *Listeria* spp. detected. **The alarm.** Hold rows `SS-26-0001*` to `SS-26-0006*` for the six hall B lots in the cold store |
| 2026-11-03T15:10* | 2026-11-03T15:20* | `lims_samples` | The 14 new swabs `S-26-1183*` to `S-26-1196*` (section 9.6) |
| 2026-11-03T15:40* | 2026-11-03T15:40* | `lims_submissions` | `SUB-26-1170*` to `SUB-26-1183*`, priority urgent |
| 2026-11-05T05:52 | 2026-11-05T05:52* | `erp_deliveries` | `delivered` for TR-306-10 (importer). The last event of the lot |
| 2026-11-03T15:10* | 2026-11-05T15:00* | `lims_results` | Reports `26-01183*` to `26-01196*` v1 on the new swabs: slicer 3 blade and infeed belt (`26-01194*`, `26-01195*`) presumptive, detected; the other twelve screen, not detected |
| 2026-11-01T10:30* | 2026-11-05T15:00* | `lims_results` | Report `26-01159*` v2: confirmed. Supersedes v1 |
| 2026-11-05T15:35 | 2026-11-05T15:35 | `erp_stock_status` | Release rows `SS-26-0007*` and `SS-26-0008*` for `L263074A` and `L263074B` (a person's decision) |

**Wording rules** (adopted from the research handoff). A **verified cleaning** is the dairy's QA policy: a deep clean, a passed pre-start check and three negative verification swabs (section 5.2). It is not proof that the slicer was free of *Listeria*. A **positive swab on a slicer is not a product result.** It starts an investigation, a hold and new swabs. A **product test is a rolling check on the line and never clears a lot**; a tested lot is not held while it waits for its result (section 9.1).

### 7.4 What `trace.lot('L263053A', as_of=t)` shows

`trace.lot` returns the lot's rows (events, links, deliveries) and the evidence rows for the equipment it ran on, from the last cleaning before the run up to `t`. That filter is a convenience; it is not a scope rule. `trace.equipment` returns everything. Section 9.5 says what each also returns from the routine programme.

| Fact | as_of 2026-11-03T14:00 | as_of 2026-11-03T15:00 | as_of 2026-11-05T15:00 |
|---|---|---|---|
| Run: `run_start`, `run_end` 32,760 packs | shown | shown | shown |
| Links: cut_from M2609-14, M2609-15, M2609-16; ran_on SL-3, LN-3 | shown | shown | shown |
| Pasteuriser records of M2609-14, M2609-15 and M2609-16, passed (recorded 2026-09-20T08:01, 10:01 and 23:00); one `heated` line each in `--summary` | shown | shown | shown |
| Offcut link to L263055A (typed 2026-11-02T08:00) | shown | shown | shown |
| Routine results of SL-3 and of other machines (section 9.5) | those recorded by the time | same | same, plus later ones |
| 30 pallets loaded, five trucks despatched | shown | shown | shown |
| `delivered` for four trucks (05:04, 06:34, 07:31, 07:56 on 2026-11-02) | shown | shown | shown |
| `delivered` for TR-306-10 (2026-11-05T05:52) | not yet | not yet | shown |
| Deep clean `CIP-26301-SL3-1`, pre-start check, verification swabs `S-26-1115` to `S-26-1117` and reports `26-01114` to `26-01116` v1 negative | shown | shown | shown |
| Alarm set `S-26-1153` to `S-26-1155` taken (10:30 to 10:38) and sent (16:00) | shown | shown | shown |
| Reports `26-01151`, `26-01152` v1 (infeed belt, outfeed chute), not detected (recorded 2026-11-03T08:00) | shown | shown | shown |
| The lot's own product test: sample `S-26-1158`, report `26-01157` v1, not detected (recorded 2026-11-03T11:40) | shown | shown | shown |
| Report `26-01159` v1, presumptive | **not shown** (no result yet) | **shown** | hidden: v2 supersedes it |
| Report `26-01159` v2, confirmed | not shown | not shown | **shown** |
| The 14 new swabs `S-26-1183` to `S-26-1196` (taken 15:10, registered 15:20) | not shown | not shown (not yet registered) | shown, with their reports `26-01183` to `26-01196` |

The boundary is `t_recorded <= t`. At 2026-11-03T14:59 the table is the same as at 14:00. The lab has had the sample since 2026-11-02T09:15, but the dairy's records do not show it until the report is issued. The new swabs are taken at 15:10, so at 15:00 they do not exist in the records. At 2026-11-03T15:30 (after registration) a reader sees fourteen samples taken, sent from 15:40, and no result; the results appear at 2026-11-05T15:00.

Rows written for this story in total: `trk_links` collected_from 25, made_from 8, cut_from 3, ran_on 5 (the lot to SL-3 and LN-3; the three make-lots to VAT-2, VAT-8 and VAT-2), on_pallet 30, loaded_on 30, offcut_from 2 (from `L263053A` and from `L263054A`). `trk_events`: run_start 1, run_end 1, stock_in 1, loaded 30, despatched 5, delivered 5. `trk_deliveries`: 5 (one per delivery line of this lot).

### 7.5 A held lot (for comparison)

`L263073A`, hall B, line 3, Day +2 shift A, 31,100 packs, ran 06:05 to 14:00 with two stops (section 5.1). At the alarm (2026-11-03T15:00) it was in the cold store, so the hold row `SS-26-0001*` in `erp_stock_status` blocks it. The generator holds six hall B lots at the alarm (`SS-26-0001` to `SS-26-0006`, in lot id order): `L263073A`, `L263073B`, `L263074A`, `L263074B`, `L263075A` and `L263075B`. `L263073A`, `L263073B`, `L263075A` and `L263075B` stay held. `L263074A` and `L263074B` (line 4, slicer 4) are released on **Day +4 at 15:35** (2026-11-05T15:35, rows `SS-26-0007` and `SS-26-0008`), 35 minutes after the new swabs of slicer 4, the grater and the shared points of hall B come back negative at 15:00 (section 9.6). In version 9 they were released at the signature, 35 minutes after the alarm. A `release` row is a stock decision by a person. It does not say why. Re-checked against `sim-events.js` (data version 10): the six lots are held by `stock_held` events at 2026-11-03T15:00 (m 13,860) with 31,100, 30,800, 6,760, 1,720, 840 and 60 packs (in the order `L263073A`, `L263074A`, `L263075A`, `L263073B`, `L263074B`, `L263075B`); the two `released` events are at 2026-11-05T15:35 (m 16,775), for `L263074A` (30,800 packs) and `L263074B` (840 packs). The simulator's own evidence line for them reads "Held at the alarm (Day +2 15:00); released Day +4 15:35, new swabs negative".

### 7.6 Alarm C: a finished pack tests positive in the dairy's own routine product test

**Facts read from `deck/data/sim-events.js` (scenario C) and `deck/sim/assumptions.json` on 14 Nov 2026 (data version 11).** The trigger is a product test, door "our routine check". The tested lot is `L263051A`: line 1, hall A, slicer 1, Day 0 shift A, run 2026-11-01T06:00 to 14:00, 28,960 packs, make-lots `M2609-08`, `M2609-09`, `M2609-10`. Our quality team took the sample at packing on Day 0; the contract lab reported to our quality team. The result and the alarm are on Day +2, 2026-11-03T15:00 (m 13,860). `product_test_result_hours` is 48 (expert assumption; "a rapid test, about two days from sampling to result"). The first scope is signed at 15:35 the same day (m 13,895): the pack names its lot but not the machine, so the first scope starts from the production records (data version 11; before, every hall A lot of the window was suspect). The named lot is affected. Seven other lots are suspect because the records tie them to it: the lots of line 1 that ran on slicer 1 since its last verified deep clean, and (none here) any lot that took its offcuts or shares a make-lot with it. The other 92 lots are clear by the records, but all hall A stock in the cold store is still held until the swabs are back. New swabs of the hall A machines are taken at the alarm; their result comes `swab_result_hours` = **48** later (it was 24 in version 9), 2026-11-05T15:00 (m 16,740), and is positive on slicer 1. The second scope is signed **2026-11-05T15:35 (m 16,775)**, Day +4 (it was Day +3): 8 lots (line 1, Days −1 to +2, both shifts) are recalled and 92 are clear. Hall A stops packing at the alarm and its cold-store stock is held. Of the held lots, `L263071A` and `L263071B` (line 1, Day +2) are suspect in the first scope and affected in the second, so they stay held; `L263072A` and `L263072B` (line 2, Day +2) are clear by the records in the first scope, held anyway, and released at the second signature. The words affected, suspect and clear are the simulator's and are stored nowhere in the records: each signed scope is a decision of the quality system that names the lots it recalls, copied from the scenario (section 7.7); a reader works out why from the production records (slicer, deep clean, offcuts, make-lots). Evidence line for the lot: "Slicer 1: last cleaning checked clean on Day −2; swab taken Day +2, positive Day +4". The last verified clean of slicer 1 is Day −2.

**Alarms A and C are two worlds over one routine base.** The routine programme (section 9) is the same in both. The scenario fixes only the results that become alarms, and what follows from them. In alarm C's world, the routine swabs of slicer 3 on 2026-11-01 (`S-26-1153*` and its two siblings) read `not_detected` for both organisms and are reported like any routine swab, at 2026-11-03T08:00 (`26-01151*` to `26-01153*`). In alarm A's world, the routine product test of `L263051A` (`S-26-1159*`) reads `not_detected` (report `26-01158*`, 2026-11-03T13:30). A reader never sees both worlds in one database: **each alarm has its own file.** Alarm A's world is `records.sqlite`; alarm C's world is `records-C.sqlite`. `python deck/sim/gen_records.py` builds both with one code path (the alarm is a parameter, `ALARMS` in the generator); `--alarm A` or `--alarm C` builds one. `tracking.js` is alarm A's world only.

**What is the same in both files, and what is not (checked by test 13).** Every layer 1 row recorded before the alarm is the same in both files, in every column, with the two exceptions below: the 90 days of history, the samples, submissions, cleans, runs, pallets, deliveries and stock moves. Lab reports are the same up to 2026-11-03T08:00. From that time the report numbers `26-01151` to `26-01159` go to other samples, because in C the slicer 3 swab is reported at 08:00 and the product test of `L263051A` at the alarm (the counter rises with the time of issue); from `26-01160` the numbers agree again until the two timelines part. The other exception, my choice*: alarm C's file also holds the make orders of the cheese that only its timeline packs. Hall B keeps packing in C after the alarm, so its 18 lots of Days +3 to +5 are cut from 36 make-lots (data version 13; 30 before) made 2026-09-23 to 2026-09-25. That cheese was made weeks before the alarm and exists in both worlds, but alarm A's file holds only the cheese that its own lots use (and A's file had to stay unchanged). So C has 36 more make orders, 36 pasteuriser records (given their pasteuriser after A's make-lots, so A's records are the same in C), 86 tanker runs, 285 farm pickups and 36 vat washes (data version 13; the vat washes of A's make-lots are numbered first, so they keep their ids in C), all dated 2026-09-23 to 09-25, written after the make-lots of A's timeline so that those keep their vats, times and tanker runs. Because the MES order counter rises with the start time, every MES order number from 2026-09-23T11:50 on is higher in C: `L263051A` is order `3302*` in C (`3272*` in A) and `L263053A` is `3303*` (`3273*` in A). The other choice was to leave that cheese out of C: then the history would be byte-identical, but the 18 hall B lots of Days +3 to +5 would name make-lots that have no make order. Open point 10.

**Who analyses.** The dairy's QA takes and registers the product sample. The contract lab `CL-1*` analyses it, as for a swab (section 10). The alarm is raised by our own routine checks; the result arrives through the dairy's lab system. The quality manager (a role) receives the report and signs the hold.

**`lims_samples`: the product sample.**

| Column | Worked value | Meaning |
|---|---|---|
| sample_id | S-26-1159* | The same id in both worlds |
| programme | routine* | The line 1 product test of the day (section 9) |
| sample_type | product* | |
| equipment_id, site, zone, context, linked_cleaning_id | NULL | A pack names its lot, not its machine |
| lot_id | L263051A | The sampled lot. From the generator |
| organism_target | Listeria monocytogenes* | A product sample is tested for *L. monocytogenes* only |
| sampler_role | QA technician* | A role |
| t_taken | 2026-11-01T13:30* | Taken at packing, in the last half hour of the run. See the note below |
| t_recorded | 2026-11-01T13:40* | Registered ten minutes later (assumption 4) |

Note on the time. 48 hours before the alarm is 2026-11-01T15:00, one hour after the run ended. The sample is taken at packing, so 13:30* is chosen; the result then comes 49.5 hours after sampling, about the generator's 48.

**`lims_submissions`.** `SUB-26-1159*`, sample `S-26-1159*`, lab `CL-1*`, agreement `AGR-2026-01*`, contact role quality manager*, chilled courier, `t_sent` 2026-11-01T16:00*, analysis *Listeria monocytogenes* detection*, method ISO 11290-1; rapid screen*, priority routine*.

**`lims_results`.** In C's world the report of `S-26-1159` is `26-01159*` (in A that number is the slicer 3 swab; the two worlds are separate files).

| Column | v1 | v2 |
|---|---|---|
| result_id | 26-01159/v1* | 26-01159/v2* |
| sample_id | S-26-1159* | S-26-1159* |
| stage | presumptive | confirmed |
| result | detected | detected |
| listeria_spp | NULL | NULL |
| method | rapid screen* | ISO 11290-1 culture* |
| t_received, receipt_temp_c | 2026-11-02T09:24*, 4.3* | same |
| t_issued | 2026-11-03T15:00 (the alarm) | 2026-11-05T15:00* (my choice, as for alarm A) |
| supersedes | NULL | 26-01159/v1* |

The receipt time and temperature are the same as in alarm A's world: the lab received the same pack whatever its result (an earlier version of this file gave 09:15 and 4.0, copied from the alarm A swab; corrected).

The `trk_evidence` row of v1: subject `L263051A` (lot), kind `product_result`, value `detected`, stage `presumptive`, report `26-01159*`, version 1, linked_record NULL, detail `{"sample":"S-26-1159","programme":"routine","sample_type":"product"}`, source `Lab system`, source_table `lims_results`, source_record_id `26-01159/v1`, t_event 2026-11-01T13:30*, t_recorded 2026-11-03T15:00. The machine comes from the lot's own MES row (`ran_on` `SL-1`), not from the sample.

**The new swabs of hall A at the alarm.** Same pattern as alarm A (section 9.6): three sites on slicer 2 and on slicer 1, zone 2 of `LN-1` and `LN-2`, both `HALL-A` drains, so 10 swabs. Programme `follow_up`, context `at_alarm*`, lot NULL (the hall has stopped), `t_taken` 2026-11-03T15:10*, registered 15:20*, sent at 15:40*, priority urgent*, received by the lab 2026-11-03T18:00*. Reports are issued 2026-11-05T15:00. The generator says only that slicer 1 is positive; the blade swab of slicer 1 reads presumptive, detected for both organisms, and every other swab reads `not_detected` (my choice).

| Where | Zone | Sites | Samples | Submissions | Reports (v1) | Result at 2026-11-05T15:00 |
|---|---|---|---|---|---|---|
| `SL-2` | 1 | blade, infeed belt, outfeed chute | `S-26-1183*` to `S-26-1185*` | `SUB-26-1170*` to `SUB-26-1172*` | `26-01183*` to `26-01185*` | all `not_detected` |
| `LN-1`, `LN-2` | 2 | frame | `S-26-1186*`, `S-26-1187*` | `SUB-26-1173*`, `SUB-26-1174*` | `26-01186*`, `26-01187*` | both `not_detected` |
| `HALL-A` | 3 | drain 1, drain 2 | `S-26-1188*`, `S-26-1189*` | `SUB-26-1175*`, `SUB-26-1176*` | `26-01188*`, `26-01189*` | both `not_detected` |
| `SL-1` | 1 | blade, infeed belt, outfeed chute | `S-26-1190*` to `S-26-1192*` | `SUB-26-1177*` to `SUB-26-1179*` | `26-01190*` to `26-01192*` | blade (`26-01190*`): presumptive, `detected` for both organisms. Belt and chute: `not_detected` |

The deep clean of slicer 1 is `CIP-26303-SL1-1`, 2026-10-30T22:30 (the generator's time) to 2026-10-31T00:10*, pre-start check 2026-10-31T05:45*. Its verification swabs are `S-26-1147*` to `S-26-1149*` (2026-10-31T12:45*, 12:49, 12:53; lot `L263041A`), with reports `26-01143*` to `26-01145*`: screen, not detected, issued 2026-11-02T08:00*. The clean counts as verified from that time.

**Other results of the week in C's world (my choices*, where the simulator is silent).** The routine set of slicer 1 of Day +2 (`S-26-1178*`, `S-26-1179*`, `S-26-1181*`, taken 2026-11-03T12:50 to 12:58, before the alarm) reads `not_detected`, reported 2026-11-05T08:00 (`26-01175*` to `26-01177*`). A swab can miss a harbourage, and the simulator puts the first positive swab result at 15:00 that day; a positive at 08:00 would change its story. The routine product tests of the other line 1 lots (`L263041A` `S-26-1150*`, `L263061A` `S-26-1161*`, `L263071A` `S-26-1170*`) read `not_detected`: one pack out of about 30,000 says almost nothing about a lot (section 9.1). No other result of the week is positive.

**Hold and release rows (`erp_stock_status`).** Holds at 2026-11-03T15:00, reason `hall A stock at alarm; report 26-01159 v1`: `SS-26-0001*` `L263071A` (31,960 packs), `SS-26-0002*` `L263071B` (2,040 packs, cut at the alarm), `SS-26-0003*` `L263072A` (32,900), `SS-26-0004*` `L263072B` (1,400). Releases at 2026-11-05T15:35, reason `released; swab reports of 2026-11-05T15:00 reviewed`: `SS-26-0005*` `L263072A` (32,900) and `SS-26-0006*` `L263072B` (1,400). They ship on Day +5 (2026-11-06) on `TR-310-10`, `TR-310-9`, `TR-310-11` and `TR-310-6` (ERP `80120*`, `80121*`, `80122*`, `80124*`).

**The timeline of alarm C in the records.** Hall A stops at the alarm: `L263071B` ends at 2026-11-03T15:00 with 2,040 packs, and hall A has no lots on Days +3 to +5. Hall B keeps packing: `L263073B` to `L263075B` run to 22:30, and 18 hall B lots of Days +3 to +5 exist (for example `L263083A`, 31,320 packs). The trucks are those of `scenarioTrucks.C`: 22 trucks of alarm A are dropped and 24 are changed or new, so the timeline has 131 trucks (alarm A: 129). Pallet numbers come from the simulator. ERP numbers follow the same rule (80001 plus the rank in dispatch order), so they are the same as in A up to the first truck that differs and different after it: in C, `80108*` is `TR-308-7` (2026-11-04T04:34, lots `L263075A`, `L263073B`, `L263074B`); in A it is `TR-308-1`.

**The deliveries of `L263051A`.** All loaded on Day +1, 2026-11-02, on four of the five trucks that also carry `L263053A` (section 7.2); 26 pallets, 28,960 packs.

| Truck | ERP delivery* | Customer (GLN) | Pallets | N | Packs | Depart | Arrive |
|---|---|---|---|---|---|---|---|
| TR-306-8 | 80091 | Food manufacturer (4012345200027) | P102185 to P102188 | 4 | 4,340 | 04:22 | 05:04 |
| TR-306-1 | 80094 | Retailer (4012345000030) | P102260 to P102274 | 15 | 17,380 | 05:11 | 07:31 |
| TR-306-6 | 80096 | Wholesaler (4012345100037) | P102326 to P102329 | 4 | 4,340 | 05:21 | 07:56 |
| TR-306-10 | 80097 | Importer (4012345300024) | P102359 to P102361 | 3 | 2,900 | 05:52 | 2026-11-05T05:52 (Day +4) |

**The story in time order (alarm C).**

| t_event | Rec. | Table (source) | What |
|---|---|---|---|
| 2026-10-30T22:30 | 2026-10-31T00:10* | `cip_manual_cleans` | Deep clean `CIP-26303-SL1-1*` of slicer 1 starts (the generator's time) |
| 2026-10-31T12:45* to 12:53* | 2026-10-31T12:55* to 13:03* | `lims_samples` | Verification swabs `S-26-1147*` to `S-26-1149*` of slicer 1 |
| 2026-10-31T12:45* | 2026-11-02T08:00* | `lims_results` | Reports `26-01143*` to `26-01145*` v1: screen, not detected. The clean counts as verified from here |
| 2026-11-01T06:00 | 2026-11-01T06:00 | `mes_pack_runs` | `run_start` `L263051A` (order `3635*`) on LN-1, SL-1; make-lots `M2609-08`, `-09`, `-10` scanned |
| 2026-11-01T13:30* | 2026-11-01T13:40* | `lims_samples` | Product sample `S-26-1159*` of `L263051A` |
| 2026-11-01T14:00 | 2026-11-01T14:00 | `mes_pack_runs`, `wms_stock_moves` | `run_end` 28,960 packs; `stock_in`. The lot is not held for the product test |
| 2026-11-01T16:00* | 2026-11-01T16:00* | `lims_submissions` | `SUB-26-1159*` sent to the contract lab by chilled courier |
| 2026-11-02T03:42 to 05:12 | 04:22 to 05:52* | `wms_pallets`, `erp_deliveries` | 26 pallets loaded; four trucks despatched (table above) |
| 2026-11-02T05:04 to 07:56 | same | `erp_deliveries` | `delivered` for TR-306-8, TR-306-1, TR-306-6 |
| 2026-11-01T10:30* | 2026-11-03T08:00* | `lims_results` | Report `26-01151*` on the slicer 3 blade swab `S-26-1153*`: screen, not detected (in this world an ordinary negative) |
| 2026-11-03T12:50* to 12:58* | 2026-11-03T13:00* to 13:08* | `lims_samples` | Routine set of slicer 1 of Day +2, `S-26-1178*`, `S-26-1179*`, `S-26-1181*` |
| 2026-11-01T13:30* | 2026-11-03T15:00 | `lims_results`; `erp_stock_status` | Report `26-01159*` v1: rapid screen, presumptive, detected. **The alarm.** Hold rows `SS-26-0001*` to `SS-26-0004*` for the four hall A lots in the cold store |
| 2026-11-03T15:10* | 2026-11-03T15:20* | `lims_samples` | The 10 new swabs of hall A, `S-26-1183*` to `S-26-1192*` |
| 2026-11-03T15:40* | 2026-11-03T15:40* | `lims_submissions` | `SUB-26-1170*` to `SUB-26-1179*`, priority urgent |
| 2026-11-05T05:52 | 2026-11-05T05:52* | `erp_deliveries` | `delivered` for TR-306-10 (importer). The last event of the lot |
| 2026-11-03T12:50* | 2026-11-05T08:00* | `lims_results` | Reports `26-01175*` to `26-01177*` on the routine set of slicer 1: screen, not detected |
| 2026-11-03T15:10* | 2026-11-05T15:00 | `lims_results` | Reports `26-01183*` to `26-01192*`: slicer 1 blade (`26-01190*`) presumptive, detected; the other nine not detected* |
| 2026-11-01T13:30* | 2026-11-05T15:00* | `lims_results` | Report `26-01159*` v2: confirmed. Supersedes v1 |
| 2026-11-05T15:35 | 2026-11-05T15:35 | `erp_stock_status` | Release rows `SS-26-0005*`, `SS-26-0006*` for `L263072A`, `L263072B` (a person's decision) |

**What `trace.lot('L263051A', as_of=t)` shows** (`python deck/sim/query_records.py --alarm C trace.lot L263051A --as-of t --summary`).

| Fact | as_of 2026-11-03T14:59 | as_of 2026-11-03T15:00 | as_of 2026-11-04T15:00 | as_of 2026-11-05T15:00 |
|---|---|---|---|---|
| Run, links (`cut_from` the three make-lots, `ran_on` SL-1, LN-1), 26 pallets, four despatches | shown | shown | shown | shown |
| Pasteuriser records of `M2609-08` (`PAST-1`, 06:10 to 06:37*), `M2609-09` (`PAST-2`, 09:55 to 10:22*) and `M2609-10` (`PAST-2`, 06:40 to 07:07*), all on 2026-09-20, all passed; one `heated` line each in `--summary` | shown | shown | shown | shown |
| `delivered` for TR-306-10 (2026-11-05T05:52) | not yet | not yet | not yet | shown |
| Product sample `S-26-1159` taken (13:30) and sent (16:00) | shown, **no result** | shown | shown | shown |
| Report `26-01159` v1, presumptive, detected | **not shown** | **shown** | shown | hidden: v2 supersedes it |
| Report `26-01159` v2, confirmed | not shown | not shown | not shown | **shown** |
| Deep clean `CIP-26303-SL1-1` and its three negative verification swabs | shown | shown | shown | shown |
| Routine set of SL-1 of Day +2 (`S-26-1178` and siblings) | taken, no report | same | same | reports shown (recorded 08:00), not detected |
| New swabs of SL-1, the lot's slicer (the SL-2, LN-1, LN-2 and HALL-A swabs are under the other machines) | not shown | not yet registered (15:20) | taken and sent; no report yet | reports **shown**: `S-26-1190` detected |
| Routine results of other machines and lots (section 9) | as recorded | as recorded | as recorded | as recorded |

The lab has had the sample since 2026-11-02T09:24, but the dairy's records show nothing of it until the report is issued. Like alarm A, a positive product test is not yet a scope: it is a fact that starts an investigation, a hold and swabs. These four times are tested by `python deck/sim/query_records.py --check`.

### 7.7 After the alarm: the recall case, its decisions and notices (alarms A and C)

Added 15 Nov 2026 (section 5.9). Every id is what the generator produces (`*`). In both worlds the case is `QC-26-0001*` and the three non-conformances and their actions are the same history rows (`NC-26-0001*` to `NC-26-0003*`, `CA-26-0001*` to `CA-26-0003*`, section 9.8). The lots and times of every decision are copied from the scenario.

**Alarm A** (`records.sqlite`).

| Time (recorded) | Table | Record |
|---|---|---|
| 2026-11-03T15:00 | `qms_cases`, `qms_case_status` | Case `QC-26-0001` opened by the quality manager on `lims_results:26-01159/v1`, title "Listeria monocytogenes on slicer 3 in hall B (report 26-01159 v1)"; status `open`, then `contained` |
| 2026-11-03T15:00 | `qms_decisions`, `qms_decision_lots` | `QD-26-0001` hold, v1, signed by the quality manager: the six hall B lots in our cold store (`L263073A`, `L263073B`, `L263074A`, `L263074B`, `L263075A`, `L263075B`), action `hold`, basis the alarm report. They equal the hold rows `SS-26-0001` to `SS-26-0006`, now postings `344` with material documents `4900000001` to `4900000006` |
| 2026-11-03T15:00 | `qms_actions` | `CA-26-0004` containment "Stop packing in hall B", done at once (records: the runs cut at the alarm, `L263073B`, `L263074B`, `L263075B`); `CA-26-0005` containment "Block the hall B stock in our cold store", done (the six hold rows); `CA-26-0006` correction "Swab the machines and shared points of hall B again", done 15:10 (recorded 15:20, the 14 swabs `S-26-1183` to `S-26-1196`) |
| 2026-11-03T15:00 | `qms_notices` | `QN-26-0001` to the food authority, contact form, names no lot: "There is reason to believe product may be unsafe (positive swab on slicer 3 in hall B). This notice does not wait for the list of lots." |
| 2026-11-03T15:35 | `qms_decisions`, `qms_decision_lots` | `QD-26-0002` recall, scope version 1, signed by the quality manager and the plant manager: 32 lots, each `recall`. Basis: the 12 lots of line 3 on slicer 3 (Days −3 to +2), `cip_manual_cleans:CIP-26301-SL3-1`; the 4 grated lots with an offcut sheet (`L263045A`, `L263045B`, `L263055A`, `L263055B`), their sheet; the 16 grated lots with no sheet, their own pack run |
| 2026-11-03T15:35 | `erp_batch_status` | The 32 batches restricted, `BS-26-1001` to `BS-26-1032` (`L263053A` is `BS-26-1021`, superseding `BS-26-0972`) |
| 2026-11-03T15:35 | `qms_notices`, `qms_notice_lines` | `QN-26-0002` update to the authority (version 1, 32 lots); `QN-26-0003` retailer (34 lines, 28 lots), `QN-26-0004` wholesaler (29 lines), `QN-26-0005` food manufacturer (31 lines), `QN-26-0006` importer (10 lines, three trucks still on the road); `QN-26-0007` press release (28 lots, those delivered to the retailer or the wholesaler). Packs per customer equal the scenario's version 1: 217,400, 76,940, 107,160 and 31,220 |
| 2026-11-03T15:35 | `qms_recall_lines`, `qms_case_status`, `qms_actions` | 104 recall lines (`RL-26-0001` to `RL-26-0104`), each `notified`; case status `notified`; `CA-26-0007` correction (deep clean of slicer 3), `CA-26-0008` corrective (due 2026-11-17), `CA-26-0009` preventive (due 2026-12-03), all open at the end of the data |
| 2026-11-03T15:52 to 2026-11-04T08:44 | `qms_replies` | Acknowledgements `QR-26-0001` (retailer, 15:52), `QR-26-0002` (food manufacturer, 15:53), `QR-26-0003` (wholesaler, 16:03), `QR-26-0004` (importer, next morning 08:44) |
| 2026-11-04T09:20 to 10:35 | `qms_replies`, `qms_reply_lines` | Stock reports `QR-26-0005` (food manufacturer, 13,720 packs on hand on 31 lines), `QR-26-0006` (wholesaler, 19,640 on 29 lines), `QR-26-0007` (retailer, 20,260 on 34 lines). The importer's report is still missing at the end of the data |
| 2026-11-05T15:35 | `qms_decisions`, `erp_stock_status` | `QD-26-0003` release, v1, signed by the quality manager: `L263074A`, `L263074B`, basis the three swabs of slicer 4 taken at the alarm (`26-01183` to `26-01185`, not detected), evidence also the other negative swabs of the alarm (`26-01186` to `26-01193`). It equals the release rows `SS-26-0007`, `SS-26-0008` (postings `343`). Their batches were never restricted |

The recall lines of `L263053A`: `RL-26-0073` (`80090/1`, retailer, 18,460 packs: notified 15:35, acknowledged 15:52, 2,600 on hand reported 2026-11-04T10:35), `RL-26-0075` (`80091/3`, food manufacturer, 4,900: 1,300 on hand), `RL-26-0081` (`80094/3`, retailer, 1,200: 140), `RL-26-0083` (`80096/3`, wholesaler, 4,920: 2,120), `RL-26-0086` (`80097/3`, importer, 3,280: in transit until 2026-11-05T05:52, acknowledged, no stock report).

**Alarm C** (`records-C.sqlite`). The same pattern; what differs:

| Time (recorded) | Record |
|---|---|
| 2026-11-03T15:00 | Case `QC-26-0001` on `lims_results:26-01159/v1` (the product test of `L263051A`); hold `QD-26-0001` of the four hall A lots (`L263071A`, `L263071B`, `L263072A`, `L263072B`) = `SS-26-0001` to `SS-26-0004`; `CA-26-0004` to `CA-26-0006` for hall A; `QN-26-0001` to the authority ("Product may be unsafe: a finished pack of lot L263051A tested positive at the contract lab. This notice does not wait for the list of lots.") |
| 2026-11-03T15:35 | `QD-26-0002` recall, scope version 1: the 8 lots of line 1 on slicer 1 (Days −1 to +2). Basis: `L263051A` its product report `lims_results:26-01159/v1`; the seven others the deep clean `cip_manual_cleans:CIP-26303-SL1-1`. Batches restricted `BS-26-1001` to `BS-26-1008` (`L263051A` is `BS-26-1003`). Notices `QN-26-0002` (authority, version 1) and `QN-26-0003` to `QN-26-0006` (6 lines each). No public notice yet (the scenario sends it at the second scope; point 12). 24 recall lines `RL-26-0001` to `RL-26-0024` |
| 2026-11-03T15:52 to 2026-11-04T10:35 | Acknowledgements `QR-26-0001` to `QR-26-0004`; stock reports `QR-26-0005` (food manufacturer), `QR-26-0006` (wholesaler), `QR-26-0007` (retailer). None from the importer |
| 2026-11-05T15:35 | `QD-26-0003` recall, scope version 2, supersedes `QD-26-0002`: the same 8 lots. Basis now the deep clean `CIP-26303-SL1-1` for all 8, with the positive swab of slicer 1 taken at the alarm (`lims_results:26-01190/v1`) and, for `L263051A`, its confirmed report `26-01159/v2`. Each lot row supersedes its row of version 1, so as of 15:35 only version 2 shows. The batches stay restricted (no new row). `QD-26-0004` release of `L263072A`, `L263072B` (basis the swabs of slicer 2 at the alarm) = `SS-26-0005`, `SS-26-0006`. Notices `QN-26-0007` (authority, version 2), `QN-26-0008` to `QN-26-0011` (customers, version 2, each after its version 1 notice), `QN-26-0012` press release (6 lots). `CA-26-0007` to `CA-26-0009` opened: slicer 1 is now known |
| 2026-11-05T15:47 to 2026-11-06T11:30 | Acknowledgements `QR-26-0008` to `QR-26-0011` (the importer the next morning, 08:30); stock reports `QR-26-0012` (retailer) and `QR-26-0013` (wholesaler), the same quantities as before. Missing at the end of the data: the importer's two stock reports and the food manufacturer's second |

**What `trace.lot` shows of it** (the status block, section 11). `L263053A` (alarm A): as of 2026-11-03T14:59 and 15:00, batch unrestricted, nothing at the dairy, no decision, four lines delivered and one in transit; the hold at 15:00 does not name it (it was not in our cold store). From 15:35: batch restricted (`QD-26-0002`), recall signed v1, each line notified; by 2026-11-05T18:00 every line delivered and acknowledged and four stock reports in. `L263051A` (alarm C): recall v1 on its product report from 2026-11-03T15:35; from 2026-11-05T15:35 only recall v2 on the deep clean and the positive swab, each line notified twice. A lot no decision names (for example `L263083A`, hall B, alarm C) shows only its batch status (unrestricted) and its stock; nothing says it is not involved.

## 8. Semantic model (one page)

No formal ontology and no graph store. A shared vocabulary, the id mapping below, and the dictionary.

**Things.**

| Thing | Id example | Kept in | Notes |
|---|---|---|---|
| Farm | F-0412 | `mc_farm_pickups` | A supplier |
| Tanker run | T-1031/2026-09-20/1* | `mc_tanker_runs` | One round of one tanker on a day |
| Make-lot | M2609-14 | `mes_make_orders` | A vat batch of cheese |
| Pack lot | L263053A | `mes_pack_runs` | One line, one shift. Sliced or grated |
| Pallet | P102152 | `wms_pallets` | Numbered at loading; never mixes two lots |
| Delivery | 80090* | `erp_deliveries` | One truck to one customer |
| Customer | 4012345000030 | `erp_customers` | Ends at the customer's door |
| Equipment | SL-3*, LN-3*, VAT-2*, GR-5*, HALL-B* | named in many tables | A slicer, a line, a vat, the grater, or a hall (drain swabs) |
| Cleaning | CIP-26301-SL3-1* | `cip_manual_cleans`, `cip_cycles` | |
| Sample | S-26-1153* | `lims_samples` | A swab or a product sample, routine or not |
| Lab report | 26-01159* v1, v2 | `lims_results` | Versioned. Reports two results: *L. monocytogenes* and *Listeria* spp. |
| Work order | 0064* | `cmms_work_orders` | |
| Offcut sheet | L263055A + L263053A | `forms_offcut_sheets` | May not exist |
| Batch | L263053A | `erp_batches`, `erp_batch_status` | The ERP's view of a pack lot: unrestricted or restricted |
| Recall case | QC-26-0001* | `qms_cases` | One per alarm world |
| Decision | QD-26-0002* | `qms_decisions`, `qms_decision_lots` | A person's signed act; names the lots it acts on |
| Notice, reply | QN-26-0003*, QR-26-0001* | `qms_notices`, `qms_replies` | Sent by the dairy, received by the dairy |
| Recall line | RL-26-0073* | `qms_recall_lines` | One delivery line of a lot acted on |
| Action, non-conformance | CA-26-0004*, NC-26-0001* | `qms_actions`, `qms_nonconformances` | |

**Link types.** collected_from, made_from, cut_from, offcut_from, on_pallet, loaded_on, ran_on (section 6.2).

**Same thing, different name, by system.**

| Thing | MES | Cleaning | Lab | ERP | WMS | Maintenance | Paper |
|---|---|---|---|---|---|---|---|
| Pack lot | `lot_id` | none | `lims_samples.lot_id` (swab: optional; product sample: always) | `lot_id` on a delivery line | `lot_id` | none | `source_lot_id`, `grated_lot_id` |
| Slicer 3 | `slicer_id` SL-3 | `equipment_id` SL-3 | `equipment_id` SL-3 | none | none | `equipment_id` | "slicer 3" |
| Pallet | none | none | none | in delivery lines by lot; pallet numbers from WMS | `pallet_id` | none | none |
| Truck | none | none | none | `truck_id` (delivery) | `truck_id` | none | none |
| Customer | none | none | none | `customer_gln` | none | none | none |

In the simulator itself the same slicer is the integer 3 and the pallet is `P` + 6 digits. A real pallet carries an 18-digit code; the number here is a short stand-in.

**Column dictionary.** The dictionary for the `trk_` tables is the "Meaning" and "Type" columns of the tables in section 6. The sync step writes it into `trk_dictionary`, one row per column, so a reader of the database can ask for it. The meanings of layer 1 columns sit with their tables in section 5.

## 9. Routine sampling: the results that come in all the time

This section was rewritten on 14 Nov 2026 after expert research (`docs/decision-lab-testing.md` and two research notes that are not in this repository). The rates are an expert judgement, not a rule: EU law requires a plant to sample its processing areas and sets no frequency (section 13, E).

### 9.1 Why it matters, and the limit

The lab system holds a regular programme, not only the samples of an alarm. Most results of that programme are "not detected". They are what lets a reader say, with evidence, that the other machines and the other lots are not involved. For alarm A, for example, the latest swabs of slicers 1, 2 and 4 and of the grater, and the product tests of lots from other lines, are part of the evidence for "not involved". Without them, "nothing found" would mean "nobody looked".

**The honest limit, stated once.** A negative result supports "not involved"; it does not prove it. A swab says something only about that surface at that time. **A negative product test never clears a lot.** Five negative packs miss a contamination of 1 pack in 100 about 95 times out of 100 (research note), and the routine product test here is one pack per line per day. It is read as a **rolling check on the line**: the last results together say whether the line has been clean lately. It says almost nothing about one lot. **A tested lot is not held for its result**: it goes to the cold store and ships the next morning, as the simulator already does. The decision note records that no duty to hold was found, and this design is about product that has left the dairy.

**The worked lot shows the limit.** In alarm A, `L263053A` is the line 3 lot of Day 0, shift A, so it has its own routine product test (`S-26-1158*`, section 7.3). That test reads `not_detected` at 2026-11-03T11:40*, three hours twenty minutes before the blade swab of its slicer comes back positive. The same holds for the other line 3 lots of shift A in the window. One pack out of about 30,000 tested negative; the lot is still recalled. The records keep both facts and say nothing more.

**Coverage.** For each machine and each period, the database can show whether a routine result exists (covered) or not. No result means not known, never "clean". A day is covered when a sample taken that day has a visible result. Coverage is worked out when a reader asks. No scope label is stored.

### 9.2 The programme

`assumptions.json` holds no sampling rate. It holds the result times only: `swab_result_hours` 48, `product_test_result_hours` 48 and, for alarm A, `confirm_swab_result_hours` 48 (expert assumptions), and the daily full clean at 05:30. **Every rate below is an assumption proposed here** (assumptions 25 to 32). The word *zone* is the industry's: zone 1 touches the cheese, zone 2 is next to the line and does not, zone 3 is the floor and the drains.

| Programme | What | How often | Taken by | Report comes | Source of the rate |
|---|---|---|---|---|---|
| (a) Zone 1 verification swabs (`check_after_clean`) | Three sponge samples of each slicer (`SL-1` to `SL-4`): `blade`, `infeed belt`, `outfeed chute`. Of the grater (`GR-5`): `drum`, `infeed belt`, `outfeed chute`. Taken **at least three hours into the shift A run** on the **first production day after the weekly deep clean**. Context `during_production`, `linked_cleaning_id` = the deep clean | Once per deep clean: each slicer and the grater has one a week. In the simulator week: the four of `records.verified_cleanings` and the grater's | Dairy QA technician | 08:00 on the second day after sampling* | The four cleans: `assumptions.json`. The grater's day and the weekly rate in history: proposed* |
| (b) Zone 1 routine swabs (`routine`) | The same three sites, at least three hours into the shift A run, **three production days after** the verification day | Once per deep clean, so each machine has two samplings of three sites a week | Dairy QA technician | 08:00 on the second day after sampling* | Proposed* |
| (c) Zone 2 routine swabs | One sponge or stick sample next to a line, not touching the cheese. `equipment_id` is the line (`LN-1` to `LN-5`); the site is `frame`, `control panel`, `underside of infeed belt` or `motor housing`, in turn | Two a week per line (ten a week) | Dairy QA technician | 08:00 on the second day after sampling* | Proposed*. The research note suggests about ten a week |
| (d) Zone 3 routine swabs | The floor and the drains: per hall (`HALL-A`, `HALL-B`) two drains (`drain 1`, `drain 2`), each swabbed on Tuesday and Friday | Eight a week | Dairy QA technician | 08:00 on the second day after sampling* | Proposed*. The research note: drains every time, about 5 to 10 a week |
| (e) Follow-up swabs (`follow_up`) | (1) After a drain swab reads *Listeria* spp.: the drain is re-cleaned the evening the report arrives, then one re-swab of the same drain on the next production day with no routine swab of it (section 9.8). (2) The swabs taken at an alarm (section 9.6) | History: 3 re-swabs, one per routine finding. Alarm A: 14 swabs at the alarm | Dairy QA technician. Priority urgent | History follow-up: 08:00 on the second day. At the alarm: 2026-11-05T15:00 (about 48 hours) | Proposed*; the 48 hours: `assumptions.json` |
| (f) Routine product test | A finished pack of one lot: the shift A lot of each line, sampled at packing. `programme` `routine`, `sample_type` `product` | One per line per day (five a day: lines 1 to 5, line 5 is the grated lot) | Dairy QA technician | 48 hours after sampling (`product_test_result_hours`). **A rolling check on the line; it never clears a lot, and the lot is not held for it** | The 48 hours: `assumptions.json`. The one-per-line-per-day rate: proposed* |

A week of routine sampling holds about 83 samples: 30 zone 1 swabs (5 machines, 2 samplings, 3 sites), 10 zone 2, 8 zone 3 and 35 product tests. That is 48 swabs a week against the research note's guess of 30 to 40. In the 90 days of history the generator writes 1,067 samples (section 12).

**The five weekly cleans and their swabs in the simulator week.** A deep clean starts at 22:30 after the last shift. The verification swabs are taken the next production day. The clean counts as verified when the last of the three reports arrives, 08:00 on the second day after the verification swabs.

| Machine | Deep clean starts | Verification swabs | Counts as verified | Routine swabs |
|---|---|---|---|---|
| `SL-4` | Day −6, 2026-10-26 | Day −5, 2026-10-27 | 2026-10-29T08:00 | Day −2, 2026-10-30 |
| `SL-2` | Day −5, 2026-10-27 | Day −4, 2026-10-28 | 2026-10-30T08:00 | Day −1, 2026-10-31 |
| `SL-3` | Day −4, 2026-10-28 | Day −3, 2026-10-29 (about 09:30) | 2026-10-31T08:00 | Day 0, 2026-11-01 (10:30): **the alarm swab is the blade swab of this set** |
| `GR-5`* | Day −3, 2026-10-29 | Day −2, 2026-10-30 | 2026-11-01T08:00 | Day +1, 2026-11-02 |
| `SL-1` | Day −2, 2026-10-30 | Day −1, 2026-10-31 | 2026-11-02T08:00 | Day +2, 2026-11-03 (taken about 12:50, no report before the alarm) |

**Always at least three hours into the run.** The research note gives two hours (EURL guideline) to three or four (US dairy industry guidance) so that germs have had time to work out of the places where they hide. The generator takes a zone 1 sample at least three hours after the start of the shift A run of the machine's line, and a zone 2 or 3 swab the same way.

**Verified cleaning** is defined in section 5.2: a deep clean, a passed pre-start check and three negative verification swabs.

### 9.3 How the rows look

- **Rows.** The same tables as an alarm sample: `lims_samples`, `lims_submissions`, `lims_results` and, through the sync, `trk_events` (`sample_taken`, `sample_sent`) and `trk_evidence`. A swab result is `kind` `swab_result` with an equipment subject (a machine, a line or a hall). A product result is `kind` `product_result` with a lot subject. Both keep every result, positive or not.
- **Stage and result.** A rapid screen with nothing found is stage `screen`, result `not_detected`. A rapid screen with a finding is stage `presumptive`, result `detected` (as report `26-01159` v1).
- **One test, two results.** The lab tests a swab for *Listeria* of any species and for *L. monocytogenes* in one test and reports both. `lims_results.result` is the *L. monocytogenes* result and the new `listeria_spp` is the *Listeria* (any species) result. In `trk_evidence`, `value` is the *L. monocytogenes* result and the JSON `detail` carries `listeria_spp`. Danish guidance lets a plant test for *Listeria* spp. if it follows up a spp. positive as if it were *L. monocytogenes* (research note, section 1.7), so the dairy follows up any *Listeria* it finds, even on a drain. A product report has `listeria_spp` NULL.
- **No scope.** Nothing in these rows says involved, not involved or clear.
- **History (Day −97 to Day −8).** Every zone 1 and zone 2 result is `not_detected` for both organisms*. Three routine drain swabs (zone 3) read `listeria_spp` `detected` with the *L. monocytogenes* result `not_detected`, stage `presumptive`: the routine findings of section 9.8. They are fixed in the generator (`FINDINGS`), no longer drawn at random. Each is closed by a re-clean and a negative re-swab. **None is in the simulator week or in the two weeks before it**: every record of a finding, its re-clean and its re-swab is before 2026-10-11. The scenario alone supplies a positive in the week (assumption 30).

### 9.4 Worked rows

All values are new (`*`) except the lot ids and the dates of the lots, which come from the generator.

**A routine set of another slicer: slicer 2, Day −1 (2026-10-31).** Three samples. The blade swab:

| Table | Row |
|---|---|
| `lims_samples` | `S-26-1144*`; programme `routine`; environmental swab; equipment `SL-2*`; site blade, zone 1; context `during_production`; lot `L263042A` (line 2, Day −1, shift A, runs from 06:10; the swab is 5 hours 45 minutes in); organism *Listeria* spp. and *L. monocytogenes*; sampler QA technician; `t_taken` 2026-10-31T11:55*; `t_recorded` 2026-10-31T12:05*. The infeed belt and outfeed chute swabs are `S-26-1145*` (11:59) and `S-26-1146*` (12:03) |
| `lims_submissions` | `SUB-26-1144*`; lab `CL-1`; contact role quality manager; courier, chilled; `t_sent` 2026-10-31T16:00*; priority routine; analysis *Listeria* spp. and *L. monocytogenes* detection |
| `lims_results` | `26-01140/v1*` (the other two: `26-01141*`, `26-01142*`); stage `screen`; result `not_detected`; `listeria_spp` `not_detected`; method rapid screen; `t_received` 2026-11-01T09:09*; `receipt_temp_c` 4.1*; `t_issued` and `t_recorded` 2026-11-02T08:00*; supersedes NULL |
| `trk_evidence` | subject `SL-2` (equipment); kind `swab_result`; value `not_detected`; stage `screen`; report `26-01140`, version 1; linked_record NULL; detail `{"sample":"S-26-1144","zone":1,"site":"blade","context":"during_production","programme":"routine","lot":"L263042A","listeria_spp":"not_detected"}`; source `Lab system`, source_table `lims_results`, source_record_id `26-01140/v1`; t_event 2026-10-31T11:55*; t_recorded 2026-11-02T08:00* |

**A routine product test of a lot from another line: `L263042A` (line 2, hall A, Day −1, shift A).**

| Table | Row |
|---|---|
| `lims_samples` | `S-26-1139*`; programme `routine`; sample_type `product`; equipment, site, zone, context, linked cleaning all NULL; lot `L263042A`; organism *Listeria monocytogenes*; sampler QA technician; `t_taken` 2026-10-31T08:45*; `t_recorded` 2026-10-31T08:55* |
| `lims_submissions` | `SUB-26-1139*`; lab `CL-1`; contact role quality manager; courier, chilled; `t_sent` 2026-10-31T16:00*; priority routine; analysis *Listeria monocytogenes* detection |
| `lims_results` | `26-01146/v1*`; stage `screen`; result `not_detected`; `listeria_spp` NULL; method rapid screen; `t_received` 2026-11-01T09:10*; `receipt_temp_c` 4.3*; `t_issued` and `t_recorded` 2026-11-02T08:45* (48 hours after sampling); supersedes NULL |
| `trk_evidence` | subject `L263042A` (lot); kind `product_result`; value `not_detected`; stage `screen`; report `26-01146`, version 1; linked_record NULL; detail `{"sample":"S-26-1139","programme":"routine","sample_type":"product"}`; source `Lab system`, source_table `lims_results`, source_record_id `26-01146/v1`; t_event 2026-10-31T08:45*; t_recorded 2026-11-02T08:45* |

**A drain swab that reads *Listeria* spp., its re-clean and its re-swab (history; the first routine finding of section 9.8).** A Tuesday drain swab in hall B: `S-26-0017*`, equipment `HALL-B*`, site `drain 1`, zone 3, context `during_production`, lot `L262093A` (line 3, shift A), `t_taken` 2026-07-28T11:20*. Report `26-00014/v1*`: stage `presumptive`, result `not_detected`, `listeria_spp` `detected`, issued 2026-07-30T08:00*. That evening the drain is re-cleaned: `CIP-26211-HALLB-1*` in `cip_manual_cleans`, `HALL-B`, site `drain 1`, `re_clean`, 2026-07-30T22:45* to 23:30*, signed by the sanitation role, reason `Listeria spp. detected on drain 1, report 26-00014`. Friday 2026-07-31 is a routine drain day, so the re-swab is taken on Saturday: `S-26-0058*`, programme `follow_up`, priority urgent, lot `L262133A`, `t_taken` 2026-08-01T10:25*, report `26-00058/v1*`: `screen`, `not_detected`, `listeria_spp` `not_detected`, issued 2026-08-03T08:00*. (Before 15 Nov 2026 the re-swab was taken the next day, before the report, as `S-26-0025` with report `26-00023`; both numbers now belong to other samples.)

The routine swab row and the product test row are both visible at alarm A's time (2026-11-03T15:00), because both were recorded before it. So are the other two swabs of the slicer 2 set.

**What a reader finds for the other machines as of 2026-11-03T15:00 (alarm A).** A sampling is three samples; "recorded" is when the report is issued.

| Machine or point | Latest sampling with a result | Taken | Recorded | Waiting at that time |
|---|---|---|---|---|
| `SL-1` | verification swabs `S-26-1147*`, `S-26-1148*`, `S-26-1149*`, not detected for both | 2026-10-31T12:45* to 12:53* | 2026-11-02T08:00* | routine set `S-26-1178*`, `S-26-1179*`, `S-26-1181*` taken 2026-11-03T12:50*, report due 2026-11-05T08:00 |
| `SL-2` | routine swabs `S-26-1144*` to `S-26-1146*` | 2026-10-31T11:55* to 12:03* | 2026-11-02T08:00* | none |
| `SL-4` | routine swabs `S-26-1128*`, `S-26-1129*`, `S-26-1131*` | 2026-10-30T11:30* to 11:38* | 2026-11-01T08:00* | none. (Verification swabs of 2026-10-27: recorded 2026-10-29T08:00*) |
| `GR-5` | verification swabs `S-26-1133*`, `S-26-1136*`, `S-26-1137*` | 2026-10-30T12:15* to 12:23* | 2026-11-01T08:00* | routine set `S-26-1167*` to `S-26-1169*` taken 2026-11-02T12:40*, report due 2026-11-04T08:00 |
| `LN-3` (zone 2) | `S-26-1143*`, motor housing | 2026-10-31T11:05* | 2026-11-02T08:00* | none |
| `LN-4` (zone 2) | `S-26-1156*`, motor housing | 2026-11-01T10:40* | 2026-11-03T08:00* | none |
| `LN-5` (zone 2) | `S-26-1134*`, motor housing | 2026-10-30T12:15* | 2026-11-01T08:00* | `S-26-1165*` (frame) taken 2026-11-02T12:05*, due 2026-11-04T08:00 |
| `HALL-B` (zone 3) | drains `S-26-1123*` (drain 1) and `S-26-1132*` (drain 2) | 2026-10-30T09:30* and 11:55* | 2026-11-01T08:00* | `S-26-1173*`, `S-26-1174*` taken 2026-11-03T10:30*, due 2026-11-05T08:00 |

Every result in this table is `not_detected` for both organisms. For `SL-3` itself, the verification swabs (reports `26-01114` to `26-01116`) were recorded on 2026-10-31T08:00, and of the routine set of Day 0 the belt and chute reports (`26-01151`, `26-01152`, not detected) were recorded at 08:00 on 2026-11-03, seven hours before the blade report (`26-01159`, presumptive) that is the alarm.

### 9.5 The query and what the trace returns

`lims.routine(equipment_or_lot, from, to, as_of)` returns the routine, verification and follow-up samples of a machine, a line or a hall, or the product tests of a lot, in the period, each with the latest visible version of its result (positive or not; `value` is the *L. monocytogenes* result and the detail has `listeria_spp`), plus the days of the period on which that machine has no result recorded (the coverage gaps). The `as_of` rule applies unchanged: a result is visible only from its `t_recorded`. `lims.results` stays as it is (one sample, latest visible version).

- `trace.equipment(id, from, to, as_of)` also returns every routine, verification and follow-up result of that machine in the period, with the sample time, the recorded time and the gaps.
- `trace.lot(id, as_of)` also returns the product tests of that lot, and the routine and verification results of the machine the lot ran on that were recorded before `as_of`, from the last cleaning before the run, the next result after the run included.

### 9.6 The new swabs at the alarm (alarm A)

When the blade swab of slicer 3 comes back presumptive positive, the plant takes new swabs at once: of the other machines and of the shared points of hall B. This is step 2 of how the scope is confirmed (section 9.7). They are new in data version 10; the simulator marks them with a `swabs_taken` marker at the alarm and a `swab_result_negative` marker two days later.

All 14 are taken at **2026-11-03T15:10***, registered 15:20*, sent at 15:40* (`SUB-26-1170*` to `SUB-26-1183*`), programme `follow_up`, context `at_alarm`, priority urgent, lot NULL (the hall has stopped). Reports are issued **2026-11-05T15:00**, about 48 hours after sampling.

| Where | Zone | Sites | Samples | Reports (v1) | Result at 2026-11-05T15:00 |
|---|---|---|---|---|---|
| `SL-4` | 1 | blade, infeed belt, outfeed chute | `S-26-1183*` to `S-26-1185*` | `26-01183*` to `26-01185*` | all `not_detected` |
| `GR-5` | 1 | drum, infeed belt, outfeed chute | `S-26-1186*` to `S-26-1188*` | `26-01186*` to `26-01188*` | all `not_detected` |
| `LN-3`, `LN-4`, `LN-5` | 2 | frame | `S-26-1189*` to `S-26-1191*` | `26-01189*` to `26-01191*` | all `not_detected` |
| `HALL-B` | 3 | drain 1, drain 2 | `S-26-1192*`, `S-26-1193*` | `26-01192*`, `26-01193*` | both `not_detected` |
| `SL-3` | 1 | blade, infeed belt, outfeed chute | `S-26-1194*` to `S-26-1196*` | `26-01194*` to `26-01196*` | blade and infeed belt: presumptive, `detected` for both organisms. Outfeed chute: `not_detected` |

Hall A is not swabbed: it keeps running and has no positive. Only the slicer 3 results are chosen by the story (the generator says the other machines come back negative); the three sites and which of them read positive are mine.

**What is known, and when.**

| As of | The 14 new swabs | Other routine sets of the week |
|---|---|---|
| 2026-11-03T15:00 (the alarm) | Not in the records: they are taken at 15:10 and registered at 15:20 | As in the table of section 9.4 |
| 2026-11-03T15:30 | Fourteen samples taken, sent from 15:40, **no result** | Same |
| 2026-11-05T14:59 | Fourteen samples taken and sent, still **no result** | `SL-1` routine set, hall B drains and `GR-5` routine set now have their reports (recorded 2026-11-05T08:00, 2026-11-04T08:00): not detected |
| 2026-11-05T15:00 | **All 14 reports**: twelve `not_detected`; `SL-3` blade and infeed belt `detected` (presumptive) | Same as the row above |

The hold rows are as in section 7.5. The release rows of `L263074A` and `L263074B` come at 2026-11-05T15:35, because the swabs of slicer 4, the grater and the shared points of hall B are back negative.

### 9.7 How we know the other lots are not involved

**The honest answer: nobody is ever sure.** A plant builds a case from four kinds of evidence, and the strongest is not the lab result (`docs/decision-lab-testing.md`).

| Evidence | What it shows | How strong |
|---|---|---|
| 1. Production records | Which lots ran on the positive machine since its last verified deep clean, and which lots took its offcuts. Everything else did not touch it | The basis of the scope. Available in minutes |
| 2. Nothing shared | No shared machine, tool, repair or rework between the positive line and the other lines | From records. Strong when the records are complete |
| 3. Swabs of the other machines | Recent routine swabs negative, then new swabs taken at the alarm, also negative | Good, for that machine at that time. The new swabs take two days |
| 4. Product tests | A tested pack was negative | Weak. Five negative packs miss a 1% contamination 95 times out of 100 |

So the scope is drawn in two steps:

1. **Scope from records, within the hour.** The lots on the positive machine from its last verified deep clean to the stop, plus the lots that took their offcuts. Records only: the routine results of section 9.4 are read next to it, not instead of it.
2. **Confirmation from the lab, two days later.** New swabs of the other machines and of the shared points of the hall are taken at the alarm (section 9.6). Until they come back negative, the other lots of the hall that are still in our cold store stay on hold. In alarm A that is why the two line 4 lots are released on Day +4 and not at the signature.

### 9.8 Routine findings: *Listeria* spp. on a drain

Added 15 Nov 2026, approved by me.

**What it is.** Drains and floors (zone 3) are wet, and *Listeria* of some species lives in many such places. A plant that swabs its drains finds it now and then. Here, a routine finding is a routine zone 3 swab whose report says *Listeria* spp. detected, *L. monocytogenes* not detected. It is not a new sample: it is one of the plan's own drain swabs, and only its result is different. The dairy follows up any *Listeria* it finds, even on a drain (section 9.3).

**How it is closed.** Three records, in this order. (1) The report arrives at 08:00 on the second day after sampling. (2) That evening, after the last shift, the sanitation team cleans and sanitises that drain again: a `re_clean` row in `cip_manual_cleans`, with the hall as equipment, the drain as site and the report in the reason (22:45 to 23:30). (3) On the next production day with no routine swab of that drain, the QA technician swabs the same drain again, at least three hours into the shift A run: programme `follow_up`, priority urgent. Its report comes 08:00 on the second day after it, like every swab, and reads not detected for both. That closes the finding. The lab and cleaning records do not say "closed": a reader sees the three rows. Since 15 Nov 2026 the quality system also holds each finding as a non-conformance (`NC-26-0001*` to `NC-26-0003*`, section 5.9): raised by the quality manager at the report, closed by the quality manager at the re-swab report, with the re-clean as its correction (`CA-26-0001*` to `CA-26-0003*`: done by the re-clean record, verified by the re-swab report). Closing it is a person's act, so it is a record (rule 3).

**Why it reads differently from the alarm.** The alarm is *L. monocytogenes* on a surface that touches the cheese (alarm A, the slicer 3 blade) or in the product itself (alarm C, a finished pack). A routine finding is another species, on a floor drain that never touches the cheese. So it starts no hold, no lot link, no scope, no decision and no alarm: no `erp_stock_status` row, no `qms_decisions` row, no `trk_links` row and no hold evidence refers to it. Its sample keeps the lot that was running when it was taken, as every routine swab does; that is context, not a link. It shows that the programme looks, and that it acts on what it finds.

**The three findings** (the same in both worlds, all before 2026-10-11, two weeks before the simulator week; none on zone 1 or zone 2).

| Hall, site | Swab taken | Report (issued) | Re-clean | Re-swab (taken) | Re-swab report (issued) |
|---|---|---|---|---|---|
| `HALL-B`, drain 1 | `S-26-0017*` Tue 2026-07-28T11:20 | `26-00014*` (2026-07-30T08:00) | `CIP-26211-HALLB-1*` 2026-07-30T22:45 | `S-26-0058*` 2026-08-01T10:25 | `26-00058*` (2026-08-03T08:00), not detected |
| `HALL-A`, drain 1 | `S-26-0306*` Fri 2026-08-21T12:45 | `26-00301*` (2026-08-23T08:00) | `CIP-26235-HALLA-1*` 2026-08-23T22:45 | `S-26-0333*` 2026-08-24T11:05 | `26-00329*` (2026-08-26T08:00), not detected |
| `HALL-B`, drain 2 | `S-26-0677*` Tue 2026-09-22T10:35 | `26-00675*` (2026-09-24T08:00) | `CIP-26267-HALLB-1*` 2026-09-24T22:45 | `S-26-0729*` 2026-09-26T12:00 | `26-00727*` (2026-09-28T08:00), not detected |

**As of.** Before its report is issued, the finding is not in the records: the swab shows as taken and sent, with no result. `lims.findings(equipment, from, to, as_of)` lists the swab results with *Listeria* found, each with the cleans and the follow-up swabs of the same site recorded after it (section 11).

## 10. Exchanges and the lab submission form

| Exchange | Channel | What the dairy's records hold | Status |
|---|---|---|---|
| (a) The dairy's lab system (the simulator's "our routine check" door) | Inside the dairy's lab system: sample registered and labelled by QA; the result arrives in it | `lims_samples`; the result in `lims_results` | Decided by me, 14 Nov 2026: the result arrives through the dairy's lab system. The analysis itself is done by the contract lab (below) |
| (b) Contract accredited lab (swabs and product samples, alarm A and alarm C, and the routine programme) | No system link by default. Chilled courier plus a submission form. Results come as a report (ISO/IEC 17025 report fields) by portal, file or e-mail. An amendment is a new version naming the first. Stages: screen, presumptive, confirmed, typed | `lims_submissions`, `lims_results` | Partly verified (section 13) |
| (c) Food authority | The authority's contact form, and its duty phone out of office hours. There is no fixed recall form: the Danish guidance lists what to give and says not to wait for all of it (corrected 15 Nov 2026; this row said a web form on virk.dk, which was never verified). The authority files the EU rapid alert (RASFF). **The dairy never does.** An agent drafts; a person signs and sends | The notice sent is a record of the quality system (`qms_notices`, section 5.9); the draft is not stored | Danish guidance (2021) sections 16.1 and 17.4, read for a research note on recall case management (not in this repository). The current layout of the contact form was not opened |
| (d) Customers | E-mail to the quality contact (phone to the out of hours contact outside office hours), with the delivery lines and pallets from ERP and WMS | The notice sent (`qms_notices`, `qms_notice_lines`) and what comes back: receipt acknowledged and the quantity on hand per line (`qms_replies`, `qms_reply_lines`). Nothing about what the customer does next | Danish guidance 17.2 and 17.3 (prove it was received); GS1 Product Removal Confirmation |

**Who takes, who analyses, who is told (decided 14 Nov 2026).** The dairy's QA takes and registers the sample, whether a swab or a finished pack. The contract accredited lab analyses it. Reports come back versioned (screen or presumptive first, confirmed later). The quality manager (a role, no person name) is the contact who receives the report and signs the hold. In the simulator, the door of alarms A and C is "our routine check": the result arrives through the dairy's lab system. (Wording corrected 15 Nov 2026: the analysis is always done by the contract lab.)

**Assumption, not verified in this stage:** plants commonly send pathogen work to an accredited outside lab rather than grow pathogens on site. The sources I used are silent on an on-site lab versus a contract lab; a research note on systems of record only lists a contract laboratory portal. This answers an earlier open question (see "Open points").

### 10.1 What a lab submission form contains: `out_lab_submission`

A derived document, generated from `lims_submissions` and `lims_samples`. It is a draft for a person to send.

| Form field | Worked value | From | On the forms read (section 13) |
|---|---|---|---|
| Customer account or agreement number | AGR-2026-01* | `lims_submissions.agreement_no` | Both |
| Company and contact (name, phone, e-mail) | the dairy; quality manager* | Constants and `contact_role` | Both |
| E-mail for the report | qa@dairy.example* | Constant | First form only |
| Sample reference | S-26-1153* | `sample_id` | Both |
| Sample type | environmental swab (or product) | `sample_type` | First form only |
| Sampling point | slicer 3 blade, zone 1 (zone 2: a line; zone 3: a drain of a hall) | `equipment_id`, `site`, `zone` | First form only |
| Sampling date and time | 2026-11-01T10:30* | `t_taken` | First form only (time) |
| Sampler | optional; not stored | none | On neither form. Optional here |
| How sent | courier, chilled | `sent_how` | First form only (transport temperature) |
| Analysis and method requested | *Listeria* spp. and *L. monocytogenes* detection for a swab (one test, two results), *L. monocytogenes* for a product; ISO 11290-1; rapid screen | `analysis`, `method` | Both (tests requested) |
| Priority | routine* (urgent for a follow-up swab and every swab at an alarm) | `priority` | First form only |
| Special instructions | none | `instructions` | Not on either form. Assumed |
| Lab use: received date and time, by whom, condition and temperature on arrival | filled by the lab | Not a dairy column. The report carries `t_received` and `receipt_temp_c` | First form only |

**Key point.** The lot, the equipment and the cleaning link stay in the dairy's own sampling record (`lims_samples`). The lab sees only the sample reference. The lab's report therefore cannot name the lot. A reader joins them through `sample_id`.

### 10.2 Other derived outputs (sketch)

These are drafts generated from layer 2. They are not stored. A person reviews and sends them.

**`out_authority_notice`**: a notice to the food authority, sent through its contact form (no fixed recall form exists; the fields follow the list of the Danish guidance, section 17.4): company and contact (also out of hours); product name and barcode; lot codes and best-before dates; quantities; customers and delivery dates (to the door only); the fact that triggered it (for example "swab report 26-01159 v1") without a conclusion; actions taken (hold); notice version; `supersedes` the earlier version. A new version is a new document. The first notice goes at once and does not wait for the lot list. A person signs and submits.

**`out_trace_table`**: one step back, one step forward, per lot. Step back: make-lots, tanker runs, farms (from `trk_links`). Step forward: customer, GLN, delivery, pallets, packs, departure, planned arrival. It stops at the customer's door. The principle (one step back, one step forward) is in Regulation (EC) 178/2002, Article 18; not re-read in this stage.

## 11. Agent jobs and queries

When this section was written none of the agents was built; jobs are described here in plain words.

| Plan's job word | Agent | Reads | Writes (drafts only) |
|---|---|---|---|
| watch | Quality Signal Agent | New lab results (`lims.results`, routine or not), the sample and its context (`lims.samples`) | An alarm message: sample, report, version, stage. No scope |
| scope | Lot Scoping Agent | Runs, cleans, samples, results, repairs, offcut sheets, links (the whole trace) | A proposed lot list **and an evidence pack per lot**, as a file outside `records.sqlite`. There is no separate evidence agent; evidence is an output of scoping |
| hold | Recall Coordination Agent | Stock, pallets, deliveries; the case, its decisions, notices and replies (`qms`) | A hold request for a person to action; draft customer lists. The dairy's side only: no message into a customer system. Once a person signs, the decision is a record of the quality system, not the agent's output |
| notify | Regulatory Notification Agent | Lot list, deliveries, lab reports, the notices already sent | A draft notice to the food authority (its contact form; the duty phone out of hours). A person signs and sends; the sent notice is then a record. The authority, not the dairy, files the EU rapid alert |
| (not in the first slice) | Root-Cause Agent | The same tables | Later |

**Query layer (stage 3, described only).** `deck/sim/query_records.py`, read-only. Every function takes `as_of`.

| Function | Reads | Returns |
|---|---|---|
| `mes.runs(line, from, to, as_of)` | `trk_events`, `trk_lots` | Pack and make runs, stops |
| `mes.pasteurisation(make_lot_or_pasteuriser, from, to, as_of)` | `trk_events`, `trk_evidence` | The pasteuriser record of a make-lot, or the runs of a pasteuriser in the period: start, end, vat, litres and, from the end of the run, temperatures, holding time, limits, flow diversions, result and who checked it (section 5.1) |
| `cip.cycles(equipment, from, to, as_of)` | `trk_events` | CIP cycles of vats and lines |
| `cip.cleans(equipment, from, to, as_of)` | `trk_evidence`, `trk_events` | Hand cleans and their checks |
| `lims.samples(equipment, from, to, as_of)` | `trk_events`, `trk_evidence` | Samples and their context |
| `lims.results(sample, as_of)` | `trk_evidence` | Latest visible version of each report |
| `lims.findings(equipment, from, to, as_of)` | `trk_evidence`, `trk_events` | Swab results with *Listeria* found (either organism), each with the cleans and follow-up swabs of the same site recorded after it (section 9.8). No word says closed |
| `lims.routine(equipment_or_lot, from, to, as_of)` | `trk_events`, `trk_evidence` | Routine, verification and follow-up samples of a machine, line or hall, or the product tests of a lot, with the latest visible result (the *L. monocytogenes* value, and `listeria_spp` in the detail), positive or not, and the days with no result (section 9.5) |
| `erp.deliveries(lot, as_of)` | `trk_deliveries`, `trk_events` | Deliveries, to the door |
| `erp.stock(lot, as_of)` | `trk_evidence`, `trk_events` | Hold and release rows |
| `wms.pallets(lot, as_of)` | `trk_lots`, `trk_links` | Pallets of a lot, each with its truck |
| `mc.runs(make_lot, as_of)` | `trk_links`, `trk_lots` | Tanker runs and farms behind a make-lot |
| `cmms.orders(equipment, as_of)` | `trk_evidence` | Repairs |
| `forms.offcuts(grated_lot, as_of)` | `trk_links`, `trk_evidence` | Offcut links; none when the sheet is missing |
| `trace.lot(id, as_of)` | all | Back and forward trace of one lot (section 7.4), with the pasteuriser record of each make-lot, its product tests and the routine results of the machine it ran on (section 9.5), and its **status** block (below) |
| `trace.status(id, as_of)` | `trk_evidence`, `trk_events`, `trk_deliveries` | The status block alone (15 Nov 2026) |
| `qms.cases(as_of)` | `trk_events` | Recall cases with their status over time and the latest status |
| `qms.decisions(case, as_of)` | `trk_events`, `trk_evidence` | Signed decisions (type, version, signers, time, evidence list, what it supersedes), each with its lots: action, basis record, more records, basis note. A later version hides the earlier one |
| `qms.notices(case, as_of)` | `trk_events` | Notices sent: to the authority, to each customer (with its delivery lines), to the public; channel, version, the notice before it |
| `qms.replies(case, as_of)` | `trk_events` | Acknowledgements and stock reports (packs on hand per line) |
| `qms.actions(case_or_nc, as_of)` | `trk_events` | Actions with their status over time and the records that show or verify them |
| `qms.nonconformances(equipment, from, to, as_of)` | `trk_events` | Non-conformances raised in the period, with their status, the record that closed them and their actions |
| `trace.equipment(id, from, to, as_of)` | all | Every run, clean, sample, result (routine ones included) and repair on one machine, line or hall, with the coverage gaps |

| Agent job | Queries it needs |
|---|---|
| watch | `lims.results`, `lims.samples`, `lims.findings`, `cip.cleans` |
| scope | `trace.equipment`, `trace.lot`, `mes.runs`, `mes.pasteurisation`, `cip.cleans`, `lims.samples`, `lims.results`, `lims.routine`, `cmms.orders`, `forms.offcuts`, `mc.runs` |
| hold | `wms.pallets`, `erp.stock`, `erp.deliveries`, `trace.status`, `qms.decisions`, `qms.notices`, `qms.replies` |
| notify | `trace.lot`, `erp.deliveries`, `lims.results`, `wms.pallets`, `qms.notices`, `qms.decisions` |

**The status block of a lot** (`trace.lot` and `trace.status`, 15 Nov 2026). Worked out on demand, as of the time asked, only from stored records; nothing of it is stored. (1) The ERP batch status (`unrestricted` or `restricted`), since when and by which decision. (2) The stock at the dairy: packs put away minus packs loaded, split by stock type (`unrestricted`, `restricted` when the batch is restricted, `blocked` by a hold posting); none before the put-away. (3) The decisions that name the lot: action, version, decision id, signed time, signers, basis record. (4) Per delivery line: `delivered` or `in transit`, and from the quality system `notified` (notice and time), `acknowledged`, `stock reported` (packs on hand). The words are factual states. A lot that no decision names shows its batch status and stock and "decision none recorded"; nothing says it is not involved. In `--summary` the block is a few short lines: one status line, one line per decision, one line per delivery line. Example, `L263053A` as of 2026-11-03T15:36:

```
status   batch restricted since 2026-11-03T15:35 (QD-26-0002); at the dairy 0 packs: unrestricted 0, restricted 0, blocked 0
decision recall signed v1 QD-26-0002 2026-11-03T15:35 (quality manager; plant manager); basis cip_manual_cleans:CIP-26301-SL3-1
line     80090/1 retailer      18460 packs  delivered 2026-11-02T06:34; notified QN-26-0003 2026-11-03T15:35
line     80097/3 export         3280 packs  in transit since 2026-11-02T05:52; notified QN-26-0006 2026-11-03T15:35
```

## 12. History (stage 2)

The database holds more than the simulator week, so that a query can look back. History is in the two records files only (`records.sqlite` and `records-C.sqlite`), the same 90 days in both (section 7.6).

| Period | Days | Dates | Where |
|---|---|---|---|
| Simulator week | Day −7 to Day +5 | 2026-10-25 to 2026-11-06 | `records.sqlite` and `tracking.js` (alarm A); `records-C.sqlite` (alarm C) |
| History | Day −97 to Day −8 | **2026-07-27 to 2026-10-24** (90 days) | `records.sqlite` and `records-C.sqlite` only |

`gen_sim.py` already holds pack lots from Day −25 and make history 42 days back. `gen_records.py` reuses those and generates the older days with the same rules and the rates in `assumptions.json`. `tracking.js` carries the simulator week plus an index of older lot ids. The history must not change any figure in `sim-events.js`.

**What the history mainly holds.** The 90 days are mainly the routine programme of section 9, with the runs, cleans and deliveries they belong to. Before the simulator week the generator writes **1,067 samples** and 1,038 reports: 450 product tests (5 a day), 195 verification swabs (65 weekly deep cleans, 3 swabs each), 186 routine zone 1 swabs, 129 zone 2 swabs, 104 drain swabs and 3 follow-up swabs. All results are `not_detected` for both organisms, except 3 drain swabs that read *Listeria* spp. (the routine findings of section 9.8; the 3 follow-up swabs are their re-swabs). The simulator week adds 139 samples: 56 product tests, 15 verification swabs, 24 routine zone 1 swabs, 16 zone 2 swabs, 14 drain swabs and the 14 swabs taken at the alarm. In all the database holds 1,206 samples, 1,206 submissions and 1,199 result rows (the alarm swab has two versions, so eight samples are still waiting for a result at the end of the data, 2026-11-06T18:00). Alarm C's file has the same 1,067 samples of history. Its simulator week also has 139 samples, but not the same ones after the alarm: 59 product tests and 17 zone 2 swabs (hall B keeps running after the alarm, hall A stops), 15 verification swabs, 24 routine zone 1 swabs, 14 drain swabs and the 10 swabs taken at the alarm. In all 1,206 samples, 1,206 submissions and 1,197 result rows (the product test of `L263051A` has two versions; ten samples are still waiting at the end of the data).

**Row counts of the two files** (as built on 15 Nov 2026, with the quality system; new or changed counts are bold).

| Table | `records.sqlite` (A) | `records-C.sqlite` (C) |
|---|---|---|
| mes_make_orders | 2,427 | 2,457 |
| **mes_pasteurisation** (new) | **2,427** | **2,457** |
| mes_pack_runs | 1,012 | 1,018 |
| mes_consumption | 8,065 | 8,135 |
| mes_stops | 1,496 | 1,508 |
| cip_cycles | 2,422 | 2,452 |
| cip_manual_cleans | **73** (70 deep cleans, 3 re-cleans) | **73** |
| lims_samples | 1,206 | 1,206 |
| lims_submissions | 1,206 | 1,206 |
| lims_results | 1,199 | 1,197 |
| erp_customers | 4 (2 columns added) | 4 |
| **erp_plants** (new) | **1** | **1** |
| **erp_customer_contacts** (new) | **12** | **12** |
| **erp_batches** (new) | **1,012** | **1,018** |
| **erp_batch_status** (new) | **1,044** (1,012 unrestricted, 32 restricted) | **1,026** (1,018, 8) |
| erp_deliveries | 980 | 981 |
| erp_delivery_lines | 4,191 | 4,208 |
| erp_stock_status | 8 (6 columns added) | 6 |
| mc_tanker_runs | 5,568 | 5,641 |
| mc_farm_pickups | 18,381 | 18,627 |
| cmms_work_orders | 69 | 69 |
| forms_offcut_sheets | 8 | 8 |
| wms_pallets | 23,846 | 23,890 |
| wms_stock_moves | 5,201 | 5,223 |
| **qms_cases** (new) | **1** | **1** |
| **qms_case_status** | **3** | **3** |
| **qms_decisions** | **3** (hold, recall v1, release) | **4** (hold, recall v1, recall v2, release) |
| **qms_decision_lots** | **40** (6 + 32 + 2) | **22** (4 + 8 + 8 + 2) |
| **qms_actions** | **9** (3 of the non-conformances, 6 of the case) | **9** |
| **qms_action_status** | **18** | **18** |
| **qms_notices** | **7** (2 authority, 4 customers, 1 public) | **12** (3, 8, 1) |
| **qms_notice_lines** | **164** | **70** |
| **qms_replies** | **7** (4 acknowledgements, 3 stock reports) | **13** (8, 5) |
| **qms_reply_lines** | **94** | **30** |
| **qms_recall_lines** | **104** | **24** |
| **qms_recall_line_status** | **302** (104 notified, 104 acknowledged, 94 stock reported) | **126** (48, 48, 30) |
| **qms_nonconformances** | **3** | **3** |
| **qms_nc_status** | **6** | **6** |
| trk_lots | 32,849 | 33,001 |
| trk_links | 78,397 | 78,837 |
| trk_events | **50,450** (48,943 + 1,507 from the quality system and the batch status) | **50,451** (49,206 + 1,245) |
| trk_evidence | **5,007** (3,923 + 1,044 batch status + 40 decision lots) | **4,997** (3,949 + 1,026 + 22) |
| trk_deliveries | 4,191 | 4,208 |
| trk_dictionary | **107** (73 column rows + 34 value rows) | **107** |

## 13. What was checked in this stage

Research on 14 Nov 2026. Each result is marked. Public sources only.

**A. Submission form fields: partly verified.**

- Two published forms read in full: a Nordic commercial lab's food and feed microbiology order form (v8, valid from 2025-12-15), https://cdnmedia.eurofins.com/european-east/media/2jnf0ydt/order-form-food-and-feed-microbiology.pdf ; and a general microbiology submission form (2014), https://cdnmedia.eurofins.com/apac/media/168318/general-microbiology-sample-submission-form.pdf .
- A submission checklist: https://www.emsl.com/PDFDocuments/SamplingGuide/Food%20Microbiology%20Sample%20Submission%20Checklist.pdf .
- ISO/IEC 17025:2017 clauses 7.4.1 to 7.4.3: handling, identification, and recording the condition on receipt.
- On both forms: company, contact, e-mail, phone, sample identifier, tests requested, order or agreement reference. Only on the first: sampling time, transport temperature, sample type, sampling point, priority, report e-mail, a lab receipt block. On neither: the sampler's name, so it is optional here.
- Not read: ISO 7218, ISO 18593, and the EU reference lab guidance.

**B. Do labs phone presumptive positives: partly verified.**

- One UK lab protocol (feed, *Salmonella*) sends an automatic e-mail alert on a presumptive result: https://cawood.co.uk/wp-content/uploads/2021/10/Salmonella-Positive-Notification-Protocol.pdf .
- A Danish lab's general terms (2020): results go by mail, e-mail or electronic means to the persons the customer names; it disclaims liability for preliminary results; no phone clause. https://cdnmediaassets.eurofins.com/eurofins-european-east/media/muxkl3mm/20200703-gts-dk_engelsk-udgave_ny-version_gaeldende-pr-10-07-2020.pdf .
- No source found that a Danish lab phones a presumptive *Listeria* positive.
- **Assumption:** the lab e-mails (and may phone) the named contact the same working day. The record of it is the report v1.
- **Turnaround is not verified from a primary source.** Rapid screen about 1 day and confirmation 3 to 5 more days are assumptions.

**C. Retention: partly verified.**

- The same Danish terms: no storage duty unless agreed; samples may be destroyed right after analysis; objections within 30 days; a repeat only if sample remains.
- A Scottish public lab's disposal procedure keeps pathogen-positive samples for months (its text says six, its table four): https://www.dundeecity.gov.uk/sites/default/files/publications/procedures_for_disposal_of_test_items_0.pdf .
- ISO/IEC 17025:2017 clause 7.5 requires technical records to be kept and sets no period.
- Regulation (EC) 2073/2005 Articles 5(2) and 7, read in the UK-retained version: sampling of processing areas; withdrawal or recall on unsatisfactory results. No retention or notification period there.
- **Not found:** isolate retention; a legal retention period for reports; any duty on the lab to notify the authority. One 2026 news report of a Danish company fined for not reporting a *Listeria* finding points to the duty sitting with the food business. It is a lead only.
- **Assumptions:** the lab keeps a positive sample and its isolate 3 months; the dairy keeps reports and records 5 years; the lab does not notify the authority, the dairy does.

**D. On-site lab or contract lab: decided, reason not verified.** The sources I used are silent. A research note on systems of record only lists a contract laboratory portal. I decided on 14 Nov 2026 that the contract lab analyses (section 10). The reason given here, that plants commonly send pathogen work to an accredited outside lab rather than grow pathogens on site, is an assumption and was not verified in this stage.

**E. Lab testing practice (14 Nov 2026): partly verified.** Two research notes and a decision note. Public sources only; the notes mark each point verified, partly verified, assumed or not found.

- The research note on routine lab testing (not in this repository; the routine programme, section 9). **Verified** in the sources named in it: EU law requires sampling of processing areas and equipment and sets no frequency (Regulation (EC) 2073/2005, Articles 4 and 5(2)); the EU reference laboratory guideline (version 4, 2023) gives no frequency, asks for wipe methods and sampling at least two hours into production; Danish guidance puts a plant at weekly or quarterly sampling with at least 5 to 10 samples per round, and allows *Listeria* spp. if a positive is followed up as *L. monocytogenes*; the rapid screen needs about a day of enrichment after the lab has the sample. **Could not verify:** the rate for a cheese slicing hall (no public source: the 30 to 40 swabs a week, the three sites, the two days a week and the drain rate are expert judgement); the lab turnaround (36 to 54 hours is built from method times, not from a lab's published figure); the Danish poster on ripened semi-hard cheese and the Danish checklist (search extracts only); the European Commission guidance on Regulation (EU) 2024/2895 (the PDF could not be opened); the Irish guidance note is a copy marked draft; how many drain swabs of a real plant read *Listeria* spp. (3 in 100 is my guess).
- The research note on the scope after a positive (not in this repository; how a plant decides which lots are involved, section 9.7). **Verified** as the shape of FDA, FSIS, Danish and Irish guidance: hold first, a first scope from the clean break, widen it for anything shared, narrow it only with evidence. **Could not open:** the FDA draft guidance PDF, the FSIS 2014 guideline, the EUR-Lex pages (copies were used, which are the retained versions and do not hold the 2024 amendment), Codex CXG 61, the Chilled Food Association 2026 guidance, the UK FSA text on batch decisions, the current Danish microbiology guidance. **Not found:** any Danish or EU official text that defines a valid clean break; any public recall from a swab alone. The strength ratings of each kind of evidence and the WGS limits are the author's synthesis from search summaries.
- `docs/decision-lab-testing.md`: the decision of 14 Nov 2026 that applies the two notes. It says the rates are an expert judgement, not a rule.

## 14. The 14 points of an earlier working note

| # | Point (short) | Verdict | What it means here |
|---|---|---|---|
| 1 | Alarm A counts stay 24 affected and 16 uncertain | Changed on 14 Nov 2026 (my decision) | Alarm A is now 16 affected and 16 uncertain (32 of 100 lots), because no slicer is borrowed. The records plan itself changes no simulator number |
| 2 | Alarm B swab result at 24 h is fast | No longer applies: alarm dropped (14 Nov 2026) | The label idea stays: the records call v1 "rapid screen, presumptive" |
| 3 | Wording: verified cleaning is policy; a swab positive is not a product result; hold, withdrawal and recall are three decisions; brine is shared by the whole bath | Adopt in this spec's wording. Since 14 Nov 2026 a verified cleaning is a deep clean, a passed pre-start check and three negative verification swabs (section 5.2); a product test is a rolling check that never clears a lot (section 9.1) | Page text changes later |
| 4 | Alarm D payment-test wording | No longer applies: alarm dropped (14 Nov 2026) | |
| 6 | Records as immutable assertions with source, event, recorded and ingested times | Change | Append-only with source, source record id, event time, recorded time and `supersedes`. No ingested time in stage 1. No redesign of `gen_sim.py` |
| 7 | Clear a lot only on positive evidence from a complete source | Defer | No scope rule is built here. The tables carry what it needs: the explicit `missing` cleaning link and the absent offcut sheet |
| 8 | One `records.sqlite`, per-system tables, vocabulary and as-of views, per-system tools | Adopt with change | Tracking tables instead of views. Python read-only queries, not MCP tools, for now. `as_of` on recorded time |
| 9 | Evaluation build, sealed world, held-out suite, scope manifest | Defer, but adopt one rule now | Store decisions, never calculated answers (rule 3, 15 Nov 2026; it replaced "no scope labels"). An evaluation runs as of a time before the first signature of its alarm |
| 10 | First slice: alarm A only | Adopt, then alarm C | Section 1. I kept alarms A and C only (14 Nov 2026). Both are built, one file each (section 7.6) |
| 11 | Shared vocabulary, no graph store | Adopt | Section 8 and `trk_dictionary` |
| 13 | Regulation (EU) 2024/2895 *Listeria* criterion | Adopt as context | For later product-test records. The research note of 14 Nov 2026 reads it as touching only category 1.2 foods; a sliced semi-hard cheese is probably category 1.3 (assumed). The Commission guidance PDF could not be opened |
| 14 | Foundry Fabric data agent tool deprecation | No action here | Re-check Microsoft Learn before any agent build |

## 15. Assumptions, not known, open points, next stages

### Assumptions

1. One shared clock; the clock change of 25 Oct 2026 is ignored.
2. Sync is instant. There is no separate ingested time.
3. Recorded times equal event times for machine records (MES, WMS put-away, milk collection): no lag in stage 1.
4. A sample is registered 10 minutes after it is taken.
5. The deep clean of slicer 3 starts at the generator's 22:30 (Day −4) and ends at 2026-10-29T00:10. The sheet is signed at the end, so both clean events are recorded at 00:10. The pre-start check (visual and surface hygiene test) is 2026-10-29T05:45. The grater's weekly deep clean is on Day −3 (my choice; `assumptions.json` names only the four slicers).
6. The verification swabs of slicer 3 (`S-26-1115` to `S-26-1117`) are taken 2026-10-29T09:30, 09:34 and 09:38, three hours twenty-five minutes into the run, and their screen reports (`26-01114` to `26-01116`, not detected) are issued 2026-10-31T08:00, 08:00 on the second day after sampling. The dairy's QA policy counts the clean as verified from that time.
7. The alarm swab set `S-26-1153` to `S-26-1155` is taken 2026-11-01T10:30, 10:34 and 10:38 and registered ten minutes later. The courier collects the samples at 16:00 and the lab receives the alarm blade swab 2026-11-02T09:15 at 4.0 degrees C.
8. Report `26-01159` v1 is issued 2026-11-03T15:00, the simulator's alarm time. v2 (confirmed, supersedes v1) is issued 2026-11-05T15:00.
9. The lab e-mails the named contact the same working day.
10. The lab keeps a positive sample and isolate 3 months; the dairy keeps reports and records 5 years; the dairy, not the lab, notifies the authority.
11. The offcut sheet is typed in the next day at 08:00 (the plant works every day).
12. Loading is confirmed at departure. Per-pallet loading times are not in the simulator, so `t_event` is the load start of the truck.
13. ERP goods issue is posted at departure with no lag. "Delivered" is recorded at arrival with no lag. Planned arrival equals actual arrival.
14. ERP delivery numbers are 80001 plus the truck's rank in dispatch order (129 trucks in the alarm A timeline of data version 10; 128 in version 9). Re-checked against version 10: the five trucks of `L263053A` have the ERP numbers 80090, 80091, 80094, 80096 and 80097, as in section 7.2.
15. A tanker run for a make-history make-lot is on the make-lot's made date, run 1.
16. Tanker and vat times in section 7.1 are chosen so each make-lot starts after its two tankers are unloaded.
17. Litres per farm stop are an equal split of the tanker litres.
18. The maintenance system holds ordinary jobs, none on a slicer, each starting after the last shift (from 22:45) and none overlapping a run on its line or a make-lot on its vat. The worked work order `0064` (a conveyor belt change on line 2, 2026-10-29T22:45 to 2026-10-30T01:15) is invented and plays no part in alarm A. The simulator has no work order.
19. The put-away of a pack lot is written as one row at run end.
20. Equipment ids (`SL-3`, `LN-3`, `VAT-2`, `HALL-B`), the run id, and the formats in section 4 marked new are proposals.
21. Customer master rows are recorded at the start of history.
22. Stage 1 writes `cip_manual_cleans` rows for the weekly deep cleans of the four slicers and the grater: the four of `records.verified_cleanings` (Days −6 to −2) and the grater's (Day −3), and in the history one a week back from each. The deep cleans that would follow them (Days +1 to +5) are not written, and neither are the daily 05:30 full clean and 14:10 short clean (`assumptions.json`).
23. A rapid screen needs about 24 to 26 hours of enrichment after the lab receives the sample, so a negative report comes about 36 to 54 hours after sampling; 48 hours is used (`swab_result_hours`, 08:00 on the second day after sampling). A confirmed positive takes 2 to 4 more days (research note); the generator uses 48 more hours for alarm A's v2. The rapid screen turnaround is an assumption (section 13, B and E).
24. The contract accredited lab `CL-1` analyses swabs and product samples (alarm A, alarm C, the routine programme). The dairy's QA takes and registers; the quality manager (a role) receives the report and signs the hold. Reason: plants commonly send pathogen work to an accredited outside lab rather than grow pathogens on site. Not verified in this stage (section 13, D).
25. Zone 1 swabs: each slicer and the grater is swabbed on two days a week, three sponge samples each time (blade or drum, infeed belt, outfeed chute), always at least three hours into the shift A run of its line. The samples of one set are four minutes apart. Proposal; `assumptions.json` holds no rate.
26. Each machine has one deep clean a week, in the history as in the simulator week. The first of its two sampling days is the first production day after the clean (the verification swabs, programme `check_after_clean`, linked to the clean); the second is three production days later (programme `routine`). Check swabs 20 minutes after a clean no longer exist.
27. Routine product test: one per line per day, the shift A lot sampled at packing, so five a day (proposal). In the simulator, the line 1 lot of Day 0 is this test, and it is the sample of alarm C. Product report 48 hours after sampling (`product_test_result_hours`). It is a rolling check on the line and never clears a lot; a tested lot is not held for its result and ships the next morning.
28. Report times: a swab report is issued at 08:00 on the second day after sampling; a product report 48 hours after sampling. Alarm A's v1 (52.5 hours after sampling) keeps the generator's alarm time. The swabs at the alarm are reported 2026-11-05T15:00 and the lab receives them at 18:00 on the day of sampling. Alarm C's sample time (2026-11-01T13:30) and its v2 (2026-11-05T15:00) are chosen here.
29. The grater of line 5 is equipment `GR-5` and is swabbed like a slicer, with `drum` in place of `blade`.
30. In the 90-day history every zone 1 and zone 2 result is `not_detected` for both organisms. Three routine drain swabs (fixed, not drawn: hall B drain 1 on 2026-07-28, hall A drain 1 on 2026-08-21, hall B drain 2 on 2026-09-22) read *Listeria* spp. with *L. monocytogenes* not detected, about 3 in 100 drain swabs of the history. Each is closed by a re-clean of the drain the evening its report arrives and a negative re-swab on the next production day with no routine swab of that drain (section 9.8). All of it is before 2026-10-11. In the simulator week a positive comes only from a scenario. The rate is a guess.
36. Pasteuriser (section 5.1, 15 Nov 2026): three HTST pasteurisers of 40,000 litres an hour, 10 litres of milk per kg of cheese (`assumptions.json`), a 5-minute flush between two vats on one pasteuriser. The run is the vat fill: it starts at the make start, or when a pasteuriser is free (at most 45 minutes later; the longest wait is 28 minutes in A and 39 in C), and ends before the make ends. Recorded temperatures 72.5 to 74.0 °C, holding time 15.5 to 17.0 s, no flow diversion, every run passed, checked by the process operator. The values come from the process control historian; the record is kept in MES. No pasteuriser clean is written, as `cip_cycles` holds none.
37. A drain re-clean (section 9.8) is a hand clean recorded in `cip_manual_cleans` with `clean_type` `re_clean`, 22:45 to 23:30 on the day the report arrives, signed by the sanitation role. Only drains are swabbed in zone 3 here, so every finding is on a drain; floor areas have no routine swab in this programme.
38. Quality system (section 5.9, 15 Nov 2026): one recall case per alarm world, opened at the alarm by the quality manager. A withdraw or recall decision is signed by the quality manager and the plant manager; a hold or a release by the quality manager. The decisions, their lots and times are the scenario's; their basis records, notes and ids are chosen here.
39. One action, `recall`, for every lot of a scope decision (section 5.9): the records cannot tell per lot whether product reached consumers. `withdraw` is in the fixed list and not used.
40. Office hours: the food authority Monday to Friday 08:00 to 16:00, the customers' quality offices Monday to Friday 08:00 to 17:00. Outside them the authority is also phoned on its duty phone and a customer's out of hours contact is phoned. In this story every notice falls in office hours.
41. Notices are sent at the scenario's step times, to the minute. A customer notice lists that customer's delivery lines of the lots acted on, issued by the signature; the press release lists the lots delivered by then to the retailer or the wholesaler.
42. Replies are seeded: acknowledgement 5 to 70 minutes after the notice (importer 1.5 to 3 hours; the next morning when that falls outside office hours); a stock report the next working day 09:00 to 11:30 from the retailer, the wholesaler and (first version only) the food manufacturer; on hand per line in whole cases, falling with the days since delivery; at a second version the same quantities. The importer does not report stock by the end of the data.
43. Actions: three at the alarm (stop the hall, block its stock, swab it again), three once the positive slicer is known (deep clean it, find the source within 14 days, review the method within 30 days), and one correction per non-conformance. Texts, owners and due dates are chosen here.
44. ERP: a batch is created, unrestricted, at the start of its run; material numbers `100150` and `200200` are placeholders. Material documents are numbered from `4900000001`.
45. Customer master: real-format location numbers in the GS1 demonstration range (prefixes 9521001 to 9521005), contacts by role at `example` domains with placeholder phone numbers.
31. Zone 2: two swabs a week per line, `equipment_id` the line, one site each time in turn (`frame`, `control panel`, `underside of infeed belt`, `motor housing`), on fixed weekdays that differ by line. Zone 3: per hall two drains, swabbed on Tuesday and Friday (eight a week). Proposals.
32. Swabs at an alarm (alarm A): 14 swabs at 2026-11-03T15:10, urgent, reported 2026-11-05T15:00; slicer 3 blade and infeed belt read detected, the chute and every other swab not detected. Only the slicer 3 result is given by the story; the rest is mine.
33. The lab reports *Listeria* spp. and *L. monocytogenes* in one test on a swab, and *L. monocytogenes* only on a product. One report per sample (a real lab may group the three swabs of a set in one report).
34. Ids are plain counters that rise with time (section 4). The first sample of the history is `S-26-0001`.
35. Alarm C (section 7.6): 10 swabs of hall A at 2026-11-03T15:10 (`S-26-1183` to `S-26-1192`), urgent, reported 2026-11-05T15:00; only the slicer 1 blade swab (`S-26-1190`) reads detected. The routine set of slicer 1 of Day +2 and the product tests of the other line 1 lots read not detected. The product report `26-01159` is received 2026-11-02T09:24 at 4.3 degrees C, as in alarm A's world. Alarm C's file also holds the make orders of the cheese its post-alarm hall B lots were cut from (30 make-lots of 2026-09-23 to 09-25), so its MES order numbers from 2026-09-23 on are higher than in A.

### Not known

- How a real dairy records a hand clean of a slicer, offcuts and label reels (no public source found; the proposal says so).
- Whether a Danish lab phones a presumptive *Listeria* positive.
- Any legal retention period for lab reports, or for isolates.
- Any duty on the lab to notify the authority.
- The current layout of the food authority's contact form (not opened). There is no fixed recall form; the guidance lists the information (section 10).
- What real customers reply and how fast (no public source; assumption 42).
- Whether the contract lab is right (decided by me on 14 Nov 2026; my sources are silent; assumption 24).
- The real rates of a dairy's routine swab and product-test programme, and how many drain swabs of a real plant read *Listeria* spp. (assumptions 25 to 31 are proposals; no public source gives a rate for a cheese slicing hall).
- The quantity of offcuts, the stop reasons, and the split of a pack lot across its make-lots (not in the simulator). `qty` is NULL, never a guess.

**Differences from the source files, found while writing.**

1. **Overlap on slicer 3: resolved.** Found on 14 Nov 2026: the generator gave slicer 3 to line 3 and line 4 at the same time on Days −2 to +1 (for example `L263053A` and `L263054A` on Day 0). A slicer cannot serve two lines at once. I chose "no borrowing": slicer 4 is not under repair, and line 4 stays on its own slicer 4 on every day. Fixed in data version 9 (`records.slicer_overrides` is now empty). No lot was removed: only the `slicer` field of the 8 line 4 lots of Days −2 to +1 changed (now 4). Alarm A is now 16 affected, 16 uncertain, 68 clear.
2. **Make-lot mass: resolved in data version 13.** `L263053A` is 32,760 packs of 150 g = 4,914 kg, cut from 3 make-lots of 2,030 + 2,040 + 2,000 = 6,070 kg (before: two make-lots of 3,830 kg, less than the packs). Every full sliced lot now packs 0.81 to 0.83 kg per kg of cheese made (`docs/decision-coherent-quantities.md`). `cut_from` qty stays NULL: the records do not say how many kg of each make-lot went into the lot.
3. **Cleaning time.** The generator's 22:30 is the end of the last shift, so a clean cannot end then. Section 5.2 treats 22:30 as the start.
4. **Hold in WMS or ERP.** The generator's evidence line for a held lot is labelled "WMS (warehouse)". The brief for this spec puts the stock status in ERP (`erp_stock_status`). The evidence labels would change if this is kept.
5. **Research note examples.** A research note on systems of record (not in this repository) shows `L263053A` with 31,240 packs and two stops; the generator has 32,760 packs and no stops. This spec uses the generator.
6. **History dates.** Ninety days before Day −7 start on 2026-07-27, not 07-20.
7. **Release rows.** A `release` row at 2026-11-05T15:35 shows which lots the new swabs cleared for release. Under rule 3 (15 Nov 2026) every decision, the release included, is a signed record visible only from its signature, and every evaluation of an agent runs as of a time before the first signature of its alarm (2026-11-03T15:35 in both worlds), so it sees neither.
8. **Maintenance overlap: resolved.** Found on 14 Nov 2026: the first generator put ordinary jobs at any hour from 07:00 to 15:00, and a repair on line 3 fell inside a run. Every job now starts after the last shift (from 22:45).
9. **Pinned ids: dropped.** The earlier generator fixed the ids of the worked rows and numbered the others around them, leaving gaps and a few numbers out of order. Ids are now plain counters (section 4) and every worked id in this file is generated.
10. **A swab at the alarm cannot exist at the alarm.** The brief asked for new swabs at 2026-11-03T15:10 and for them to be "taken but without a result as of 2026-11-03T15:00". A sample taken at 15:10 and registered at 15:20 is not in the records at 15:00 (rule 5: no future values). The tests check that they are absent at 15:00, taken without a result at 15:30 and until 2026-11-05T14:59, and reported at 2026-11-05T15:00.

### Open points

1. **Ingested time.** Stage 1 has no `t_ingested`. Add it if a sync delay is to be shown.
2. **Routine programme rates** (section 9.2): zone 1 on two days a week with three sites (a verification set after each weekly deep clean and a routine set three days later), two zone 2 swabs a week per line, eight drain swabs a week, one product test per line per day, report times, a grater swab, all history results `not_detected` except 3 drain swabs that read *Listeria* spp. (assumptions 25 to 33). The rates are an expert judgement; no public source gives a rate for a cheese slicing hall.
3. **Report v2 time.** Day +4 15:00 is my choice, inside the simulator week, for alarm A and alarm C.
4. **One routine base for both alarms, one file per alarm** (section 7.6): the same routine swab set of slicer 3 and routine product test of `L263051A` exist in both scenarios, with different results. Alarm A is `records.sqlite`; alarm C is `records-C.sqlite` (built 14 Nov 2026).
   **A recalled lot with a negative product test** (section 9.1): at one product test per line per day, the affected line 3 lots of shift A each carry a negative test of their own. This is realistic and it makes the limit visible.
5. Cleaning records as an eighth source (`cip_`); the equipment id format (`SL-3`, `LN-3`, `VAT-2`, `GR-5`, `HALL-B`); the tanker run id format (`T-1031/2026-09-20/1`).
6. The table name `cip_manual_cleans` for a hand clean that is not CIP. It is kept because the plan named it.
7. Whether the daily cleans (assumption 22) get rows, and whether the deep cleans after the simulator's own four (Days +1 to +5) should be written. Settled on 15 Nov 2026: a hold is an ERP stock posting (344, 343), linked to the signed hold or release decision; the WMS pallet keeps no hold of its own. Related: the deep clean of the positive slicer after the alarm has no record, so its action stays open (section 5.9).
9. **Lab testing design** (14 Nov 2026, `docs/decision-lab-testing.md`): the grater's deep clean on Day −3; the 14 swabs at the alarm and which sites read positive on slicer 3; the drain rate of 3 in 100; one report per sample; the new swabs at 15:10 (they cannot be in the records at 15:00, difference 10). I approved on 14 Nov 2026 that alarm C's first scope starts from the production records (decision note, section 5).

10. **Alarm C's file: choices made when it was built** (14 Nov 2026, section 7.6). (a) The cheese of the 18 hall B lots that only alarm C's timeline packs (Days +3 to +5) has its make orders, tanker runs and farm pickups in C's file. The cost: MES order numbers from 2026-09-23 on differ between the two files (`L263053A` is `3600` in A, `3636` in C, data version 13). Leaving them out instead keeps the history byte-identical but leaves those 18 lots without an upstream trace. (b) The routine set of slicer 1 of Day +2 (taken before the alarm, reported Day +4 08:00) and the product tests of the line 1 lots of Days −1, +1 and +2 read not detected, so the first positive swab result of slicer 1 is the one the simulator names (Day +4 15:00). (c) Of the 10 swabs at the alarm, only the slicer 1 blade swab reads detected. (d) The lab receives the product sample at the same time in both worlds (09:24, 4.3 degrees C), not at the 09:15 and 4.0 of the alarm A swab that this file gave before.
11. **Pasteuriser record and routine findings: choices made when they were built** (15 Nov 2026, sections 5.1 and 9.8). (a) The brief asked for the run between the milk intake and the vat fill. In half the make orders the last tanker is unloaded 5 minutes before the make start, too short to heat 20,000 litres. So the run is the vat fill itself (the milk is heated on its way into the vat), from the make start. (b) The simulator's make starts are close together, so three pasteurisers are needed and a vat may wait up to 28 minutes (39 in alarm C) for a free one. One pasteuriser would need the make times to be spread out, which would change existing rows. (c) Three findings, not four or five: that keeps every simulator-week id of this file unchanged. (d) Zone 3 holds only drain swabs, so all three findings are on drains. (e) The re-swab is taken on the next production day with no routine swab of that drain (for a Tuesday finding: Saturday). (f) Found, not fixed: `tracking.js` does not hold the make-lots, tanker runs and farms behind the week's lots that its note promises (an index error in `write_tracking_js`; it reads the link's type where it means the link's target). Fixing it would add rows that other code reads, so it was left as it is.

12. **Alarm C: recall at once or withdrawal first** (section 5.9). Under the Danish guidance a lot whose finished pack tested positive and that may have reached consumers is recalled, consumers included, at once. The records use `recall` for both scope versions of alarm C, but the scenario sends the notice to the public only at the second scope (Day +4 15:35), and the records copy that. Either the scenario sends the press release at the first scope (a change to the simulator), or the first scope is a withdrawal; the records follow whichever is chosen.
13. **Quantities do not add up** (decision note of 15 Nov 2026, point 1; difference 2 above). Lot `L263053A` is 4,914 kg of packs made from 3,830 kg of cheese. Fixing it may change make-lot kilograms in the simulator data.
14. **Slicer 3 on Day 0** (decision note, point 2). The map page's likely-cause panel names a repair and a cut-short clean on slicer 3. The simulator and the records say no repair touched a slicer (section 5.6). One of the two has to change. If the repair stays in the story, the daily cleans and that repair should be written into the records.

**Answered on 14 Nov 2026: who analyses.** The dairy's QA takes and registers the sample; the contract accredited lab analyses swabs and product samples; the quality manager receives the report and signs the hold. The simulator's door "our routine check" means that the alarm is raised by our own routine checks and the result arrives through the dairy's lab system (section 10). The reason (plants commonly send pathogen work to an outside lab) is an assumption, not verified.

### Next stages

- **Stage 2:** `gen_records.py`, layer 1 and the sync, with `--days 90` for history and `--check` for the tests below.
- **Stage 3:** `query_records.py`, the read-only query layer in section 11.
- **Part 2 of the real structures (decision note, section 4):** transport (`tms_`: trips, stops, proof of delivery, trailer temperature), the 18-digit pallet code, a material master, milk collection detail, an equipment master. Not started.

### Done means

Stage 1 is done when the open points above are answered. Stage 2 is done when `--check` passes:

1. Every `trk_` row points to one layer 1 row (`source_table`, `source_record_id`), and no `trk_` value is absent from layer 1.
2. No `trk_` row has `t_recorded` before the layer 1 row's recorded time. No row holds a value its source did not yet know.
3. `as_of(t)` is unchanged by any row recorded after `t` (non-interference).
4. A superseding chain has no branch. `as_of` hides a row once its replacement is recorded.
5. No column name and no value of any table says affected, uncertain, suspect or clear. Decision rows are allowed (rule 3): every `qms_decision_lots` row has an action from the fixed list (`hold`, `withdraw`, `recall`, `release`) and a basis that names a record that exists.
6. The last event of every delivery is `delivered`. No row exists for shelved, sold or used.
7. For `L263053A`: the five deliveries sum to 32,760 packs and 30 pallets; pallet packs per truck equal the delivery line; per lot, `load` moves equal the pallet rows.
8. Every evidence line of alarm A in `sim-events.js` has a source record behind it, and so has every evidence line of alarm C, in both of its scope versions. Every verification swab has a cleaning id or the explicit `missing`. Every delivery line matches a truck of the alarm's timeline.
9. `python deck/sim/gen_records.py --check` gives the same database twice for a fixed seed.
10. `python deck/sim/gen_sim.py --check` still passes. `sim-events.js` is unchanged by the records work, and every page is unchanged.
11. Every routine, verification and follow-up result is copied to `trk_evidence`, positive or not, with `listeria_spp` in the detail. Every `lims_samples` row has a result row or is still waiting for one as of the time asked. A product sample has `lot_id` set and `equipment_id` NULL.
12. The routine programme matches section 9.2: one deep clean a week per slicer and the grater, three verification swabs and three routine swabs per clean, two zone 2 swabs per line and eight drain swabs per week, one product test per line per day. For a machine and a period with no result, `lims.routine` returns the gap, never a clean.
13. The two scenarios (A and C) differ only in the results that become alarms and in what follows from them. Each is its own file. Tested on the two files built side by side: (a) every layer 1 row of A recorded before the alarm (lab reports: before 2026-11-03T08:00) is in C and the same in every column, except MES order numbers from 2026-09-23 on; C's extra rows are only the make records (make orders, pasteuriser records, tanker runs, farm pickups, vat washes) of the 30 make-lots that only its timeline uses; (b) the alarm results swap (`S-26-1153` positive in A, negative in C; `S-26-1159` the reverse); (c) holds, swabs at the alarm and deliveries follow each timeline.
14. Every zone 1 sampling takes three sites.
15. Every verification swab is linked to a deep clean of its machine, taken the day the clean ends, after a passed pre-start check.
16. No zone 1 routine or verification sample is taken earlier than three hours into its run.
17. No maintenance job overlaps a run on its line or a make-lot on its vat; none is on a slicer.
18. The ids of each kind (samples, submissions, reports, moves, MES orders, work orders, stock rows; since 15 Nov 2026 also material documents, batch status rows, decisions, notices, replies, actions, non-conformances and recall lines) rise with time with no exception.
19. The release rows of `L263074A` and `L263074B` are at 2026-11-05T15:35; the six hold rows are at 2026-11-03T15:00. Alarm C: four hold rows at 2026-11-03T15:00; release rows of `L263072A` and `L263072B` at 2026-11-05T15:35. Both are checked against the scenario's own list of held lots.
20. The 14 swabs at the alarm (alarm C: 10) are not in the records at 2026-11-03T15:00, are taken without a result at 15:30 and until 2026-11-05T14:59, and have their results at 2026-11-05T15:00. The positive report of the alarm (alarm A: the swab; alarm C: the product test) is absent before 15:00, version 1 from 15:00 (still at 2026-11-04T15:00), and only version 2 from 2026-11-05T15:00.
21. Routine findings (section 9.8): 3 to 5 swabs read *Listeria* spp., none *L. monocytogenes*; all are routine zone 3 swabs of the history in both halls, and every record of them is before 2026-10-11. Each has one re-clean of its drain that starts after its report and names it, and one urgent re-swab of the same drain after the re-clean that reads not detected for both. No stock row, hold row or link refers to them. As of one minute before its report the finding is not visible; at the report it is. Every other zone 1, 2 and 3 result is negative for both organisms; nothing positive in the simulator week except the samples of the alarm story (alarm A: `S-26-1153`, `S-26-1194`, `S-26-1195`; alarm C: `S-26-1159`, `S-26-1190`). Test 13d: the findings, their re-cleans and re-swabs are the same in both worlds.
22. Pasteuriser (check P): every make-lot has exactly one `mes_pasteurisation` record, passed, at least 72.0 °C and at most 74.0 °C, held at least 15 s, no flow diversion, checked by a role; it matches its make order (order, vat, litres); it starts after the milk intake, at the make start or at most 45 minutes later, and ends before the make ends; one pasteuriser fills one vat at a time; it is synced as one `trk_evidence` row and two `trk_events` rows that point back to it, and its proof is not visible before the run ends.
23. Quality system and batch status (checks Q1 to Q7, both worlds, 15 Nov 2026). (Q1) The lots and signature time of every scope decision equal the scenario's signed scope, version by version, and a later version supersedes the earlier one; the hold and release decisions equal the `erp_stock_status` rows (344 and 343, the same lots and times) and the scenario's held and released lots. (Q2) Every decision lot has an action from the fixed list and a basis record that exists and was recorded at or before the signature; so do the evidence lists and the records an action or a non-conformance names. (Q3) One minute before the first scope signature the case system shows only the case (open, contained), the hold decision, the actions taken at the alarm and the first notice to the authority, which names no lot; no decision, decision lot, restricted batch, notice, reply or recall line is visible before its own recorded time. (Q4) Every customer that received a lot acted on by the signature has one notice for that version listing exactly its delivery lines, with the packs and trucks of the scenario's notice version; no notice names a lot the customer did not receive; the authority and public notices sit at the scenario's step times; no reply precedes its notice; a reported quantity never exceeds the packs delivered on that line; one recall line per delivery line; no delivery of a restricted lot after the restriction. (Q5) Every customer notice is acknowledged; the stock reports still missing are listed. (Q6) The three non-conformances match `lims.findings`, each raised at its report and closed by its negative re-swab report. (Q7) One batch per pack run, unrestricted from its start; restricted exactly for the lots of a withdraw or recall decision, at its signature, superseding the unrestricted row. Test 13a covers the new tables too. Test 18 covers the new ids.
24. `query_records.py --check`, 15 Nov 2026: (9a) the `qms` namespace shows nothing of the case before the alarm and, before the first signature, only the case, the hold decision and the first notice to the authority; (9b) every reply after its notice, on hand never above the line; (9c) the three non-conformances open until their re-swab report; (10) the status block of `L263053A`, a held lot, a released lot (alarm A) and of `L263051A` across the two scope versions and a lot no decision names (alarm C); non-interference and the no-verdict test cover the `qms` functions and the status block.

`python deck/sim/query_records.py --check` is the stage 3 test. In both files it also checks (15 Nov 2026) the pasteuriser record of each make-lot of the worked lot in `trace.lot` and in its `--summary` (one `heated` line each), `mes.pasteurisation` by make-lot and by pasteuriser with the as-of rule, and `lims.findings` over the history (the three findings with their re-clean and re-swab, none listed before its report). It checks both files: alarm A as below, and alarm C (`trace.lot('L263051A')` at 2026-11-03T14:59, 15:00, 2026-11-04T15:00 and 2026-11-05T15:00; the new swabs of slicer 1, slicer 2, `LN-1`, `LN-2` and hall A; the holds and releases; non-interference and read-only). `--alarm C` (or `--db path`) points any query at alarm C's file; the default is alarm A. Stage 3 is done when `trace.lot('L263053A', as_of)` at four times shows the lab result only after its report time, with report version 2 replacing version 1 (section 7.4), and `lims.routine` returns the routine results, the waiting samples and the gaps for slicers 1, 2 and 4 and the grater as of alarm A, and the new swabs of slicers 3 and 4, the grater and hall B at 2026-11-03T15:30 and 2026-11-05T15:00 (sections 9.5 and 9.6).

## 16. Records part 2 (15 Nov 2026): transport, real identifiers, daily cleans, lab coherence, milk collection

Built on 15 Nov 2026 from the decision notes `docs/decision-case-system-and-lot-status.md` (section 4), `docs/decision-slicer-3-likely-cause.md`, `docs/decision-coherent-quantities.md` and `docs/decision-lab-testing.md`, an expert review of this spec and a coherence audit of the data (neither is in this repository). Simulator data version 13 is unchanged: `sim-events.js` was not touched (no version 14). Every value of this section was read from the generated files. All data is synthetic; the haulier, the lab, the customers and the dairy are fictional and named by role only.

### 16.1 What changed, in one table

| Letter | What | Tables | Existing rows that changed |
|---|---|---|---|
| A | A transport system, the tenth source (`tms_`, "Transport system") | `tms_shipments`, `tms_stops`, `tms_pod`, `tms_temp_log`, `tms_temp_reports` (new) | none: ERP keeps its deliveries and its `despatched` and `delivered` events |
| B | Real identifiers as new columns | `erp_materials` (new); `sscc` on `wms_pallets`; `material_no`, `unit`, `cases`, `net_kg` on `erp_delivery_lines`; `delivery_no` on `erp_deliveries`; `process_order_no` and `material_no` on `mes_make_orders` and `mes_pack_runs` | `erp_batches.material_no`: the placeholders `100150` and `200200` are now `30000150` and `30000200` |
| C | Daily cleans in the records, with step ticks, and the cut-short clean of slicer 3 | `cip_manual_cleans` (new rows of `clean_type` `daily_full` and `short`; new column `planned_minutes`), `cip_clean_steps` (new) | none: every `deep` and `re_clean` row keeps its id and every value |
| D | Lab receipt follows the courier van; method and result wording | `lims_results` (new columns `lab_sample_no`, `method_ref`, `test_portion`, `result_text`, `species`, `t_analysis_start`) | `lims_results.t_received` of every row (now the van's arrival, about 16:45 the same day) |
| E | Milk collection and history: shared tanker runs, every day made, metered pickups, intake tests | `mc_intake_tests` (new); `t_depart` on `mc_tanker_runs`; `mc_farm_pickups` metered | every history make order, pasteuriser record, vat wash, tanker run and farm pickup before Day -8; the farm order, litres and times of the window pickups; MES order numbers |
| F | Equipment master, work order types, drain findings confirmed | `cmms_equipment` (new); `notification_no`, `notification_type`, `order_type`, `pm_order_no` on `cmms_work_orders`; a `v2` report for each drain finding | the 60 history work orders (the 9 of the simulator week are kept exactly) |

### 16.2 Transport system (`tms_`)

The trip is the truck of the simulator (one truck, one customer, one stop). The ERP delivery is unchanged: goods issue at departure, `t_eta` and `t_delivered` at the simulator's arrival. The transport system adds what a haulier's system and the trailer's temperature recorder hold. Shaped like SAP TM freight orders with stops and execution events (`DEPARTURE`, `ARRIV_DEST`, `UNLOAD_END`, `POD`) and an ePOD (research note `lot-status-and-real-data-structures.md`, B4).

**`tms_shipments`**: key `shipment_id` (= the truck id, `TR-306-2`). Columns `shipment_no` (10 digits, `1000080090`*), `delivery_id`, `carrier_id` (`HAUL-1`* domestic, `HAUL-2`* export; names by role only), `vehicle_id` and `trailer_id` (fleet numbers `V-1xx`, `TRL-2xx`*, no registration), `seal_no` (`SEAL-50xxxxx`*, a counter by departure), `from_location` `DK01`, `setpoint_c` 3.0*, `band_low_c` 2.0*, `band_high_c` 4.0*, `t_planned_depart`, `t_planned_arrive`, `t_load_start`, `t_depart` (= ERP goods issue), `t_recorded_plan` (16:00 the day before*: the trip is planned then) and `t_recorded_depart`. A tractor and trailer are reused when they are back (domestic: after the return drive; export: three days back).

**`tms_stops`**: key `stop_id` (`TR-306-2/1`). `t_planned_arrive`, `t_arrive` (geofence; equal to ERP `t_delivered`), `t_unload_end` (arrival + 15 minutes + 1 a pallet*), `temp_at_door_c` (the load's air temperature when the door opens), and three recorded times (plan, arrival, unload end). A trip still on the road has no arrival yet.

**`tms_pod`**: key `pod_id` (`POD-26-00001`* up, by signature time). `cmr_no`, `t_signed` (3 to 10 minutes after the unload end*), `signed_by_role` `customer goods-in`, `cases_delivered` (the cases of the ERP delivery lines), `cases_received`, `exceptions` (`none` or `damaged`), `note`, `temp_at_door_c` as goods-in writes it. Ten history trips (before the simulator week) have one case refused as damaged; none in the week.

**`tms_temp_log`**: key (`shipment_id`, `t_reading`): a reading every 15 minutes from the load start to the end of unloading, `trailer_id`, `temp_c`, `door_open` (1 at the dock: while loading and while unloading). With the door closed the air stays inside 2 to 4 °C; with the door open it rises to at most 6 °C (rule: at most 7 °C). EN 12830 recorders log at a set interval (research note B4).

**`tms_temp_reports`**: key `report_id` (`TR-306-10/T3`). A telematics summary every 6 hours on the road (`kind` `on_road`) and one at the end of unloading (`at_delivery`): readings, min, max, mean, door openings, the highest door-open reading, the door-closed min and max, and `result` `in_range` or `out_of_range` (every summary is `in_range`).

**Sync.** `trk_events` gains `departed` (source `tms_shipments`, subject_type `shipment`, location `DK01`, ref_id the ERP delivery; detail: planned times, vehicle, trailer, seal, set point), `arrived` and `unloaded` (`tms_stops`; the customer's GLN), and `pod_signed` (`tms_pod`; qty the cases received). `trk_evidence` gains `transport_temperature` (one row per summary, never one per reading; value `in_range`). The subject type is `shipment`, so the ERP delivery's own events (`despatched`, `delivered`) and test 6 are untouched. Steps: `shipping`, `arriving`, `receiving` (GS1 CBV words).

**Worked rows (alarm A).** `TR-306-2` (delivery `80090`, 18,460 packs of `L263053A` among 1,911 cases): planned departure 04:10*, departed 2026-11-02T04:14, arrived 06:34 (planned 06:40*), unloaded 07:22, POD `POD-26-00946`* at 07:27, 1,911 of 1,911 cases, one summary `TR-306-2/T1` 03:45 to 07:22, 15 readings, 2.3 to 5.2 °C, door opened twice (at the dock), in range. The export trip `TR-306-10` (delivery `80097`, 3,280 packs of `L263053A`, 1,258 cases, vehicle `V-157`*, trailer `TRL-257`*, seal `SEAL-5000953`*): departed 2026-11-02T05:52 (planned 05:49*), planned arrival 2026-11-05T05:53*. **As of the alarm (2026-11-03T15:00) it is in transit:** departed, no arrival, no POD, last summary `TR-306-10/T5` at 11:52, in range. It arrives 2026-11-05T05:52, unloads by 06:31 and the importer's goods-in signs at 06:41 (`POD-26-00968`*), 1,258 of 1,258 cases; 12 summaries, all in range.

**Query.** `tms.shipment(trip, as_of)` returns the trip as known at as_of with a `state` (`not departed`, `in transit`, `arrived`, `delivered, POD signed`: facts of the records, never a verdict), the planned and actual times, the POD and the temperature summaries; `tms.shipments(lot, as_of)` returns the trips of a lot. `trace.lot` has `transport` (one per delivery line), and `--summary` prints one `transport` line per delivery line: trip, departed (planned), arrived (planned) or in transit with the planned arrival, POD with cases, temperature in range yes or no.

### 16.3 Real identifiers

- **SSCC** on every pallet (`wms_pallets.sscc`): extension digit 3, the dairy's company prefix `9521001` (from `erp_plants`, a GS1 demonstration prefix, so it belongs to no real company), the pallet number as the 9-digit serial, and a GS1 mod 10 check digit. `P102152` is `395210010001021524`*. The internal `P` number stays the key.
- **Material master** (`erp_materials`, 3 rows): `30000150`* sliced semi-hard cheese 150 g, GTIN-13 `9521001100151`*, case GTIN-14 `19521001100158`* (indicator 1), 20 packs a case, 60 cases a pallet, 3.0 kg a case, 41 days, chilled 2 to 4 °C, legacy code `0000001000016` (the simulator's barcode); `30000200`* grated 200 g, GTIN-13 `9521001200202`*, case `19521001200209`*; `20000100`* the cheese block of a make-lot (no GTIN). `product_code` stays everywhere.
- **Delivery lines** carry `material_no`, `unit` `CS` (case), `cases` and `net_kg`: `80090/1` is 923 cases, 2,769.0 kg.
- **SAP-style numbers** as new columns: `erp_deliveries.delivery_no` = 80100000 + the delivery id (`80180090`*), `process_order_no` 7 digits in its own range per order type (make orders from `1000001`, pack runs from `1100001`, rising with the start), `cmms_work_orders.pm_order_no` (`4000064`*) and `notification_no` (`10000064`*).

### 16.4 Daily cleans and the cut-short clean

**Rule.** Every day a slicer or the grater runs, the night sanitation team gives it a **daily full clean after the last shift**: from 22:45, planned 120 to 150 minutes* (seeded, 5-minute steps), steps rinse, foam (alkaline foam cleaner, 2 %), rinse, disinfect (peracetic acid, 0.2 %), final rinse, each ticked and signed on the sheet; a visual pre-start check the next morning at 05:45 (`visual pre-start check: pass`). Not on the evening of the machine's weekly deep clean (the deep clean replaces it) and not after a run the alarm cut short. Between the shifts the line operator gives it a **short clean**: 14:10, 15 to 18 minutes*, rinse, foam, rinse, **no disinfection step by design**. Ids: `CIP-yyddd-SL3-F` (full) and `CIP-yyddd-SL3-S` (short), the date of the start. The deep cleans keep their 100 minutes (the audit's safe list does not change them; see 16.10).

**`cip_clean_steps`** (new): key (`clean_id`, `step_no`): `step`, `chemical`, `done` (1 or 0), `signed_by_role` (NULL when not done), `t_done` (the end of the step), `t_recorded` (the sheet, at the end of the clean). Deep cleans (take apart, rinse, foam, scrub, rinse, disinfect, reassemble) and drain re-cleans (rinse, foam, scrub, rinse, disinfect) have their steps too, all signed.

**The cut-short clean** (decision of 15 Nov 2026 on slicer 3): `CIP-26304-SL3-F`*, slicer 3, `daily_full`, 2026-10-31T22:45 to 2026-11-01T00:30, `planned_minutes` 140*, signed by the sanitation role, pre-start check 2026-11-01T05:45 visual: pass. Steps: rinse 23:06, foam 23:48, rinse 00:09, **disinfect not done, not signed**, final rinse 00:30. It ended 35 minutes early (the disinfection step's share). It is the only clean of the whole history with an unsigned step, it is in both worlds (before either alarm), and it ends before the alarm swab `S-26-1153` is taken (2026-11-01T10:30). **It is a record, not a label**: no column calls it a cause. The Day 0 short clean `CIP-26305-SL3-S` (14:10 to 14:28) is an ordinary short clean.

**The evidence window** of a machine in `trace.lot` still opens at its last **deep** clean before the run (`CIP-26301-SL3-1` for `L263053A`): the daily cleans are listed inside the window, with their steps (`steps 4 of 5 signed (not signed: disinfect)`), but they do not open it. The sync copies the steps (child rows) and the planned minutes into the `cleaning` evidence detail; its value is the `clean_type`.

**The recall case's action** "Strip down and deep clean slicer 3, then three verification swabs" (`CA-26-0007`) stays open: the simulator holds no deep clean of slicer 3 after the alarm, so no clean record is linked and none is made up.

**The map's cleaning sheets** (`deck/sim/gen_map_info.py`, `MAPINFO.cleanSheets`) now read every sheet from the records: deep, daily full (shown as "full", the page's word) and short, with the steps of `cip_clean_steps`, the record's times, roles (`Sanitation team`, `Line operator`) and minutes; nothing is built from the 05:30 and 14:10 schedule any more and no sheet is flagged `fromAssumptions`. The cut-short sheet is the Day -1 evening clean of slicer 3: id `CIP-26304-SL3-F`, 22:45 to 00:30, planned 140 minutes, cut short after 105, disinfect unticked. `map_info_assumptions.json` `clean_sheets.cut_short` names that record (`machine` SL-3, `day` -1, `kind` full, `record`); the generator checks that it is the one record with an unsigned step and that the "deep cleans equal MAPINFO.cleans" check filters on `clean_type` deep. `MAPINFO.slicerStory.cutShortClean` replaces `shortCleanDay0`.

### 16.5 Lab receipt and wording (audit a4, a5)

- **Receipt = the courier van's arrival**: `t_received` = `t_sent` + 45 minutes (the drive of `map_info_assumptions.json` courier). A routine sample sent at 16:00 is received 16:45 the same day; the urgent swabs at the alarm, sent 15:40, at 16:25. The alarm swab `S-26-1153`: received 2026-11-01T16:45 at 4.0 °C (it was 2026-11-02T09:15).
- **The analysis starts at registration**, 30 minutes later (`t_analysis_start`, 17:15). Report times did not move (48 hours after sampling for a product test, 08:00 on the second day for a swab, the alarm reports at 2026-11-03T15:00 and 2026-11-05T15:00). So every report comes at least 38.3 hours after its analysis started: 24 to 26 hours of enrichment, the rapid run and the review fit.
- **Wording** (new columns; `result`, `listeria_spp`, `stage`, `method` keep their values): `method_ref` `alternative method validated to ISO 16140-2 (rapid screen)` for version 1, `ISO 11290-1:2017 (culture)` for a confirmation, `ISO 11290-1:2017 (culture and identification)` for a drain species; `test_portion` `25 g` or `one sponge`; `result_text` as the report words it, for example `Listeria monocytogenes: not detected in 25 g` and `Listeria spp.: not detected per sponge; L. monocytogenes: not detected per sponge`; the alarm swab v1 `... presumptive positive per sponge (screen), confirmation to follow`, v2 `detected per sponge (confirmed)`, `species` `Listeria monocytogenes`. `lab_sample_no`: the lab's own number, `CL-26-10xxxx`*, by receipt (the lab numbers across all its clients); `S-26-1153` is `CL-26-105153`*.
- No sample, submission or report id changed (they rise with taking, sending and issue, not with receipt).
- The `swab_result` and `product_result` evidence detail now also holds `lab_sample_no`, `t_received`, `t_analysis_start`, `method_ref`, `result_text` (and `species`); `lims.routine` and `trace.lot --summary` show `lab received 16:45`.
- **Drain findings (F)**: each of the three gets a version 2 two days after its first report, stage `confirmed`, `listeria_spp` detected, *L. monocytogenes* not detected, species `Listeria innocua`. `lims.findings` returns the latest version and counts what was done after the first report (`t_first_report`). The non-conformances still close on the negative re-swab report.

### 16.6 Milk collection and history (audit a1 to a3)

- **Every made date** from 2026-06-15 (the cheese of the oldest pack lot) to 2026-10-23 is built the way the simulator builds its days: **24 make-lots a day on 8 vats**, 3 batches a vat, the first within two hours of 06:00, each next one after the batch and its 75-minute wash, **every start between 06:00 and 17:30**; **16 tanker runs a day by 9 tankers** (7 do a second run), first runs arriving 04:30 to 11:00, all in the arrival window, at most 2 unloading at once, the round's real road time (`deck/sim/real_roads.py`), 25,500 to 32,000 L; the day is drawn again until its milk is 9.6 to 10.4 L per kg of the cheese made. **Each make-lot is made from the silo milk of the two runs unloaded just before it started** (the simulated days' rule; it may be the evening before). Day -8 to +5 come from the simulator as before.
- The four weeks **26 September to 23 October** now have their make orders, pasteuriser records, vat washes, tanker runs, pickups and intake tests (cheese still ripening at the end; no pack lot). Make orders a day from 20 September to 31 October: 24 every day (42 days).
- **Both worlds hold the same make-lots** (all 24 of every day): the cheese was made weeks before either alarm. Alarm C's file no longer has extra make orders, so MES order numbers before the alarm are the same in both files (`L263053A` is order `4308`* in both; `L263051A` `4307`*).
- **Kept from the simulator's make history** (`makeHistory`, made 13 to 22 September): the id and kg of every make-lot, and its vat while that vat has a free batch that day. The history gave some vats up to 7 batches a day, which do not fit, so **53 of its 240 make-lots are on another vat in the records** (for example `M2609-16`: vat 2 in `makeHistory`, `VAT-1` here). `M2609-14` keeps vat 2, 07:30 and its tankers `T-1031` and `T-1053`, with the litres `makeHistory` gives (28,300 and 29,700). The page's trace panel reads `makeHistory` and still shows the other make-lots' 2 or 3 tankers with full loads (16.10).
- **Farm pickups are metered**: litres per farm drawn around the mean and summing to the run (window runs: the litres, arrival minute and tank temperature of `tanker-gps.js`), tank temperature 3.0 to 5.0 °C (EU limit 8 °C with daily collection), and a sample bottle per stop, `S260920-1031-1-1`* (date, tanker, run, stop; unique; `tanker-gps.js` uses date, tanker and stop only, so its ids repeat on a second run).
- **`mc_intake_tests`** (new): four tests per tanker run before unloading, by the milk reception operator: antibiotic residue rapid screen (beta-lactams and tetracyclines) `negative`, 8 minutes after arrival; milk temperature at intake (at most 10.0 °C; window runs use `tanker-gps.js` `arriveTemp`); titratable acidity 6.4 to 7.0 °SH (at most 7.5); smell and appearance `normal`. Synced as `trk_evidence` kind `intake_test` (subject the tanker run). The map's milk samples now read the antibiotic test from here.
- **`M2609-14`**: made 2026-09-20 on `VAT-2` 07:30 to 10:00, 2,030 kg, heated on `PAST-2`* 07:30 to 08:01, **20,300 L** of milk (10.0 L per kg), from the silo milk of `T-1031/2026-09-20/1` (west, 28,300 L, arrived 06:10, unloaded 06:50) and `T-1053/2026-09-20/1` (south, 29,700 L, 06:30 to 07:10). Those two runs are shared with other make-lots of the morning. `T-1031` makes 2 runs that day (it made 7). Pickups of `T-1031/2026-09-20/1`: `F-0412` 9,580 L at 04:06, `F-0503` 7,690 L at 04:39, `F-0457` 11,030 L at 05:18. `trace.lot --summary` prints one `milk` line per make-lot: `M2609-14 2,030 kg made from 20,300 L of milk (10.0 L per kg); silo milk of T-1031/2026-09-20/1 (28,300 L, 3 farms), T-1053/2026-09-20/1 (29,700 L, 3 farms)`.
- `M2609-15` (`VAT-8`, 09:30) is now made from `T-1034/2026-09-20/1` and `T-1061/2026-09-20/1`; `M2609-16` (`VAT-1`, 06:45) from `T-1058/2026-09-20/1` and `T-1064/2026-09-20/1`.
- Milk a day / cheese made a day: 9.61 to 10.38 L per kg on every day from 15 June to Day +4, except the simulator's run-in Day -8 (10.50, the simulator's own figures; its check 21 covers Day -7 to +5).

### 16.7 Small real structures (F)

- **`cmms_equipment`** (23 rows): equipment number (`10010001`* up), functional location (`DK01-HB-LN03-SL03`*), description, kind, hall, line, hygiene zone (1 for a slicer or the grater, 2 for a line, 3 for a hall; vats and pasteurisers have none). Every equipment id used in the records is in it.
- **Work orders** carry `notification_type` (`M2` malfunction for a repair, `M1` request for an inspection), `order_type` (`PM01` corrective, `PM03` inspection), `notification_no` and `pm_order_no`. The planner now picks among the 8 vats, with one random stream per job. **The 9 jobs of the simulator week are kept exactly** (`0061` to `0069`, the `LN-2` belt change `0064` among them): the new history make plan moved the 60 history jobs, and keeping the week's jobs stops a new job falling on line 3 in the week the story looks at. None is on a slicer.

### 16.8 Row counts per world

| Table | A before | A now | C before | C now |
|---|---|---|---|---|
| `tms_shipments` | - | 980 | - | 981 |
| `tms_stops` | - | 980 | - | 981 |
| `tms_pod` | - | 977 | - | 978 |
| `tms_temp_log` | - | 41,209 | - | 41,240 |
| `tms_temp_reports` | - | 2,084 | - | 2,085 |
| `erp_materials` | - | 3 | - | 3 |
| `cip_clean_steps` | - | 4,178 | - | 4,202 |
| `mc_intake_tests` | - | 9,344 | - | 9,344 |
| `cmms_equipment` | - | 23 | - | 23 |
| `mes_make_orders`, `mes_pasteurisation` | 2,772 | 3,480 | 2,808 | 3,480 |
| `cip_cycles` | 2,765 | 3,473 | 2,801 | 3,473 |
| `mc_tanker_runs` | 6,307 | 2,336 | 6,393 | 2,336 |
| `mc_farm_pickups` | 20,881 | 6,269 | 21,166 | 6,269 |
| `cip_manual_cleans` | 73 | 1,010 (70 deep, 3 re_clean, 431 daily_full, 506 short) | 73 | 1,016 |
| `lims_results` | 1,199 | 1,202 | 1,197 | 1,200 |
| `trk_events` | 52,513 | 62,546 | 52,550 | 62,383 |
| `trk_evidence` | 5,352 | 18,859 | 5,348 | 18,829 |
| `trk_dictionary` | 107 | 119 | 107 | 119 |

### 16.9 Checks added

`gen_records.py --check`, both worlds: **T1** one trip and one stop per ERP delivery; departure = goods issue, after the load start and the plan; arrival = ERP delivered, before the unload end, before the POD; planned times differ from the actual by 1 to 15 minutes (departure) and up to 30 (arrival); a trip on the road at the end has no arrival and no POD. **T2** POD cases delivered = the cases of the delivery lines; received equal them unless an exception says otherwise. **T3** a reading every 15 minutes; door closed within 2 to 4 °C; door open only at the dock and at most 7 °C; every summary equals its readings and is in range; one summary at delivery per unloaded trip. **T4** event counts; ERP's `delivered` events unchanged; the export trip of `L263053A` in transit at the alarm and delivered by 2026-11-05T18:00. **B** SSCC and GTIN check digits valid and unique, serial = pallet number; delivery lines cases, kg and material; delivery and process order numbers unique. **C** exactly one clean with an unsigned step, the slicer 3 daily full clean of Day -1, disinfection unsigned, ended early, before the Day 0 swab; steps in order and signed by the clean's role, the last at its end; short cleans have no disinfection step; no daily clean overlaps a run on its line. **D** receipt = sent + 45 minutes, analysis 30 minutes later, at least 27 hours (38.3 found) before the report; wording per sample type and version; the alarm and new-swab report times unchanged. **E** 24 make orders on every day to Day +4, starts 06:00 to 17:30; milk a day 9.5 to 10.5 L per kg (history and simulated days; Day -8 shown); every make-lot heated 9.5 to 10.5 L per kg; 16 runs a day by 9 tankers, at most 2 each and 2 unloading at once; pickups sum to the run, inside the round, at most 8 °C, unique bottles; 4 intake tests a run, antibiotics negative, at most 10 °C; every make-lot made from runs unloaded before it; `M2609-14`. **F** equipment master covers every id; work order types; the week's 9 jobs unchanged; drain findings confirmed as *L. innocua*. **13e** make orders, pasteuriser records, vat washes, tanker runs, pickups and intake tests are the same in both worlds, row for row (except the shared MES order number after the alarm); **13a** now finds no extra row in C and no MES order number that differs before the alarm.

`query_records.py --check`, both worlds: **11a** one transport line per delivery line of the worked lot, departure = goods issue, the export trip in transit at the alarm and delivered with a POD later, not departed one minute before; **11b** the window opens at the last deep clean, daily full and short cleans in it, one clean of the whole history with an unsigned step (`CIP-26304-SL3-F`, disinfect); **11c** each make-lot of the worked lot 9.5 to 10.5 L per kg, from two runs unloaded before it; **11d** the product test received 45 minutes after it was sent, worded "in 25 g". Check 8 now also asserts the confirmed species and that a finding is presumptive at its first report. Non-interference covers `tms.shipment` and `tms.shipments`. 69 checks (61 before).

`gen_map_info.py`: the lab receipt equals the van's arrival on every courier run; the farm bottles of every run equal `mc_farm_pickups`; the intake test is read from the records at arrival + 8 minutes; every sheet is read from the records; the cut-short sheet is the record of `cut_short.record`, with its times and minutes, before the alarm swab; short cleans have no disinfect step.

### 16.10 Decisions where the brief was silent, and open points

1. **No simulator version 14.** a1 and a2 are done in the records only. Changing `makeHistory` in `gen_sim.py` would have to give it start times and shared runs, and the page shows its tanker litres as full loads anyway. Cost: the plant pages' trace panel (reading `makeHistory`) still shows 2 or 3 tankers per history make-lot with their own full loads, and its vats; the records have 2 shared runs and, for 53 of the 240, another vat. `M2609-14` agrees in both (vat 2, `T-1031` 28,300 L and `T-1053` 29,700 L). **Open:** a version 14 that writes the records' plan into `makeHistory`.
2. **The make-lots of every day exist in both worlds**, including the cheese of lots an alarm stopped (it goes back to the store; not built).
3. **The ERP planned arrival (`t_eta`) still equals the actual**; the transport system's planned times differ. ERP rows were kept as they were (brief).
4. **Deep cleans stay 100 minutes** while a daily full clean is 120 to 150. The audit (F31, group b3) proposes 4 to 8 hours for a deep clean; it is outside the safe list and moves the map's sheets and the chain map's cleaning row. **Open.**
5. **`assumptions.json` still names a 05:30 full clean** (`slicer_clean_full`). The records hold none; the full clean is after the last shift. The simulator file is not changed in this task. **Open.**
6. **Ids kept**: hand cleans keep the `CIP-` prefix (the review suggests `SAN-` for new kinds); the daily ones end in `-F` and `-S`.
7. **The cut-short clean ends early by its disinfection step's minutes** (35 of 140); its final rinse is signed. The visual pre-start check of the next morning passes (disinfection is not visible).
8. **The work orders of the simulator week are pinned** to their version 13 values (16.7).
9. **Positions** (`tms_positions`) were skipped: the map routes exist and the brief marked them optional.
10. Lab receipt follows `map_info_assumptions.json` courier `drive_minutes` (45): the records read that file.
11. `tanker-gps.js` sample ids repeat on a tanker's second run (`S261025-1040-1` twice); the records use their own unique ids. For `gen_tanker_gps.py` (not changed here).

**Not changed and stable** (checked against copies taken before): every sample, submission and report id and value (receipt aside), every delivery, delivery line (new columns aside), pallet (SSCC aside), stock move, stock status row, batch and batch status row (material number aside), every `qms_` row, every deep and re-clean row, the 9 work orders of the week, and the simulator week's make orders, tanker runs, pasteuriser records and vat washes. Changed: MES order numbers (one counter over more make orders), history make records, window farm pickups (metered), lab receipt times.

### 16.11 Done means (part 2)

Part 2 is done when `gen_records.py --check` (with T1 to T4, B, C, D, E, F, 13a to 13e), `query_records.py --check` (with 11a to 11d) and `gen_map_info.py` pass.
