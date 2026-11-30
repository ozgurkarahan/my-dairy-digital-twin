"""Verify stage 9's permitted write boundary."""
import hashlib
import json
from pathlib import Path
import sys

STAGE = Path(__file__).resolve().parent
ROOT = STAGE.parents[3]
ALLOWED = {ROOT / "deck" / "sim" / name for name in
           ("twin_engine.py", "twin_server.py", "twin_rules.py", "twin_mcp.py", "TWIN-API.md")}
ALLOWED.update(ROOT / "deck" / name for name in ("twin.html", "twin-helper.html"))


def manifest():
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in ROOT.rglob("*") if p.is_file()
            and ".git" not in p.relative_to(ROOT).parts
            and p not in ALLOWED and not p.is_relative_to(STAGE.parent)}


if __name__ == "__main__":
    phase = sys.argv[1]
    current = manifest()
    (STAGE / ("frozen-" + phase + ".json")).write_text(json.dumps(current, indent=2))
    if phase == "after":
        before = json.loads((STAGE / "frozen-before.json").read_text())
        changed = [p for p in before.keys() | current.keys() if before.get(p) != current.get(p)]
        print(f"Frozen files: {len(current)}; changed/added/removed: {len(changed)}")
        print("\n".join(sorted(changed)))
        sys.exit(bool(changed))
    print(f"Frozen files before: {len(current)}")
