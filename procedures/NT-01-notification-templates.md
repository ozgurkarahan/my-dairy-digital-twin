# NT-01 Notification templates and fixed wording

| Field | Value |
|---|---|
| Number | NT-01 |
| Title | Notification templates and fixed wording |
| Version | 1 |
| Status | In force |
| Owner | Communications lead |
| Approver | Managing director |
| Effective date | 2026-11-17 |
| Review date | 2027-11-17 |

Synthetic document of a fictional dairy cooperative, written for a case study. No real company, brand or person.

## 1. Purpose and scope

This document holds the fixed wording of the notices of a withdrawal or recall: the words that are not written by an agent but added to a draft by code. Today the wording is a copy, character for character, of the constants in the two draft agents' code (the one for the authority, customers and consumers, and the one for customer instructions); the code is meant to read it from this document later. Until then a change here must also be made in the code. Source of each wording: company rule, except the legal duty to inform the authority and consumers (Regulation (EC) No 178/2002, Article 19; Danish guidance VEJ 9078 §17).

Each wording is one fenced block. The line just before the block, `Wording NAME:`, names it; code finds a wording by that name. A block of two lines is one wording joined by a line break. Where a wording holds a placeholder (`%s` or `%d`), the line under the block says which kind of draft it belongs to and what the placeholder stands for. A change to a wording needs a new version of this document and the approval of the approver.

## 2. How a draft is built

### 2.1 The parts of a draft

A draft has a title and a text. The text begins with "Subject: " and the agent's subject, then the agent's own words, the fixed wording of this document, and the lines for the sender; a line the agent left unchecked begins "Not checked: ". The agent writes only the subject and the body. Code checks them against the records and drops a draft whose facts are not in the records. The fixed wording is added by code after the agent's words and is never cut. A notice of NT-01 §3 to NT-01 §6 is limited to 2000 characters and its body is shortened first; a customer instruction (NT-01 §7) longer than 2000 characters is dropped, not shortened.

### 2.2 The lines for the sender

Every draft ends with the lines for the sender. They tell the person who would send the notice to whom, how and when. They come from the destinations in this document, never from an agent.

Wording `SENDER_LINE`:

```
For the sender:
To: %s. How: %s. When: %s.
```

Authority, customer and consumer drafts: the recipient, the channel and the time, as given in NT-01 §3.2, NT-01 §5.2 and NT-01 §6.2.

### 2.3 The signature line

When a person has signed the scope, a draft for the authority, a customer notice and a consumer notice carry this line after the lines for the sender.

Wording `SIGNATURE_LINE`:

```
Scope signed by %s (%s) at %s.
```

Authority update, customer and consumer drafts: the name of the signer, the role of the signer, and the time of the signature, as recorded.

### 2.4 Nothing is sent

A draft is a record. The twin has no outgoing channel: it sends no e-mail, no phone call and no press release. A person sends a notice outside the twin, after the approval of its kind (RP-01 §4.8).

## 3. First notice to the authority

### 3.1 Title words

A first notice is a draft for the authority made while no signed scope is in force (RP-01 §4.4).

Wording `TITLE_FIRST_NOTICE`:

```
Draft: First notice to the authority (Fødevarestyrelsen), case %s, no signed scope in force
```

First notice: the case number, or the words "not named" when the case is not known.

### 3.2 Destination

The authority is the Danish Veterinary and Food Administration. It is told at once, even with incomplete information; the rest follows as updates.

Wording `DEST_AUTHORITY`:

```
To: Fødevarestyrelsen, the Danish food authority. How: the contact form on the authority's website; out of office hours also its duty phone (Fødevarevagten). When: at once; do not wait for all data, send the rest as updates.
```

First notice and update to the authority: no placeholder; it is the line `SENDER_LINE` filled in.

### 3.3 The EU rapid alert line

A draft for the authority carries one more line for the sender. The alert is filed by the authority, never by the dairy.

Wording `EU_ALERT_LINE`:

```
EU rapid alert: filed by Fødevarestyrelsen, never by the dairy.
```

First notice and update to the authority: no placeholder.

### 3.4 The meaning of "suspect"

When the agent's text names suspect lots and does not already say "not yet confirmed", code adds this sentence after the text.

Wording `SUSPECT_MEANING`:

```
Suspect: lots that share the finished product's history; the rule holds them; not yet confirmed.
```

First notice and update to the authority: no placeholder.

### 3.5 What the agent writes in a first notice

That the dairy has reason to believe product may be unsafe; what was found, as the laboratory report names it; the sample (what was sampled and where, when it was taken, when the result came); the products concerned so far (name and barcode); what the dairy has done so far; and that the list of lots follows as an update. Missing facts do not delay it (VEJ 9078 §17).

## 4. Update to the authority

### 4.1 Title words

An update is a draft for the authority made while a signed scope is in force.

Wording `TITLE_UPDATE`:

```
Draft: Update to the authority (Fødevarestyrelsen), case %s, scope signed at %s on the list calculated at %s (step: %s)
```

Update to the authority: the case number, the time of the signature, the time at which the signed list was calculated, and the signed step (hold, withdrawal or recall).

### 4.2 Destination and other fixed wording

The destination, the EU rapid alert line and the meaning of "suspect" are those of NT-01 §3.2, NT-01 §3.3 and NT-01 §3.4. The signature line is NT-01 §2.3.

## 5. Customer notice

### 5.1 Title words

A customer notice is made only when the signed step is withdrawal or recall; a hold keeps the stock inside the dairy (RP-01 §3.1).

Wording `TITLE_CUSTOMER_NOTICE`:

```
Draft: notice to customer %s, GLN %s, case %s, scope signed at %s on the list calculated at %s (step: %s)
```

Customer notice: the name of the customer (or "name not recorded"), its GLN (the 13-digit number that identifies a company), the case number, and the signature details as in NT-01 §4.1.

### 5.2 Destination

Wording `DEST_CUSTOMER`:

```
To: %s (GLN %s). How: e-mail to its quality contact; out of office hours also a phone call. When: at each signed scope version.
```

Customer notice: the name and the GLN of the customer.

## 6. Consumer notice

### 6.1 Title words

A consumer notice is made only when the signed step is recall.

Wording `TITLE_CONSUMER_NOTICE`:

```
Draft: notice to consumers (public), case %s, scope signed at %s on the list calculated at %s (step: %s)
```

Consumer notice: the case number and the signature details as in NT-01 §4.1.

### 6.2 Destination

Wording `DEST_CONSUMERS`:

```
To: consumers (public notice). How: press release; the authority publishes a news item for recalls of products sold to consumers. When: only when the signed step is recall.
```

Consumer notice: no placeholder.

### 6.3 The risk sentence for Listeria monocytogenes

Code adds the risk sentence after the agent's text, chosen by the organism that the laboratory result names. The agent never writes it. To be confirmed by the owner: standard wording, not sourced.

Wording `RISK_LISTERIA_MONOCYTOGENES`:

```
Listeria monocytogenes can cause serious illness, especially in pregnant women, newborns, older people and people with a weakened immune system. If you have eaten the product and feel unwell, contact your doctor.
```

Consumer notice, when the laboratory result names Listeria monocytogenes: no placeholder.

### 6.4 When there is no risk sentence

For an organism with no sentence in this document, code adds no risk sentence. It adds this line for the sender and tells the person that the sentence must be written by hand.

Wording `RISK_SENTENCE_MISSING`:

```
Risk sentence missing: no risk sentence for %s: a person must write it (the risk and what to do if the product was eaten).
```

Consumer notice, for any other organism: the organism, or the words "the organism, which could not be read".

### 6.5 The consumer contact line

Wording `CONSUMER_CONTACT`:

```
A contact point for consumers (phone, e-mail) must be added by a person: the records hold none.
```

Consumer notice: no placeholder; added to the lines for the sender.

## 7. Customer instruction

### 7.1 Title words

A customer instruction is the draft of the second agent: what a customer is asked to block and hold, made only for a signed withdrawal or recall.

Wording `TITLE_INSTRUCTION`:

```
Draft: instructions for %s (GLN %s), scope %s signed at %s on the list calculated at %s
```

Customer instruction: the name of the customer, its GLN, the case number, the time of the signature and the time of the list.

### 7.2 The lines of an instruction

Each line below begins with fixed words; the rest of the line is the agent's, except where the line says "calculated by rule".

Wording `INSTRUCTION_BLOCK`:

```
Block and hold for return (%s): %s
```

Customer instruction: the signed step, then the agent's instruction.

Wording `INSTRUCTION_FALLBACK`:

```
If you do not record lots: %s
```

Customer instruction: the agent's instruction for a customer who does not record lots.

Wording `INSTRUCTION_ON_ROAD`:

```
On the road to you (calculated by rule): %s truck(s), %s pallet(s), %s packs. %s
```

Customer instruction, only when trucks are on the road to that customer: the trucks, the pallets and the packs as calculated by rule, then the agent's words on what to do with them.

Wording `INSTRUCTION_LIST_BELOW`:

```
Your lots, pallet numbers and trucks are listed below.
```

Customer instruction: no placeholder.

### 7.3 The request to report back

Wording `REPORT_BACK`:

```
Please answer us: (1) confirm receipt of this notice; (2) report the quantities you have blocked and hold for return, by product and lot; (3) say whether any was sent on to other sites or customers, and to which.
```

Customer instruction: no placeholder; it follows the lines of NT-01 §7.2, then an empty line.

### 7.4 The lines for the sender and the origin

An instruction has its own lines for the sender, then the origin line.

Wording `INSTRUCTION_SENDER`:

```
For the sender:
To: %s (GLN %s), its quality contact. The list below: the notice reading (seq %s).
```

Customer instruction: the customer name (or "name not recorded"), its GLN, and the number of the reading that holds the list.

Wording `INSTRUCTION_FROM`:

```
Instruction from: %s (%s), signed %s, step: %s; scope %s, list calculated at %s. Draft only: nothing has been sent.
```

Customer instruction: the name and role of the signer, the time of the signature, the signed step, the case number and the time of the list.

### 7.5 How the sample is described

Customer and consumer drafts describe what was sampled in these words, chosen by code from the kind of the first result. The agent is told them; code refuses a draft that says otherwise.

Wording `SAMPLE_WORDS_SWAB`:

```
a routine hygiene swab of equipment at our plant
```

Customer and consumer drafts, for a swab of a machine or site (kind swab_result): no placeholder.

Wording `SAMPLE_WORDS_PACK`:

```
a routine laboratory test of a finished pack
```

Customer and consumer drafts, for a sample of a finished pack (kind product_result): no placeholder.

## 8. Findings that are not drafts

### 8.1 No customer instructions drafted

When no signature is in force, or its step is hold, the second agent drafts nothing and one finding says why.

Wording `NO_INSTRUCTIONS_TITLE`:

```
No customer instructions drafted for %s: %s
```

Finding of the customer-instruction agent: the case number and the reason.

Wording `NO_INSTRUCTIONS_TEXT`:

```
%s Drafts for customers are made only while a person's signature of the scope is in force (the list of lots it signed has not changed) for a withdrawal or a recall. %s
```

Same finding, its text: the reason with a capital letter and a full stop, then any words of the agent.

### 8.2 Reconciliation

The reconciliation is a finding that compares the packs made with the packs accounted for.

Wording `RECONCILIATION_TITLE`:

```
Reconciliation of scope %s signed at %s: difference %s packs
```

Reconciliation finding: the case number, the time of the signature and the difference.

Wording `RECONCILIATION_LINE`:

```
Packs made %s; in our cold store %s; on our trucks %s; at customers %s; difference %s (calculated by rule: made less cold store, on our trucks and at customers).
```

Reconciliation finding: the totals of the notice reading (packs made, in the cold store, on trucks, at customers, and the difference).

Wording `RECONCILIATION_RULE`:

```
A difference other than zero must be explained by a person before the reconciliation is closed.
```

Reconciliation finding: no placeholder; it is the second sentence of the text.

Wording `RECONCILIATION_NOT_ZERO`:

```
 It is not zero now.
```

Reconciliation finding, only when the difference is not zero: no placeholder; the text begins with a space and follows `RECONCILIATION_RULE`.

### 8.3 Our own cold store

This finding is made when pallets of the signed scope's lots are in the dairy's cold store with stock type unrestricted.

Wording `OWN_STORE_TITLE`:

```
Our own cold store: %d pallet(s) of %d scope lot(s) are not on hold
```

Own-store finding: the number of pallets not on hold and the number of lots.

Wording `OWN_STORE_LINE`:

```
In the records at the story clock (seq %s): %d pallet(s) of the signed scope's lots are in our cold store with stock type unrestricted.
```

Own-store finding, its first line: the number of the reading and the number of pallets not on hold. The agent's words follow on the next line.

Wording `OWN_STORE_NO_WORDS`:

```
No instruction for our own store was kept: a person must decide the hold.
```

Own-store finding, instead of the agent's words when they are dropped: no placeholder.

## Change log

| Version | Date | Change |
|---|---|---|
| 1 | 2026-11-17 | First issue. |
