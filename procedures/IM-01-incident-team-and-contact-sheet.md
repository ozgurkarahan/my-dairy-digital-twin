# IM-01 Incident team and contact sheet

| Field | Value |
|---|---|
| Number | IM-01 |
| Title | Incident team and contact sheet |
| Version | 1 |
| Status | In force |
| Owner | Quality assurance manager |
| Approver | Managing director |
| Effective date | 2026-11-17 |
| Review date | 2027-11-17 |

Synthetic document of a fictional dairy cooperative, written for a case study. No real company, brand or person.

## 1. Purpose and scope

This document names the roles that act when a food safety incident may lead to a withdrawal or a recall, and the outside parties by role. It holds roles only. No person, telephone number or e-mail address is written here: they are kept in the staff directory, not in this document. The steps themselves are in RP-01 §4; the roles are summarised in RP-01 §2. Source: company rule.

## 2. The incident team

### 2.1 Quality assurance (QA) manager: incident lead

Leads the incident, keeps the incident log, reads the laboratory result and confirms the match with the sample, approves the notices the matrix gives to this role, and signs the scope (the list of lots to hold, withdraw or recall). Acts in RP-01 §4.1 to RP-01 §4.8.

### 2.2 Production manager

Stops the line when needed (AP-01 §3), keeps half-finished product, offcuts and rework of the hall apart while they are held, makes the production and cleaning records available, and has the machine cleaned before it runs again (EM-01 §3.4). Acts in RP-01 §4.2; signs second on a release (HR-01 §5.1).

### 2.3 Laboratory technician

Takes the swabs (a swab is a wipe of a surface sent to the laboratory) and other samples, sends them to the external laboratory (IM-01 §4.2), and explains a result: its stage (first test or confirmed) and the sample it belongs to. Acts in RP-01 §4.1 and RP-01 §4.2.

### 2.4 Logistics lead

Holds stock in the cold store and at dispatch, and lists what has left the dairy and for which customers. Prepares the customers' notices with the QA manager and passes on their instructions. Acts in RP-01 §4.2, RP-01 §4.7 and RP-01 §4.8.

### 2.5 Communications lead

Prepares the wording of the consumer notice when a recall is chosen, from the fixed wording of the notification templates. Acts in RP-01 §4.7 and RP-01 §4.8.

### 2.6 Managing director: approver

Approves the consumer notice of a recall (AP-01 §3), is told before the scope is signed, and names a deputy when the QA manager cannot be reached out of hours (IM-01 §3.2). Acts in RP-01 §4.8.

### 2.7 On-call duty manager

Out of hours, is called first and calls the team. When the QA manager cannot be reached, may confirm holds, block lots, stop a line and approve the first notice to the authority (AP-01 §3). The signature of the scope and the later notices stay with the QA manager, or with a deputy the managing director names (IM-01 §3.2). The on-call duty manager may not sign the scope as a withdrawal or a recall, and may not approve a consumer notice.

## 3. Who is called first

### 3.1 In working hours

The QA manager is called first, then the production manager and the logistics lead. The laboratory technician is called when a result must be read or a swab taken. The managing director is told when the scope is about to be signed.

### 3.2 Out of hours

The on-call duty manager is called first and calls the QA manager. If the QA manager cannot be reached, the on-call duty manager calls the managing director, who names a deputy. Nothing waits for the morning: the authority must be informed immediately (Regulation (EC) No 178/2002, Article 19; VEJ 9078 §17), and own stock is held at once (company rule; HR-01 §2.1).

## 4. Outside parties, by role

### 4.1 The authority

The Danish Veterinary and Food Administration (Fødevarestyrelsen). It is informed immediately, even with incomplete information (VEJ 9078 §17). The first notice is drafted in RP-01 §4.4.

### 4.2 The external laboratory

An accredited laboratory, not named here, that tests the samples and reports the results. Its contact is kept in the staff directory.

### 4.3 The customers

Retailer, wholesaler, food manufacturer and importer that received affected lots. They receive the customer notices drafted in RP-01 §4.7 and approved in RP-01 §4.8.

### 4.4 The carrier

The haulier that moves stock to customers. The dairy does not ask it to stop goods in transit: pallets that have left the gate are covered by the customer's notice and instructions (NT-01 §7.2).

## 5. The contact sheet

The sheet that gives each role above a name, a telephone number and an e-mail address is kept in the staff directory, not in this document, and is checked by the QA manager at least once a year, and after each incident or practice run (TR-01 §6).

## 6. The software's parts, by who speaks

| Part | What it does | Mark |
|---|---|---|
| The rule | Sets the list of lots from the records. Only the rule sets this list | `=` calculated, `?` proposed |
| The agents | Read the records and draft notices and findings. They change nothing | `~` proposed by an agent |
| The Incident Supervisor | Code, not a model. It follows RP-01 §4 step by step and keeps the incident log | `=` its checks, `?` its proposals |
| The person | Confirms, signs and approves. Only a person decides | `!` decided by a person |

Nothing is sent by the software: a notice is a draft and an approval is a recorded decision (RP-01 §4.9).

## 7. Sources

- Regulation (EC) No 178/2002, Article 19.
- Danish guidance VEJ 9078 §17.
- Company rule, for the roles and the order of calls.

## Change log

| Version | Date | Change |
|---|---|---|
| 1 | 2026-11-17 | First issue. |
