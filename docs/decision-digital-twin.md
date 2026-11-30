# Decision: from simulator to digital twin of the dairy

Plan approved on 15 November 2026, before anything was built. The twin was then built in the ten stages listed below; what is built today and how it works is in [architecture](architecture.md) and [how it works](how-it-works.md). Every figure is synthetic.

## What changes

The simulator shows results worked out in advance for two alarms we wrote ourselves. The twin is a screen over a back end that holds only what the dairy's systems of record hold. A positive lab result arriving from outside is the alarm. Impacted lots, pallets, customers and farms are worked out when it arrives. The screen and the agents use the same contract.

Ours is a twin of the records, on synthetic data, not of a real plant. The page says so.

## The picture

**Plant engine** (plays the real plant) → **mock systems of record** → sync → **tracking database** (the contract) → **API** (named read functions, a few action calls) and a described model → the **twin's screen**, the **trace rule** and the **agents**. From outside, a **helper** sends the lab's e-mail. A person confirms an action; one record is written into a system of record; the engine reacts.

| Store | Holds | Written by |
|---|---|---|
| Built history | Normal life of the plant. No alarm, scope, hold or case | The engine, once. Never written afterwards. Also the frozen fallback |
| Run copy | The history plus what happened in this run | The lab e-mail intake, the confirmed actions, the engine |
| Twin's ledger | Agent findings, proposals, recorded agent runs | The rule and the agents |

## Decisions

| Point | Decision |
|---|---|
| Who sets the lot list | A fixed rule, from the records: same alarm, same list. Agents judge around it: width of scope, likely cause, missing or conflicting records, proposed actions |
| Time | Replay with a moving clock and jump to any moment. Every question carries an "as of" time |
| Where a positive comes from | By hand, from outside: a helper sends the lab's e-mail for any sample still waiting for its result |
| Alarm or finding | A positive on a product-contact surface or a finished pack is an alarm. A drain is a finding. A presumptive result later cleared is not an alarm |
| History | One file of normal life. Alarms A and C become two prepared lab e-mails |
| A scope that grows | While nobody has stopped the line, the window ends at "now". The figures of alarm A will change |
| Screen and agents | They meet in the case and never talk directly. Case panel and chat beside the map. An answer can carry a link that sets the clock and highlights lots |
| Marks on screen | Three, always distinct: calculated by rule, suggested by an agent, decided by a person |
| Agent runs | Recorded with their time; a replay shows the same findings; "run again live" runs them for real |
| Agent access | Two doors. Named functions (local MCP server) for anything that feeds the lot list or an action. Free questions over the described model, marked "not checked", never into the scope |
| Beyond the customer's door | An estimate from a stated selling rule, marked as an estimate |
| Measured numbers | Separate mock recalls with a hidden cause, sharing no code with the trace rule |
| Back end | Local now (Python and SQLite); contract designed to move to the cloud (Fabric) unchanged |
| Later | New names for project and simulator, truck-tracking tables, other triggers, the cloud |

## Three amendments to the first plan (15 November)

1. **The generator is a stepping engine from stage 2.** The history is the engine run with no action. The rules are written once, and "the run copy equals the built history, row for row" holds by construction. Stage 8 shrinks to running the engine live on a run copy.
2. **Own stock is held at once.** Suspect lots still in our own cold store get a quality hold as soon as the rule lists them; a person confirms afterwards. This restores the first design of 11 November. Every other action (stop a hall, notify, recall, release, new swabs) waits for a person.
3. **Approval before the plant can react.** In stage 7 an approval records a signed decision that lot status follows; the page says the plant does not react until stage 9.

## What this replaces

- The two alarm databases of the simulator and its prepared timelines: kept untouched as reference and as frozen fixtures for the stage 1 check (`deck/data/records/`, packed in this repository).
- Case decisions copied from `deck/data/sim-events.js` into the records.
- The write-back gateway of [write-back actions](decision-write-back-actions.md) (already parked): replaced by plain action calls on the API, one record per confirmation.
- "Every action waits for a person", an earlier rule of the same day: replaced by amendment 2.

## Stages

0. This note. 1. Rules in the back end (`detect`, `scope`, `trace`). 2. One history, written by the stepping engine. 3. API, reading. 4. The twin's screen. 5. Helper and the lab's e-mail. 6. Two doors for agents. 7. Agents, case panel, chat. 8. Live engine. 9. Confirmed actions. 10. Mock recalls for the numbers.

Stages 1 to 5 are the base. After stage 5, the agents (6, 7) and the plant that reacts (8, 9) do not depend on each other. Each stage is reviewed before the next.
