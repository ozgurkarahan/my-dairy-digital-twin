"""The one place that knows where the twin's files are.

Every other twin module takes its locations from here; none computes a path from its own
position. Each location can be replaced by an environment variable, so a hosted back end
can point elsewhere without a code change.

The old simulator under deck/ is frozen. The twin still uses three of its modules
(query_records, gen_records, real_roads), its assumptions.json, its two alarm databases and,
for the laboratory's place on the map, its map_info_assumptions.json.
Those modules find their own files from their own position, so they stay where they are
and this module puts their folder on the import path.
"""
import os
from pathlib import Path
import sys


def _place(variable, default):
    return Path(os.environ.get(variable) or default).resolve()


HERE = Path(__file__).resolve().parent
ROOT = _place("TWIN_ROOT", HERE.parents[1])

# The twin's own places.
FRONTEND = _place("TWIN_FRONTEND", ROOT / "frontend")           # what the server serves as pages
DATA = _place("TWIN_DATA", ROOT / "data")
HISTORY = DATA / "twin" / "twin.sqlite"                         # the published history, never written
RUNS = _place("TWIN_RUNS", DATA / "runs")                       # one folder per run: copy, plant state, ledger
TWIN_ASSUMPTIONS = HERE / "twin_assumptions.json"
PROCEDURES = _place("TWIN_PROCEDURES", ROOT / "procedures")     # the controlled documents, served read-only

# The frozen old simulator.
LEGACY_SIM = _place("TWIN_LEGACY_SIM", ROOT / "deck" / "sim")
LEGACY_RECORDS = _place("TWIN_LEGACY_RECORDS", ROOT / "deck" / "data" / "records")
LEGACY_ASSUMPTIONS = LEGACY_SIM / "assumptions.json"
LEGACY_MAP_INFO = LEGACY_SIM / "map_info_assumptions.json"     # the contract laboratory's place
RECORDS_A = LEGACY_RECORDS / "records.sqlite"
RECORDS_C = LEGACY_RECORDS / "records-C.sqlite"

for _folder in (HERE, LEGACY_SIM):
    if str(_folder) not in sys.path:
        sys.path.append(str(_folder))
