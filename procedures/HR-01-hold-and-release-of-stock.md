# HR-01 Hold and release of stock

| Field | Value |
|---|---|
| Number | HR-01 |
| Title | Hold and release of stock |
| Version | 1 |
| Status | In force |
| Owner | Quality assurance manager |
| Approver | Managing director |
| Effective date | 2026-11-17 |
| Review date | 2027-11-17 |

Synthetic document of a fictional dairy cooperative, written for a case study. No real company, brand or person.

## 1. Purpose and scope

This document says how the dairy holds stock that may be unsafe, and who may release it. A hold keeps stock inside the dairy: it is the first and smallest action of an incident (RP-01 §3.1). It covers the stock in the dairy's own cold store and the proposals made to a person at an alarm. Stock that has already left the dairy is covered by withdrawal and recall (RP-01 §3.2 and RP-01 §3.3). Where a section says "In the twin", it says what the software does and does not check; the sentences before it are the company rule.

## 2. What a hold is

### 2.1 Own stock is held at once

When a case opens, the rule works out the list of lots (affected, uncertain and suspect; SC-01 §5). Each lot of the list that still has packs in the dairy's own cold store is held at once, without waiting for a person. In the twin, the refresh of the case does this: one record per lot, set by the "automatic quality rule", with the stock type changed from "unrestricted" to "quality hold", covering the pallets of that lot that are in the cold store. A lot that joins the list later is held at the next refresh; a lot already held is not changed. Source: company rule.

### 2.2 The hold is awaiting confirmation

An automatic hold carries the reason "Calculated suspect scope; awaiting confirmation by a person". It is a hold in force from the moment it is made. The confirmation of a person makes it a decision of that person; it does not start it.

### 2.3 What the rule never does

The rule never releases a hold. When the list of lots shrinks, the holds stay. Only a person's recorded decision changes a hold into a release (HR-01 §5).

## 3. What is proposed to a person at the alarm

### 3.1 The proposals

At the alarm, and at every refresh of the case, the rule proposes the following to a person. A proposal is marked "? Proposed by rule". It is a proposal only; nothing happens until a named person decides.

| Proposal | When it is made |
|---|---|
| Confirm the hold | For each lot of the list whose hold was set by the automatic rule and has not been confirmed. |
| Block the lot | For each lot of the list that has no hold: it has left the cold store, has no stock in it, or was released by a person while still on the list. |
| Stop the line | For the line that carries the alarm machine, unless a stop is already recorded for it or for its hall. Also for a grater line that took offcuts of an affected lot and has had no verified clean since. |
| Take a new swab | For the alarm machine (EM-01 §3.3), when no follow-up swab of it is waiting for a result and no swab has been decided for this case. |

A proposal is withdrawn when it is no longer wanted (for example the line is stopped, or the lot is held).

### 3.2 Who decides, and what is recorded

A proposal is decided by a named person with a role (AP-01 §3). The decision records the action, the lot, line or machine, the name, the role and the time. A decision on a lot writes a new stock record: "hold" (confirm), "blocked" (block) or "released" (release). A stop is recorded as a production hold on the line. A swab is recorded as a new follow-up sample of the machine. Nothing is sent outside the twin. The automatic hold carries the case; a decision carries the proposal it answers, when one is given, and the target. Together the records show what was held, from when, by whom and until when, and are kept with the incident record (RP-01 §6).

### 3.3 What the twin cannot do

The twin can record a stop but not its end or a restart: a restart is a person's decision recorded outside the twin (EM-01 §3.4).

## 4. Suspect and uncertain lots wait for the evidence

### 4.1 What suspect means

A suspect lot is tied to the finding by the production records: it ran on the same machine in its window, shares a make-lot, or is named by the offcut sheet (SC-01 §5.3), but the source is not confirmed. The rule does not clear a suspect lot by itself, and a person decides on the follow-up evidence.

### 4.2 The lot stays in the cold store

A suspect lot stays in the cold store, on hold, until the next laboratory result linked to it arrives. A sample is linked to a lot when it was taken from the lot, or on a machine or line the lot ran on, within the lot's cleaning cycle (from the last verified clean of the machine before the run to the next verified clean after it). A first laboratory test that still needs its confirmation test counts as waiting. In the twin, a first test counts as waiting when its latest result is recorded at the stage "presumptive"; a first test entered at the laboratory intake at the stage "screen" does not block a release.

An uncertain lot (SC-01 §5.2) is held the same way. The rule never clears it; a person may release it under HR-01 §5.

### 4.3 A clear result only shows the way

When every follow-up swab taken since the first report on the machines and lines of a suspect lot is back negative, the twin lists the lot as a candidate for clearing, "for a person to decide". The lot stays suspect until a person clears it. Such a lot may still be refused a release while a routine sample linked to it (HR-01 §4.2) waits.

## 5. Release

### 5.1 Who releases

Company rule: a release follows the approval matrix (AP-01 §3): the QA manager releases, with the production manager as second signer.

In the twin: only a named person releases, and only that person's decision is recorded as a release. The person gives name and role; neither can be left empty. The twin records one decision with one name and role. It does not check the role against the matrix and holds no second signature; the second signature is kept with the incident record, outside the twin.

### 5.2 What the twin refuses

The twin refuses a release (or a lift-hold decision, the separate action that ends a hold) when:

- the current list of lots has the lot as affected;
- a sample linked to the lot has no full result yet (HR-01 §4.2);
- the lot has no hold to lift (this applies to the lift-hold decision, not to a release).

Any other release is accepted if the person decides it. The twin does not check by itself that the person has the evidence of HR-01 §5.3.

### 5.3 The evidence a person looks at

Before releasing, the person reads: the negative follow-up results of the machines and lines the lot ran on; the cleaning records of the machine; any product test of the lot (it supports a decision, but a negative pack test never clears a lot on its own); and the list of lots of the case, to see that the lot is not affected. The twin records the action, the lot, the name, the role and the time; the reason is written in the incident record kept outside the twin.

### 5.4 After the release

A release writes a stock record "released" with the stock type "unrestricted" for that lot. The release is recorded, but any further movement of the stock is a decision outside the twin.

### 5.5 Stock that is not released

Held stock that is not released, and stock returned by customers, is destroyed or sent to a use the QA manager approves. The quantity and the way are recorded with the incident record, outside the twin. Source: company rule.

## Change log

| Version | Date | Change |
|---|---|---|
| 1 | 2026-11-17 | First issue. |
