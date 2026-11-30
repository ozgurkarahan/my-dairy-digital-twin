# Decision: mock recalls, for the numbers (stage 10)

Proposed on 15 November 2026, before anything was built. It was built with the choices proposed here (`backend/mock_recalls/`); the results are in [evaluation](evaluation.md). Every figure is synthetic.

## 1. Why

The twin on screen shows one alarm at a time, chosen by hand. It cannot say how good the rule and the agents are, because nobody knows which lots were really contaminated. A mock recall is a history with a **hidden cause**: a model decides where the contamination really was, the twin never sees it, and afterwards the twin's list is compared with the truth.

## 2. The hidden cause (proposed)

A contamination model, kept in its own file and sharing no code with the trace rule, the engine's sampling or the agents. For each mock recall it draws, with a fixed seed:

| What | Proposed choices | Why it is realistic |
|---|---|---|
| Where it starts | A slicer or a grater (product-contact), a drain or floor (not product-contact), or the product itself from one make-lot | These are the three places listeria is found in a hard-cheese packing plant |
| When it starts | After a maintenance job, after a short cleaning cycle, or with no visible event | Maintenance and shortened cleaning are the classic openings |
| How it travels | To every lot run on that machine afterwards, with a chance per lot below 100%; through offcuts to the grater; from a make-lot to all its packing lots | Contact contamination is intermittent; offcuts are the known cross-line route |
| What a cleaning does | A verified deep clean removes it in most cases and, in a stated share of cases, does not (a niche the clean does not reach) | The case of contamination that survives a cleaning is the one where a rule based on "last verified clean" misses lots |
| What the lab sees | Each sample of a contaminated lot or surface is positive with a stated chance below 100%; a clean one is never positive | Sampling does not find everything; this decides when the alarm comes |

The truth (which lots and surfaces were contaminated, from when) is written to a file outside every database the twin can read.

## 3. How a mock recall runs

1. The engine writes a normal history; the contamination model decides the truth and which routine samples come back positive.
2. The positives are sent as lab e-mails at their due time, with no person at the helper.
3. The rule opens the case, sets the scope and places the holds. If stage 7 is approved, the agents run too.
4. The run stops when a list is ready to sign. The list is compared with the truth.

No screen is involved. The same API, rule and doors are used as in the demo.

## 4. The numbers reported

| Number | Meaning |
|---|---|
| Lots missed | Contaminated lots not in the affected or uncertain groups. The number that matters most |
| Share recalled for nothing | Lots in the affected or uncertain groups that were not contaminated |
| Packs already out of the door | Contaminated packs delivered before the alarm, and before the hold |
| Time to a list ready to sign | Story time from the lab's e-mail to the first scope version |
| Tool calls and cost per case | For the agents only, once stage 7 exists |

Each number is given for the rule alone and, later, for the rule with the agents, so the agents' contribution is visible. The rule's numbers are exact and repeatable; the agents' numbers are given with their spread over repeated runs.

A comparison line is useful: **today's way**, an illustrative baseline rather than a measured figure (a wide recall by product and date, decided after about 72 hours). It shows what the twin's list saves.

## 5. The choices proposed

1. **The hidden cause**: accept the table in point 2, or change it. In particular the share of cleanings that fail to remove the contamination. I propose stating it as an assumption on the page, not presenting it as a measured rate.
2. **How many mock recalls**: I propose 50 histories with a fixed list of seeds. Each takes minutes to build, so the set runs unattended.
3. **Whether to include "today's way"** as the comparison line, and which figures define it.
4. **Whether to wait for stage 7**: the rule-only numbers can be produced now; the agents' numbers need stage 7.

## 6. Checks once built

- The contamination model imports nothing from the trace rule, and the rule imports nothing from it.
- The truth cannot be read through the API or either door.
- Rerunning the set gives the same numbers for the rule.
- At least one mock recall in the set has contamination that survives a cleaning, and the report says how many lots the rule missed in it.
