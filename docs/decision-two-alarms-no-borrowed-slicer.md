# Decision: two alarms, no borrowed slicer

Decided on 14 November 2026 and applied to the simulator the same day (data version 9); the simulator's other pages and notes were brought in line on 15 November 2026. Every figure is synthetic.

It changes two points of [two shifts and 100 lots](decision-100-lots.md): the recalled count and the borrowed slicer.

## What was decided

1. **Two alarms only.** Alarm A (our routine check: the contract lab finds a positive swab on slicer 3) and alarm C (our routine check: the contract lab finds listeria in a finished pack of one lot). Alarm B (food authority, a shop pack) and alarm D (a farm milk sample) are removed. "No alarm" stays. The reason: no need to complicate at this stage.
2. **No borrowed slicer.** The generator had line 3 and line 4 both running on slicer 3 in the same shifts while slicer 4 was under repair, which one machine cannot do. I chose the simplest fix: slicer 4 is not under repair and line 4 stays on its own slicer.
3. **Routine lab results are part of the story.** Regular swabs and product tests, mostly negative, are the evidence that other machines and lots are not involved. They are specified in the records specification (a working note); they are not in the simulator.

## What changed in the numbers (alarm A)

| Figure | Before (version 8) | Now (version 9) |
|---|---|---|
| Lots in the story | 100 | 100 |
| Recalled lots | 40 = 24 affected + 16 uncertain | 32 = 16 affected + 16 uncertain |
| Clear lots | 60 | 68 |
| Recalled share by lots | 40% | 32% |
| Recalled share by packs | about 28% | about 18% |
| Recalled lots in our cold store at the alarm | 4 | 4 |
| Recalled lots with customers at the alarm | 36 | 28 |

Affected lots are now: line 3 on Days −3 to +2 (12 lots) and the grated lots of Days −1 and 0 (4 lots). The eight line 4 lots of Days −2 to +1 are clear.

Nothing else moved: lots, trucks, pallet numbers, tankers, make-lots and alarm C are the same as in version 8. Check 18 of `deck/sim/gen_sim.py` proves this against the saved version 8 data.

## Files changed

- `deck/sim/assumptions.json`, `deck/sim/gen_sim.py`, `deck/sim/gen_map_alarms.py`
- Generated: `deck/data/sim-events.js`, `deck/sim/DATA.md`, and the simulator's map data and assumptions page (not published)
- The simulator's pages and their one-file copies (not published)

An old link with `?alarm=B` or `?alarm=D` opens alarm A.

## Tested

- `python deck/sim/gen_sim.py --check`: passes, repeatable.
- The plant pages' own checks (`?test=sim`) at 1280 x 720 and 1270 x 790, and their one-file copies: all pass. The map of Denmark opens with alarms A and C, with no console error.
