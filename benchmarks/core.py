"""The benchmark's core: where records live, the record itself, statistics, the machine and its calibration.

A record is one run of one tier on one machine at one commit. Its summary (medians, spread, checks, the
machine) is committed under benchmarks/results/history/; its raw samples are written outside the repository
(BENCH_OUT, default %USERPROFILE%\\bench-out\\<record id>\\raw.json), so a synced folder never sees them.
"""
import json
import os
from pathlib import Path
import platform
import socket
import sqlite3
import statistics
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "recall-bench/1"
FEATURES_FILE = ROOT / "docs" / "feature-map" / "features.json"
NO_FEATURE = "-"                       # infrastructure (calibration, server start): no feature of the map
DRIFT_LIMIT = 0.10                     # calibration before/after differing more than this: the run is noisy


def results_dir():
    return Path(os.environ.get("BENCH_RESULTS") or ROOT / "benchmarks" / "results")


def history_dir():
    return results_dir() / "history"


def raw_root():
    return Path(os.environ.get("BENCH_OUT") or Path.home() / "bench-out")


def stats(samples):
    """n, median, MAD (median absolute deviation, not scaled), min, max and mean of a list of numbers, and whether
    the samples form two groups (bimodal: a gap above 10 % of the median and six spreads of either group, at least
    two samples on each side). The median of two groups jumps from one to the other; the mean does not."""
    xs = [float(x) for x in samples]
    if not xs:
        return {"n": 0, "median": None, "mad": None, "min": None, "max": None, "mean": None, "bimodal": False}
    med = statistics.median(xs)
    out = {"n": len(xs), "median": round(med, 4), "mad": round(statistics.median(abs(x - med) for x in xs), 4),
           "min": round(min(xs), 4), "max": round(max(xs), 4), "mean": round(statistics.fmean(xs), 4),
           "bimodal": False}
    s = sorted(xs)
    if len(s) >= 4:
        k = max(range(len(s) - 1), key=lambda i: s[i + 1] - s[i])
        low, high = s[:k + 1], s[k + 1:]
        if len(low) >= 2 and len(high) >= 2:
            spread = max(statistics.median(abs(x - statistics.median(g)) for x in g) for g in (low, high))
            gap = s[k + 1] - s[k]
            if gap > 0.1 * med and gap > 6 * 1.4826 * spread:
                out.update(bimodal=True, modes=[round(statistics.median(low), 4), round(statistics.median(high), 4)])
    return out


def feature_ids():
    """The feature ids of the map; None in a copy without the map (the public one), where no id is refused."""
    if not FEATURES_FILE.exists():
        return None
    data = json.loads(FEATURES_FILE.read_text(encoding="utf-8"))
    return {f["id"] for f in data["features"]}


def inject_rules():
    """BENCH_INJECT: a benchmark-only switch to prove that a regression travels from collection to the report.
    'delay:<part of a metric id>:<amount>' adds <amount> (in the metric's unit) to each sample of the matching
    metrics; 'wrong:<part of a check id>' turns the matching checks to failed. Several rules: separated by ';'."""
    rules = {"delay": [], "wrong": []}
    for part in filter(None, (os.environ.get("BENCH_INJECT") or "").split(";")):
        bits = part.split(":")
        if bits[0] == "delay" and len(bits) == 3:
            rules["delay"].append((bits[1], float(bits[2])))
        elif bits[0] == "wrong" and len(bits) == 2:
            rules["wrong"].append(bits[1])
        else:
            raise ValueError("BENCH_INJECT: cannot read %r" % part)
    return rules


class Recorder:
    """Collects the metrics and checks of one run. A metric is a timing or size with its raw samples, or a
    single value; a check is a yes/no against a pinned truth. Each carries a feature id of the feature map."""

    def __init__(self, features=None):
        self.features = feature_ids() if features is None else set(features)
        self.metrics, self.checks, self.raw = {}, {}, {}
        self.inject = inject_rules()

    def _feature(self, feature):
        if feature != NO_FEATURE and self.features is not None and feature not in self.features:
            raise ValueError("unknown feature id %r (docs/feature-map/features.json)" % feature)
        return feature

    def timing(self, mid, feature, samples, unit, floor, kind="latency", better="lower", label=None):
        samples = [float(s) for s in samples]
        for part, amount in self.inject["delay"]:
            if part in mid:
                samples = [s + amount for s in samples]
        m = {"feature": self._feature(feature), "kind": kind, "unit": unit, "better": better, "floor": floor}
        m.update(stats(samples))
        if label:
            m["label"] = label
        self.metrics[mid] = m
        self.raw[mid] = samples
        return m

    def value(self, mid, feature, value, unit, better="lower", kind="correctness", label=None):
        m = {"feature": self._feature(feature), "kind": kind, "unit": unit, "better": better, "value": value}
        if label:
            m["label"] = label
        self.metrics[mid] = m
        return m

    def check(self, cid, feature, ok, detail=None):
        ok = bool(ok) and not any(part in cid for part in self.inject["wrong"])
        self.checks[cid] = {"feature": self._feature(feature), "ok": ok}
        if not ok and detail is not None:
            self.checks[cid]["detail"] = json.dumps(detail, sort_keys=True, default=str)[:600]
        return ok


def git(*args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def environment():
    """What the numbers depend on: the commit, the machine, the interpreter, the browser library."""
    try:
        from importlib.metadata import version
        playwright = version("playwright")
    except Exception:          # noqa: BLE001  (not installed: recorded as such)
        playwright = None
    dirty = [line for line in git("status", "--porcelain").splitlines() if "benchmarks/results/" not in line]
    return {
        "sha": git("rev-parse", "HEAD"), "branch": git("rev-parse", "--abbrev-ref", "HEAD"), "dirty": bool(dirty),
        "machine": os.environ.get("COMPUTERNAME") or socket.gethostname(), "os": platform.platform(),
        "arch": platform.machine(), "cores": os.cpu_count(), "python": sys.version.split()[0],
        "playwright": playwright,
    }


SYNC_CLIENT = "OneDrive"               # the process name of the file-sync client (a sync during a run can slow it)
STATE_PS = (
    "$ErrorActionPreference='SilentlyContinue';"
    "$c=Get-CimInstance Win32_Processor; $o=Get-CimInstance Win32_OperatingSystem;"
    "$p=Get-Process; $plan=(powercfg /getactivescheme) -join ' ';"
    "[pscustomobject]@{cpu=($c|Select-Object -First 1).Name; cpu_load_pct=($c|Measure-Object LoadPercentage -Average).Average;"
    "ram_gb=[math]::Round($o.TotalVisibleMemorySize/1MB,1); free_ram_gb=[math]::Round($o.FreePhysicalMemory/1MB,1);"
    "python_processes=@($p|Where-Object Name -like 'python*').Count;"
    "browser_processes=@($p|Where-Object {$_.Name -in 'msedge','chrome','chromium','headless_shell'}).Count;"
    "sync_client_running=[bool]($p|Where-Object Name -eq '" + SYNC_CLIENT + "'); power_plan=$plan} | ConvertTo-Json -Compress")


def machine_state():
    """The machine's load at one moment (Windows; elsewhere only the load average). Never fails the run."""
    if os.name != "nt":
        return {"loadavg": os.getloadavg() if hasattr(os, "getloadavg") else None}
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", STATE_PS], capture_output=True, text=True,
                             timeout=60).stdout
        return json.loads(out)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return {"error": str(exc)[:200]}


def calibration(folder):
    """A fixed amount of work, timed three times: a CPU loop and one read of a small SQLite file. Taken before
    and after a run; when the two differ by more than DRIFT_LIMIT the machine changed under the run."""
    folder.mkdir(parents=True, exist_ok=True)
    db = folder / "calibration.sqlite"
    if not db.exists():
        con = sqlite3.connect(db)
        try:
            con.execute("CREATE TABLE t (k INTEGER PRIMARY KEY, v INTEGER)")
            con.executemany("INSERT INTO t VALUES (?, ?)", ((i, i * 7919 % 10007) for i in range(200000)))
            con.commit()
        finally:
            con.close()
    cpu, read = [], []
    for _ in range(3):
        t = time.perf_counter()
        sum(i * i for i in range(2000000))
        cpu.append((time.perf_counter() - t) * 1000)
        t = time.perf_counter()
        con = sqlite3.connect(db)
        try:
            con.execute("SELECT count(*), sum(v) FROM t WHERE v % 7 = 3").fetchone()
        finally:
            con.close()
        read.append((time.perf_counter() - t) * 1000)
    return {"cpu_ms": round(statistics.median(cpu), 2), "sqlite_ms": round(statistics.median(read), 2)}


def drift(before, after):
    """The largest relative change between two calibrations (0.12 = 12 %)."""
    worst = 0.0
    for key in ("cpu_ms", "sqlite_ms"):
        a, b = before.get(key), after.get(key)
        if a and b:
            worst = max(worst, abs(b - a) / a)
    return round(worst, 3)


def record_id(started, env, tier):
    return "%s_%s_%s_%s" % (time.strftime("%Y-%m-%dT%H%M%S", time.localtime(started)), (env["sha"] or "nosha")[:7],
                            env["machine"], tier)


def build_record(rid, tier, started, env, series, rec, state, calib, raw_path, notes):
    d = drift(calib["before"], calib["after"]) if calib.get("after") else None
    return {
        "schema": SCHEMA, "id": rid, "tier": tier,
        "date": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(started)),
        "seconds": round(time.time() - started, 1), "env": env, "series": series,
        "state": state, "calibration": dict(calib, drift=d, noisy=bool(d is not None and d > DRIFT_LIMIT)),
        "inject": os.environ.get("BENCH_INJECT") or None,
        "metrics": dict(sorted(rec.metrics.items())), "checks": dict(sorted(rec.checks.items())),
        "raw": str(raw_path), "notes": notes,
    }


def write_record(record, raw):
    history_dir().mkdir(parents=True, exist_ok=True)
    path = history_dir() / (record["id"] + ".json")
    path.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    raw_file = Path(record["raw"])
    raw_file.parent.mkdir(parents=True, exist_ok=True)
    raw_file.write_text(json.dumps(raw, indent=1, sort_keys=True), encoding="utf-8")
    return path


def load_record(ref):
    """A record by path, by file name or by id."""
    p = Path(ref)
    if not p.exists():
        p = history_dir() / (ref if ref.endswith(".json") else ref + ".json")
    return json.loads(p.read_text(encoding="utf-8"))


def records(machine=None, tier=None):
    """Every record in the history, oldest first, optionally of one machine and tier."""
    out = []
    for p in sorted(history_dir().glob("*.json")):
        r = json.loads(p.read_text(encoding="utf-8"))
        if (machine is None or r["env"]["machine"] == machine) and (tier is None or r["tier"] == tier):
            out.append(r)
    return sorted(out, key=lambda r: (r["date"], r["id"]))


def sum_attempts(attempts):
    """Totals over every attempt of one agent run (timeouts and retries included). A field that an attempt does
    not report makes the total unknown (None), never 0. Used by the agents tier (slice 2)."""
    total = {}
    for key in ("seconds", "input_tokens", "output_tokens", "model_calls", "tool_calls"):
        vals = [a.get(key) for a in attempts]
        total[key] = None if not vals or any(v is None for v in vals) else round(sum(vals), 3)
    total["attempts"] = len(attempts)
    total["final_status"] = attempts[-1].get("status") if attempts else None
    return total
