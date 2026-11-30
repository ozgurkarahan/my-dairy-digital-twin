# Dynamics 365 Customer Service as the real recall case system: trial result

Date: 17 November 2026. A trial in a sandbox environment; it is not part of the demo path, which needs no sign-in. All data is synthetic.

## What was decided

- I approved a small trial on 17 November 2026.
- I gave a separate yes before the environment was created, and a second one before the tables were created and the case was loaded.
- Agents only read from Dynamics 365.

## What was created

| Object | Detail |
|---|---|
| Environment | One sandbox environment with Dataverse and the Dynamics 365 apps enabled, template `D365_CustomerService`, language English, currency EUR, no security group |
| Where | Macro region EU and EFTA; the service placed it in Switzerland (see "What was learned") |
| Solution | "Recall case" (`RecallCase`), publisher `recallcase`, prefix `rcl` |
| Custom tables | `rcl_casestatus`, `rcl_recalldecision`, `rcl_decisionlot`, `rcl_recallnotice`, `rcl_noticereply`, each with one text alternate key |
| On standard tables | Case (`incident`): `rcl_caseid` (alternate key) and seven text columns of the mock case. Account: `rcl_partyid` (alternate key) |
| Rows | 1 subject "Recall"; 6 accounts (the dairy, the food authority, 4 customers); 1 case `QC-26-0001` (Active); 3 status lines; 3 decisions; 40 decision lots; 7 notices (164 lines kept as JSON on them); 7 replies (94 lines as JSON) |

Column names and links are in one place: `backend/dynamics/spec.py`.

## How to remove it

- The rows and the solution: `python -B backend/dynamics/schema.py --remove --yes` with `DYNAMICS_URL` set. **Not tried live.**
- Everything: delete the environment in the Power Platform admin center (Manage, Environments, select it, Delete). A deleted sandbox can be recovered for 7 days.

## What was built

The code is in `backend/dynamics/` and its tests in `tests/twin/dynamics/`, inside the project's existing layout.

| File | What it does |
|---|---|
| `backend/dynamics/client.py` | Dataverse Web API calls. Token from the `az` sign-in for the environment's URL; nothing stored |
| `backend/dynamics/spec.py` | The one description of tables, columns, keys and links |
| `backend/dynamics/schema.py` | Creates publisher, solution, columns, tables, links and keys; skips what exists; waits for the key indexes; publishes |
| `backend/dynamics/load_case.py` | Reads the alarm A `qms_` rows and upserts them by alternate key. `--dry-run`, `--counts` |
| `backend/dynamics/case_source.py` | Read only. `cases`, `decisions`, `notices`, `replies` with the mock's exact return value and the mock's "as of" rule, applied in Python on the stored `t_recorded` and `supersedes` |
| `backend/twin/twin_server.py`, `twin_mcp.py` | The read `case-record`, tool `twin_case_record` (arguments `as_of`, optional `case`, `part`). `TWIN_CASE_SOURCE` = `mock` (default) or `dynamics` (needs `DYNAMICS_URL`) |
| `agents/twin_agents/chat.py` | The tool is given to the chat agent only, with three lines in its instructions |
| `agents/twin_agents/harness.py`, `supervisor.py` | Two one-line changes that the plan did not foresee: the tool is added to the harness's list of allowed readings, and the two variables are passed to the agents' reading process |
| `tests/twin/dynamics/` | Offline tests (fake Dataverse), live tests, the tool's test |
| Three existing tests | `tests/twin/agents/test_chat.py`, `tests/twin/mock/test_mock_recalls.py`, `tests/twin/asof/asof_stable.py`: the new read added to their fixed lists |

To use the real system: set `TWIN_CASE_SOURCE=dynamics` and `DYNAMICS_URL` (the environment's address) in the window that starts the server **and** in the one that starts the Supervisor. With the variables unset nothing changes.

## What was checked, and how

| Check | Result |
|---|---|
| Counts in Dynamics | case 1, decisions 3, decision lots 40, notices 7, replies 7 (statuses 3); the same after a second load |
| Parity, live (`tests/twin/dynamics/test_dynamics_live.py`) | The reader's answer equals the mock's, whole structures, at 3 November 14:59, 4 November 09:00 and 6 November 00:00, for all cases and for `QC-26-0001` |
| The tool in both modes, live | Six questions: the same bytes from the mock and from Dynamics. Over two private servers: the same answer |
| Chat agent, one question per mode (a model of the GitHub Copilot subscription, run at 4 November 12:00 on the twin's clock) | Both name recall decision QD-26-0002, the same 32 lots, and the same four acknowledgements with the same times. The wording differs. Mock: 1 reading, 15 s. Dynamics: 2 readings, 153 s (the second reading was the model's choice; the time was not looked into) |
| Customer Service Hub | The case opens (title, number, subject Recall, customer "The dairy (synthetic)", In Progress). "Recall decisions" and "Recall notices" are under its Related tab |
| Offline tests | 9 of 9, and the tool's test 6 of 6 |

## What was learned

1. **`pac` (the Power Platform CLI) was not used.** Its sign-ins on that machine were for other tenants. The environment was created with one call to the Power Platform admin API with the `az` token (`https://service.powerapps.com/`).
2. **A region could not be chosen.** The API refuses `location` and wants `macroRegion` (`eu-efta`, `emea`, `europe-uk`, ...). With `eu-efta` the service chose Switzerland. A country can only be chosen with the Advanced Data Residency licence (Microsoft Learn, "macro regions").
3. **The three open points of the plan hold:** an `az` token for the environment URL works; the template is `D365_CustomerService`; the creator gets System Administrator.
4. **Creation took about 10 minutes**, not 15 to 60.
5. **Table creation is not steady right after a table is made.** The service answered "An unexpected error occurred" or "does not exist" on the next call several times. Because the script skips what exists, running it again was enough (8 runs in all). A wait after each new table would remove this.
6. **A link's name can clash with a column.** The link "Recipient" makes a hidden column "RecipientName", which already existed. The link is now `rcl_RecipientAccount`.
7. **`/` is refused in a key value.** Status ids such as `QC-26-0001/1` are stored as `QC-26-0001~2F1`; the original id is kept beside it.
8. **The agents' reading process is a process of its own** and reads the records directly, not through the server. The switch must reach it, hence the change in `supervisor.py`.
9. **The mock case is a fixed story.** It does not follow what a person signs in a run. At the alarm minute (3 November 15:00) it holds only the hold decision and the first notice to the authority; the recall appears at 15:35. A run on alarm C would still be shown the alarm A case.
10. **No row of alarm A replaces another**, so parity on the real data never uses the "supersedes" rule. A separate offline test does.

## Known limits (independent code review, 17 November 2026)

The review found no path from the agent's tool to a write in Dynamics, no token in a file or a log, and no change for the existing reads when the switch is unset. It found these, not fixed in the trial:

- **In `dynamics` mode the server waits for Dynamics while it holds its one work lock.** A slow or unreachable Dynamics stalls every other read of that server, for minutes in the worst case (timeouts and retries add up). To fix before real use: a short timeout for reads, or read outside the lock.
- **The removal script deletes every subject named "Recall"** and the publisher and solution, also if they existed before. Safe in this environment, which was empty; not safe as it is in a shared one.
- **The removal script stops midway if the tables were only partly created.**
- The reader follows the service's "next page" address with the token attached, without checking the host.
- The reader's "as of" rule gives the mock's result on this data; ties are ordered by id where the mock uses its row number.

## Not done

- No form or view was designed in Dynamics: the custom tables show with their default lists.
- The removal script was not run.
- Agents do not write to Dynamics. Alarm C, non-conformances, actions and recall lines per delivery are not loaded.
- The page shows nothing of this. Only the chat agent can read the case record.
