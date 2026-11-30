# TR-01 Traceability test and mock recall

| Field | Value |
|---|---|
| Number | TR-01 |
| Title | Traceability test and mock recall |
| Version | 1 |
| Status | In force |
| Owner | Quality assurance manager |
| Approver | Managing director |
| Effective date | 2026-11-17 |
| Review date | 2027-11-17 |

Synthetic document of a fictional dairy cooperative, written for a case study. No real company, brand or person.

## 1. Purpose and scope

A mock recall is a timed practice run of a withdrawal or recall, made on a real product lot as if a problem had been found in it. It shows whether the dairy can trace a lot forwards to its customers and backwards to its milk, quickly and completely, before a real incident asks it to. It covers all finished products. The real steps are in RP-01 §4. Source: company rule.

## 2. How often

At least once a year, and again after a major change to the plant, the records or RP-01. Customer certification schemes ask for a written recall procedure and a yearly test; this document is the dairy's answer to the second. The date of each run is entered in the plan of the QA manager.

## 3. How a run is made

### 3.1 Choosing the lot

The QA manager picks a finished lot and does not announce the run in advance. The pretended problem names the lot, as a laboratory result or a customer complaint would, in one sentence.

### 3.2 The timed run

The clock starts when the QA manager hands over the sentence. The team follows RP-01 §4.2 to RP-01 §4.6 with its roles (IM-01 §2). Own stock is found and held, the lots that stand or fall together are listed, and the customers who received them are named. No real notice is sent: all notices are drafts.

### 3.3 Stopping the run

The clock stops when the person who signs the scope has a list of lots and a list of customers. The QA manager notes the time and then reads the quantities of the produced, held, shipped and returned stock for the same lots.

## 4. What it measures

| Measure | How it is read |
|---|---|
| Time to a list of lots | Minutes from the start of the clock to the signed list of lots |
| Share of the lots found | Lots found by the team, divided by the lots the QA manager knows to be involved |
| Share of the quantity accounted for (the mass balance) | Quantity held, shipped and returned, divided by the quantity produced, for the same lots; the rest must be explained |

This document sets no pass mark: it says what is measured, and the gaps found are closed as in TR-01 §6.

## 5. Who takes part

The QA manager leads and keeps time. The production manager, the logistics lead and the laboratory technician take part with the roles of IM-01 §2. The managing director is told the result. The communications lead takes part when the pretended problem would lead to a recall.

## 6. What is recorded and reviewed

The record holds the date, the lot, the pretended problem, the three measures, the gaps found and who is to close each one. The QA manager reviews it with the team, closes the gaps, and the managing director signs the review. The contact sheet of IM-01 §5 is checked at the same time. Records are kept with the incident log (RP-01 §6).

## 7. What the twin's 50 mock recalls measured

The twin, the software model of this dairy, ran 50 mock recalls on synthetic histories, with the rule alone: in a mock recall no person and no agent acts. Every figure below is the rule on synthetic histories under stated assumptions, not a field rate. The source is `docs/twin-mock-recalls.md`.

- Of 50 hidden causes, a routine sample raised an alarm for **29**; **21 never** did; those 21 contaminated 44 lots, and 1.27 million packs of them left the dairy. Whether a sample finds the cause is drawn at random in the model (a swab finds it one time in two, a pack sample one in five), so it says nothing about the rule.
- When the alarm is a swab of the machine, the rule's list held every contaminated lot: **37** of the 50 recalls, **0 of 256** contaminated lots missed.
- When the alarm is a finished pack, the rule lists the named lot as affected and holds the lots tied to it as suspect until a swab of the machine: **13** of the 50 recalls, **67 of 82** contaminated lots not listed as affected or uncertain (median 5 per case, 2 to 12), of which 55 were held as suspect and **12 called clear**; a later result reported as detected listed 61 of them 0.1 to 96 hours later (median 24) and **6 never**, because in a mock recall nobody takes the follow-up swab.
- The lists are wide: for swab alarms, lists of 12 to 46 lots (median 24) with a **median 69% not contaminated** (middle half 58% to 81%, range 31% to 93%); two pack alarms gave lists of 171 and 275 lots.
- The list is ready the minute the laboratory's e-mail arrives: **0 story minutes** and **0.6 s** of calculation (0.2 to 2.0 s). The time is lost before: a median **4.7 days** from the cause to the alarm (2.4 to 7.7), about 70 hours of it in the laboratory. The 0 minutes is by construction for the rule alone, and the seconds are one laptop's.

A real mock recall under this document measures people, records and stock. These figures measure only the rule.

## 8. Sources

- Regulation (EC) No 178/2002, Article 19, and VEJ 9078 §16 and §17: the duties the run rehearses (they do not require the run).
- Company rule, for the yearly run, the measures and the review.
- `docs/twin-mock-recalls.md`, for the figures of TR-01 §7.

## Change log

| Version | Date | Change |
|---|---|---|
| 1 | 2026-11-17 | First issue. |
