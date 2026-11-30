# Decision: the likely cause of alarm A (slicer 3)

Decided on 15 November 2026, to make the story coherent. Every figure is synthetic.

## The conflict

The map page's likely-cause panel named a repair on slicer 3 on Day 0 and a cleaning cut short after it. The simulator, the records and the chain map said no repair touched a slicer. It had already been decided on 14 November that no slicer is under repair ([two alarms, no borrowed slicer](decision-two-alarms-no-borrowed-slicer.md)).

## Decision

1. **No repair touched slicer 3.** Not on Day 0, not in the window.
2. **The cause is not known inside the simulator week.** In a real plant the cause of a positive swab takes weeks to establish (typing of the bacteria alone takes a week or more).
3. **The records give one lead:** the daily cleaning of slicer 3 after the last shift of Day -1, before the Day 0 start, was cut short. Its disinfection step is not signed.
4. **It is a lead, not a proof, and it does not narrow the scope.** The scope still starts at the last verified deep clean.

## Why the timing matters

The positive swab was taken on Day 0 at 10:30. A cause must come before its effect. The map data placed the cut-short clean on Day 0 at 14:10, after the swab (found by a data coherence audit, a working note not published). The clean therefore moves to the evening of Day -1.

## What follows

- Page texts say "the cleaning of slicer 3 before the Day 0 start was cut short", with no repair (done 15 November 2026).
- The daily cleans, including this one, are to be written into the records (`cip_manual_cleans`, with their own clean type), with realistic durations. The map's cleaning sheet then reads them from the records. Not yet built on 15 November.
- Two dead code lines in `deck/sim/gen_sim.py` could still write "borrowed slicer" and "under repair", to be removed with the next generator change. They have since been removed.

In the digital twin the same lead is data, not code: one entry in `cleaning.deviations` of `backend/twin/twin_assumptions.json`, the daily full clean of slicer 3 on the evening of 31 October 2026, the evening before the blade swab of 1 November 10:30, with its disinfect step and final rinse recorded as not done. Daily cleans never count as verified cleans, so it does not change the scope.
