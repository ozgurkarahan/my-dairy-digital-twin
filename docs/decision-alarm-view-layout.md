# Decision note: the layout of the view after an alarm

Decided on 17 November 2026, before it was built. Every figure about the dairy is synthetic.

## Decision in one paragraph

The twin's page gets the layout of **sample B, "the brief on top"**: one row at the top instead of five; while a case is open, a strip of three tiles (what was found, how far, waits for you); the map whole, with one red badge per customer; the detail in one sheet at the right. On a day with no alarm there is no strip: the page is the twin, with the date one click away.

## Why

The alarm view was too loaded, and the rows at the top of the page took too much room. Measured on the page on alarm A before the change: five rows and 198 px above the map at 1600 × 900 and at 1280 × 720; 80 buttons on the screen; the tab "The alarm" 12 to 17 screens long with 28 Confirm buttons. Three samples were made from a run's figures, checked at both sizes and reviewed by an independent reviewer; the reviewer and the designer both recommended B, because it is the only one where the page answers the three questions before any click and the map stays whole.

## What I decided

| When | What I decided | What it means |
|---|---|---|
| 17 November | Sample B | The layout above |
| 17 November | A day with no problem has no summary strip: sometimes I only come to look at a production date, the map and the history, in digital-twin mode | No strip when no case is open at the clock shown; the date in the top row; "Follow a lot" in the top row |
| 17 November | The build plan and its three questions, as recommended | (1) Approving a kind of action: every lot or line has a tick, all ticked, and the approver may untick some first. (2) Two cases open at once: the strip names its case and says "1 more case open"; choosing between cases is left for later. (3) The sheet stays 360 px wide |

The plan also settled these points, which change what the page says:

- **Farms are never coloured by a finding made after pasteurisation** (a swab of a machine, a finished pack). The milk's origin shows on request, in a calm colour, starting with "The milk is not suspected". This was fixed first, on the page of that time too.
- **A lab result is worded by the stage of its record.** A first test is "detected · first lab test, not confirmed yet", never "positive" alone, and it carries the label "Lab record", not the mark "= Calculated by rule".
- **One line and one Approve per kind of proposed action** (27 lines become four on alarm A). The approval box says what is approved before the name and role. Every decision is still recorded by itself.
- The four marks that say who speaks keep their shapes; their key moves to the bottom line.

## What is not decided here

- A sheet wider than 360 px; a chooser between two open cases (not built); removing the earlier layout from the page for good (it is still reachable with `?layout=0`).
- Why the trace of lot `L263075B` gives no farm. When a trace gives no farm, the page says so: "The trace gives no farm for this lot."
