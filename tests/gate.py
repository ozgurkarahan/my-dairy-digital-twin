"""The verification gate: what must pass before a change is kept.

    python -B tests/gate.py fast               every commit: patch guard, compile, lint, feature map, page build, quick groups
    python -B tests/gate.py merge              once per piece of work: fast, the demo path, the server and agent groups,
                                               the reads compared with their record (fails at once without one)
    python -B tests/gate.py guard [--inventory]   the patch guard alone; --inventory prints every site
    python -B tests/gate.py full               every group (tests/run_all.py --jobs 6)
    python -B tests/gate.py compare OLD NEW    groups and failed tests that differ between two test outputs
    python -B tests/gate.py reads record|compare   byte comparison of the page's reads on alarm A
    python -B tests/gate.py same-ast REF       every changed .py file parses to the same tree as at REF (comments only)

Ports: groups from --port-base (default 8811), the demo path on --demo-port (default 8925).
Output: TWIN_TEST_OUT (default tests/_out). The agents' jobs and door use this interpreter.
"""
import argparse
import ast
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
import tokenize
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
FEATURE_MAP = ROOT / "docs" / "feature-map"   # absent from the public copy: the gate then skips its check and lint
LINT_PATHS = ["backend", "agents", "tests"] + (["docs/feature-map"] if FEATURE_MAP.is_dir() else []) + ["benchmarks"]
LINT_FAIL = "E9,F63,F7,F82,F401,F841"
FAST = ["stage1", "rulefixes", "deviation", "readforms", "agentmodules", "agentreads", "playbook", "procedures"]
MERGE = ["engine", "engactions", "reads", "backend", "actions", "qualitysignal", "agentjobs", "procedurereads",
         "mcpdoor", "incident"]
NARRATIVE = re.compile(r"\b(wave|lane|task|stage|review|slice)\s+[0-9][0-9a-z]*\b|\b\d{1,2} (november|october) 2026\b", re.I)
READS_RUN = "reads-A"
READS_AT = ("2026-11-03T15:00", "2026-11-03T18:00")
SERVER_MODULE = "twin_server"
SERVER_FILE = "backend/twin/twin_server.py"
GUARD_PATHS = ["tests", "agents", "backend", "doors"]
CODE_PLACEHOLDER = re.compile(r"%[-#0 +]*\d*(?:\.\d+)?[rsdifx]")


def out_root():
    return Path(os.environ.get("TWIN_TEST_OUT") or ROOT / "tests" / "_out")


def environment():
    env = dict(os.environ)
    env.setdefault("TWIN_AGENT_COMMAND", json.dumps([PY, "-B", "-m", "agents.twin_agents.supervisor"]))
    env.setdefault("TWIN_DOOR_PYTHON", PY)
    return env


def step(name, command, env=None):
    print("== %s" % name, flush=True)
    start = time.monotonic()
    code = subprocess.call(command, cwd=str(ROOT), env=env or environment())
    print("== %s: %s in %.0f s" % (name, "PASS" if code == 0 else "FAIL", time.monotonic() - start), flush=True)
    return code == 0


def python_files(paths):
    for top in paths:
        for path in sorted((ROOT / top).rglob("*.py")):
            if "_out" not in path.parts:
                yield path


def narrative_comments():
    found = 0
    for path in python_files(["backend", "agents", "tests"]):
        with path.open("rb") as handle:
            try:
                tokens = list(tokenize.tokenize(handle.readline))
            except (tokenize.TokenError, SyntaxError):
                continue
        found += sum(1 for t in tokens if t.type == tokenize.COMMENT and NARRATIVE.search(t.string))
    print("narrative comments (wave, lane, task, review, dates) in backend, agents, tests: %d" % found)
    return True


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        return ".".join([node.id] + parts[::-1])
    return None


def _call_name(node):
    return _dotted(node.func) or "" if isinstance(node, ast.Call) else ""


def _text(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


class _Scan:
    """The server-module aliases of one file (or code string) and the sites that go through them."""

    def __init__(self, tree, where):
        self.tree, self.where, self.names, self.factories = tree, where, set(), set()
        self.rebinds, self.reads = [], []

    def is_alias(self, node):
        if isinstance(node, ast.Call):
            target = _text(node.args[0]) if node.args else None
            if _call_name(node).split(".")[-1] in ("import_module", "__import__") and target:
                return target.split(".")[-1] == SERVER_MODULE
            return isinstance(node.func, ast.Name) and node.func.id in self.factories and not node.args
        return _dotted(node) in self.names

    def bind(self, target, value):
        if isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, (ast.Tuple, ast.List)):
            for t, v in zip(target.elts, value.elts):
                self.bind(t, v)
            return False
        name = _dotted(target)
        if not name or not self.is_alias(value) or name in self.names:
            return False
        self.names.add(name)
        if name.split(".")[0] in ("self", "cls"):
            self.names.add("self." + name.split(".", 1)[1])
            self.names.add("cls." + name.split(".", 1)[1])
        return True

    def find_aliases(self):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if a.name.split(".")[-1] == SERVER_MODULE:
                        self.names.add(a.asname or a.name)
            elif isinstance(node, ast.ImportFrom):
                for a in node.names:
                    if a.name == SERVER_MODULE:
                        self.names.add(a.asname or a.name)
        changed = True
        while changed:
            changed = False
            for node in ast.walk(self.tree):
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        changed |= self.bind(target, node.value)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name not in self.factories:
                    if any(isinstance(r, ast.Return) and r.value is not None and self.is_alias(r.value)
                           for r in ast.walk(node)):
                        self.factories.add(node.name)
                        changed = True

    def rebind(self, node, name, how):
        self.rebinds.append((self.where(node), name, how))

    def read(self, node, name, how):
        self.reads.append((self.where(node), name, how))

    def find_sites(self):
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Attribute) and self.is_alias(node.value):
                if isinstance(node.ctx, ast.Load):
                    self.read(node, node.attr, "read")
                else:
                    self.rebind(node, node.attr, "assign" if isinstance(node.ctx, ast.Store) else "delete")
            elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[-1] == SERVER_MODULE:
                for a in node.names:
                    self.read(node, a.name, "from-import")
            elif isinstance(node, ast.Call):
                self.call_site(node)

    def call_site(self, node):
        func = _call_name(node).split(".")
        first = node.args[0] if node.args else None
        second = _text(node.args[1]) if len(node.args) > 1 else None
        if func[-1] in ("setattr", "delattr", "object") and first is not None and self.is_alias(first) and second:
            self.rebind(node, second, "patch" if func[-1] == "object" else func[-1])
        elif func[-1] == "getattr" and first is not None and self.is_alias(first) and second:
            self.read(node, second, "getattr")
        elif func[-1] in ("patch", "setattr") and _text(first):
            match = re.search(r"(?:^|\.)%s\.([A-Za-z_]\w*)$" % SERVER_MODULE, _text(first))
            if match:
                self.rebind(node, match.group(1), "patch")
        elif func[-1] == "multiple" and first is not None and (
                self.is_alias(first) or (_text(first) or "").split(".")[-1] == SERVER_MODULE):
            for keyword in node.keywords:
                if keyword.arg:
                    self.rebind(node, keyword.arg, "patch")


def server_top_level():
    """Names the server module defines itself at top level: assigned, def or class; not those it imports."""
    names = set()

    def walk(body):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                for target in getattr(node, "targets", None) or [node.target]:
                    names.update(n.id for n in ast.walk(target) if isinstance(n, ast.Name))
            elif isinstance(node, (ast.If, ast.Try, ast.With, ast.For, ast.While)):
                for field in ("body", "orelse", "finalbody"):
                    walk(getattr(node, field, []))
                for handler in getattr(node, "handlers", []):
                    walk(handler.body)
    walk(ast.parse((ROOT / SERVER_FILE).read_bytes()).body)
    return names


def patch_sites():
    """Every rebinding and read through a server-module alias, in files and in code strings that import it."""
    rebinds, reads, unscanned = [], [], []
    for path in python_files(GUARD_PATHS):
        rel = path.relative_to(ROOT).as_posix()
        if rel == SERVER_FILE:
            continue
        try:
            tree = ast.parse(path.read_bytes())
        except SyntaxError:
            unscanned.append("%s (does not parse)" % rel)
            continue
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        scans = [_Scan(tree, lambda n, rel=rel: "%s:%d" % (rel, n.lineno))]
        for node in ast.walk(tree):
            code = _text(node)
            if not code or not re.search(r"import\s+(?:\w+\.)*%s\b|import_module\(" % SERVER_MODULE, code):
                continue
            code = CODE_PLACEHOLDER.sub("_", code)
            try:
                inner = ast.parse(code)
            except SyntaxError:
                unscanned.append("%s:%d" % (rel, node.lineno))
                continue

            def where(n, rel=rel, outer=node, code=code):
                text = ast.get_source_segment(code, n) or ""
                at = next((i for i in range(outer.lineno, outer.end_lineno + 1) if text and text in lines[i - 1]),
                          outer.lineno)
                return "%s:%d (code string)" % (rel, at)
            scans.append(_Scan(inner, where))
        for scan in scans:
            scan.find_aliases()
            scan.find_sites()
            rebinds += scan.rebinds
            reads += scan.reads
    rebound = {name for _, name, _ in rebinds}

    def order(site):
        return site[0].split(":")[0], int(re.search(r":(\d+)", site[0]).group(1)), site[1]
    return sorted(set(rebinds), key=order), sorted({r for r in reads if r[1] in rebound}, key=order), unscanned


def patch_guard(inventory=False):
    """Fail when a test assigns or patches, through the server module, a name that module only imports."""
    print("== patch guard", flush=True)
    rebinds, reads, unscanned = patch_sites()
    owned = server_top_level()
    if inventory:
        counts = {}
        for _, name, how in rebinds + reads:
            counts.setdefault(name, {}).setdefault(how, 0)
            counts[name][how] += 1
        for name in sorted(counts):
            print("  %-12s %s" % (name, ", ".join("%s %d" % kv for kv in sorted(counts[name].items()))))
        for site, name, how in rebinds + reads:
            print("  %s %s %s" % (site, name, how))
    bad = sorted({(name, site) for site, name, _ in rebinds + reads if name not in owned})
    for name, site in bad:
        print("  assign or patch %s on the module that owns it (%s; %s does not define it)" % (name, site, SERVER_FILE))
    for site in unscanned:
        print("  unscanned code string: %s" % site)
    print("== patch guard: %s, %d rebinding(s) and %d read(s) of %d name(s)" % (
        "PASS" if not bad else "FAIL", len(rebinds), len(reads), len({n for _, n, _ in rebinds})), flush=True)
    return not bad


def fast(args):
    ok = patch_guard(args.inventory)
    ok &= step("compile", [PY, "-m", "compileall", "-q"] + LINT_PATHS)
    ok &= step("lint", [PY, "-m", "ruff", "check", "--no-cache", "--select", LINT_FAIL] + LINT_PATHS)
    if FEATURE_MAP.is_dir():
        ok &= step("feature map", [PY, "-B", "docs/feature-map/check_features.py", "--no-gh"])
    else:
        print("== feature map: skipped, no docs/feature-map/ in this copy", flush=True)
    ok &= step("page build", [PY, "-B", "tools/page_build.py", "--check"])
    ok &= step("page build self-test", [PY, "-B", "tools/page_build.py", "--self-test"])
    narrative_comments()
    ok &= step("groups: " + " ".join(FAST), [PY, "-B", "tests/run_all.py", "--jobs", str(args.jobs),
                                             "--port-base", str(args.port_base)] + FAST)
    return ok


def demo(args):
    env = environment()
    env["TWIN_TEST_PORT"] = str(args.demo_port)
    return step("demo path", [PY, "-B", "tests/twin/demo/demo_path_check.py"], env)


def merge(args):
    record = out_root() / "reads-baseline" / "reads.json"
    if not record.exists():
        print("== reads: FAIL, no record at %s; run `gate.py reads record` on a known-good tree first" % record,
              flush=True)
        return False
    ok = fast(args)
    ok &= demo(args)
    ok &= step("groups: " + " ".join(MERGE), [PY, "-B", "tests/run_all.py", "--jobs", str(args.jobs),
                                              "--port-base", str(args.port_base)] + MERGE)
    ok &= reads(args, "compare")
    return ok


def full(args):
    return step("every group", [PY, "-B", "tests/run_all.py", "--jobs", str(args.jobs), "--port-base", str(args.port_base),
                                "--timeout", "1800"])


def summary_of(folder):
    groups = {}
    text = (Path(folder) / "summary.txt").read_text(encoding="utf-8")
    for line in text.splitlines():
        match = re.match(r"^(\S+)\s+(PASS|FAIL)\b.*?result: (ran=\d+ failed=\d+)?", line)
        if match:
            groups[match.group(1)] = (match.group(2), match.group(3) or "")
    return groups


def failed_tests(folder, group):
    log = Path(folder) / (group + ".log")
    if not log.exists():
        return set()
    names = set()
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        match = re.match(r"^(?:FAIL|ERROR):\s+(\S+)\s+\(([^)]+)\)", line) or re.match(r"^\s*FAIL\s+(.+)$", line)
        if match:
            names.add(re.sub(r"\d+", "#", " ".join(g for g in match.groups() if g).strip())[:200])
    return names


def compare(old, new):
    a, b = summary_of(old), summary_of(new)
    worse = []
    for group in sorted(set(a) | set(b)):
        before, after = a.get(group, ("absent", "")), b.get(group, ("absent", ""))
        new_failures = failed_tests(new, group) - failed_tests(old, group) if after[0] == "FAIL" else set()
        if before[0] != after[0] or new_failures:
            mark = "WORSE" if after[0] != "PASS" and (before[0] == "PASS" or new_failures) else "better" if after[0] == "PASS" else "same"
            print("%-6s %-13s %s %s -> %s %s" % (mark, group, before[0], before[1], after[0], after[1]))
            for name in sorted(new_failures):
                print("         new failure: %s" % name)
            if mark == "WORSE":
                worse.append(group)
    print("compare: %d group(s) worse than %s" % (len(worse), old))
    return not worse


def reads(args, what):
    env = environment()
    folder = out_root() / ("reads-baseline" if what == "record" else "reads-now")
    runs = folder / "runs"
    shutil.rmtree(folder, ignore_errors=True)
    runs.mkdir(parents=True)
    env["TWIN_RUNS"] = str(runs)
    port = args.demo_port + 1
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            print("== reads: port %d is in use" % port)
            return False
    base = "http://127.0.0.1:%d" % port
    server = subprocess.Popen([PY, "-B", "backend/twin/twin_server.py", "--port", str(port)], cwd=str(ROOT), env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(240):
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.25)

        def post(endpoint, body):
            req = urllib.request.Request(base + "/api/" + endpoint, data=json.dumps(body).encode(), method="POST",
                                         headers={"Content-Type": "application/json"})
            return urllib.request.urlopen(req, timeout=600).read()

        post("runs", {"run": READS_RUN, "as_of": READS_AT[0]})
        post("intake", {"run": READS_RUN, "as_of": READS_AT[0],
                        "email": "Sample: S-26-1159\nResult: detected\nReport: Synthetic lab report."})
        tool = [PY, "-B", "tests/twin/_tools/reads_identical.py"]
        kept = out_root() / "reads-baseline"
        if what == "record":
            return step("reads record", tool + ["record", "--base", base, "--run", READS_RUN, "--out", str(kept)], env)
        post("advance", {"run": READS_RUN, "as_of": READS_AT[1]})
        return step("reads compare", tool + ["compare", "--base", base, "--out", str(kept)], env)
    finally:
        server.terminate()
        server.wait(30)


def same_ast(ref):
    changed = subprocess.run(["git", "diff", "--name-only", ref, "--", "*.py"], cwd=str(ROOT),
                             capture_output=True, text=True, check=True).stdout.split()
    bad = []
    for name in changed:
        path = ROOT / name
        if not path.exists():
            bad.append(name + " (deleted)")
            continue
        before = subprocess.run(["git", "show", "%s:%s" % (ref, name)], cwd=str(ROOT), capture_output=True, check=False)
        if before.returncode != 0:
            bad.append(name + " (new file)")
            continue
        if ast.dump(ast.parse(before.stdout)) != ast.dump(ast.parse(path.read_bytes())):
            bad.append(name)
    print("same-ast: %d changed .py file(s), %d with a different tree%s" % (
        len(changed), len(bad), "".join("\n  " + b for b in bad)))
    return not bad


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["fast", "merge", "full", "compare", "reads", "same-ast", "guard"])
    parser.add_argument("more", nargs="*")
    parser.add_argument("--inventory", action="store_true", help="print every site the patch guard finds")
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--port-base", type=int, default=8811)
    parser.add_argument("--demo-port", type=int, default=8925)
    args = parser.parse_args()
    start = time.monotonic()
    if args.what == "compare":
        ok = compare(*args.more[:2])
    elif args.what == "reads":
        ok = reads(args, (args.more or ["compare"])[0])
    elif args.what == "same-ast":
        ok = same_ast((args.more or ["HEAD"])[0])
    elif args.what == "guard":
        ok = patch_guard(args.inventory)
    else:
        ok = {"fast": fast, "merge": merge, "full": full}[args.what](args)
    print("GATE %s %s in %.0f s" % (args.what, "PASS" if ok else "FAIL", time.monotonic() - start))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
