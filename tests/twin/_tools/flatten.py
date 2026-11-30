"""Flatten the twin test suites: write, for every test file the runner chain adapts at load time,
the exact source text Python executes today, so the files need no load-time patching.

    python -B tests/twin/_tools/flatten.py            write tests/twin/** and the generated report parts
    python -B tests/twin/_tools/flatten.py --verify   recompute, compare with the files on disk, compile everything

Nothing is retyped here. The adaptations come from the runners themselves:
  * stage-2b/run_2b_regressions.py is imported (module code only reads the history database and patches
    Path.read_text / SourceFileLoader.get_code in THIS process; main() is behind its __main__ guard) and its
    adapt_text(), ids(), HELPERS, ADAPTATIONS are used as they are.
  * review-fixes/run_hardening_regressions.py is NOT imported (its module code creates hardening-run/<argv[1]>
    under deck/). ADAPTED and the inline replacements of its main() are read from its syntax tree.
  * stage-8/run_regressions.py is NOT imported (it imports twin_server). Its inline text.replace(...) calls
    are read from its syntax tree and evaluated.
Reads deck/, never writes there. Runs no test and starts no server.
"""
import ast
import importlib.util
import json
from pathlib import Path
import re
import shutil
import sys

sys.dont_write_bytecode = True
TOOLS = Path(__file__).resolve().parent
DEST = TOOLS.parent                                   # tests/twin
REPO = DEST.parents[1]
TWIN = REPO / "deck" / "_working" / "twin"
BASE_RUNNER = TWIN / "stage-8" / "run_regressions.py"
HARD_RUNNER = TWIN / "review-fixes" / "run_hardening_regressions.py"
R2B_RUNNER = TWIN / "stage-2b" / "run_2b_regressions.py"

# Copied byte for byte (suites that run on their own, modules the suites import, small fixtures they read).
COPIES = [
    "stage-1/test_contract.py",            # loaded by stage-2/test_rule_contract.py (not in the 2b FILES map)
    "stage-2/frozen_integrity.py", "stage-2/check_query_fixtures.py",
    "stage-2b/test_stage2b.py", "stage-2b/browser_2b.py", "stage-2b/run_stage9_browser.py",
    "stage-2b/make_fixture_runs.py",
    "stage-3/frozen_integrity.py",
    "stage-4/integrity_check.py", "stage-4/support_checks.py", "stage-4/browser_checks.js",
    "stage-4/screen-fixtures.json",        # read by stage-6/test_mcp.py
    "stage-5/integrity_check.py", "stage-5/support_checks.py", "stage-5/browser_checks.py",
    "stage-6/mcp_client.py", "stage-6/integrity_check.py",
    "stage-8/integrity_check.py", "stage-8/browser_checks.py",
    "stage-9/integrity_check.py",
    "review-fixes/hardening_browser.py",
]
COPY_GLOBS = ["stage-*/frozen-*.json", "stage-*/retry-frozen-*.json"]
MAX_FIXTURE = 1_000_000


def load_2b():
    spec = importlib.util.spec_from_file_location("run_2b_regressions_for_flatten", R2B_RUNNER)
    module = importlib.util.module_from_spec(spec)
    saved = sys.argv
    sys.argv = [str(R2B_RUNNER)]
    try:
        spec.loader.exec_module(module)            # __name__ is not "__main__": main() does not run
    finally:
        sys.argv = saved
    return module


def tree_of(path, r2b):
    return ast.parse(r2b._read_text(path, encoding="utf-8"))


def function(tree, name):
    return next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)


def value(node, names):
    return eval(compile(ast.Expression(node), "<runner expression>", "eval"), dict(names))


def replace_calls(func, names):
    """(old, new, lineno) of every <text>.replace(old, new[, n]) in func whose arguments can be evaluated."""
    found = []
    for node in ast.walk(func):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "replace" \
                and len(node.args) >= 2:
            try:
                found.append((value(node.args[0], names), value(node.args[1], names), node.lineno))
            except NameError:
                pass
    return sorted(found, key=lambda x: x[2])


class Flattener:
    def __init__(self):
        self.r2b = r = load_2b()
        self.stats = {}
        # --- hardening runner, from its syntax tree
        hard = tree_of(HARD_RUNNER, r)
        adapted = next(ast.literal_eval(n.value) for n in hard.body if isinstance(n, ast.Assign)
                       and getattr(n.targets[0], "id", "") == "ADAPTED")
        # run_2b_regressions.main(): runner.ADAPTED = {k: [(ids(o), ids(n)) ...]}
        self.adapted = {k: [(r.ids(o), r.ids(n)) for o, n in v] for k, v in adapted.items()}
        hmain = function(hard, "main")
        consts = replace_calls(hmain, {})
        assert len(consts) == 1 and "endpoint" in consts[0][0], consts
        self.mcp_endpoint = consts[0][:2]
        old = next(n.value.value for n in ast.walk(hmain) if isinstance(n, ast.Assign)
                   and getattr(n.targets[0], "id", "") == "old" and isinstance(n.value, ast.Constant))
        live = [n for n in ast.walk(hmain) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "adapt"
                and isinstance(n.args[2], ast.List)]
        assert len(live) == 1
        self.live = value(live[0].args[2], {"old": old, "ADAPTED": self.adapted})
        # --- base runner, from its syntax tree
        bmain = function(tree_of(BASE_RUNNER, r), "main")
        self.reads = [c[:2] for c in replace_calls(bmain, {})]
        assert len(self.reads) == 3, self.reads
        engine_out = r.HERE / "regression-run" / "engine"       # STAGE of the base runner in group "engine"
        both = replace_calls(bmain, {"STAGE": engine_out, "Path": Path})
        self.parties = [c[:2] for c in both if c[:2] not in self.reads]
        assert len(self.parties) == 1, self.parties
        # --- 2b runner main(): STAGE replacement of the two script-style checks
        self.r2b_main = function(tree_of(R2B_RUNNER, r), "main")

    def stage_replace(self, group):
        out = self.r2b.HERE / "regression-run" / group
        calls = replace_calls(self.r2b_main, {"out": out})
        assert len(calls) == 1, calls
        return calls[0][:2]

    def layer_2b(self, rel):
        r = self.r2b
        path = TWIN / rel
        raw = r._read_text(path, encoding="utf-8")
        text = r.adapt_text(raw, path)
        # Statistics only: redo the steps and insist on the same result as the runner's own function.
        ids_n = sum(raw.count(k) for k in r.IDS)
        t = r.ids(raw)
        counts = []
        for old, new in r.ADAPTATIONS.get(rel, []):
            old, new = r.ids(old), r.ids(new)
            counts.append(t.count(old))
            t = t.replace(old, new)
        raw_n = copy_n = 0
        if rel in r.STATE_AWARE:
            raw_n, copy_n = t.count(r.RAW), t.count("shutil.copyfile(")
        helpers = rel in r.STATE_AWARE or rel in r.ADAPTATIONS
        assert r.APPLIED[rel]["id_and_sha_replacements"] == ids_n + raw_n + copy_n
        assert (r.HELPERS in text) == helpers and text.count(r.HELPERS) == int(helpers)
        self.stats[rel] = {"in_2b_FILES": True, "ids_sha": ids_n, "adaptations_2b": counts,
                           "sqlite3_connect_to__cws": raw_n, "copyfile_to__copy_with_state": copy_n,
                           "helpers_injected": helpers, "hardening": [], "base": [], "stage_replace": []}
        return raw, text

    def apply(self, rel, text, pairs, layer):
        for old, new in pairs:
            self.stats[rel][layer].append(text.count(old))
            text = text.replace(old, new)
        return text

    def flattened(self):
        """{relative path: final text}, each layer in the order the chain applies it."""
        r = self.r2b
        out = {}
        for rel in sorted(r.FILES.values()):
            raw, text = self.layer_2b(rel)
            if rel in ("stage-3/test_api.py", "stage-4/server-tests.py"):        # base runner, group reads
                text = self.apply(rel, text, self.reads, "base")
            elif rel == "stage-5/test_parties.py":                                # base runner, group engine
                text = self.apply(rel, text, self.parties, "base")
            elif rel == "stage-5/test_backend.py":                                # hardening adapt()
                text = self.apply(rel, text, self.adapted["backend"], "hardening")
            elif rel == "stage-6/test_mcp.py":                                    # hardening patched load
                text = self.apply(rel, text, [self.mcp_endpoint, *self.adapted["mcp"]], "hardening")
            elif rel == "stage-8/test_live.py":                                   # hardening group live
                text = self.apply(rel, text, self.live, "hardening")
            elif rel == "stage-9/browser_checks.py":                              # 2b main(), group browser9
                text = self.apply(rel, text, [self.stage_replace("browser9")], "stage_replace")
            elif rel == "stage-9/mcp_actions_check.py":                           # 2b main(), group mcpactions
                text = self.apply(rel, text, [self.stage_replace("mcpactions")], "stage_replace")
            self.stats[rel]["changed"] = text != raw
            out[rel] = text
        return out

    def copies(self):
        files = [TWIN / rel for rel in COPIES]
        for pattern in COPY_GLOBS:
            files += sorted(TWIN.glob(pattern))
        for f in files:
            assert f.is_file(), f
            assert f.suffix != ".json" or f.stat().st_size < MAX_FIXTURE, f
        return files

    def baked(self):
        r = self.r2b
        return {"A_ID": r.A_ID, "C_ID": r.C_ID, "PRES": r.PRES, "V1": r.V1, "V2": r.V2, "BETWEEN": r.BETWEEN,
                "FIRST_NOV4": r.FIRST_NOV4, "PARTIAL": r.PARTIAL, "A_DUE": r.A_DUE, "TOO_LATE": r.TOO_LATE,
                "OLD_SHA": r.OLD_SHA, "NEW_SHA": r.NEW_SHA, "IDS": r.IDS,
                "engine_folder": str(r.HERE / "regression-run" / "engine"),
                "parties_label": str(r.HERE / "build" / "full-1.sqlite"),
                "browser9_STAGE": str(r.HERE / "regression-run" / "browser9"),
                "mcpactions_STAGE": str(r.HERE / "regression-run" / "mcpactions")}


PATH_REFS = re.compile(
    r"parents\[|\bROOT\s*=|\bTWIN\s*=|\bHERE\s*=|\bSTAGE\s*=|\bRUNS\s*=|\bOUT\s*=|\bBUILD\s*=|\bRECORDS\s*=|\bBUILT\s*="
    r"|\bBASE\s*=|[\"'/\\]deck[\"'/\\]|\bdeck/|deck\\|_working|8766|TWIN_TEST_PORT|\.DECK\b|\.RUNS\b|\.DATABASES\b"
    r"|\.FROZEN\b|engine\.HERE|mcp_client\.HERE|TWIN_ASSUMPTIONS|twin_assumptions|assumptions\.json|sys\.path"
    r"|twin_server\.py|twin_mcp\.py|make_server\(|Popen\(|subprocess\.call|C:\\\\Users|C:\\Users|__file__"
    r"|STAGE\.parent|HERE\.parent|stage-\d|review-fixes|tempfile\.tempdir|environ")


def report_parts(flat, f):
    """Sections 5b and 5d of FLATTEN-REPORT.md, generated from the run."""
    lines = ["| File | IDs and SHA replaced (2b) | 2b ADAPTATIONS (match counts) | sqlite3.connect( -> _cws( "
             "| shutil.copyfile( -> _copy_with_state( | HELPERS injected | Hardening layer (match counts) "
             "| Base runner layer (match counts) | 2b STAGE replacement (match counts) | Differs from original |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    flags = []
    for rel, s in sorted(f.stats.items()):
        def cell(v):
            return "%d: %s" % (len(v), v) if v else "0"
        lines.append("| %s | %d | %s | %d | %d | %s | %s | %s | %s | %s |" % (
            rel, s["ids_sha"], cell(s["adaptations_2b"]), s["sqlite3_connect_to__cws"],
            s["copyfile_to__copy_with_state"], "yes" if s["helpers_injected"] else "no", cell(s["hardening"]),
            cell(s["base"]), cell(s["stage_replace"]), "yes" if s["changed"] else "NO (identical)"))
        for layer in ("adaptations_2b", "hardening", "base", "stage_replace"):
            for i, n in enumerate(s[layer]):
                if n != 1:
                    flags.append("- **%s**: %s replacement #%d matched **%d** times (not exactly once)"
                                 % (rel, layer, i + 1, n))
    lines += ["", "Replacements that did NOT match exactly once:", ""] + (flags or ["- none"])
    (TOOLS / "generated-5b.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    refs = []
    for path in sorted(p for p in DEST.rglob("*") if p.suffix in (".py", ".js") and TOOLS not in p.parents):
        rel = path.relative_to(DEST).as_posix()
        hits = [(n, line.strip()) for n, line in enumerate(
            f.r2b._read_text(path, encoding="utf-8").splitlines(), 1) if PATH_REFS.search(line)]
        refs.append("\n### %s (%d)\n" % (rel, len(hits)))
        refs += ["- `%s:%d` `%s`" % (rel, n, line[:170].replace("`", "'")) for n, line in hits]
    (TOOLS / "generated-5d.md").write_text("\n".join(refs) + "\n", encoding="utf-8", newline="\n")


def main():
    verify = "--verify" in sys.argv
    f = Flattener()
    flat = f.flattened()
    copies = f.copies()
    problems = []
    for rel, text in flat.items():
        target = DEST / rel
        data = text.encode("utf-8")
        if verify:
            if target.read_bytes() != data:
                problems.append("DIFFERS " + rel)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        compile(text, str(target), "exec")
    for src in copies:
        target = DEST / src.relative_to(TWIN)
        if verify:
            if target.read_bytes() != src.read_bytes():
                problems.append("COPY DIFFERS " + str(target))
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, target)
        if src.suffix == ".py":
            compile(src.read_bytes(), str(target), "exec")
    if verify:
        # Byte identity with the runner's own function, for the files where adapt_text is the only layer.
        r = f.r2b
        for rel in sorted(flat):
            s = f.stats[rel]
            if not (s["hardening"] or s["base"] or s["stage_replace"]):
                path = TWIN / rel
                direct = r.adapt_text(r._read_text(path, encoding="utf-8"), path).encode("utf-8")
                same = direct == (DEST / rel).read_bytes()
                print("adapt_text() == file on disk: %-38s %s (%d bytes)" % (rel, same, len(direct)))
                if not same:
                    problems.append("NOT IDENTICAL " + rel)
        for path in sorted(p for p in DEST.rglob("*.py")):
            compile(path.read_bytes(), str(path), "exec")
        print("compiled:", len(list(DEST.rglob("*.py"))), "python files; problems:", problems or "none")
        return not problems
    (TOOLS / "flatten-manifest.json").write_text(json.dumps(
        {"baked_values": f.baked(), "flattened": f.stats,
         "copied": [p.relative_to(TWIN).as_posix() for p in copies]}, indent=1, sort_keys=True) + "\n",
        encoding="utf-8", newline="\n")
    report_parts(flat, f)
    print("flattened", len(flat), "copied", len(copies))
    return True


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
