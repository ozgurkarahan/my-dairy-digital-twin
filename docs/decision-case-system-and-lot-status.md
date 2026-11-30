# Decision: the recall case system and how a lot is labelled

> Superseded in part on 15 November 2026: point 2 of "Open points at the time" is settled. No repair touched slicer 3. The records give one lead: the cleaning of slicer 3 before the Day 0 start was cut short. It is a lead, not a proof, and it does not narrow the scope ([the likely cause of alarm A](decision-slicer-3-likely-cause.md)). Point 1 was fixed the same day ([quantities made coherent](decision-coherent-quantities.md)).

Decided on 15 November 2026, after I asked for a domain expert's review of what should go into the records after a scope is signed, and how. Every figure is synthetic.

Sources: three research notes written the same day (not published), each with its own list of what could not be verified:

- quality systems, standards, the Danish recall guidance, the life of a recall case;
- how real ERP, warehouse, production, lab and transport systems label a lot; GS1 status words;
- the records specification compared with real systems, with a ranked change list.

## The two gaps

1. Nothing in the records said what happens to a lot after the scope is signed. Only hold and release of stock in our cold store were recorded.
2. A recall is run as a case in a quality system. The twin had seven systems and none was that.

## What real plants do

- **No real system has a "recalled" status on the lot.** The research found none in SAP, Dynamics 365, Infor M3 or the warehouse systems checked. What exists:
  - a **batch status** in the ERP with two values, unrestricted and restricted;
  - **stock types** as quantities (unrestricted, quality inspection, blocked, blocked returns), changed by stock movements (in SAP: 344 to blocked, 343 back);
  - the **decision** (hold, withdraw, recall, release), recorded in the recall case of the quality system, with who signed and when;
  - for delivered product, **what the dairy sent and what came back**: notice sent, receipt acknowledged, quantity the customer reports on hand.
- The label a person sees ("recalled, 3 of 4 customers acknowledged") is **worked out on demand** from those records.
- An everyday finding (a drain) is a **non-conformance** with an action and a check. It is not a recall case, but a case can link to one.
- In Denmark the dairy informs the food authority through its contact form and the duty phone out of hours. There is no fixed recall form. The authority, not the dairy, files the EU alert.

## Decisions

### 1. The rule: store decisions, never calculated answers

This replaces "no scope label in the database".

- A decision is a record of a person's act: who signed, when, which lots, which action, on which evidence. The case system writes it at the signature time, never before.
- A decision names only the lots it acts on, with an action from a fixed list: `hold`, `withdraw`, `recall`, `release`. No row says clear, uncertain, suspect or affected.
- The lot list is copied from the simulator's signed scope. The records generator does not work out a scope.
- Asked "as of" a time before the signature, the records show no decision. Any later test of an agent runs before the first signature of its alarm.
- What an agent proposes stays outside the database. Only what a person signed becomes a record.

### 2. A quality system as a new source (`qms_`)

Shaped like the quality notification of SAP (header, items, causes, tasks, activities) and the neutral model of the research.

- **Cases:** recall cases, with status over time (open, contained, notified, closed).
- **Decisions and their lots:** versioned; each lot with its action and a reference to the record that is its basis (a cleaning record, an offcut sheet, a lab report).
- **Actions:** containment, correction, corrective, preventive; each can be verified by a swab or a clean.
- **Notices:** to the food authority and to each customer, with the version sent and the channel.
- **Replies:** what the dairy receives from a customer: receipt acknowledged, and the quantity the customer reports on hand. Nothing beyond that (the twin stays on the dairy's side; returns and destruction are a later step).
- **Non-conformances:** the three routine drain findings, each closed by its clean re-swab.

### 3. Lot status in the ERP, the real way

- A batch master, and a batch status row (unrestricted, restricted) at each change. A recall sets the batch to restricted at the signature.
- Holds and releases become stock movements with their movement type and a material document number, linked to the case and the decision.
- Delivered product: one line per delivery line in the recall case, with status rows over time (notified, acknowledged, stock reported).
- The query layer shows a **computed status line** for a lot at any time, built from these records.

### 4. Other real structures added now (no existing name or value changes)

- A transport system (`tms_`): trips, stops, proof of delivery, trailer temperature log. Shows the truck still on the road at the alarm.
- The 18-digit pallet code (SSCC) on pallets; a material master; material, unit, cases and kilograms on delivery lines.
- Customer master with sold-to and ship-to location numbers and recall contacts by role (no names).
- Milk collection: metered litres and temperature per farm, sample id, intake test.
- An equipment master; lab submission details.

### 5. Not done then

- Renaming existing ids to real formats: skipped. Real formats go in new columns, so the pages and the map data keep working.
- Returns, scrap and destruction; brining and ripening; ingredient and packaging lots; label checks; complaints; cleaning steps: later.

## Open points at the time

1. **Quantities did not add up.** Lot L263053A was 4,914 kg of packs made from 3,830 kg of cheese. Fixing it could change make-lot kilograms in the simulator data.
2. **Slicer 3 on Day 0.** The map page's likely-cause panel named a repair and a cut-short clean on slicer 3. The simulator and the records said no repair touched a slicer. One of the two had to change. If the repair stayed in the story, the daily cleans and that repair should be written into the records.
