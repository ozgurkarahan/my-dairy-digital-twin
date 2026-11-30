"""The as-of rule on a run, measured: an answer at a clock time is built only from what was
recorded by that time, and asking again later gives the same answer.

A library (the permanent test tests/twin/asof/test_asof_stable.py uses it) and a tool by hand:

    python -B tests/twin/asof/asof_stable.py none A C G history

Each name is one scenario, on runs of its own under tests/_out/a1 (or --out):

    none     a run without an alarm across a production morning, a night and the next morning
    A        alarm A (swab S-26-1159): advances, the intake that opens the case, a hold confirmed,
             a line stopped, a night
    C        alarm C (product sample S-26-1164): the same
    G        alarm C by the laboratory's free-text e-mail (POST inbox), matched by a person
             (action confirm_match in the cursor's minute)
    history  no read is repeated: one run is stepped to ten clock times and at each the published
             history, read at that clock, must say what the run says (the run holds nothing after
             its clock, so any other answer of the history is a fact from later)

What is recorded at a clock time: the full answer of every read of twin_server.INPUTS and of the
agent reads, and, below the reads, the rows of
the ten tracking tables.

The rule that is checked, for an action (advance, intake, decision) at clock A on a run whose
cursor was C:

  * every read at a clock before A is the same after the action as when it was first asked;
  * the tracking rows recorded up to C (A later than C), or before A (an action in the cursor's
    own minute, which may add facts of that minute), are the same rows, every column, with counts.

A read at A itself in the cursor's own minute is recorded again after the action: a fact of that
minute was added. Every difference is reported by read, by key path, with the source table and
record of the row behind it.
"""
import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timedelta
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402
import twin_engine as engine  # noqa: E402
import twin_server as server  # noqa: E402
import twin_state  # noqa: E402
import query_records as q  # noqa: E402

EXCLUDED = set()                          # every read is asked (moves since #6)
RUN_ONLY = {"cases", "proposals", "decisions", "inbox", "agent-runs"}
SAMPLES = {"A": "S-26-1159", "C": "S-26-1164"}
PERSON = {"name": "Synthetic person", "role": "quality manager"}


def plus(at, minutes):
    return (datetime.fromisoformat(at) + timedelta(minutes=minutes)).isoformat(timespec="minutes")


def canon(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True)


def _ro(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)


# ---------------------------------------------------------------------------------- the reads

def choose(path, at, sample=None, ledger=None):
    """The parameters of the reads at one clock, taken from the records visible at that clock."""
    with closing(_ro(path)) as conn:
        def column(sql, *args):
            return [row[0] for row in conn.execute(sql, args)]

        lots = column("SELECT lot_id FROM trk_lots WHERE t_recorded<=? AND lot_type='pack_lot' "
                      "ORDER BY t_recorded DESC,lot_id LIMIT 3", at)
        running = column("SELECT subject_id FROM trk_events WHERE t_recorded<=? AND event_type='run_start' "
                         "AND subject_type='pack_lot' ORDER BY t_recorded DESC,subject_id LIMIT 2", at)
        pallets = (column("SELECT pallet_id FROM trk_pallets WHERE t_recorded<=? ORDER BY t_recorded DESC,pallet_id LIMIT 1", at)
                   + column("SELECT subject_id FROM trk_events WHERE t_recorded<=? AND event_type='loaded' "
                            "ORDER BY t_recorded DESC,subject_id LIMIT 1", at))
        trucks = column("SELECT truck_id FROM trk_deliveries WHERE t_recorded<=? ORDER BY t_recorded DESC,truck_id LIMIT 1", at)
        findings = column("SELECT report_id FROM trk_evidence WHERE t_recorded<=? AND kind IN ('swab_result','product_result') "
                          "AND value='detected' ORDER BY t_recorded DESC,report_id LIMIT 1", at)
    case_lots = []
    if ledger:
        with closing(_ro(ledger)) as conn:
            row = conn.execute("SELECT payload FROM snapshots WHERE as_of<=? ORDER BY as_of DESC LIMIT 1", (at,)).fetchone()
        if row:
            scope = json.loads(row[0])["scope"]
            case_lots = sorted(set(scope["affected"] + scope["uncertain"] + scope["suspect"]))[:12]
    lots = list(dict.fromkeys(case_lots + lots + running)) or ["none"]
    trigger = sample or (findings[0].split("/")[1] if findings and "/" in findings[0] else "S-26-1159")
    return {"lots": lots, "pallets": pallets or ["none"], "trucks": trucks or ["none"],
            "sample": sample or trigger, "trigger": trigger}


def reads(at, chosen, run=False, variants=True):
    """(label, endpoint, parameters) of every read asked at one clock. The label starts with the endpoint.

    Without ``variants`` every read is asked in one form only (the label is then the endpoint)."""
    day, week, lots = plus(at, -24 * 60), plus(at, -7 * 24 * 60), ",".join(chosen["lots"])
    items = [
        ("results", {}), ("results sample", {"sample": chosen["sample"]}),
        ("alarms", {}),
        ("scope", {"trigger": chosen["trigger"]}), ("scope brief", {"trigger": chosen["trigger"], "brief": "1"}),
        ("trace", {"lots": lots}),
        ("lot-status", {"lot": chosen["lots"][0]}), ("lot-status last", {"lot": chosen["lots"][-1]}),
        ("events", {"from": day, "to": at}), ("events subject", {"from": week, "to": at, "subject": chosen["lots"][0]}),
        ("cleans", {"equipment": "SL-3", "from": week, "to": at}), ("cleans grater", {"equipment": "GR-5", "from": week, "to": at}),
        ("dictionary", {}),
        ("plant", {}), ("plant window", {"window_days": "2"}),
        ("moves", {}), ("moves days", {"days": "7"}),
        ("lab", {}), ("lab days", {"days": "7"}),
        ("clean-sheets", {}), ("dairy", {}), ("dairy days", {"days": "4"}),
        ("assumptions", {}), ("samples", {}),
        ("customers", {}), ("parties", {}), ("farms", {}),
        ("cold-store", {"lot": chosen["lots"][0]}), ("cold-pallets", {}),
        ("silos", {}), ("silos days", {"days": "4"}),
        ("notice", {}), ("notice lots", {"lots": lots}), ("case-record", {}),
    ]
    items += [("pallet %d" % i, {"pallet": p}) for i, p in enumerate(chosen["pallets"])]
    items += [("truck %d" % i, {"truck": t}) for i, t in enumerate(chosen["trucks"])]
    if run:
        items += [(name, {}) for name in ("cases", "proposals", "decisions", "inbox", "agent-runs")]
    if not variants:
        first = {}
        for label, params in items:
            first.setdefault(label.split()[0], (label.split()[0], params))
        items = list(first.values())
    asked = {label.split()[0] for label, _ in items}
    every = (set(server.INPUTS) | set(server.AGENT_READS)) - EXCLUDED - (set() if run else RUN_ONLY)
    assert asked == every, "reads not asked, or unknown: %s" % sorted(asked ^ every)
    return [(label, label.split()[0], params) for label, params in items]


def take(at, items, run=None):
    """{label: the answer's data as canonical JSON text, or the refusal} of the reads at one clock."""
    out = {}
    for label, endpoint, params in items:
        params = {**params, "as_of": at, **({"run": run} if run else {})}
        try:
            out[label] = canon(server.answer(endpoint, params)["data"])
        except server.APIError as error:
            out[label] = canon({"refused": error.status, "message": str(error)})
    return out


# ------------------------------------------------------------------------------ the difference

TYPES = ("event_type", "kind", "link_type", "lot_type")


def _identity(item):
    if not isinstance(item, dict):
        return None
    if "source_table" in item and "source_record_id" in item:
        return ("row", item["source_table"], item["source_record_id"], next((item[k] for k in TYPES if item.get(k)), None))
    keys = sorted(k for k in item if (k == "id" or k.endswith("_id")) and isinstance(item[k], (str, int)))
    return ("ids",) + tuple((k, item[k]) for k in keys) if keys else None


def _source(item, inherited):
    if isinstance(item, dict) and item.get("source_table"):
        return (item["source_table"], item.get("source_record_id"))
    return inherited


def _named(item):
    """The identifying fields of an answer row that names no source record."""
    if not isinstance(item, dict):
        return None
    found = {k: v for k, v in item.items() if (k == "id" or k.endswith("_id")) and isinstance(v, (str, int))}
    return canon(found)[:160] if found else None


def difference(before, after, path="", source=(None, None), near=None):
    """[(key path, kind, before, after, (source table, source record), nearest row's own ids)].

    Lists are compared as bags of rows: a row that moved is not a difference, a list whose rows are
    the same in another order is one ("order"). A row present on one side only is paired with the
    row of the same source record (or the same ids) on the other side when there is exactly one,
    and then compared field by field. List positions are not in the path, so paths can be counted.
    """
    out = []
    if before == after:
        return out
    if isinstance(before, dict) and isinstance(after, dict):
        source, near = _source(before, _source(after, source)), _named(before) or _named(after) or near
        for key in sorted(set(before) | set(after)):
            where = "%s.%s" % (path, key)
            if key not in before:
                out.append((where, "field only after", None, after[key], source, near))
            elif key not in after:
                out.append((where, "field only before", before[key], None, source, near))
            else:
                out += difference(before[key], after[key], where, source, near)
    elif isinstance(before, list) and isinstance(after, list):
        a, b = Counter(canon(x) for x in before), Counter(canon(x) for x in after)
        gone = [json.loads(text) for text in sorted((a - b).elements())]
        come = [json.loads(text) for text in sorted((b - a).elements())]
        if not gone and not come:
            return [(path + "[]", "order", None, None, source, near)]
        groups = {}
        for side, rows in ((0, gone), (1, come)):
            for row in rows:
                groups.setdefault(canon(_identity(row)), ([], []))[side].append(row)
        for name, (left, right) in sorted(groups.items()):
            if name != "null" and len(left) == 1 and len(right) == 1:
                out += difference(left[0], right[0], path + "[]", source, near)
                continue
            out += [(path + "[]", "row only before", row, None, _source(row, source), _named(row) or near) for row in left]
            out += [(path + "[]", "row only after", None, row, _source(row, source), _named(row) or near) for row in right]
    else:
        out.append((path, "value", before, after, source, near))
    return out


def compare(label, before, after):
    """The differences between two recorded answers of one read (canonical texts)."""
    if before == after:
        return []
    return [dict(read=label, path=path or ".", kind=kind, before=old, after=new, source_table=src[0],
                 source_record_id=src[1], near=near)
            for path, kind, old, new, src, near in difference(json.loads(before), json.loads(after))]


# ---------------------------------------------------------------------------- the tracking rows

def tracking_changes(earlier, now, upto, inclusive=True):
    """Rows of the tracking tables recorded by ``upto`` that are not the same in two files.

    {table: [(row..., count)]}: count is positive for copies only in ``now``, negative for copies
    only in ``earlier``. A row is the same when every column is (looked up by row_id, the primary
    key of every tracking table, so no table is sorted). trk_dictionary has no recorded time and
    no key: all of it is compared, with counts.
    """
    out = {}
    sign = "<=" if inclusive else "<"
    with closing(_ro(now)) as conn:
        conn.execute("ATTACH DATABASE ? AS earlier", (Path(earlier).resolve().as_uri() + "?mode=ro",))
        for table in engine.TRACKING:
            columns = [row[1] for row in conn.execute("PRAGMA main.table_info(%s)" % table)]
            if columns != [row[1] for row in conn.execute("PRAGMA earlier.table_info(%s)" % table)]:
                out[table] = [("the columns differ", 0)]
                continue
            names = ",".join(columns)
            if "t_recorded" not in columns:
                rows = conn.execute(
                    "SELECT %s,SUM(side) FROM (SELECT %s,1 AS side FROM main.%s UNION ALL "
                    "SELECT %s,-1 AS side FROM earlier.%s) GROUP BY %s HAVING SUM(side)<>0"
                    % (names, names, table, names, table, names)).fetchall()
            else:
                same = " AND ".join(("b.%s=a.%s" if c == "row_id" else "b.%s IS a.%s") % (c, c) for c in columns)
                rows = []
                for count, here, there in ((1, "main", "earlier"), (-1, "earlier", "main")):
                    rows += [tuple(row) + (count,) for row in conn.execute(
                        "SELECT a.* FROM %s.%s a WHERE a.t_recorded%s? AND NOT EXISTS "
                        "(SELECT 1 FROM %s.%s b WHERE %s)" % (here, table, sign, there, table, same), (upto,))]
            if rows:
                out[table] = rows
    return out


def row_findings(table, rows, columns):
    """One finding per source record of a table: which columns changed, or the row came or went."""
    by_record = {}
    for row in rows:
        key = (table, row[0]) if table == "trk_dictionary" or len(row) < 5 else (row[2], row[3])
        by_record.setdefault(key, []).append(row)
    out = []
    for (source_table, record), group in sorted(by_record.items(), key=repr):
        gone = [row[:-1] for row in group if row[-1] < 0]
        come = [row[:-1] for row in group if row[-1] > 0]
        if len(gone) == 1 and len(come) == 1:
            changed = [columns[i] for i in range(len(columns)) if gone[0][i] != come[0][i]]
            out.append(dict(table=table, kind="row changed", columns=changed, source_table=source_table,
                            source_record_id=record, before=dict(zip(columns, gone[0])), after=dict(zip(columns, come[0]))))
        else:
            for kind, side in (("row gone", gone), ("row new", come)):
                for row in side:
                    out.append(dict(table=table, kind=kind, columns=[], source_table=source_table, source_record_id=record,
                                    before=dict(zip(columns, row)) if kind == "row gone" else None,
                                    after=dict(zip(columns, row)) if kind == "row new" else None))
    return out


def columns_of(path, table):
    with closing(_ro(path)) as conn:
        return [row[1] for row in conn.execute("PRAGMA table_info(%s)" % table)]


def tracking_findings(earlier, now, upto, inclusive=True, **more):
    out = []
    for table, changed in tracking_changes(earlier, now, upto, inclusive).items():
        out += [dict(finding, **more) for finding in row_findings(table, changed, columns_of(now, table))]
    return out


# ------------------------------------------------------------------------------------ one run

class Watch:
    """One run under watch: what was answered at each clock, and every action's effect on it."""

    def __init__(self, name, sample=None, log=print, follow=True, variants=True):
        """``follow``: every clock the run reaches is recorded too (the tool); without it only the
        clocks given to ``record`` are (the test, which must be quick)."""
        self.name, self.sample, self.log = name, sample, log
        self.follow, self.variants = follow, variants
        self.path, self.ledger = server._run_paths(name)
        self.snapshot = self.path.with_name("before-action.sqlite")
        self.recorded = {}        # clock -> (reads, {label: answer text})
        self.findings = []        # differences of reads at clocks before the action
        self.seen = set()
        self.rows = []            # differences of tracking rows recorded before the action
        self.same_minute = []     # (action, clock, labels whose answer changed): allowed, listed
        self.actions = []

    def cursor(self):
        return server._run_cursor(self.ledger)

    def record(self, at):
        items = reads(at, choose(self.path, at, self.sample, self.ledger), run=True, variants=self.variants)
        self.recorded[at] = (items, take(at, items, self.name))

    def act(self, label, endpoint, at=None, ask=True, **fields):
        """One write through the server, then every recorded clock is asked again.

        Without ``ask`` only the tracking rows are compared now; the reads are asked again after
        the next action (the test uses this between two actions in the same minute, to be quick).
        """
        before = self.cursor()
        at = at or before
        shutil.copyfile(self.path, self.snapshot)
        started = time.perf_counter()
        data = server.write(endpoint, {"run": self.name, "as_of": at, **fields})["data"]
        seconds = time.perf_counter() - started
        later = at > before
        rows = tracking_findings(self.snapshot, self.path, before if later else at, inclusive=later, action=label, at=at)
        self.rows += rows
        reads_changed = 0
        for clock in sorted(self.recorded) if ask else ():
            items, answers = self.recorded[clock]
            if clock > at:
                continue
            again = take(clock, items, self.name)
            if clock == at:
                changed = sorted(name for name in answers if answers[name] != again[name])
                if changed:
                    self.same_minute.append((label, clock, changed))
                self.recorded[clock] = (items, again)
                continue
            for name in answers:
                for finding in compare(name, answers[name], again[name]):
                    # A difference that stays is one difference: it is counted at the action it appeared with.
                    key = (clock, name, finding["path"], finding["kind"], canon(finding["before"]), canon(finding["after"]),
                           finding["source_record_id"], finding["near"])
                    if key not in self.seen:
                        self.seen.add(key)
                        self.findings.append(dict(finding, action=label, at=at, clock=clock))
                        reads_changed += 1
        if self.follow and at not in self.recorded:
            self.record(at)
        self.actions.append(label)
        self.log("  %-34s %s -> %s  %5.1fs  new read differences %d, tracking rows %d"
                 % (label, before, at, seconds, reads_changed, len(rows)))
        return data

    def advance(self, minutes, label=None):
        at = plus(self.cursor(), minutes)
        return self.act(label or "advance %d min" % minutes, "advance", at)

    def intake(self, sample, at):
        email = "Sample: %s\nResult: detected\nReport: Synthetic as-of check report" % sample
        return self.act("intake " + sample, "intake", at, email=email)

    def decide(self, action, target=None, ask=True):
        """A confirmed action at the cursor. Without a target: the first proposal of that action."""
        at = self.cursor()
        if target is None:
            proposals = server.answer("proposals", {"run": self.name, "as_of": at})["data"]
            target = next(p["target"] for p in proposals if p["action"] == action)
        request = "asof-%s-%d" % (action, len(self.actions))
        return self.act("%s %s" % (action, target), "actions", at, ask=ask, request_id=request, action=action,
                        target=target, **PERSON)

    def close(self):
        self.snapshot.unlink(missing_ok=True)


def create(name, at, log=print):
    started = time.perf_counter()
    server.write("runs", {"run": name, "as_of": at})
    log("  created %s at %s  %5.1fs" % (name, at, time.perf_counter() - started))


def copy_run(source, name):
    shutil.copytree(twin_state.RUNS / source, twin_state.RUNS / name)


# ------------------------------------------------------------------------------- the scenarios

def scenario_none(log):
    create("a1-none", "2026-10-29T06:00", log)
    watch = Watch("a1-none", log=log)
    for at in ("2026-10-28T12:00", "2026-10-29T05:30", "2026-10-29T06:00"):
        watch.record(at)
    for minutes in (10, 10, 60, 60, 40, 40, 60):          # 06:10 06:20 07:20 08:20 09:00 09:40 10:40
        watch.advance(minutes)
    watch.advance(20 * 60 - 10, "advance overnight")          # 30 October 06:30
    watch.advance(10)
    watch.advance(60)
    return watch


def scenario_alarm(letter, log):
    name, sample = "a1-" + letter.lower(), SAMPLES[letter]
    if not (twin_state.RUNS / "a1-seed").exists():
        create("a1-seed", "2026-11-03T14:00", log)
    copy_run("a1-seed", name)
    watch = Watch(name, sample, log=log)
    for at in ("2026-11-02T10:00", "2026-11-03T13:00", "2026-11-03T14:00"):
        watch.record(at)
    watch.advance(10)                                         # 14:10
    watch.intake(sample, "2026-11-03T15:00")                  # opens the case, places the own-stock holds
    watch.advance(10)                                         # 15:10: what the other builder saw
    watch.advance(60)                                         # 16:10
    watch.decide("confirm-hold")
    watch.decide("stop")
    watch.advance(10)
    watch.advance(15 * 60, "advance overnight")               # 4 November 07:20
    watch.advance(60)
    return watch


def scenario_email(log):
    """Alarm C by the laboratory's free-text e-mail: received, then matched to its sample by a person."""
    name, sample = "a1-g", SAMPLES["C"]
    if not (twin_state.RUNS / "a1-seed").exists():
        create("a1-seed", "2026-11-03T14:00", log)
    copy_run("a1-seed", name)
    watch = Watch(name, sample, log=log)
    for at in ("2026-11-03T13:00", "2026-11-03T14:00"):
        watch.record(at)
    watch.advance(10)
    mail = "Dear quality team,\nsample %s: Listeria monocytogenes DETECTED in 25 g.\nRegards, the laboratory" % sample
    message = watch.act("e-mail received", "inbox", "2026-11-03T15:00", email=mail)["message_id"]
    watch.advance(10)                                         # 15:10
    watch.act("confirm_match " + sample, "actions", request_id="asof-match", action="confirm_match", target=message,
              sample=sample, verdict="detected", **PERSON)    # in the cursor's minute: opens the case, places the holds
    watch.advance(10)
    watch.advance(60)
    return watch


HISTORY_CLOCKS = ("2026-10-27T08:15", "2026-10-28T13:30", "2026-10-29T09:00", "2026-10-30T23:10", "2026-11-01T11:45",
                  "2026-11-02T10:00", "2026-11-03T15:00", "2026-11-04T03:20", "2026-11-05T14:05", "2026-11-06T17:45")


def history_against_run(name, clocks, log=print, sample=None, variants=True):
    """At each clock: the history read at that clock against a run stepped to exactly that clock.

    Returns (differences of reads, differences of tracking rows). A difference is a value the
    history gives at a clock that a plant standing at that clock does not have.
    """
    history = server.DATABASES["twin"]
    findings, rows = [], []
    path, _ = server._run_paths(name, exists=False)
    label = "history against a run at its clock"
    for at in clocks:
        if not path.exists():
            create(name, at, log)
        else:
            server.write("advance", {"run": name, "as_of": at})
        items = [item for item in reads(at, choose(history, at, sample), run=True, variants=variants)
                 if item[1] not in RUN_ONLY]
        ours, theirs = take(at, items, name), take(at, items)
        count = len(findings)
        for name_ in ours:
            findings += [dict(f, action=label, at=at, clock=at) for f in compare(name_, ours[name_], theirs[name_])]
        found = tracking_findings(path, history, at, action=label, at=at)
        rows += found
        with closing(_ro(path)) as conn:
            late = sum(conn.execute("SELECT COUNT(*) FROM %s WHERE t_recorded>?" % table, (at,)).fetchone()[0]
                       for table in engine.TRACKING if table != "trk_dictionary")
        log("  history at %s against the run: read differences %d, tracking rows %d, run rows after its clock %d"
            % (at, len(findings) - count, len(found), late))
    return findings, rows


# ---------------------------------------------------------------------------------- the report

def cause(finding):
    """A first sorting by cause, from the source record behind the difference."""
    record = str(finding.get("source_record_id") or "")
    table = finding.get("source_table")
    if (table == "erp_stock_status" and record.startswith("HOLD/")) or (table == "lims_results" and record.startswith("INTAKE/")):
        return "a: the server's own tracking rows"
    return "to sort: " + str(table)


def short(value, limit=150):
    text = canon(value)
    return text if len(text) <= limit else text[:limit] + "..."


def report(title, findings, rows, same_minute=()):
    lines = ["## " + title, ""]
    lines.append("Reads at an earlier clock that changed: %d. Tracking rows recorded earlier that changed: %d." % (len(findings), len(rows)))
    if findings:
        def key_of(f):
            return (cause(f), f["read"].split()[0], f["path"], f["kind"], str(f["source_table"]))
        groups = Counter(key_of(f) for f in findings)
        lines += ["", "| cause | read | key path | kind | source table | count | example (record: before -> after; action, clock) |", "|---|---|---|---|---|---|---|"]
        for key, count in sorted(groups.items()):
            example = next(f for f in findings if key_of(f) == key)
            lines.append("| %s | %s | `%s` | %s | %s | %d | %s: `%s` -> `%s`; %s, read at %s |" % (
                key[0], key[1], key[2], key[3], key[4], count, example["source_record_id"] or example["near"],
                short(example["before"]), short(example["after"]), example["action"], example["clock"]))
    if rows:
        def key_of(r):
            return (cause(r), r["table"], r["kind"], ",".join(r["columns"]), str(r["source_table"]))
        groups = Counter(key_of(r) for r in rows)
        lines += ["", "| cause | tracking table | kind | columns | source table | count | example |", "|---|---|---|---|---|---|---|"]
        for key, count in sorted(groups.items()):
            example = next(r for r in rows if key_of(r) == key)
            shown = {c: (example["before"] or {}).get(c) for c in example["columns"]} if example["columns"] else example["before"]
            after = {c: (example["after"] or {}).get(c) for c in example["columns"]} if example["columns"] else example["after"]
            lines.append("| %s | %s | %s | %s | %s | %d | %s: `%s` -> `%s`; %s at %s |" % (
                key[0], key[1], key[2], key[3], key[4], count, example["source_record_id"], short(shown), short(after),
                example["action"], example["at"]))
    for action, clock, labels in same_minute:
        lines.append("")
        lines.append("Allowed (an action in the cursor's own minute adds facts of that minute): after `%s` the reads at %s changed: %s."
                     % (action, clock, ", ".join(labels)))
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("scenarios", nargs="+", choices=["none", "A", "C", "G", "history"])
    parser.add_argument("--out", default=str(_support.OUT_ROOT / "a1"))
    parser.add_argument("--tag", default="", help="suffix of the report files (for example: before, after)")
    args = parser.parse_args()
    out = Path(args.out)
    twin_state.RUNS = out / "runs"
    twin_state.RUNS.mkdir(parents=True, exist_ok=True)
    total = 0

    def log(text):
        print(text, flush=True)

    for scenario in args.scenarios:
        started = time.perf_counter()
        log("scenario " + scenario)
        if scenario == "history":
            shutil.rmtree(twin_state.RUNS / "a1-history", ignore_errors=True)
            findings, rows = history_against_run("a1-history", HISTORY_CLOCKS, log)
            same = []
        else:
            shutil.rmtree(twin_state.RUNS / ("a1-" + scenario.lower()), ignore_errors=True)
            watch = (scenario_none(log) if scenario == "none" else scenario_email(log) if scenario == "G"
                     else scenario_alarm(scenario, log))
            findings, rows, same = watch.findings, watch.rows, watch.same_minute
            watch.close()
        q.use_db()
        stem = "asof-%s%s" % (scenario, "-" + args.tag if args.tag else "")
        (out / (stem + ".json")).write_text(
            json.dumps({"reads": findings, "rows": rows, "same_minute": same}, indent=1, default=str), encoding="utf-8")
        (out / (stem + ".md")).write_text(report("Scenario " + scenario, findings, rows, same), encoding="utf-8")
        total += len(findings) + len(rows)
        log("scenario %s: %d read differences, %d tracking rows, %.0f s -> %s" % (
            scenario, len(findings), len(rows), time.perf_counter() - started, out / (stem + ".md")))
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
