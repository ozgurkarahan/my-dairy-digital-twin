# Decision: quantities made coherent (data version 13)

Built on 15 November 2026, after I was shown the figures that move. Every figure is synthetic.

Source: a data coherence audit of the simulator and its records (a working note, not published). This change applies the part of its fix plan that closes the arithmetic.

## What was wrong

- Packs weighed more than the cheese they were cut from. A sliced lot was cut from 2 or 3 make-lots of a random weight; the lots cut from 2 packed up to 137% of their cheese (`L263053A`: 4,914 kg of packs from 3,830 kg).
- The plant packed more than it made: 40.2 t of cheese a day for 40.4 t of packs, before any ripening loss, trim or giveaway.

## The consistent set

The packs are the fixed end; everything upstream is sized back from them. A make-lot's kg is the cheese that goes into ripening after brining. Ripening and handling lose 2%. Of the ripened cheese, 83.7% ends in packs, 14% is offcuts and 2.3% is cut loss and giveaway; the grater keeps 95% of the offcuts of lines 3 and 4. So 1 kg of sliced packs needs 1.219 kg of cheese made. Every sliced lot is cut from 3 make-lots that share that weight, each within 2% (seeded), rounded to 10 kg. The weight follows the packs of a full shift; a lot cut short by an alarm used fewer blocks and the rest go back to the store (not built).

| Figure | Version 12 | Version 13 |
|---|---|---|
| Milk a day (average, Day -7 to +5) | 394,338 L | 459,046 L |
| Cheese made a day (average) | 40,205 kg | 46,004 kg |
| Vats | 7 | 8 (3 batches each, 2.5 h a batch plus a 75-minute wash) |
| Make-lots a day | 21 | 24 |
| Make-lots per sliced lot | 2 or 3 | 3 |
| Make-lot weight | random, 1,780 to 2,050 kg | follows the lot, 1,720 to 2,040 kg |
| Make start window | 07:00 to 17:00 | 06:00 to 17:30 |
| Tanker size | 21,500 to 27,500 L, unloaded in 35 min | 25,500 to 32,000 L, unloaded in 40 min |
| Tanker runs a day | 16 | 16 |
| Milk per kg of cheese, per day | 9.6 to 10.25 L | 9.64 to 10.28 L |
| Ripening stock | 1,699.2 t (42 days of packs) | 1,932.2 t (42 days of cheese made) |
| `L263053A` | 4,914 kg of packs from `M2609-14`, `M2609-15` = 3,830 kg (1.28) | 4,914 kg from `M2609-14`, `M2609-15`, `M2609-16` = 6,070 kg (0.81) |
| `L263051A` | 4,344 kg from `M2609-08` to `-10` = 5,930 kg (0.73) | 4,344 kg from the same three = 5,350 kg (0.81) |
| Packs kg / cheese kg, 78 full sliced lots of the window | 0.73 to 1.33, 29 above 1.0 | 0.807 to 0.832, median 0.821 |
| The same, 808 full sliced lots of the records | 0.73 to 1.37, 301 above 1.0 | 0.805 to 0.836, none above 1.0 |

Every grated lot now uses at most 98% of the usable offcuts of lines 3 and 4 of its shift. The make-lots behind each window day are within 0.5% of what its packs need.

Three things differ from the audit's worked numbers, each the smallest change that closes the arithmetic:

1. **Make-lot codes.** The audit kept 4-day batch blocks of 96 numbers. With `M2609-14` kept as the first make-lot of `L263053A`, the sequence would reach 103, three digits. A block now covers 3 days (72 numbers, 08 to 79).
2. **Offcut share.** With 12.5% offcuts the busiest grated lots would need more offcuts than lines 3 and 4 give (up to 15.6% of their sliced weight against 14.2%). The offcut share is 14% and the cut loss 2.3%; the share that ends in packs stays 83.7%, so the cheese made, the milk and the ratio of 0.82 stay as the audit worked them.
3. **Vat wash.** The simulator left only 20 minutes between two batches of a vat; it now waits for the 75-minute wash the records already use, which is the audit's 11.25 hours a vat.

## What did not move

Checked by generator check 18 of `deck/sim/gen_sim.py` against a saved copy of the data from before the change: every pack lot (id, line, slicer, day, shift, packs, times, segments, stops), the 129 trucks, pallets and deliveries, the move events of the three timelines, both alarms' scopes, groups, counts and held lots, markers, notices, clocks and cost figures. Alarm A still recalls 32 lots (472,360 packs) and clears 68; alarm C still has 1 + 7 lots in its first scope and 8 in its second. A make-lot still feeds one lot only, so alarm C's make-lot rule still adds no lot. In the records, every sample, submission, report, hand clean, delivery, pallet, stock move, decision, notice and reply keeps its content and id.

What moved besides the figures above: every make-lot code except `M2609-14` (and `M2609-08` to `-10`, which keep theirs by the numbering), the tanker runs and the make-lots' tankers, the MES order numbers in the records (`L263053A` 3273 to 3600 in A, 3303 to 3636 in C), and 38 of the 69 maintenance work orders in the records (a job planned on a vat that is busy that evening moves to a line).

New generator check 21 holds the balance: packs kg / make-lot kg between 0.75 and 0.92 for every full-shift sliced lot of the three timelines; grated bags within the usable offcuts; 9.5 to 10.5 L of milk per kg of cheese made each day; the cheese made behind each window day within 2% of its need.

## Left open on 15 November 2026

- History make-lots should draw their 2 or 3 tankers from the 16 runs of their day. It needs both `makeHistory` in `deck/sim/gen_sim.py` and `deck/sim/gen_records.py`, so it was left whole; until then a make-lot's trace panel shows 2 or 3 full tanker loads, about 58,000 L for `M2609-14`, and `T-1031` makes 7 runs on 20 September in the records.
- The production records (make orders, pasteuriser runs, tanker runs, pickups and vat washes) of the four weeks from 26 September to 23 October; pickup temperatures and farm samples; lab receipt times; method and result wording; drain findings.
- The cleaning durations and daily cleans; history make starts outside 06:00 to 17:30 (222 of 2,772 in alarm A's file, for example `M2609-16` at 22:30, pushed by busy vats); and the maintenance planner that picks vats 1 to 7 only.

## Deliberately not fixed

- The slicer cleaning wording and a new full wet clean after shift B: it would change the "Slicer cleaning times" row and the cleaning sheets in `deck/sim/map_info_assumptions.json`, outside this change.
- The sheet of the cut-short clean in the map information (see [the likely cause of alarm A](decision-slicer-3-likely-cause.md)); the wording of notes beyond `deck/sim/assumptions.json`; the wording of "two days a week" in [lab testing](decision-lab-testing.md); and the audit's minor findings.
