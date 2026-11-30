# SC-01 Defining the scope of affected lots

| Field | Value |
|---|---|
| Number | SC-01 |
| Title | Defining the scope of affected lots |
| Version | 2 |
| Status | In force |
| Owner | Quality assurance manager |
| Approver | Managing director |
| Effective date | 2026-11-21 |
| Review date | 2027-11-17 |

Synthetic document of a fictional dairy cooperative, written for a case study. No real company, brand or person.

## 1. Purpose and scope

The rule that sets the list of lots after a Listeria alarm is a fixed calculation in the twin (`scope` in `backend/twin/twin_rules.py`). It works only from records visible at the moment of the read, and the authority may ask the dairy to go further back than its list. Source: VEJ 9078 §16 (delimit the lots); the detail is company rule.

The core is what the trade calls a clean break: the lots made on a machine between two verified cleans stand or fall together. A lot is the quantity of product made together under one number.

## 2. The two kinds of alarm

### 2.1 A swab of a machine surface

A swab is a wipe of a surface sent to the laboratory. It is an alarm when Listeria is reported as detected (in the result or in the Listeria spp. field) and the surface touches product. The window is set on the swabbed machine and starts from the last verified clean completed before the sample was taken.

### 2.2 A finished pack

A finished pack reported as detected is always an alarm. The window is set on the machines the named lot ran on and starts from the last verified clean completed before that lot's run started.

### 2.3 What touches product

A swab touches product when its zone is 1 (a surface that touches the cheese), or when the machine is a slicer or the grater in the equipment master and the site is not one of the four that do not touch product (frame, control panel, underside of infeed belt, motor housing). A missing zone on such a machine counts as contact. A swab reported as detected elsewhere is a "finding", not an alarm, and gets an empty scope.

## 3. A verified clean

### 3.1 What the rule tests

A clean is verified only when all of these hold:

- it is a deep clean (the machine taken apart), completed and signed, with its cleaning steps present and all signed;
- its pre-start checks pass and cover both the visual check and the surface hygiene test;
- its check swabs were taken at or after the end of the clean and are exact negatives: the result and the Listeria spp. field both "not detected", a missing field not being read as negative; the rule tests no other time condition on them;
- every required site has a negative check swab: blade, infeed belt and outfeed chute for a slicer; drum, infeed belt and outfeed chute for the grater.

### 3.2 What does not count

A clean that is not a deep clean (for example the daily clean) does not count. A clean missing any item of SC-01 §3.1 is not verified, and the window runs back to the verified clean before it.

### 3.3 Fixed at the first report

A clean counts only if it was verified when the alarm was first reported and is still verified now. The scope never shrinks by itself: where a later verified clean would narrow it, the rule lists it as a possible narrowing for a person to decide (RP-01 §4.6).

## 4. The window on a machine

### 4.1 Start

The window starts at the end of the last verified clean before the cutoff (the cutoff is the time the sample was taken, or the start of the named lot's run). A lot is in the window if its run on the machine started after that moment. With no verified clean visible, the start is open.

### 4.2 End

The window ends at the time of the read, unless a production stop of the machine's line or hall took effect at or after the first report and has not been lifted. The earliest such stop ends it.

## 5. The four words

### 5.1 Affected

A lot is affected when it ran on the alarm machine inside the window, when an offcut record names an affected lot as its source, when the grater rule of SC-01 §6 applies, or when it is the named pack and a follow-up swab of its machine reported as detected already exists (SC-01 §5.3). What is done with affected lots is set in RP-01 §3 and HR-01 §2.

### 5.2 Uncertain

A lot is uncertain when its offcut record is missing: it was made on a grated line that takes offcuts, no offcut record exists, and its run falls inside the period in which offcuts of an affected lot could have reached it. The period is bounded by the longest time offcuts are kept, when the equipment master records it. In the twin the master records no such time, so the upper bound stays open to the time of the read.

### 5.3 Suspect

Suspect is used only for a pack alarm. While no follow-up swab of its machine reported as detected exists since the first report, every lot the records tie to the named lot is suspect: lots in the machine window, lots cut from the same make-lot (the batch of cheese a pack lot is sliced from), and the sources named by its offcut sheet. The named lot is affected. The source of the contamination is not confirmed.

Once such a swab exists on the machine, the tied lots in the machine window become affected; a lot tied only by a make-lot or an offcut sheet, outside the machine window, stays suspect. A suspect lot stays suspect until a person clears it. The rule only lists as candidates for clearing (HR-01 §4.3) those suspect lots for which every follow-up swab taken since the first report on their machines and lines is reported as not detected.

### 5.4 Clear

Every other lot is clear: no shared machine window, make-lot or offcut record ties it to the alarm.

A lot made on the alarm machine **before** the window, that is before its last verified deep clean, is clear by the records but not cleared by evidence: the last verified clean is where the assessment starts, not a proof that earlier lots are safe, because a negative swab can be false and contamination can predate it. Such a lot is shown as "under review by the QA manager". The rule does not hold it or list it in the signature; the QA manager decides whether the evidence (typing, earlier results of the hall, a complaint, an official finding) calls for going further back, and the authority may ask for it (SC-01 §1). In the twin these lots are listed in `under_review` and counted with the clear lots. Source: company rule, after the lab-testing research (exposure window as a recorded judgement).

## 6. Offcuts and product carried to another line

Offcuts are trimmings of cheese fed to another line, the grater. Where an offcut record names an affected lot, the lot made from it is affected, and so on from lot to lot. Offcuts of an affected lot contaminate the grater: every lot grated on it from then until its next verified clean is affected. If that clean was verified only after the first report, the window ends when its verification became known. For a grated pack reported as detected, with no offcut sheet, lots on its feeding lines in the period its offcuts could come from are uncertain.

## 7. Records read, and what the rule does not do

### 7.1 Records read

The rule reads laboratory results (latest version of each sample), cleaning sheets with their pre-start checks and check swabs, production runs, the equipment master, offcut and make-lot links, production holds, and follow-up samples.

### 7.2 What it does not do

It does not look at milk before pasteurisation, silos, tankers or farms for a finding made after pasteurisation. The scope calculation only lists lots: it does not release, hold or recall anything. Own stock of the listed lots is then held at once by the twin's case refresh (HR-01 §2.1); every other step is a person's decision (RP-01 §4.6).

## 8. Worked examples

A swab of a product-contact surface of a slicer, taken during production: the lots made on that machine between the last verified clean and the next are affected, and lots that may have taken its offcuts are uncertain.

A finished pack reported as detected: that lot is affected, and the lots tied to it through the machines it ran on are suspect until follow-up results arrive.

## Change log

| Version | Date | Change |
|---|---|---|
| 1 | 2026-11-17 | First issue. |
| 2 | 2026-11-21 | Section 5.4: lots made on the alarm machine before the window are clear by the records but under review by the QA manager, not cleared by evidence (#178). |
