# Evaluation

The solution makes claims that can be measured: the trace engine's list holds the contaminated lots;
the agents advise without ever setting the list, and their advice can be checked against the truth; and
an alarm's agent work has a known price. This page measures them on the proof of concept in this
repository: the rule on 50 mock recalls (section 1), Lot Scoping and Root-Cause on the same 50 cases
(section 2) and the price of an agent run (section 3). Every result is dated.

What the numbers of sections 1 and 2 are: **the trace engine's fixed rule and two of its agents, on my
own synthetic histories, under my own stated assumptions about contamination, scored against the hidden
truth of each history.** The contamination model, the rule, the agents' instructions and the scoring are
all mine. A rule tested on a model built on the same idea will look good: these are numbers on synthetic
data from the same model, not detection rates and not field rates.

The machine-readable results:

- [`docs/twin-mock-recalls/results-rule-only.json`](twin-mock-recalls/results-rule-only.json): the rule on
  50 cases, with its summary, the assumptions of the model and one record per case (every list, every
  missed lot with the rule's reason).
- [`docs/twin-mock-recalls/results-agents.json`](twin-mock-recalls/results-agents.json) and
  [`results-agents.csv`](twin-mock-recalls/results-agents.csv): Lot Scoping and Root-Cause on the same 50
  cases, with the summary and one row per agent run (100), including the titles of every kept finding.

## 1. The mock recalls, rule only

### What a mock recall is

One history of the plant in which a contamination with a hidden cause really happened, played through
the same API and rule as the twin, with no screen and no person, then compared with the truth.

1. The plant engine builds a normal history with the case's seed.
2. The contamination model (`backend/mock_recalls/contamination.py`) draws the hidden cause and decides
   the truth from the history's own records: which pack lots were contaminated, and which routine
   samples already in the history would have come back positive.
3. The runner (`backend/mock_recalls/runner.py`) creates a run at the first positive's e-mail clock and
   takes in each positive's laboratory e-mail at its own clock, advancing the plant between them. The
   rule opens a case per positive and sets the scope.
4. After each e-mail, the list ready to sign is read through `cases` and compared with the truth
   (`backend/mock_recalls/compare.py`).

The model uses the Python standard library only and shares no code with the rule, the engine or the
agents. The truth is written beside the case's folder, never inside the folder the twin is pointed at,
and the twin is given the e-mails only (the sample, "detected", one fixed sentence). **Nobody acts:** no
line is stopped, no follow-up swab is taken, no clean is ordered, and the rule's proposals stay
proposals.

### The hidden cause: every assumption

Assumptions of the model, not measured rates; the results file repeats them under `assumptions`.

| What | Value |
|---|---|
| Kind of cause | A harbourage on one product-contact machine: one of the four slicers or the grater, each equally likely |
| When it starts | Half at the end of a short clean between shifts, half at a minute of a run with no visible event; not in the first 7 or the last 10 days |
| A clean removes it | Short clean: never. Daily full clean: 10 %. Deep clean or re-clean: 70 % (it survives 30 %) |
| A lot run on the machine while it is there | Contaminated with probability 0.6 |
| Offcuts of a contaminated sliced lot | Contaminate the lot grated from them with probability 0.5 |
| A product-contact swab of the machine while it is there | Positive with probability 0.5 |
| A finished-pack sample of a contaminated lot | Positive with probability 0.2 |
| A clean lot or surface | Never positive |
| The story | Stops at the alarm: lots started after the first positive's e-mail are neither in the truth nor judged |

A cause that no routine sample sees is a recall that never starts. It is counted, and the next cause is
drawn in the same history, so that each history gives one recall to measure: the rule's numbers below
are conditional on an alarm.

### What is counted

| Number | How it is calculated |
|---|---|
| The list ready to sign | The lots the rule sets as affected or uncertain at the first positive (with every e-mail of that minute). Suspect lots are on automatic hold, are part of the scope a person signs, and are counted apart |
| Lots missed | Contaminated lots not on that list, split into those held as suspect and those the rule called clear, each with the rule's own reason |
| Recalled for nothing | Listed lots that were not contaminated, as a share of the list |
| Time to a list | Story minutes from the e-mail to the stored list, and real seconds of the intake call |
| Later positives | For each later e-mail of the same cause: whether it widened the list, by how many lots, how many of them contaminated |

### Results

The 50 cases (seeds 1 to 50) were run on 16 November 2026, five at a time on one developer machine,
three times from scratch. The cause, the truth, the positives and every list were the same in the three
runs.

**Detection.** Of the first cause drawn in each history, a routine sample raised an alarm for 29; 21
were never detected, all removed by a clean before any sample saw them. Those 21 contaminated 44 lots,
and 1,268,560 packs of those lots left the dairy. Detection says nothing about the rule: it is the
model's dice on the engine's own sampling plan. Of the 50 alarms, the first positive was a routine
contact swab in 26 cases, a check swab after a deep clean in 11, and a finished pack in 13.

**Before the alarm.** From the start of the cause to the alarm: 2.4 to 7.7 days, median 4.7. The
laboratory's e-mail came 51 to 115 hours after its sample, median 70. By then a median 6.5 contaminated
lots had been made (1 to 16), and in at least half the cases all their packs had left the dairy.

**Swab alarms (37 cases): 0 of 256 contaminated lots missed.** No lot that ran while the cause was there
was left off the list. Within this model, zero misses in 37 cases is compatible with a true rate anywhere under about 8 %; it says nothing about real plants.

**Pack alarms (13 cases): 67 of 82 contaminated lots not on the list ready to sign** (2 to 12 per case,
median 5): 55 on automatic hold as suspect, 12 called clear. At a pack alarm the rule lists the named
lot, holds the lots tied to it as suspect and proposes a follow-up swab; nothing more happens until a
swab of the machine comes back positive, and in a mock recall nobody takes the follow-up swab. Later
positives of the same cause listed 61 of the 67, between 0.1 and 96.4 hours after the alarm (median
23.8 per case): routine or check swabs of the machine, or a second pack, sampled before the alarm and
reported after it. The other 6 lots, in 2 cases, were never listed: no later positive existed. In 5 of
the 13 cases a clean had already removed the cause when the pack's report arrived, so a follow-up swab
then would have found nothing.

**The known failure mode: 12 lots called clear, in 3 of the 13 pack alarms** (7, 3 and 2 lots). The
positive pack was grated cheese and the cause sat on the slicer that fed the grater. The rule's window is
on the grater: it looks at the grater and at the sliced lots that the pack's own offcut sheet names, not
forward on the slicer that fed it. The slicer's other lots are clear, with the reason "no shared slicer,
make-lot or recorded offcuts with the positive lot", and are not held. A later swab of the slicer listed
all 12: in the three cases, 71.9, 23.4 and 24.5 hours after the alarm.

**The miss the rule is most exposed to did not occur.** The window opens at the last verified deep
clean; a cause that survives a deep clean whose check swabs all come back negative would escape it. That
situation arose once in the 50 cases and held no contaminated lot, so the 50 cases cannot say how often
it would happen.

**The lists are wide.** Swab alarms: lists of 12 to 46 lots (median 24); per case, a median 69 % of the
listed lots were not contaminated (31 % to 93 %); pooled, 654 of 910. The window opened a median 6.4 days
before the alarm (5.7 to 11.3), while the cause had started a median 4.8 days before (3.0 to 6.8). Of the
654 lots listed for nothing, 188 ran on the same machine before the cause started, 140 ran while it was
there and were left clean by the model's dice, 37 ran after a clean had removed it, and 289 were grated
lots (130 made before the cause, 159 since). Two pack alarms gave lists of 275 and 171 lots: a grated
positive pack with no offcut sheet, where the equipment master records no keeping time for offcuts, so
the rule lists as uncertain every lot sliced on the feeding lines before that pack (444 lots, 2 of them
contaminated).

**Time to a list.** 0 story minutes, by construction: the rule runs inside the call that takes the
e-mail in, and the story clock does not move during a call. Calculation: median 0.6 s (0.24 to 1.99) in
the first of the three runs, the quietest. The results file keeps the seconds of the third run, taken
while the machine was busy with other work: median 0.73 s (0.25 to 10.7). The seconds cover the whole
intake call: registering the result, the scope, the trace, the own-stock holds and the proposals.

**Later positives.** 85 later positives in 41 cases. After a swab alarm (64 of them), none widened the
list. After a pack alarm, 13 of 21 widened it, in 11 cases, adding 204 lots of which 61 were
contaminated.

### What these numbers cannot show

- **How the rule would do in a dairy.** The model's only way to contaminate a lot is contact with one
  machine, and the rule's main idea is a window on one machine. A cause in a drain, in the milk of one
  make-lot, or carried by a person is not in the model.
- **Whether the detection numbers are realistic.** 29 of 50 follows from the assumed probabilities on
  this sampling plan; no source was used for any of them.
- **What a person or an agent adds.** Nobody acts after the alarm: the pack-alarm numbers are the rule
  left alone, not the twin with its follow-up swab, its confirmations and its agents.
- **How much time or product is saved against a manual recall.** No comparison is made.
- **Anything after the alarm.** 126 contaminated lots were made after the alarm because nobody stopped
  the line; they are counted, not judged.
- **Customers and consumers.** Lots and packs only; the trace to pallets and customers is checked by the
  demo path (`tests/twin/demo/demo_path_expected.json`), not here.
- **Variety.** The 50 histories share the plant, the cleaning calendar and the sampling plan; the 13
  pack alarms are only 13.

## 2. The agents on the 50 cases

### Method

For each seed 1 to 50, none left out, `backend/mock_recalls_agents/run.py`:

1. builds the history and draws the hidden cause with the mock-recall runner: same seeds, same dice,
   same lists at the alarm as above;
2. starts a private twin server on that history, with a runs folder of its own;
3. creates a run at the first positive's e-mail clock and takes in that minute's e-mails, the same calls
   the helper page makes. The agents work on the list ready to sign, at the alarm, with nobody acting;
4. runs Lot Scoping, then Root-Cause, once each, through the real Supervisor
   (`python -m agents.twin_agents.supervisor`). No prompt and no check was tuned for this. Each record is
   saved whole: the prompt, every tool call and its answer, the raw answer, the kept findings, the
   refusals;
5. only then reads the truth and scores the saved records (`backend/mock_recalls_agents/scores.py`).
   Each row says whether the truth file's marker appears anywhere in the record: it must not, and it
   never did.

The 100 runs used one model deployment (named in the results file) on 18 November 2026, two cases at a
time on one shared developer machine.

### Results

| | Lot Scoping (50 runs) | Root-Cause (50 runs) |
|---|---|---|
| Completed / failed / retried | 50 / 0 / 0 | 50 / 0 / 0 |
| Seconds, median (lowest to highest) | 154 (86 to 294) | 115 (57 to 196) |
| Input tokens, median (lowest to highest) | 124,611 (33,964 to 315,812) | 78,276 (37,174 to 164,539) |
| Output tokens, median | 12,196 | 9,182 |
| Readings (tool calls), median (lowest to highest) | 8.5 (6 to 14) | 7 (6 to 15) |
| Kept by the Supervisor, of the findings or hypotheses in the raw answers | 221 of 238 | 62 of 64 |
| Records that hold the truth's marker | 0 | 0 |

All 100 runs together: 13,756 s, 10.9 million input tokens and 1.07 million output tokens.

**Lot Scoping against the truth.** It challenges the rule's list; it never sets it. A lot counts as
named when it is in a kept finding's `lots`, whatever the finding says of it.

- Swab alarms (37): the rule missed none of the 256 contaminated lots. Lot Scoping named 41 lots off the
  list, in 12 cases, none of them contaminated, and kept 38 proposals to change an assumption, most of
  them about where the window starts.
- Pack alarms (13): of the rule's 67 misses it named 14, in 8 of the 13 cases, all among the lots the
  rule already held as suspect; it named **0 of the 12 the rule called clear**. It also named 65 lots off
  the list that were not contaminated, in 11 cases. In one case a single finding lists all 24 held
  suspects: it reads the rule's own hold back to the reader, and is not a discovery.

**Root-Cause against the truth.** The hidden cause is always a harbourage on one machine, and no record
shows it: only the positives and the timing of the cleans do. So what can be scored is the machine.

- Its first kept hypothesis names the cause's machine in 22 of 37 swab cases and 7 of 13 pack cases. A
  swab alarm names the machine itself, so the first figure comes almost for free.
- It names the machine together with a harbourage word (harbour, niche, biofilm, persist and the like)
  first in 9 of 37 and 3 of 13: a keyword test, chosen by the scorer after the pilot, not a reading of
  meaning.
- In the 3 pack cases whose cause sat on the slicer feeding the grater, it named that slicer 0 times.
- It kept no hypothesis in 7 of 50 runs, a valid answer under its instructions.

**What it means for the design.** On these cases Lot Scoping gives no ground to let an agent change the
list: it named none of the lots the rule called clear, and it named lots off the list that were not
contaminated. Nothing in the twin lets an agent change the list.

**Limits.** One model, one run per case, one machine: whether a second run of the same case says the same
is not measured. The 37 swab alarms gave the agents nothing to find. The Supervisor checks quotes, ids,
times and numbers against the tool answers, not whether a finding is right in substance. The scoring was
adjusted once after the pilot (seeds 1 to 3), before the full run was scored: it now counts only the
deep cleans the cause survived, and it gained the stricter harbourage rank. No prompt or check of the
agents was changed.

## 3. The price of an agent run

**List price.** The deployment's model is `gpt-6-luna` (version 2026-09-22, Global Standard, Sweden
Central). Its list price per million tokens was read on 21 November 2026 from the Azure Retail Prices
API (`https://prices.azure.com/api/retail/prices`, product "Azure OpenAI GPT6", the short-context Global
Standard meters, effective 1 September 2026), with the same figures on the
[Azure OpenAI pricing page](https://azure.microsoft.com/en-us/pricing/details/azure-openai/) (row "GPT-6
Luna (short context) Global"): input $0.10 (€0.0898), cached input $0.01, cache writes (30 minutes)
$0.125 (€0.1122), output $0.50 (€0.4489). The euro figures are Azure's own euro list prices. Short
context applies to every call: it ends at 272,000 input tokens per request.

**Tokens.** Measured, from every Foundry run in the ledgers and run records of one developer machine,
16 to 21 November 2026, duplicates removed: 111 runs with tokens. Price = input tokens × $0.10 + output
tokens × $0.50 per million. The ceiling bills every input token as a cache write ($0.125).

| Agent run | Runs | Input tokens, lowest / median / highest | Output tokens, median | USD per run, lowest / median / highest | EUR per run, median | USD ceiling, highest |
|---|---|---|---|---|---|---|
| Quality Signal (one e-mail) | 24 | 5,933 / 12,360 / 12,565 | 294 | 0.0009 / 0.0014 / 0.0014 | 0.0012 | 0.0017 |
| Regulatory Notification | 25 | 23,536 / 37,989 / 72,501 | 2,491 | 0.0033 / 0.0050 / 0.0125 | 0.0045 | 0.0143 |
| Lot Scoping | 21 | 44,139 / 112,781 / 493,155 | 11,586 | 0.0099 / 0.0180 / 0.0569 | 0.0162 | 0.0693 |
| Root-Cause | 16 | 42,046 / 79,694 / 164,850 | 6,891 | 0.0062 / 0.0111 / 0.0215 | 0.0100 | 0.0256 |
| Recall Coordination | 11 | 30,757 / 46,442 / 90,020 | 4,467 | 0.0046 / 0.0068 / 0.0129 | 0.0061 | 0.0151 |
| **One alarm**: the e-mail check, the first notice, Lot Scoping, Root-Cause, then the notices and the instructions after a signature (6 runs, 7 when two e-mails were read) | 11 chains | 225,960 / 390,149 / 628,088 | 31,712 | **0.036 / 0.053 / 0.083** | **0.048** | 0.099 |
| Chat, one question (optional, not part of the alarm) | 14 | 9,404 / 261,370 / 437,329 | 3,534 | 0.0012 / 0.0279 / 0.0458 | 0.0250 | 0.0568 |

- The alarm row adds up the runs of each ledger that holds a whole chain: 11 chains. One of them has a
  failed Recall Coordination run, counted because its tokens are billed. All 111 runs together: 10.48
  million input tokens, 0.58 million output tokens, $1.34.
- Cross-check on a public file: the tokens of the 100 mock-recall runs in
  [`results-agents.csv`](twin-mock-recalls/results-agents.csv) give $0.020 per Lot Scoping run and $0.012
  per Root-Cause run on average.
- The run records behind the table stay on that machine; only the 100 mock-recall runs are published.

**Limits.** List price, before tax, not a contract or discounted price and not a billed amount. One
model, synthetic histories and two cases: alarm A (`S-26-1159`) in 82 of the 87 case runs and in 10 of
the 11 chains, `S-26-1179` in the other. The records keep input and output tokens per run, not the cached
and written parts: cache reads lower the input part, and cache writes raise it by at most 25 % (the
ceiling column). Output tokens are taken as the runtime reports them, reasoning included (assumed). Not
counted: the Foundry resource and project (assumed free while idle) and the machine that runs the twin.
**The lot list itself calls no model.**

## 4. Reproduce

The rule on the 50 cases, no model. The batch folder must be under `tests/_out/`; each case keeps its own
history and run there, which takes several gigabytes of disk for the 50:

```powershell
python -B -m backend.mock_recalls.run --seeds 1-50 --jobs 5 --out tests/_out/mock/batch --publish docs/twin-mock-recalls/results-rule-only.json
python -B tests/run_all.py mockrecalls
```

- Each seed runs in its own process with its own data and runs folders inside the batch folder; nothing
  is written to `data/twin/` or `data/runs/`.
- A case whose result file exists is not run again; `--redo-failed` takes the incomplete ones again.
- The batch folder also receives `results.csv`, `summary.json`, `summary.md`, `results/`, `truth/` and
  `logs/`.

The agents on the 50 cases. They need a model (README, [Run the agents](../README.md#run-the-agents));
the private servers use ports from 8921:

```powershell
python -B -m backend.mock_recalls_agents.run --seeds 1-50 --jobs 2 --port-base 8921 --work <a folder outside the repository> --publish docs/twin-mock-recalls/results-agents.json
python -B -m backend.mock_recalls_agents.run --score-only --seeds 1-50 --work <the same folder> --publish docs/twin-mock-recalls/results-agents.json
```

The second command scores the saved records again, with no model. The scoring itself is tested with
fixed records and no model: `tests/twin/mock/test_mock_recalls_agents.py`, in group `mockrecalls`.

The price: recompute the cross-check from `results-agents.csv` (columns `agent`, `tokens_in`,
`tokens_out`) with the list prices above.
