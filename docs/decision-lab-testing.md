# Decision: how lab testing works in the twin

> Superseded in part on 15 November 2026: the known gap "the guided tour texts are still the old story" is closed: the guided tours of the two plant pages now follow this note.

Decided on 14 November 2026, after I asked for a realistic, expert view of lab testing and for the simulator to be fixed where real practice differs. Applied to the simulator the same day (data version 10, then version 11 for alarm C's first scope, see section 5). The records specification (section 9), the records generator and the query layer were brought in line the same day; their checks pass.

I reviewed it on 15 November 2026 and said yes to five points: an outside accredited lab, with our quality team taking the samples; a swab result in 48 hours and a confirmed result two to four days later; the routine plan; what a verified clean is; after an alarm, a scope from the production records within the hour, new swabs, and uncertain stock held until they are back. Left open, not decided: whether the lab phones a positive result (the simulator shows portal and e-mail only), and whether lots wait for results (they do not). Every figure is synthetic.

Sources: two research notes written the same day (not published), one on routine lab testing practice and one on the scope after a positive. Several primary texts could not be opened directly (each note lists them), so the rates below are an expert judgement, not a rule. EU law requires sampling of the processing areas and sets no frequency.

## The question

When an alarm comes, how do we know the other lots are not involved?

**The honest answer: nobody is ever sure. A plant builds a case from four kinds of evidence, and the strongest is not the lab result.**

| Evidence | What it shows | How strong |
|---|---|---|
| 1. Production records | Which lots ran on the positive machine since its last verified deep clean, and which lots took their offcuts. Everything else did not touch it | The basis of the scope. Available in minutes |
| 2. Nothing shared | No shared machine, tool, repair or rework between the positive line and the other lines | From records. Strong when the records are complete |
| 3. Swabs of the other machines | Recent routine swabs negative, then new swabs taken at the alarm, also negative | Good, for that machine at that time. The new swabs take two days |
| 4. Product tests | A tested pack was negative | Weak. Five negative packs miss a 1% contamination 95 times out of 100 |

So the scope is drawn in two steps:

1. **Scope from records, within the hour.** Lots on the positive machine from its last verified deep clean to the stop, plus the lots that took their offcuts.
2. **Confirmation from the lab, two days later.** New swabs of the other machines and of the shared points of the hall are taken at the alarm. Until they come back negative, the other lots of the hall that are still in our cold store stay on hold.

## Decisions

### 1. The routine programme

| | Before (my first assumption) | Now |
|---|---|---|
| Swabs on surfaces that touch the cheese | Blade of each slicer once a week | Each slicer and the grater on two days a week, three sites each time (blade, infeed belt, outfeed chute), with a sponge |
| When | Any time in the run | At least three hours into the run |
| Swabs near the lines, floors and drains | None | About ten a week next to the lines, about eight a week on floors and drains |
| What the lab reports | *Listeria monocytogenes* | *Listeria* (any species) and *Listeria monocytogenes* in one test. Any *Listeria* on a surface that touches the cheese is followed up |
| Swab result time | 24 hours | 48 hours (rapid screen after a day of enrichment, plus transport) |
| Product test | One pack per line per day | Unchanged: one pack per line per day, read as a rolling check on the line, **not** as a test that clears a lot. Result in 48 hours |
| Confirmed result | Two days after the first | Unchanged (two to four more days is the real range) |
| Who analyses | Contract accredited lab | Unchanged |
| Tested lots held until the result | Not stated | **Not held.** Lots ship the next morning as today. There is no legal duty to hold, and the problem to solve is product that has already left |

### 2. What "verified cleaning" means

Before: a full clean followed by one negative swab taken right after it. Guidance warns that a swab straight after cleaning gives false comfort.

Now: the weekly **deep clean** of a slicer (taken apart), checked before the start (visual and a hygiene test of the surface), and then the three-site swab taken at least three hours into the **first run after it**, all negative. The clean counts as verified when that result arrives.

The four verified cleans of the simulator week keep their days. The scope window of alarm A does not move.

### 3. After an alarm

- **Alarm A (swab positive on slicer 3).** The scope from records stays: 32 lots recalled, 68 clear. New: swabs of slicer 4, the grater and the shared points of hall B are taken at the alarm. The two line 4 lots held in the cold store are released when those swabs come back negative (two days later), not 35 minutes after the alarm.
- **Alarm C (a pack of one lot positive).** The lot is unsafe as a whole from the first minute. The follow-up swabs of the hall A machines take 48 hours, not 24, so the second scope is signed on Day +4, not Day +3.
- **Lots held in our cold store** that the scope calls uncertain can be tested with a large sample (30 packs a lot) before a decision. Recorded as an option; not built.
- **Typing of the bacteria** (whole genome sequencing) takes a week or more and is outside the simulator week. Recorded as a later step; not built.

### 4. What does not change

100 lots in the story; alarm A 32 recalled (16 + 16) and 68 clear; alarm C 8 recalled and 92 clear; lots, trucks, pallets and deliveries.

### 5. Alarm C: first scope from the records (approved 14 November 2026)

**Why the whole hall is wrong, in both directions.** It is too wide: hall A has lines that share nothing with the positive lot (another slicer, another make-lot, no offcuts), and 32 of the 39 suspect lots were of that kind. It is also too narrow: a lot sliced in hall B from the same make-lot as the positive lot would be missed, because the rule looks only at the hall. A real plant starts from the production records of the positive lot, not from a building.

**The new rule.** The first scope is signed at the same time as before (35 minutes after the alarm). The named lot is affected. Every other lot that the records tie to it is suspect: (a) lots that ran on the same slicer since its last verified deep clean, and lots that took their offcuts (the same set that the second scope marks affected, minus the named lot); (b) lots that share a make-lot with the named lot, on any line or hall. Everything else is clear by the records. The make-lot rule is general. With the current data it adds no lot, because make-lots are per line and shift.

**The hold does not change.** All hall A stock in our cold store is held at the alarm. Lots that the records clear stay held until the follow-up swabs of the hall A machines are back, and they are released at the second signature (Day +4 15:35). Alarm A has worked this way since version 10. Hall A still stops packing.

**Numbers.**

| | Before (version 10) | After (version 11) |
|---|---|---|
| First scope | 1 affected, 39 suspect, 60 clear | 1 affected, 7 suspect, 92 clear |
| Lots in the first customer notice | 40 | 8 |
| Second scope | 8 affected, 92 clear | unchanged |
| Final counts, trucks, pallets, lots, events | | unchanged |

The 7 suspect lots become affected when the swab shows slicer 1 positive. The data version is 11. Check 18 of `deck/sim/gen_sim.py` compares against a saved copy of the data from before the change.

## What changed in the simulator (version 10, tested)

| | Version 9 | Version 10 |
|---|---|---|
| Alarm A: scope signed | Day +2 15:35 | Unchanged |
| Alarm A: new swabs of slicer 4, the grater and shared points of hall B | None | Taken at the alarm; back negative Day +4 15:00 |
| Alarm A: the two held line 4 lots released | Day +2 15:35, ship Day +3 | Day +4 15:35, ship Day +5 |
| Alarm C: follow-up swab result | Day +3 15:00 | Day +4 15:00 |
| Alarm C: second scope signed | Day +3 15:35 | Day +4 15:35 |
| Counts of both alarms | | Unchanged |

Ten trucks changed in alarm A and twelve in alarm C (the released lots ship two days, or one day, later); pallet numbers after them moved, by the same rule. Tested: `python deck/sim/gen_sim.py --check`, and the two plant pages' own checks (`?test=sim`) at 1280 x 720 and 1270 x 790 (the pages are not published).

Known gaps: the caption line of the page stops three hours after the last signature, so alarm A's Day +4 markers show in the event log but not in the caption. The guided tour texts are still the old story.

## Files touched

- `deck/sim/assumptions.json`: swab result 48 hours; notes of the verified cleans.
- `deck/sim/gen_sim.py`: alarm A gets a second moment (swabs of the other machines back, held line 4 lots released); alarm C's second signature moves to Day +4. Data version 10.
- The records specification (section 9, a working note) and its worked rows; `deck/sim/gen_records.py` rates.
- Page texts that say "24 hours".
