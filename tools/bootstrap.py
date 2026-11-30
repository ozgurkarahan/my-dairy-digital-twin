"""First steps after a clone: unpack the two alarm databases and build the twin's history.

    python -B tools/bootstrap.py                    unpack and check the databases, build the history if absent
    python -B tools/bootstrap.py --test-fixtures    also build the test fixtures in tests/fixtures/

Run it from the repository root. Standard library only. Run again, it does only what is missing.

1. Checks the Python version (3.12 or later).
2. Checks deck/data/records/*.sqlite.gz against deck/data/records/SHA256SUMS, unpacks each to its .sqlite file
   and checks that file too. A .sqlite file already there with the right SHA-256 is kept; with a wrong one,
   nothing is changed and the script stops.
3. When data/twin/twin.sqlite or its plant-state file is absent, builds and publishes the synthetic history with
   backend/tools/publish_history.py.
4. With --test-fixtures: runs the test group stage2b, which builds a full history in its output folder
   (TWIN_TEST_OUT, or tests/_out), and copies that build and its plant-state file to tests/fixtures/.
"""
import argparse
import gzip
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
RECORDS = ROOT / "deck" / "data" / "records"
SUMS = RECORDS / "SHA256SUMS"
PACKED = ("records.sqlite", "records-C.sqlite")
HISTORY = ROOT / "data" / "twin" / "twin.sqlite"
HISTORY_STATE = ROOT / "data" / "twin" / "twin-plant-state.sqlite"
FIXTURES = ROOT / "tests" / "fixtures"
FIXTURE_PAIR = ("full-1.sqlite", "full-1-plant-state.sqlite")
CHUNK = 1 << 20


class Refused(Exception):
    pass


def rel(path):
    try:
        return Path(path).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def read_sums():
    if not SUMS.is_file():
        raise Refused("%s is missing." % rel(SUMS))
    sums = {}
    for number, line in enumerate(SUMS.read_text(encoding="ascii").splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        if len(parts) != 2 or len(parts[0]) != 64:
            raise Refused("%s line %d is not '<sha256>  <file>'." % (rel(SUMS), number))
        sums[parts[1].lstrip("*")] = parts[0].lower()
    return sums


def unpack(name, sums):
    packed, target = RECORDS / (name + ".gz"), RECORDS / name
    for wanted in (name, name + ".gz"):
        if wanted not in sums:
            raise Refused("%s has no line for %s." % (rel(SUMS), wanted))
    if not packed.is_file():
        raise Refused("%s is missing." % rel(packed))
    if file_sha256(packed) != sums[name + ".gz"]:
        raise Refused("%s does not match %s: the file is damaged or changed. Restore it from git "
                      "(git checkout -- %s) and run this again." % (rel(packed), rel(SUMS), rel(packed)))
    if target.exists():
        if file_sha256(target) == sums[name]:
            print("  %s: present, SHA-256 checked" % rel(target))
            return
        raise Refused("%s is there but its SHA-256 does not match %s. Delete it and run this again."
                      % (rel(target), rel(SUMS)))
    part = target.with_name(target.name + ".part")
    digest = hashlib.sha256()
    try:
        with gzip.open(packed, "rb") as source, open(part, "wb") as out:
            for block in iter(lambda: source.read(CHUNK), b""):
                digest.update(block)
                out.write(block)
        if digest.hexdigest() != sums[name]:
            raise Refused("%s unpacks to bytes that do not match %s." % (rel(packed), rel(SUMS)))
        os.replace(part, target)
    finally:
        if part.exists():
            part.unlink()
    print("  %s: unpacked from %s, SHA-256 checked" % (rel(target), packed.name))


def run(args, env=None):
    print("  $ python " + " ".join('"%s"' % a if " " in a else a for a in args), flush=True)
    return subprocess.call([sys.executable] + args, cwd=str(ROOT), env=env)


def history():
    missing = [p for p in (HISTORY, HISTORY_STATE) if not p.exists()]
    if not missing:
        print("  %s and its plant-state file: present (kept)" % rel(HISTORY))
        return
    print("  %s %s absent: building the synthetic history (several minutes)" % (" and ".join(rel(p) for p in missing), "are" if len(missing) > 1 else "is"),
          flush=True)
    code = run(["-B", "backend/tools/publish_history.py", "--publish", "--what", "First install"])
    if code != 0 or not (HISTORY.exists() and HISTORY_STATE.exists()):
        raise Refused("the history build stopped (exit code %d); see its output above." % code)
    print("  %s: built" % rel(HISTORY))


def test_fixtures():
    if all((FIXTURES / name).is_file() for name in FIXTURE_PAIR):
        print("  tests/fixtures/: %s present (kept; delete them to build them again)" % " and ".join(FIXTURE_PAIR))
        return
    out_root = Path(os.environ.get("TWIN_TEST_OUT") or ROOT / "tests" / "_out")
    build = out_root / "stage2b" / "build"
    env = dict(os.environ)
    env.pop("TWIN_2B_HISTORY", None)        # build a history, do not check an existing one
    print("  building the test fixtures with group stage2b in %s (several minutes)" % build, flush=True)
    code = run(["-B", "tests/twin/groups/stage2b.py"], env=env)
    if code != 0:
        raise Refused("group stage2b failed (exit code %d); tests/fixtures/ was not changed." % code)
    FIXTURES.mkdir(parents=True, exist_ok=True)
    for name in FIXTURE_PAIR:
        if not (build / name).is_file():
            raise Refused("group stage2b left no %s." % (build / name))
    for name in FIXTURE_PAIR:
        part = FIXTURES / (name + ".part")
        shutil.copyfile(build / name, part)
        os.replace(part, FIXTURES / name)
        print("  tests/fixtures/%s: copied from %s" % (name, build / name))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--test-fixtures", action="store_true",
                        help="also build tests/fixtures/full-1.sqlite and its plant-state file (for the merge gate)")
    args = parser.parse_args()
    if sys.version_info < (3, 12):
        print("Refused: Python 3.12 or later is needed; this is %d.%d." % sys.version_info[:2])
        return 1
    try:
        print("1. Python %d.%d.%d" % sys.version_info[:3])
        print("2. Alarm databases")
        sums = read_sums()
        for name in PACKED:
            unpack(name, sums)
        print("3. History")
        history()
        if args.test_fixtures:
            print("4. Test fixtures")
            test_fixtures()
    except Refused as why:
        print("Refused: %s" % why)
        return 1
    print("""
Ready. Next:
  python -B backend/twin/twin_server.py --port 8766      the twin's server
  http://localhost:8766/twin.html                         the page
  python -B tests/gate.py fast                            the quick checks (tests/README.md)
  python -B tests/gate.py merge                           all checks; first this script with --test-fixtures, then `gate.py reads record` on a known-good tree (tests/README.md)""")
    return 0


if __name__ == "__main__":
    sys.exit(main())
