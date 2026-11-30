# Decision: the plant moves to two shifts and 100 lots

> Superseded in part on 15 November 2026: the recalled count is 32 of 100 (16 affected, 16 uncertain), not 40, and no line ever borrows slicer 3 ([two alarms, no borrowed slicer](decision-two-alarms-no-borrowed-slicer.md)). The outside contract lab analyses the samples, and swab results take 48 hours ([lab testing](decision-lab-testing.md)). The simulator's current figures are in `deck/sim/assumptions.json`.

Decided on 12 November 2026, for the plant simulator (`deck/sim/gen_sim.py`). The allergen story was parked the same day (see "Parked"). Every figure is synthetic and illustrative.

## Why

A review of the plant simulator against real slicing and packing lines found the plant too small and too slow:

- Real lines pack 50 to 100 retail packs a minute, up to 160 at the high end (equipment makers' published figures). The simulator runs at about 50.
- Real sites run two or three shifts. The simulator runs one.
- The whole simulated plant (about 5,000 tonnes a year) equals roughly one real line.
- A lot code built from date and shift, often with the line, is common practice. The simulator uses date and line.

The share of recalled lots does not change: 20 of 50 becomes 40 of 100.

## What changes

Figures marked "estimate" are orders of magnitude. The generator produces the exact values, and the simulator's pages copy them from the generator's output.

| Figure | Today | New | Note |
|---|---|---|---|
| Shifts | one, 06:00 to 14:00 | two, 06:00 to 14:00 and 14:30 to 22:30 | Seven days a week, as today |
| A lot | one line, one day | one line, one shift | |
| Lots in the story | 50 | 100 | 5 lines x 2 shifts x 10 days |
| Recalled lots | 20 = 12 affected + 8 uncertain | 40 = 24 affected + 16 uncertain | Still 40% of lots |
| Recalled lots in our cold store at the alarm | 2 of 20 | 4 of 40 | |
| The alarm and the signature | Day +2 at 09:00 and 09:35 | Day +2 at 15:00 and 15:35 | See "The alarm time" below |
| Recalled lots with customers at the alarm | 18 | 36 | |
| Slicing speed | 2,760 to 3,120 packs an hour | about 4,200 packs an hour (70 a minute), each line a little different | Estimate inside the published range |
| Grating speed | 660 packs an hour | about 920 packs an hour | Keeps the same share of offcuts |
| Size of a full sliced lot | 19,040 to 24,700 packs | about 28,000 to 33,000 packs, 23 to 28 pallets | Estimate |
| Lot code | L263053 | L263053A (first shift), L263053B (second shift) | The example code stays recognisable |
| Packs in the story | 905,580 | about 2.5 million | Estimate |
| Plant size | about 5,000 tonnes a year | about 14,000 tonnes a year | Described as "one of the cooperative's packing sites" |
| Milk each day | 6 tankers | about 16 tankers | Estimate, 10 litres per kg of cheese |
| Make-lots each day | 8 | about 21 | Estimate; the number of vats rises to fit |
| Cheese in ripening | about 600 tonnes | about 1,650 tonnes | Estimate, 42 days |
| Trucks each day | 5 | about 7 to 9 | Estimate, 33 pallets a truck |

## What stays

- Two halls and five lines: hall A with lines 1 and 2, hall B with lines 3, 4 and 5. Line 5 grates the offcuts of lines 3 and 4.
- Pack sizes (150 g sliced, 200 g grated), 20 packs a case, 60 cases a pallet.
- Cleaning times: full cleaning at 05:30, short cleaning at 14:10. The short cleaning now falls between the two shifts. It is not a verified cleaning, so it does not end the affected window.
- The scope rule, the channel split, the stays at each customer type and the sales rule.
- Ten days, Day -7 to Day +2, with Day 0 on 1 November 2026.
- The story: a positive swab on slicer 3, the slicer borrowed by another line for some days, offcut records partly missing.

## The alarm time: 15:00

The alarm is the moment our own lab reports the positive swab on slicer 3. The recall clock starts there.

With the alarm at 09:00 on Day +2, hall B stops before its second shift. Only 97 lots are then made and the recall comes to 38, not 40.

**Settled the same day:** the alarm moves to 15:00 on Day +2 and the signature to 15:35. A lab result arriving in the afternoon is ordinary. All 100 lots then exist and every count doubles exactly.

If a hall B line has not yet packed anything at 15:00 because of its start delay, the generator moves the alarm later in the second shift rather than leaving an empty lot.

This is an invented figure. The alternative, if it is reversed: keep 09:00 and lengthen the affected window by a day to reach 40.

## Parked

On 12 November 2026 I decided to focus on the listeria story first. These two were left out of the simulator and its pages:

- **A second product on line 1.** A flavoured variant in the second shift with a different film, so the allergen story becomes the wrong film loaded at a product changeover, scoped by the changeover window. The earlier allergen story (a label reel missing a declaration) is weak for plain cheese, where milk is self-evident. Every slicing line packs the same plain cheese in both shifts.
- **Packaging faults**, a third kind of alert. One sentence would cover them: the same engine scopes them by packaging material lot.

## Checks the generator must pass

- 100 lots, each with at least one pack.
- 40 recalled lots: 24 affected and 16 uncertain.
- At the alarm: 4 recalled lots in our cold store and 36 with customers.
- For every lot at every moment, packs made equals packs at each place plus packs sold.
- The page states the recalled share both ways: by lots (40%) and by packs. Grated lots are small, so the share by packs is lower (about 28% at the time).

## Design points settled the same day

These were written into the design on 12 November 2026, so that the pages use the same words:

1. **Hold, withdrawal, recall.** Three steps, each wider than the last: a hold inside the cooperative, a withdrawal from customers' warehouses and shops, a recall from consumers with a public notice. The scope version says which lots; the QA director decides how far to go and may stop at a hold or a withdrawal.
2. **The authority is informed at once.** The first notice to the Danish authority does not wait for the scope signature; the signed scope follows as an update.
3. **Test and hold** (testing the lots and holding them until the results are back) is rejected as the answer and kept as a complement: it does not cover lots made since the last verified cleaning.
4. **The cleaning window is a signed assumption**, listed among the limits we disclose. Lots missed because that assumption was wrong are counted separately in the evaluation and reported as a known failure mode.
5. **The signal rule floor** fires on any listeria species found on a surface that touches product.
6. **Evaluation:** the executed scope per retailer is reported next to the signed scope, and the recalled share is reported as a spread across incidents. The simulator's 40% is one story, not the claim.

Left open: whether releasing cleared stock at the signature needs a condition, such as a product test.

## Not verified when this was written

- The four-hour traceability test benchmark in retailer certification schemes: seen only in secondary sources.
- The exact wording of the July 2026 change to the EU listeria criteria for ready-to-eat food: confirmed in substance through a national food authority's guidance, not read in the regulation itself.
- Egg-derived lysozyme as an allergen in semi-hard cheese: confirmed only for hard grana-type cheese. Do not use it for this product.
- The 41-day shelf life is on the short side for sliced semi-hard cheese in protective packaging (a reviewer's estimate is 60 to 120 days). Not changed by this decision.

## Sources for the line figures

- Equipment maker's cheese line page, 50 to 80 packs a minute, up to 90: https://us.weberweb.com/your-product/cheese/
- Equipment maker's news item, up to 100 packs a minute: https://www.weberweb.com/company/news/high-performance-line-for-the-processing-and-packaging-of-cheese/
- Lot code practice, a national food inspection agency: https://inspection.canada.ca/en/food-safety-industry/traceability/lot-code

Plant size, shifts per site, lots per day and efficiency are the reviewers' expert estimates, not sourced figures.
