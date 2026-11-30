"""A resumable, synthetic records plant. Standard library only.

``Engine(path).step("2026-11-06T18:00")`` advances an operational event queue.
Only due transitions reach the source tables. Tracking is an atomic projection
of those records at the end of each step, using the existing source-only sync.
No simulator timeline, alarm world, scope, or answer key is used.

Stage 2b (15 November 2026): the plant's future (its work queue, counters and
clock) lives in its own file beside the records, ``<records>-plant-state.sqlite``,
attached as schema ``plant``. The records file holds records only. Farms are
sized from their cows (backend/twin/twin_assumptions.json), tankers unload into
raw-milk silos, make-lots draw silos empty, pallets exist from put-away, the
ERP posts a goods receipt per batch, samples are numbered at registration, the
lab issues on working days, deliveries arrive in opening hours, and findings
come from seeded sampling.

Incremental tracking (16 November 2026): a step updates the tracking tables
with what was written since the last projection, instead of rebuilding them
from the whole history. ``_sync`` is unchanged and stays the reference: it
builds a new file, any jump of more than seven days (so the published
history), and every case where the engine cannot be sure (see
``_rebuild_reason`` and ``_sync_touched``). The touched source records are
caught by TEMP triggers on the writing connection (``_watch``); they wait as
``touched:`` keys in the plant state until the next step has projected them.
"""

import argparse
from contextlib import contextmanager
from datetime import date, datetime, timedelta
import hashlib
import heapq
import json
import math
from pathlib import Path
import random
import re
import sqlite3
import zlib

try:
    from . import twin_paths as paths
except ImportError:
    import twin_paths as paths
import gen_records as schema  # frozen old simulator, found through twin_paths
import twin_indexes


HERE = Path(__file__).resolve().parent
VERSION = 4  # 4: stage 2b realism (farms, silos, pallets, lab calendar, plant state file)
STATE_SUFFIX = "-plant-state.sqlite"
FROZEN = paths.HISTORY.resolve()
TWIN_ASSUMPTIONS = paths.TWIN_ASSUMPTIONS
HOLD_DDL = (
    "hold_id TEXT PRIMARY KEY, target_type TEXT CHECK(target_type IN ('line','hall')), "
    "target_id TEXT, t_start TEXT, t_recorded TEXT, who TEXT, reason TEXT"
)
EQUIPMENT_DDL = (
    "line_id TEXT, hall TEXT, kind TEXT, machine_id TEXT, offcut_feeders TEXT, "
    "valid_from TEXT, valid_to TEXT"
)
PARTIES_DDL = (
    "gln TEXT, name TEXT, kind TEXT, town TEXT, country TEXT, "
    "valid_from TEXT, valid_to TEXT"
)
PALLETS_DDL = (
    "pallet_id TEXT, sscc TEXT, lot_id TEXT, packs INTEGER, cases INTEGER, customer_gln TEXT, channel TEXT, "
    "bin TEXT, t_put_away TEXT"
)
FARMS_DDL = (
    "farm_id TEXT, name TEXT, herd_size INTEGER, village TEXT, municipality TEXT, lat REAL, lon REAL, "
    "round_id TEXT, collection_every_days INTEGER, first_collection TEXT, valid_from TEXT, valid_to TEXT"
)
# Stage 2b source tables (layer 1). Each belongs to the system named by its prefix.
NEW_SOURCES = {
    # Milk collection system: the supplier master, with herd size and place.
    "mc_farms": "farm_id TEXT PRIMARY KEY, name TEXT, herd_size INTEGER, village TEXT, municipality TEXT, lat REAL, "
                "lon REAL, round_id TEXT, collection_every_days INTEGER, first_collection TEXT, valid_from TEXT, "
                "valid_to TEXT, t_recorded TEXT",
    # Milk reception: one whole tanker load into one silo.
    "mc_silo_receipts": "receipt_id TEXT PRIMARY KEY, run_id TEXT, silo_id TEXT, silo_lot_id TEXT, litres INTEGER, "
                        "t_start TEXT, t_end TEXT, t_recorded TEXT",
    # MES: a silo's content from its clean to its emptying (the raw-milk silo lot).
    "mes_silo_lots": "silo_lot_id TEXT PRIMARY KEY, silo_id TEXT, collection_date TEXT, t_first_in TEXT, t_emptied TEXT, "
                     "litres_in INTEGER, litres_out INTEGER, clean_cycle_id TEXT, t_recorded_start TEXT, t_recorded_end TEXT",
    # MES: milk drawn from a silo lot into a make-lot's vat.
    "mes_silo_draws": "draw_id TEXT PRIMARY KEY, silo_lot_id TEXT, silo_id TEXT, make_lot_id TEXT, order_no TEXT, "
                      "litres INTEGER, t_start TEXT, t_end TEXT, t_recorded TEXT",
    # WMS: a pallet (handling unit) from put-away, with its SSCC and cold-store bin.
    "wms_handling_units": "pallet_id TEXT PRIMARY KEY, sscc TEXT, lot_id TEXT, material_no TEXT, packs INTEGER, "
                          "cases INTEGER, customer_gln TEXT, channel TEXT, bin TEXT, t_put_away TEXT, t_recorded TEXT",
    # ERP: one goods receipt per batch at put-away (stock type unrestricted).
    "erp_goods_receipts": "material_doc TEXT PRIMARY KEY, batch TEXT, material_no TEXT, plant_id TEXT, "
                          "storage_location TEXT, stock_type TEXT, movement_type TEXT, packs INTEGER, pallets INTEGER, "
                          "t_posted TEXT, t_recorded TEXT",
}
# ---- incremental tracking -------------------------------------------------
# source_record_id of a source row, as SQL over its columns (the frozen map, plus the twin's own tables).
SOURCE_ID = dict(schema.SRC_ID)
SOURCE_ID.update({table: ddl.split()[0] for table, ddl in NEW_SOURCES.items()})
SOURCE_ID.update(mes_equipment="line_id||'@'||valid_from", mes_production_holds="hold_id")
# Source tables no tracking row is made from and no projection reads.
NOT_PROJECTED = {"tms_temp_log", "erp_plants", "erp_customer_contacts", "erp_batches", "erp_materials",
                 "cmms_equipment"}
QUALITY_SYSTEM = {table for table in schema.L1 if table.startswith("qms_")}
WATCHED = [table for table in SOURCE_ID if table not in NOT_PROJECTED]
# Small action tables: reconciled on every step, whoever wrote them (a stock status is a transition
# over all the statuses of its lot; tests and the server write them from their own connections).
ALWAYS = ("erp_stock_status", "mes_production_holds")
STAMPED = [table for table in WATCHED if table not in ALWAYS]
TRACKING = list(schema.L2) + ["trk_dictionary", "trk_equipment", "trk_parties", "trk_farms", "trk_pallets"]
ONE_SOURCE = {"trk_farms": "mc_farms", "trk_parties": "erp_customers", "trk_equipment": "mes_equipment",
              "trk_pallets": "wms_handling_units"}
MAX_INCREMENTAL_HOURS = 7 * 24   # a longer jump is rebuilt in full (and is what builds the published history)
PAGE_CACHE_KB = 64000            # the default 2 MB page cache thrashes during a full rebuild
TOUCHED = "touched:"
WEEKDAYS = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
DAIRY = (55.53612, 9.64472)  # Taulov, near Fredericia (deck/data/geo-places.js)


# One encoder, kept: json.dumps with these arguments builds the same encoder again on every call.
_ENCODER = json.JSONEncoder(sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def jd(value):
    return _ENCODER.encode(value)


def iso(value):
    return value.isoformat(timespec="minutes")


def at(day, minute=0):
    return iso(datetime.combine(day, datetime.min.time()) + timedelta(minutes=minute))


def plus(value, minutes):
    return iso(datetime.fromisoformat(value) + timedelta(minutes=minutes))


def stable_id(value):
    # SQLite's positive signed-integer range; collisions are rejected, not hidden.
    return int.from_bytes(hashlib.sha256(value.encode()).digest()[:8], "big") & ((1 << 63) - 1)


def lot_id(day, line, shift):
    return "L%02d%03d%d%s" % (day.year % 100, day.timetuple().tm_yday, line, shift)


def state_path(path):
    """The plant's own state file beside a records file: <stem>-plant-state.sqlite."""
    path = Path(path)
    return path.with_name(path.stem + STATE_SUFFIX)


FROZEN_STATE = state_path(FROZEN)


def attach_state(conn, path):
    """Attach the plant state of records file ``path`` as schema ``plant``.

    Call before any transaction (SQLite cannot attach inside one). Readers of
    records never call this: the API and the doors open the records file alone.
    A connection prepared here is a writer's: it gets a larger page cache and
    the triggers that note which source records it writes (``_watch``).
    """
    if not any(name == "plant" for _, name, _ in conn.execute("PRAGMA database_list")):
        if conn.in_transaction:
            raise ValueError("Attach the plant state before the transaction starts")
        conn.execute("ATTACH DATABASE ? AS plant", (str(state_path(path)),))
        conn.execute("PRAGMA cache_size=-%d" % PAGE_CACHE_KB)
    # Every connection that may write source rows of this plant is watched from here on.
    _watch(conn)


def _has_temp(conn, name):
    return bool(conn.execute("SELECT 1 FROM sqlite_temp_master WHERE name=?", (name,)).fetchone())


def _watch(conn):
    """Catch every write to a projected source table on this connection. Safe to call again.

    One TEMP trigger per table and operation writes the key ``touched:<table>:<source_record_id>``
    into the plant state, with the row's rowid (empty when the row is gone), in the writer's own
    transaction. A change of key leaves both the old and the new key. A write to a quality-system
    table leaves ``touched:*:<table>``: the next step rebuilds in full. Only DDL here: Python's
    sqlite3 would open a transaction before DML, and the engine must not find one it did not start.
    Nothing is installed (and the next step rebuilds in full) before the source tables exist.
    """
    if _has_temp(conn, "twin_capture"):
        return
    have = {row[0] for row in conn.execute("SELECT name FROM main.sqlite_master WHERE type='table'")}
    if not have.issuperset(WATCHED) or not any(name == "plant" for _, name, _ in conn.execute("PRAGMA database_list")) \
            or not conn.execute("SELECT 1 FROM plant.sqlite_master WHERE name='engine_state'").fetchone():
        return

    def mark(table, row):
        # DELETE then INSERT, not INSERT OR REPLACE: a trigger inherits the conflict rule of the
        # statement that fired it (an INSERT OR IGNORE would then never refresh the rowid).
        if table in QUALITY_SYSTEM:
            key, value = "'%s*:%s'" % (TOUCHED, table), "''"
        else:
            record = re.sub(r"\b([a-z_][a-z_0-9]*)\b", row + r".\1", SOURCE_ID[table])
            key = "'%s%s:' || COALESCE(%s,'')" % (TOUCHED, table, record)
            value = "NEW.rowid" if row == "NEW" else "''"
        return "DELETE FROM engine_state WHERE key=%s; INSERT INTO engine_state VALUES (%s,%s);" % (key, key, value)

    for table in WATCHED:
        for operation, rows in (("INSERT", ("NEW",)), ("UPDATE", ("OLD", "NEW")), ("DELETE", ("OLD",))):
            conn.execute("CREATE TEMP TRIGGER twin_%s_%s AFTER %s ON %s WHEN (SELECT v FROM twin_capture) BEGIN %s END"
                         % (table, operation.lower(), operation, table, " ".join(mark(table, row) for row in rows)))
    # Last, so that its presence means the whole set exists. 1 = capture on.
    conn.execute("CREATE TEMP TABLE twin_capture AS SELECT 1 AS v")


def km(a, b):
    """Great-circle distance in km between (lat, lon) pairs."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def value(entry):
    return entry["value"] if isinstance(entry, dict) and "value" in entry else entry


def span(entry):
    return entry["range"] if isinstance(entry, dict) and "range" in entry else entry


class Engine:
    """One writer, transaction per step; reopen the same path to resume.

    Queue entries are operational work orders / due reports, not a pre-generated
    history. Planning is lazy (one day at a time); source actuals stay unknown
    until their event. Exceptions roll back the entire step, clock included.
    The queue, counters and clock are in the attached ``plant`` state file.
    """

    def __init__(self, path, assumptions=None, days=90, seed=None, connection=None, twin_assumptions=None):
        self.path = Path(path)
        self.state_file = state_path(self.path)
        if self.path.resolve() == FROZEN or self.path.resolve() == FROZEN_STATE:
            raise ValueError("Publish the verified stage-2 history separately; use a working path")
        raw = json.loads(Path(assumptions or paths.LEGACY_ASSUMPTIONS).read_text(encoding="utf-8"))
        # Deliberate allowlist: scenarios, expectations, notice/recall clocks and
        # simulator answers cannot influence this engine, including its config hash.
        self.A = {key: raw[key] for key in ("plant", "products", "upstream", "movement")}
        self.A["calendar"] = {key: raw["calendar"][key] for key in
                              ("day0_date", "window_first_day", "sim_end_day", "sim_end_hour")}
        self.T = json.loads(Path(twin_assumptions or TWIN_ASSUMPTIONS).read_text(encoding="utf-8"))
        self.seed = raw["seed"] if seed is None else seed
        self.day0 = date.fromisoformat(self.A["calendar"]["day0_date"])
        self.pack_start = self.day0 + timedelta(days=self.A["calendar"]["window_first_day"] - days)
        self.first_day = self.pack_start - timedelta(days=self.A["upstream"]["ripening_days"] + 1)
        self.end = at(self.day0 + timedelta(days=self.A["calendar"]["sim_end_day"]),
                      self.A["calendar"]["sim_end_hour"] * 60)
        self.signature = hashlib.sha256(jd([VERSION, self.A, self.T, self.seed, days]).encode()).hexdigest()
        self.lines = {r["line"]: r for r in self.A["plant"]["lines"]}
        self.shifts = [{**s, "start": self.minute(s["start"]), "end": self.minute(s["end"])}
                       for s in self.A["plant"]["shifts"]]
        self.slots = [(s["id"], n) for s in self.shifts for n, line in self.lines.items()
                      if line["product"] == "sliced"]
        counts = self.A["upstream"]["make_lots_per_sliced_lot"]
        self.slot_j, offset = {}, 0
        for slot, count in zip(self.slots, counts):
            self.slot_j[slot] = (offset, count)
            offset += count
        self._build_farms()
        self._build_false_screen()
        self.deviations = self._deviations()
        self._build_customers()
        self._put_away_packs = {}
        self._put_sql = {}       # INSERT text per (table, columns): the same statement, not built again per row
        self._ahead = None       # inside a step: (until, heap of the queue rows due by then); see step
        self.projection = None   # how the last step updated tracking: mode none, incremental or full (and why)
        self._owns_connection = connection is None
        if self._owns_connection:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.exists() and not self.state_file.exists() and self._has_records(self.path):
                raise ValueError("The plant state file beside these records is missing: " + self.state_file.name)
            self.conn = sqlite3.connect(self.path)
        else:
            self.conn = connection
        try:
            attach_state(self.conn, self.path)
        except BaseException:
            self.close()
            raise
        for _, _, filename in self.conn.execute("PRAGMA database_list").fetchall():
            if filename and Path(filename).resolve() in (FROZEN, FROZEN_STATE):
                self.close()
                raise ValueError("The built history must never be opened for engine writes")
        if self._owns_connection:
            self.conn.execute("PRAGMA journal_mode=DELETE")
            self.conn.execute("PRAGMA plant.journal_mode=DELETE")
        if self.conn.execute("SELECT 1 FROM main.sqlite_master WHERE name='engine_state'").fetchone():
            self.close()
            raise ValueError("This records file still holds an engine queue (made before stage 2b); "
                             "rebuild it with the current engine")
        exists = self.conn.execute("SELECT 1 FROM plant.sqlite_master WHERE name='engine_state'").fetchone()
        if exists and not self.conn.execute("SELECT 1 FROM main.sqlite_master WHERE name='mes_pack_runs'").fetchone():
            # A plant state left beside a deleted records file has nothing to resume: start afresh.
            for (name,) in self.conn.execute("SELECT name FROM plant.sqlite_master WHERE type='table'").fetchall():
                self.conn.execute('DROP TABLE plant."' + name + '"')
            self.conn.commit()
            exists = None
        if exists:
            if self._get("signature") != self.signature:
                self.close()
                raise ValueError("Existing engine configuration differs; refusing incompatible resume")
        else:
            if self.conn.execute("SELECT 1 FROM main.sqlite_master WHERE name='mes_pack_runs'").fetchone():
                self.close()
                raise ValueError("Records exist but their plant state is missing; refusing to start over")
            with self._transaction():
                schema.create_l1(self.conn)
                self.conn.execute("ALTER TABLE erp_stock_status ADD COLUMN pallets TEXT")
                self.conn.execute("ALTER TABLE erp_batch_status ADD COLUMN packs INTEGER")
                for table, ddl in NEW_SOURCES.items():
                    self.conn.execute("CREATE TABLE " + table + " (" + ddl + ")")
                self.conn.execute("CREATE TABLE mes_equipment (" + EQUIPMENT_DDL + ", PRIMARY KEY(line_id,valid_from))")
                self.conn.execute("CREATE TABLE mes_production_holds (" + HOLD_DDL + ")")
                self.conn.execute("CREATE TABLE plant.engine_state (key TEXT PRIMARY KEY,value TEXT NOT NULL)")
                self.conn.execute("CREATE TABLE plant.engine_queue (event_id TEXT PRIMARY KEY,t_due TEXT NOT NULL,"
                                  "priority INTEGER NOT NULL,kind TEXT NOT NULL,payload TEXT NOT NULL)")
                self.conn.execute("CREATE INDEX plant.ix_engine_due ON engine_queue(t_due,priority,event_id)")
                self._set("signature", self.signature)
                self._set("moment", plus(at(self.first_day), -1))
                self._set("version", str(VERSION))
                for counter in ("sample_sequence", "material_doc_sequence"):
                    self._set(counter, "0")
                self._set("pallet_sequence", str(self.T["warehouse"]["first_pallet"] - 1))
                self._master()
                self._enqueue(at(self.first_day), "day", self.first_day.isoformat(), 0)
                self._sync()

    @staticmethod
    def _has_records(path):
        try:
            with sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True) as c:
                return bool(c.execute("SELECT 1 FROM sqlite_master WHERE name='mes_pack_runs'").fetchone())
        except sqlite3.Error:
            return False

    @contextmanager
    def _transaction(self):
        """Join a caller's transaction without committing or rolling it back."""
        nested = self.conn.in_transaction
        self.conn.execute("SAVEPOINT twin_engine" if nested else "BEGIN")
        try:
            yield
        except BaseException:
            if nested:
                self.conn.execute("ROLLBACK TO twin_engine")
                self.conn.execute("RELEASE twin_engine")
            else:
                self.conn.rollback()
            raise
        else:
            if nested:
                self.conn.execute("RELEASE twin_engine")
            else:
                self.conn.commit()

    @staticmethod
    def minute(value):
        h, m = map(int, value.split(":"))
        return h * 60 + m

    def rng(self, key):
        return random.Random("%s:%s" % (self.seed, key))

    @property
    def state(self):
        return {"moment": self._get("moment"), "seed": self.seed, "end": self.end,
                "first_day": self.first_day.isoformat(), "pack_start": self.pack_start.isoformat(),
                "pending_events": self.conn.execute("SELECT COUNT(*) FROM plant.engine_queue").fetchone()[0]}

    def _get(self, key):
        return self.conn.execute("SELECT value FROM plant.engine_state WHERE key=?", (key,)).fetchone()[0]

    def _set(self, key, value):
        self.conn.execute("INSERT OR REPLACE INTO plant.engine_state VALUES (?,?)", (key, value))

    def _next(self, counter):
        number = int(self._get(counter)) + 1
        self._set(counter, str(number))
        return number

    def _enqueue(self, when, kind, payload, priority=10):
        text = jd(payload)
        # jd([when, kind, text]), written out: a compact JSON array is its encoded items joined by commas.
        eid = hashlib.sha256(("[%s,%s,%s]" % (jd(when), jd(kind), jd(text))).encode()).hexdigest()
        self.conn.execute("INSERT INTO plant.engine_queue VALUES (?,?,?,?,?)", (eid, when, priority, kind, text))
        ahead = self._ahead
        if ahead is not None and when <= ahead[0]:
            heapq.heappush(ahead[1], (when, priority, eid, kind, text))

    def _put(self, table, row):
        columns = tuple(row)
        sql = self._put_sql.get((table, columns))
        if sql is None:
            sql = self._put_sql[table, columns] = "INSERT INTO %s (%s) VALUES (%s)" % (
                table, ",".join(columns), ",".join("?" for _ in columns))
        self.conn.execute(sql, tuple(row.values()))

    def _row_event(self, table, row, when, key=None, updates=None):
        self._enqueue(when, "row", [table, row, key, updates])

    def _span(self, table, row, key, start, end, completion):
        row.update(t_recorded_start=start, t_recorded_end=None)
        self._row_event(table, row, start)
        self._row_event(table, completion | {"t_recorded_end": end}, end, key, True)

    # ------------------------------------------------------------------ farms
    def season(self, day):
        """Per-day milk index of the month (Statistics Denmark ANI71), linear between mid-months."""
        index = self.T["farms"]["season_index"]["by_month"]
        mid = date(day.year, day.month, 15)
        if day >= mid:
            a = mid
            b = date(day.year + (day.month == 12), day.month % 12 + 1, 15)
        else:
            b = mid
            a = date(day.year - (day.month == 1), (day.month - 2) % 12 + 1, 15)
        fa, fb = index[MONTHS[a.month - 1]], index[MONTHS[b.month - 1]]
        return fa + (fb - fa) * (day - a).days / (b - a).days

    def _build_farms(self):
        """The supplier master, drawn once with the seed; the number of farms follows from the intake."""
        F, tk = self.T["farms"], self.T["tankers"]
        herd = F["herd_size"]
        yield_ = value(F["yield_litres_per_cow_day"])
        target = value(F["target_intake_litres_per_day"])
        def draw(median):
            r = self.rng("farms:herds")
            out, total = [], 0.0
            while total < target:
                cows = 0
                while not herd["min"] <= cows <= herd["max"]:
                    cows = round(r.lognormvariate(math.log(median), herd["sigma"]))
                factor = round(r.uniform(*span(F["farm_factor"])), 4)
                out.append((cows, factor))
                total += cows * yield_ * factor
            return out

        # Calibration: the median of the draw is set (bisection, same seed every try) so that the mean herd
        # of the farms actually drawn matches the cited national mean; the number of farms still follows
        # from the intake. The spread (sigma, bounds) is kept.
        cal = herd["calibration"]
        national = herd["national_mean"]
        lo, hi = cal["median_search"]
        for _ in range(60):
            median = (lo + hi) / 2
            drawn = draw(median)
            mean = sum(c for c, _ in drawn) / len(drawn)
            if abs(mean - national) <= cal["tolerance"] * national:
                break
            lo, hi = (median, hi) if mean < national else (lo, median)
        else:
            raise ValueError("Herd-size calibration did not reach the national mean")
        self.herd_calibration = {"median": round(median, 2), "farms": len(drawn), "mean": round(mean, 1),
                                 "min": min(c for c, _ in drawn), "max": max(c for c, _ in drawn)}
        villages = list(F["villages"])
        self.rng("farms:villages").shuffle(villages)
        if len(drawn) > 2 * len(villages):
            raise ValueError("Not enough villages for the farms (at most two a village)")
        place = self.rng("farms:places")
        per_village = {}
        farms = []
        for k, (cows, factor) in enumerate(drawn):
            v = villages[k % len(villages)]
            per_village[v["name"]] = per_village.get(v["name"], 0) + 1
            dist = place.uniform(0.2, F["jitter_km"])
            angle = place.uniform(0, 2 * math.pi)
            lat = v["lat"] + dist * math.cos(angle) / 111.32
            lon = v["lon"] + dist * math.sin(angle) / (111.32 * math.cos(math.radians(v["lat"])))
            farms.append(dict(farm_id="F-%04d" % (101 + k), name="%s farm %d" % (v["name"], per_village[v["name"]]),
                              herd_size=cows, village=v["name"], municipality=v.get("municipality"),
                              lat=round(lat, 5), lon=round(lon, 5), factor=factor))
        # Collection rounds: walk round the dairy by bearing, close a round when the next farm's
        # two-day milk would pass the round plan; alternate rounds between the two collection days.
        def bearing(f):
            return math.atan2(f["lon"] - DAIRY[1], f["lat"] - DAIRY[0])

        plan = value(tk["round_plan_litres"])
        every = value(F["collection_every_days"])
        def milk(f):
            return every * f["herd_size"] * yield_ * f["factor"]

        # Sweep with a short look-ahead: a farm that does not fit may wait while one of the next
        # few farms by bearing fills the tanker (fewer half-empty rounds).
        waiting, rounds = sorted(farms, key=lambda f: (bearing(f), f["farm_id"])), []
        while waiting:
            current, load = [waiting.pop(0)], 0.0
            load = milk(current[0])
            for f in list(waiting[:tk["round_look_ahead"]]):
                if load + milk(f) <= plan:
                    current.append(f)
                    waiting.remove(f)
                    load += milk(f)
            rounds.append(current)
        capacity = value(tk["capacity_litres"])
        peak = max(self.T["farms"]["season_index"]["by_month"].values()) * span(F["day_factor"])[1]
        self.rounds = []
        for i, members in enumerate(rounds):
            if every * sum(f["herd_size"] * yield_ * f["factor"] for f in members) * peak > capacity:
                raise ValueError("A collection round would not fit one tanker at the seasonal peak")
            # Visiting order: nearest farm first from the dairy, then the nearest next farm.
            order, here, left = [], DAIRY, list(members)
            while left:
                nxt = min(left, key=lambda f: (km(here, (f["lat"], f["lon"])), f["farm_id"]))
                order.append(nxt)
                left.remove(nxt)
                here = (nxt["lat"], nxt["lon"])
            rid = "R%02d" % (i + 1)
            for f in order:
                f["round_id"], f["parity"] = rid, i % 2
            self.rounds.append({"id": rid, "parity": i % 2, "farms": order})
        self.farms = sorted(farms, key=lambda f: f["farm_id"])

    def _build_false_screen(self):
        """The one zone 2 screen that the lab's confirmation clears: drawn with the seed among the routine
        zone 2 swabs taken at least eight days before the end (so its confirmation is in the history)."""
        last = date.fromisoformat(self.end[:10]) - timedelta(days=8)
        slots, day = [], self.pack_start
        while day <= last:
            for n in sorted(self.lines):
                if day.weekday() in schema.Z2_WEEKDAYS[n]:
                    slots.append((day.isoformat(), "LN-%d" % n))
            day += timedelta(days=1)
        self.false_screen = self.rng("false-screen").choice(slots) if slots else None

    def _build_customers(self):
        """The customers as data (twin_assumptions.json "customers", parity build 15 Nov 2026): per channel,
        in list order, each with its GLN, share of the channel, drive time and truck code."""
        self.customers = {c: [] for c in schema.CHANNELS}
        for entry in self.T["customers"]:
            channel = entry["channel"]
            k = len(self.customers[channel]) + 1
            self.customers[channel].append(dict(entry, gln=schema.gln(schema.GLN_PREFIX[channel], entry["gln_ref"]),
                                                code=channel[0] + ("" if k == 1 else str(k))))
        for channel, members in self.customers.items():
            if not members or abs(sum(c["share"] for c in members) - 1) > 1e-9:
                raise ValueError("Customer shares of channel %s must add up to 1" % channel)
            if channel != "export" and any(c["drive_hours"] is None for c in members):
                raise ValueError("A domestic customer of channel %s has no drive time" % channel)
        self.customer_by_gln = {c["gln"]: c for members in self.customers.values() for c in members}

    def _customer_for(self, channel, packs):
        """The customer of a lot's part for a channel: the one furthest below its share of the channel's
        packs put away so far (counting this part), first in list order on a tie. Deterministic."""
        members = self.customers[channel]
        if len(members) == 1:
            return members[0]
        got = self._packs_put_away(channel)
        total = sum(got.values()) + packs
        return max(members, key=lambda c: (c["share"] * total - got.get(c["gln"], 0), -members.index(c)))

    def _packs_put_away(self, channel):
        """Packs put away so far per customer of a channel. Read once in a step, then kept in step by
        _put_away, the only writer of wms_handling_units: adding up the whole table for every lot made
        a build's cost grow with the square of the history."""
        if channel not in self._put_away_packs:
            self._put_away_packs[channel] = dict(self.conn.execute(
                "SELECT customer_gln,SUM(packs) FROM wms_handling_units WHERE channel=? "
                "GROUP BY customer_gln", (channel,)).fetchall())
        return self._put_away_packs[channel]

    def _master(self):
        t = at(self.first_day)
        for channel in schema.CHANNELS:
            for c in self.customers[channel]:
                gln = c["gln"]
                self._row_event("erp_customers", dict(
                    customer_gln=gln, name=c["name"], channel=channel, town=c["town"], t_recorded=t,
                    sold_to_gln=schema.gln(schema.GLN_PREFIX[channel], c["sold_to_ref"]), ship_to_gln=gln), t)
                for i, role in enumerate(schema.CONTACT_ROLES, 1):
                    mailbox = role.replace(" ", "-") + ("" if c["gln_ref"] == 10 else "." + c["place_id"])
                    self._row_event("erp_customer_contacts", dict(contact_id=gln + "/" + str(i),
                        customer_gln=gln, role=role, channel="email",
                        email=mailbox + "@" + schema.MAIL_DOMAIN[channel],
                        phone="+00 0000 0000", t_recorded=t), t)
        self._row_event("erp_plants", dict(plant_id="DK01", name="Synthetic cheese dairy",
                         gln=schema.gln(schema.DAIRY_PLANT[2], 1), t_recorded=t), t)
        for kind in ("sliced", "grated", "block"):
            p = self.A["products"].get(kind, {})
            gtin = schema.DAIRY_PLANT[2] + schema.GTIN_ITEM[kind] if kind != "block" else None
            gtin = gtin + schema.gs1_digit(gtin) if gtin else None
            case = "1" + gtin[:-1] if gtin else None
            self._row_event("erp_materials", dict(material_no=schema.MATERIAL_NO[kind],
                description=p.get("name", "Block for ripening"), material_type="HALB" if kind == "block" else "FERT",
                legacy_code=self.product_code(kind), gtin=gtin,
                case_gtin=case + schema.gs1_digit(case) if case else None,
                pack_g=p.get("pack_grams"), packs_per_case=p.get("packs_per_case"),
                cases_per_pallet=p.get("cases_per_pallet"),
                case_net_kg=p.get("pack_grams", 0) * p.get("packs_per_case", 0) / 1000 or None,
                shelf_life_days=self.A["movement"]["shelf_life_days"] if p else None,
                storage="chilled" if p else "ripening", t_recorded=t), t)
        for n, line in self.lines.items():
            machine = "SL-%d" % line["slicer"] if line["slicer"] else "GR-%d" % n
            master = dict(line_id="LN-%d" % n, hall=line["hall"], kind=line["product"],
                          machine_id=machine, offcut_feeders=jd(["LN-%d" % x for x in line.get("offcuts_from_lines", [])]),
                          valid_from=t, valid_to=None)
            self._row_event("mes_equipment", master, t)
            for eq, kind in ((master["line_id"], "packing line"), (machine, line["product"])):
                self._row_event("cmms_equipment", dict(equipment_id=eq, equipment_no=eq,
                    functional_location="DK01-" + line["hall"], description="Synthetic " + kind,
                    kind=kind, hall=line["hall"], line_id=master["line_id"], hygiene_zone=1, t_recorded=t), t)
        every = value(self.T["farms"]["collection_every_days"])
        for f in self.farms:
            first = self.first_day
            while first.toordinal() % 2 != f["parity"]:
                first += timedelta(days=1)
            self._row_event("mc_farms", dict(farm_id=f["farm_id"], name=f["name"], herd_size=f["herd_size"],
                village=f["village"], municipality=f["municipality"], lat=f["lat"], lon=f["lon"],
                round_id=f["round_id"], collection_every_days=every, first_collection=first.isoformat(),
                valid_from=t, valid_to=None, t_recorded=t), t)

    def product_code(self, kind):
        if kind == "block":
            return None
        # Same legacy product identifiers as the source fixtures; no answer keys.
        base = "000000100001" if kind == "sliced" else "000000200002"
        return base + schema.gs1_digit(base)

    def make_id(self, day, j):
        """M + yy + block + - + sequence; 4-day blocks counted from 1 January, so a number never repeats
        within a calendar year (stage 2b point 8)."""
        rule = self.T["make_lot_numbering"]
        doy = day.timetuple().tm_yday - 1
        return "M%02d%02d-%02d" % (day.year % 100, doy // rule["block_days"],
                                   self.A["upstream"]["make_lots_per_day"] * (doy % rule["block_days"])
                                   + j + rule["first_sequence"])

    def lot_plan(self, day, shift, line):
        """Copied effective-rate / short-stop movement rule from gen_records."""
        n = line["line"]
        rel = (day - self.day0).days
        start = shift["start"] + line["start_minute"]
        end = shift["end"]
        r = self.rng("lot:%s:%s:%s" % (rel, shift["id"], n))
        ss = self.A["plant"]["short_stops"]
        count = r.randint(ss["per_lot_min"], ss["per_lot_max"])
        durations = [r.randint(ss["minutes_min"], ss["minutes_max"]) for _ in range(count)]
        free = end - start - 20 - sum(durations) - 5 * max(0, count - 1)
        cuts = sorted(r.randint(0, free) for _ in range(count))
        stops, acc = [], 0
        for i, (cut, duration) in enumerate(zip(cuts, durations)):
            s = start + 10 + cut + acc + 5 * i
            stops.append((s, s + duration))
            acc += duration
        segments, cur = [], start
        for s, e in stops:
            segments.append((cur, s))
            cur = e
        segments.append((cur, end))
        ppc = self.A["products"][line["product"]]["packs_per_case"]
        packs = sum(line["packs_per_hour"] * (b - a) // 60 for a, b in segments)
        packs -= packs % ppc
        return dict(id=lot_id(day, n, shift["id"]), start=start, end=end, packs=packs, stops=stops)

    def _day(self, day):
        self._collect(day)
        if day > self.first_day:
            self._make(day)
        if day >= self.pack_start:
            for shift in self.shifts:
                for line in self.lines.values():
                    self._packing(day, shift, line)
            self._sanitation_and_sampling(day)
            self._dispatch(day)
        tomorrow = day + timedelta(days=1)
        # End is a caller convenience, not a stop of the plant: live runs can
        # continue beyond it with the same rules.
        self._enqueue(at(tomorrow), "day", tomorrow.isoformat(), 0)

    # ------------------------------------------------------------- milk side
    def _collect(self, day):
        """Every second day each farm's two days of milk; rounds of the day by tanker; loads into silos."""
        F, tk, S = self.T["farms"], self.T["tankers"], self.T["silos"]
        yield_ = value(F["yield_litres_per_cow_day"])
        lo, hi = span(F["day_factor"])
        capacity = value(tk["capacity_litres"])
        speed, road = value(tk["speed_kmh"]), value(tk["road_factor"])
        pump, hook = value(tk["pump_litres_per_minute"]), value(tk["hookup_minutes"])
        rounds = [r for r in self.rounds if r["parity"] == day.toordinal() % 2]
        ids = tk["ids"]
        if len(rounds) > 2 * len(ids):
            raise ValueError("More collection rounds than two runs per tanker")

        def drive(a, b):
            return km(a, b) * road / speed * 60

        plans = []
        for i, rd in enumerate(rounds):
            pickups = []
            for f in rd["farms"]:
                litres = 0.0
                for d in (day - timedelta(days=1), day):
                    factor = self.rng("farmday:%s:%s" % (f["farm_id"], d.isoformat())).uniform(lo, hi)
                    litres += f["herd_size"] * yield_ * f["factor"] * self.season(d) * factor
                pickups.append((f, int(round(litres))))
            total = sum(x[1] for x in pickups)
            if total > capacity:
                raise ValueError("Tanker load over capacity: " + rd["id"])
            trip, here, legs = 0.0, DAIRY, []
            for f, litres in pickups:
                trip += drive(here, (f["lat"], f["lon"]))
                legs.append(trip)
                trip += hook + litres / pump
                here = (f["lat"], f["lon"])
            trip += drive(here, DAIRY)
            plans.append(dict(round=rd, tanker=ids[i % len(ids)], run_no=i // len(ids) + 1, pickups=pickups,
                              litres=total, trip=math.ceil(trip), legs=legs))
        bay_free = [0] * self.T["tankers"]["bays"]
        unload_end = {}
        for run_no in sorted({p["run_no"] for p in plans}):
            batch = []
            for k, p in enumerate(x for x in plans if x["run_no"] == run_no):
                if run_no == 1:
                    depart = self.minute(tk["first_depart"]) + k * tk["depart_gap_minutes"]
                else:
                    depart = unload_end[p["tanker"]] + tk["turnaround_minutes"]
                batch.append((depart + p["trip"], depart, p))
            for arrival, depart, p in sorted(batch, key=lambda x: (x[0], x[2]["round"]["id"])):
                bay = min(range(len(bay_free)), key=lambda b: (bay_free[b], b))
                start = max(arrival, bay_free[bay])
                end = start + value(tk["unload_extra_minutes"]) + math.ceil(p["litres"] / pump)
                bay_free[bay] = end
                unload_end[p["tanker"]] = end
                p.update(depart=depart, arrival=arrival, bay=bay + 1, unload_start=start, unload_end=end)
        if any(p["unload_end"] >= 23 * 60 for p in plans):
            raise ValueError("Milk collection crosses the planning day")
        # Silos: this collection day's group; whole loads, next silo when the load would not fit.
        group = list(range(1, S["count"] // 2 + 1)) if day.toordinal() % 2 == 0 else \
            list(range(S["count"] // 2 + 1, S["count"] + 1))
        cap = value(S["capacity_litres"])
        silo, level, opened = 0, 0, set()
        temp = self.T["tankers"]["temperature_c"]
        for p in sorted(plans, key=lambda x: (x["unload_start"], x["round"]["id"])):
            tid, run_no, rd = p["tanker"], p["run_no"], p["round"]
            rid = "%s/%s/%d" % (tid, day.isoformat(), run_no)
            ta, te = at(day, p["arrival"]), at(day, p["unload_end"])
            row = dict(run_id=rid, tanker_id=tid, route=rd["id"], run_date=day.isoformat(),
                       run_no=run_no, litres=None, t_arrive=ta, t_unload_end=None,
                       bay=p["bay"], t_depart=at(day, p["depart"]))
            self._span("mc_tanker_runs", row, {"run_id": rid}, ta, te,
                       dict(litres=p["litres"], t_unload_end=te))
            rr = self.rng("pickups:" + rid)
            for stop, ((farm, litres), leg) in enumerate(zip(p["pickups"], p["legs"]), 1):
                tp = at(day, round(p["depart"] + leg))
                pid = rid + "/" + str(stop)
                self._row_event("mc_farm_pickups", dict(pickup_id=pid, run_id=rid, farm_id=farm["farm_id"],
                    stop_no=stop, litres=litres, temp_c=round(rr.uniform(*temp), 1),
                    farm_sample_id="MILK/" + pid, t_pickup=tp, t_recorded=tp), tp)
            for k, (test, method, unit, limit) in enumerate(schema.INTAKE_TESTS, 1):
                tt = at(day, p["arrival"] + (8 if test == "antibiotic" else 2 + k))
                value_, result = {"antibiotic": (None, "negative"), "temperature": (4.6, "passed"),
                                  "acidity": (6.7, "passed"), "sensory": (None, "normal")}[test]
                self._row_event("mc_intake_tests", dict(test_id=rid + "/" + str(k), run_id=rid,
                    test=test, method=method, value=value_, unit=unit, result=result, limit_text=limit,
                    t_tested=tt, by_role="milk reception operator", t_recorded=tt), tt)
            if level + p["litres"] > cap:
                silo, level = silo + 1, 0
            if silo >= len(group):
                raise ValueError("A collection day needs more silos than its group holds")
            sid = "SILO-%d" % group[silo]
            slot = "RM-%s-S%d" % (day.strftime("%y%m%d"), group[silo])
            us = at(day, p["unload_start"])
            if slot not in opened:
                opened.add(slot)
                self._row_event("mes_silo_lots", dict(silo_lot_id=slot, silo_id=sid, collection_date=day.isoformat(),
                    t_first_in=us, t_emptied=None, litres_in=None, litres_out=None, clean_cycle_id=None,
                    t_recorded_start=us, t_recorded_end=None), us)
            level += p["litres"]
            self._row_event("mc_silo_receipts", dict(receipt_id=rid, run_id=rid, silo_id=sid, silo_lot_id=slot,
                litres=p["litres"], t_start=us, t_end=te, t_recorded=te), te)

    def _make(self, day):
        """A day's make-lots draw the previous day's milk: whole silos, first in first out."""
        up, C, S = self.A["upstream"], self.T["cheese"], self.T["silos"]
        prev = (day - timedelta(days=1)).isoformat()
        lots = self.conn.execute(
            "SELECT l.silo_lot_id,l.silo_id,l.t_first_in,SUM(r.litres) FROM mes_silo_lots l "
            "JOIN mc_silo_receipts r USING(silo_lot_id) WHERE l.collection_date=? "
            "GROUP BY l.silo_lot_id ORDER BY l.t_first_in,l.silo_lot_id", (prev,)).fetchall()
        if not lots:
            raise ValueError("No milk received the day before " + day.isoformat())
        yl = up["cheese_yield"]
        keep = (1 - yl["ripening_loss"]) * yl["packs_share"]
        target_day = day + timedelta(days=up["ripening_days"])
        items = []
        for shift in self.shifts:
            for line in self.lines.values():
                if line["product"] != "sliced":
                    continue
                plan = self.lot_plan(target_day, shift, line)
                total = plan["packs"] * self.A["products"]["sliced"]["pack_grams"] / 1000 / keep
                j0, count = self.slot_j[(shift["id"], line["line"])]
                for j in range(j0, j0 + count):
                    mid = self.make_id(day, j)
                    noise = self.rng("mkkg:" + mid).uniform(-yl["make_lot_kg_noise"], yl["make_lot_kg_noise"])
                    items.append((j, mid, max(1, round(total / count * (1 + noise)))))
        milk = sum(x[3] for x in lots)
        litres = schema.split_weighted(milk, [x[2] for x in items])
        per_kg = value(C["litres_per_kg"]) * (1 + self.rng("yield:" + day.isoformat()).uniform(
            -value(C["daily_variation"]), value(C["daily_variation"])))
        schedule = []
        for (j, mid, _), need in zip(items, litres):
            vat = j % up["vats"] + 1
            batch = j // up["vats"]
            minute = 420 + (vat - 1) * 15 + batch * (
                round(up["make_lot_vat_hours"] * 60) + up["make_lot_wash_minutes"])
            schedule.append((minute, j, mid, vat, need))
        remaining = [[x[0], x[1], x[3], x[3]] for x in lots]  # silo lot, silo, litres in, litres left
        current = 0
        for minute, j, mid, vat, need in sorted(schedule):
            ts, te = at(day, minute), at(day, minute + round(up["make_lot_vat_hours"] * 60))
            kg = int(round(need / per_kg / 10) * 10)
            order = "MAKE/" + mid
            row = dict(order_no=order, make_lot_id=mid, vat_id="VAT-%d" % vat, product="Semi-hard cheese",
                       kg=None, t_start=ts, t_end=None, process_order_no=order, material_no=schema.MATERIAL_NO["block"])
            self._span("mes_make_orders", row, {"order_no": order}, ts, te, dict(kg=kg, t_end=te))
            past_minutes = math.ceil(need * 60 / schema.PAST_FLOW_L_H)
            pt = at(day, minute + past_minutes)
            # Draws: the vat fills through the pasteuriser from the oldest silo still holding milk.
            left, part, cursor = need, 0, minute
            while left:
                lot, silo, litres_in, have = remaining[current]
                take = min(left, have)
                part += 1
                end = minute + past_minutes if take == left else cursor + max(1, round(past_minutes * take / need))
                self._row_event("mes_silo_draws", dict(draw_id=mid + "/" + str(part), silo_lot_id=lot, silo_id=silo,
                    make_lot_id=mid, order_no=order, litres=take, t_start=at(day, cursor), t_end=at(day, end),
                    t_recorded=at(day, end)), at(day, end))
                remaining[current][3] -= take
                left -= take
                if remaining[current][3] == 0:
                    emptied = at(day, end)
                    cs = plus(emptied, S["clean_start_after_minutes"])
                    ce = plus(cs, S["clean_minutes"])
                    cid = "SILO-CIP/" + lot
                    self._row_event("mes_silo_lots", dict(t_emptied=emptied, litres_in=litres_in, litres_out=litres_in,
                        clean_cycle_id=cid, t_recorded_end=emptied), emptied, {"silo_lot_id": lot}, True)
                    self._span("cip_cycles", dict(cycle_id=cid, equipment_id=silo,
                        circuit="raw milk " + silo.lower().replace("-", " "), programme="silo CIP (caustic and acid)",
                        temp_c=None, duration_min=None, t_start=cs, t_end=None, result=None),
                        {"cycle_id": cid}, cs, ce, dict(temp_c=75., duration_min=S["clean_minutes"], t_end=ce, result="passed"))
                    current += 1
                cursor = end
            pid = "PAST-%d" % ((vat - 1) % schema.PAST_UNITS + 1)
            prid = pid + "/" + mid
            pr = self.rng("past:" + mid)
            temp = round(pr.uniform(72.5, 73.1), 1)
            self._span("mes_pasteurisation", dict(record_id=prid, order_no=order, make_lot_id=mid,
                pasteuriser_id=pid, vat_id="VAT-%d" % vat, litres=None, t_start=ts, t_end=None,
                temp_limit_c=72.0, hold_limit_s=15.0), {"record_id": prid}, ts, pt,
                dict(litres=need, t_end=pt, temp_min_c=temp,
                     temp_max_c=round(temp + .5, 1), hold_s=16.0, flow_diversions=0,
                     result="passed", checked_by_role="process operator"))
            cs, ce = te, plus(te, up["make_lot_wash_minutes"])
            cid = "VAT-WASH/" + mid
            self._span("cip_cycles", dict(cycle_id=cid, equipment_id="VAT-%d" % vat,
                circuit="vat %d" % vat, programme="caustic wash", temp_c=None, duration_min=None,
                t_start=cs, t_end=None, result=None), {"cycle_id": cid}, cs, ce,
                dict(temp_c=75., duration_min=up["make_lot_wash_minutes"], t_end=ce, result="passed"))
        if any(x[3] for x in remaining):
            raise ValueError("Silo milk left after the day's make-lots")

    # ------------------------------------------------------------- packing
    def _offcut_sheet(self, day, shift):
        rule = self.T["offcut_sheets"]
        kept = rule["kept_pattern"]
        if kept["from"] <= day.isoformat() <= kept["to"]:
            return day.isoformat() in kept["present_days"]
        return self.rng("offcut-sheet:%s:%s" % (day.isoformat(), shift["id"])).random() >= value(rule["missing_share"])

    def _packing(self, day, shift, line):
        p = self.lot_plan(day, shift, line)
        lid, kind = p["id"], line["product"]
        ts, te = at(day, p["start"]), at(day, p["end"])
        if self.conn.execute(
                "SELECT 1 FROM mes_production_holds WHERE t_start<=? AND t_recorded<=? "
                "AND ((target_type='line' AND target_id=?) OR "
                "(target_type='hall' AND target_id IN (?,?)))",
                (ts, ts, "LN-%d" % line["line"], line["hall"],
                 "HALL-" + line["hall"].removeprefix("HALL-"))).fetchone():
            return
        n = line["line"]
        order = "PACK/" + lid
        bb = (day + timedelta(days=self.A["movement"]["shelf_life_days"])).isoformat()
        self._span("mes_pack_runs", dict(lot_id=lid, order_no=order, product_code=self.product_code(kind),
            line_id="LN-%d" % n, hall=line["hall"], slicer_id="SL-%d" % line["slicer"] if line["slicer"] else "GR-%d" % n,
            shift=shift["id"], t_start=ts, t_end=None, packs=None, rate_per_h=line["packs_per_hour"],
            pack_g=self.A["products"][kind]["pack_grams"], best_before=bb,
            process_order_no=order, material_no=schema.MATERIAL_NO[kind]),
            {"lot_id": lid}, ts, te, dict(t_end=te, packs=p["packs"]))
        if kind == "sliced":
            j0, count = self.slot_j[(shift["id"], n)]
            made = day - timedelta(days=self.A["upstream"]["ripening_days"])
            for j in range(j0, j0 + count):
                mid = self.make_id(made, j)
                # Quantity is read when consumed, not from a frozen answer.
                self._enqueue(ts, "consume", [lid, mid])
        elif self._offcut_sheet(day, shift):
            tr = at(day + timedelta(days=1), 480)
            for src in line.get("offcuts_from_lines", []):
                self._row_event("forms_offcut_sheets", dict(grated_lot_id=lid,
                    source_lot_id=lot_id(day, src, shift["id"]),
                    qty_kg=None, t_written=te, t_recorded=tr), tr)
        for i, (a, b) in enumerate(p["stops"], 1):
            sid = lid + "/STOP%d" % i
            self._span("mes_stops", dict(stop_id=sid, lot_id=lid, line_id="LN-%d" % n,
                t_start=at(day, a), t_end=None, reason="film change or line check"), {"stop_id": sid},
                at(day, a), at(day, b), dict(t_end=at(day, b)))
        # Batch, goods receipt and pallets are made when the lot is put away; the
        # quantity is read then (a stopped run puts away what it packed).
        self._enqueue(te, "put_away", [lid], 20)  # after the run-end record of the same minute
        # The same daily schedule gives the required Nov 1 sample naturally.
        if shift["id"] == "A":
            self._sample(day, "product", None, None, None, lid, at(day, 810), None, "routine")

    def _put_away(self, lid, when):
        """Palletise to the customers' orders, post the goods receipt, store the pallets."""
        run = self.conn.execute("SELECT line_id,packs,best_before,material_no,product_code FROM mes_pack_runs "
                                "WHERE lot_id=? AND t_recorded_end IS NOT NULL", (lid,)).fetchone()
        if run is None:
            raise ValueError("Put-away of a lot that has not ended: " + lid)
        line_id, packs, bb, material, code = run
        kind = self.lines[int(line_id.removeprefix("LN-"))]["product"]
        prod = self.A["products"][kind]
        self._put("erp_batches", dict(batch=lid, material_no=material, product_code=code, plant_id="DK01",
                                      line_id=line_id, t_produced=when, best_before=bb, t_recorded=when))
        self._put("erp_batch_status", dict(status_id="STATUS/" + lid, batch=lid, status="unrestricted",
                                           reason="normal production", case_id=None, decision_id=None,
                                           set_by_role="production operator", t_effective=when, t_recorded=when,
                                           supersedes=None, packs=packs))
        self._put("wms_stock_moves", dict(move_id="IN/" + lid, lot_id=lid, move_type="put_away",
                                          from_loc=line_id, to_loc="COLD", qty=packs, t_event=when, t_recorded=when))
        if not packs:
            return
        shares = schema.split_cases(packs, prod["packs_per_case"], prod["split_share"])
        bins = self.T["warehouse"]["bins"]
        size = len(bins["aisles"]) * bins["bays"] * bins["levels"]
        pallets = 0
        for channel in schema.CHANNELS:
            left = shares[channel]
            # The whole part of this lot for a channel goes to one customer of the channel (parity build).
            customer = self._customer_for(channel, left)["gln"] if left > 0 else None
            while left > 0:
                take = min(left, prod["packs_per_case"] * prod["cases_per_pallet"])
                number = self._next("pallet_sequence")
                slot = (number - self.T["warehouse"]["first_pallet"]) % size
                place = "COLD-%s-%02d-%d" % (bins["aisles"][slot // (bins["bays"] * bins["levels"])],
                                             slot % (bins["bays"] * bins["levels"]) // bins["levels"] + 1,
                                             slot % bins["levels"] + 1)
                self._put("wms_handling_units", dict(pallet_id="P%06d" % number,
                    sscc=schema.sscc(schema.DAIRY_PLANT[2], number), lot_id=lid, material_no=material,
                    packs=take, cases=take // prod["packs_per_case"],
                    customer_gln=customer, channel=channel,
                    bin=place, t_put_away=when, t_recorded=when))
                if channel in self._put_away_packs:
                    got = self._put_away_packs[channel]
                    got[customer] = got.get(customer, 0) + take
                pallets += 1
                left -= take
        self._put("erp_goods_receipts", dict(material_doc="49%08d" % self._next("material_doc_sequence"),
            batch=lid, material_no=material, plant_id="DK01", storage_location="COLD", stock_type="unrestricted",
            movement_type="101", packs=packs, pallets=pallets, t_posted=when, t_recorded=when))

    # ------------------------------------------------------------- cleaning and sampling
    def _deviations(self):
        """The planted cleaning deviations of the assumptions (cleaning.deviations), keyed by
        (date, equipment, clean type). Each names steps of its clean that were not done; the list
        holds data only, and an empty list gives the history without any deviation."""
        found = {}
        for d in self.T["cleaning"].get("deviations", []):
            kind = d["clean_type"]
            if kind not in ("daily_full", "deep", "short"):
                raise ValueError("A cleaning deviation needs a planned clean type: " + kind)
            names = [s[0] for s in schema.STEPS[kind]]
            skipped = d["steps_not_done"]
            if not skipped or any(names.count(s) != 1 for s in skipped):
                raise ValueError("A cleaning deviation must name steps of its clean, each once: %s" % skipped)
            key = (date.fromisoformat(d["date"]).isoformat(), d["equipment"], kind)
            if key in found:
                raise ValueError("Two cleaning deviations for one clean: %s" % (key,))
            found[key] = frozenset(skipped)
        return found

    def _clean(self, day, eq, kind, minute, duration, linked_site=None, reason=None):
        cid = "%s/%s/%s" % (day.isoformat(), eq, kind)
        if kind == "re_clean" and linked_site:
            cid += "/" + linked_site.replace(" ", "-")
        steps = list(zip(schema.STEPS[kind], schema.step_minutes(kind, duration)))
        # A planted deviation (cleaning.deviations): the steps not done take no time, so the clean
        # ends earlier than planned; it keeps its planned minutes and is still signed at its end.
        skipped = self.deviations.get((day.isoformat(), eq, kind), frozenset())
        ts, te = at(day, minute), at(day, minute + sum(m for (s, _, _), m in steps if s not in skipped))
        self._span("cip_manual_cleans", dict(clean_id=cid, equipment_id=eq, clean_type=kind,
            t_start=ts, t_end=None, signed_by_role=None, pre_start_check=None, t_pre_start_check=None,
            t_recorded_check=None, site=linked_site, reason=reason, planned_minutes=duration),
            {"clean_id": cid}, ts, te, dict(t_end=te, signed_by_role="sanitation"))
        elapsed = minute
        for i, ((step, chem, _), minutes) in enumerate(steps, 1):
            # A sanitation sheet is entered when the completed clean is signed.
            if step in skipped:
                # A step not done: not ticked, no signature, no time.
                self._row_event("cip_clean_steps", dict(clean_id=cid, step_no=i, step=step, chemical=chem,
                    done=0, signed_by_role=None, t_done=None, t_recorded=te), te)
                continue
            elapsed += minutes
            tt = at(day, elapsed)
            self._row_event("cip_clean_steps", dict(clean_id=cid, step_no=i, step=step, chemical=chem,
                done=1, signed_by_role="sanitation", t_done=tt, t_recorded=te), te)
        if kind != "short":
            check = at(date.fromisoformat(te[:10]), 345)
            if check <= te:
                check = plus(check, 1440)
            # docs/decision-lab-testing.md section 2: a deep clean is checked before
            # the start visually AND with a surface hygiene test (as the source
            # generator records it); a daily full clean has the visual check only.
            text = ("visual and surface hygiene test: pass" if kind == "deep"
                    else "visual pre-start check: pass")
            self._row_event("cip_manual_cleans", dict(pre_start_check=text,
                t_pre_start_check=check, t_recorded_check=check), check, {"clean_id": cid}, True)
        return cid

    def _sanitation_and_sampling(self, day):
        C = self.T["cleaning"]
        calendar = {eq: WEEKDAYS[name] for eq, name in C["calendar"].items()}
        for n, line in self.lines.items():
            eq = "SL-%d" % line["slicer"] if line["slicer"] else "GR-%d" % n
            lo, hi = C["short"]["minutes"]
            self._clean(day, eq, "short", self.minute(C["short"]["start"]),
                        self.rng("short:" + eq + day.isoformat()).randint(lo, hi))
            deep_day = calendar[eq]
            if day.weekday() == deep_day:
                self._clean(day, eq, "deep", self.minute(C["deep"]["start"]), C["deep"]["minutes"])
            else:
                lo, hi = C["daily_full"]["minutes"]
                step = C["daily_full"]["step"]
                minutes = self.rng("full:" + eq + day.isoformat()).randrange(lo, hi + 1, step)
                self._clean(day, eq, "daily_full", self.minute(C["daily_full"]["start"]), minutes)
            # The three-site swab of the first run after the deep clean, and a routine set
            # three days later: each machine swabbed on two days a week.
            verification = (day - timedelta(days=1)).weekday() == deep_day
            routine = (day - timedelta(days=4)).weekday() == deep_day
            if verification or routine:
                linked = "%s/%s/deep" % ((day - timedelta(days=1)).isoformat(), eq) if verification else None
                for i, site in enumerate(schema.ZONE1_SITES[eq[:2]]):
                    self._sample(day, "environmental swab", eq, site, 1, lot_id(day, n, "A"),
                                 at(day, 630 + i * 4), linked, "check_after_clean" if verification else "routine")
            if day.weekday() in schema.Z2_WEEKDAYS[n]:
                self._sample(day, "environmental swab", "LN-%d" % n, "frame", 2,
                             lot_id(day, n, "A"), at(day, 650), None, "routine")
        if day.weekday() in schema.Z3_WEEKDAYS:
            for hall, n in schema.HALL_LINE.items():
                for drain in ("drain 1", "drain 2"):
                    self._sample(day, "environmental swab", hall, drain, 3,
                                 lot_id(day, n, "A"), at(day, 660), None, "routine")

    def _sample(self, day, typ, eq, site, zone, lot, taken, linked, programme):
        """Plan a sample. Its number is given when the lab system registers it (stage 2b point 3)."""
        self._enqueue(plus(taken, 10), "sample", dict(day=day.isoformat(), typ=typ, eq=eq, site=site, zone=zone,
                                                      lot=lot, taken=taken, linked=linked, programme=programme))

    def _issue(self, ready, r):
        """The lab issues a report on working days in office hours (docs/decision-lab-testing.md says nothing
        of weekends, so there are none)."""
        L = self.T["lab"]
        office = L["office"]
        t = datetime.fromisoformat(plus(ready, r.randint(*span(L["validation_minutes"]))))
        opens, closes = self.minute(office["open"]), self.minute(office["close"])
        now = t.hour * 60 + t.minute
        if t.weekday() in office["weekdays"] and opens <= now < closes:
            return iso(t)
        d = t.date() if (now < opens and t.weekday() in office["weekdays"]) else t.date() + timedelta(days=1)
        while d.weekday() not in office["weekdays"]:
            d += timedelta(days=1)
        return at(d, opens + r.randint(*span(L["after_hours_minutes"])))

    def _register(self, s, when):
        day = date.fromisoformat(s["day"])
        typ, eq, site, zone, lot, taken = s["typ"], s["eq"], s["site"], s["zone"], s["lot"], s["taken"]
        sid = "S-%02d-%04d" % (day.year % 100, self._next("sample_sequence"))
        sample = dict(sample_id=sid, programme=s["programme"], sample_type=typ, equipment_id=eq,
            site=site, zone=zone, context="during_production" if eq else None, lot_id=lot,
            linked_cleaning_id=s["linked"], organism_target=schema.LISTERIA_LM if typ == "product" else schema.LISTERIA_BOTH,
            sampler_role="QA technician", t_taken=taken, t_recorded=when)
        self._put("lims_samples", sample)
        L = self.T["lab"]
        courier = L["courier"]
        sent = at(day, self.minute(courier["sent"]))
        self._row_event("lims_submissions", dict(submission_id="SUB/" + sid, sample_id=sid,
            lab_id="CL-1", agreement_no="AGR-2026-01", contact_role="quality manager", sent_how="courier, chilled",
            t_sent=sent, analysis=sample["organism_target"], method="ISO 11290-1; rapid screen",
            priority="routine", instructions="none", t_recorded=sent), sent)
        # Variation and the finding draws are keyed on the sample's facts, not on its number.
        key = "%s|%s|%s|%s|%s" % (taken, eq, site, lot, s["programme"])
        r = self.rng("lab:" + key)
        received = plus(sent, courier["transit_minutes"])
        lo, hi = span(L["method_hours"])
        due = self._issue(plus(received, round(r.uniform(lo, hi) * 60)), r)
        rate = value(self.T["sampling_findings"]["drain_listeria_spp_rate"])
        finding = (zone == 3 and s["programme"] == "routine"
                   and self.rng("drain:%s|%s|%s" % (s["day"], eq, site)).random() < rate)
        cleared = (zone == 2 and s["programme"] == "routine" and self.false_screen is not None
                   and (s["day"], eq) == tuple(self.false_screen))
        report = "REP/" + sid
        result = dict(result_id=report + "/v1", report_id=report, version=1, sample_id=sid,
            stage="presumptive" if finding or cleared else "screen", result="not_detected",
            listeria_spp="detected" if finding or cleared else (None if typ == "product" else "not_detected"),
            method="rapid screen", t_received=received, receipt_temp_c=4.,
            t_issued=due, t_recorded=due, supersedes=None, lab_sample_no="CL/" + sid,
            method_ref=schema.METHOD_SCREEN, test_portion="25 g" if typ == "product" else "one sponge",
            result_text="Listeria spp.: presumptive positive" if finding or cleared else "Listeria monocytogenes: not detected",
            species=None, t_analysis_start=plus(received, courier["analysis_start_minutes"]))
        self._row_event("lims_results", result, due)
        if finding or cleared:
            a, b = span(L["confirm_days"])
            confirm = self._issue(plus(due, r.randint(a * 1440, b * 1440)), r)
            result2 = result | dict(result_id=report + "/v2", version=2, stage="confirmed",
                t_issued=confirm, t_recorded=confirm, supersedes=result["result_id"],
                method="culture and identification", method_ref=schema.METHOD_IDENTIFY,
                species=schema.DRAIN_SPECIES if finding else None,
                listeria_spp="detected" if finding else "not_detected",
                result_text="Listeria innocua detected; L. monocytogenes not detected" if finding else "Confirmation: not detected")
            self._row_event("lims_results", result2, confirm)
        if finding:
            clean_day = date.fromisoformat(due[:10])
            self._clean(clean_day, eq, "re_clean", 1365, 45, site, "Routine drain finding: " + report)
            follow = clean_day + timedelta(days=1)
            self._sample(follow, typ, eq, site, zone,
                         lot_id(follow, schema.HALL_LINE[eq], "A"), at(follow, 660), None, "follow_up")

    # ------------------------------------------------------------- despatch
    def _dispatch(self, day):
        """At midnight, plan the morning's trucks from the pallets in the cold store (any lot put away
        before midnight, also one that ended after the previous midnight), 33 pallets a truck, each
        truck booked to arrive in its customer's opening hours."""
        if day <= self.pack_start:
            return
        mv, D = self.A["movement"], self.T["deliveries"]
        plan_at = at(day)
        blocked = self._stock_blocks(plan_at)
        kinds = {schema.MATERIAL_NO[k]: k for k in ("sliced", "grated")}
        # One truck serves one customer (parity build: several customers per channel, from the pallets' orders).
        all_pallets = {c["gln"]: [] for c in self.customer_by_gln.values()}
        since = at(day - timedelta(days=1))
        for pid, lid, packs, gln, material, put in self.conn.execute(
                "SELECT pallet_id,lot_id,packs,customer_gln,material_no,t_put_away FROM wms_handling_units h "
                "WHERE t_put_away<? AND NOT EXISTS (SELECT 1 FROM wms_pallets w WHERE w.pallet_id=h.pallet_id) "
                "ORDER BY t_put_away,pallet_id", (plan_at,)).fetchall():
            # Yesterday's production is booked whatever its stock status, as before stage 2b: a held lot is
            # taken off its truck at loading (_hold_transport), so other pallets keep their trucks and times.
            # Older stock left in the cold store is booked again only when it is not held or blocked.
            if put >= since or lid not in blocked:
                all_pallets[gln].append((pid, lid, packs, kinds[material]))
        trucks = []
        for channel in schema.CHANNELS:
            c = mv[channel]
            for k, cust in enumerate(self.customers[channel]):
                pals = all_pallets[cust["gln"]]
                drive = c["road_days"] * 1440 if channel == "export" else round(cust["drive_hours"] * 60)
                days_on_road = c["road_days"] if channel == "export" else 0
                for chunk_no, i in enumerate(range(0, len(pals), mv["truck_pallets"]), 1):
                    # Booked arrival: opening time plus one slot per earlier truck of this customer.
                    arrive = days_on_road * 1440 + c["open_hour"] * 60 + (chunk_no - 1) * value(D["slot_minutes"])
                    depart = arrive - drive
                    trucks.append((depart - mv["truck_load_minutes"], channel, k, chunk_no, drive,
                                   pals[i:i + mv["truck_pallets"]]))
        bay_free = [0] * D["bays"]
        for wanted_load, channel, k, chunk_no, drive, chunk in sorted(trucks, key=lambda x: (x[0], x[1], x[2], x[3])):
            bay = min(range(len(bay_free)), key=lambda x: (bay_free[x], x))
            load = max(wanted_load, bay_free[bay])
            dep = load + mv["truck_load_minutes"]
            bay_free[bay] = dep
            arrive = dep + drive
            c = mv[channel]
            if not c["open_hour"] * 60 <= arrive % 1440 < c["close_hour"] * 60:
                raise ValueError("A delivery would arrive outside its customer's opening hours")
            cust = self.customers[channel][k]
            truck = "TR-%s-%s-%02d" % (day.strftime("%y%j"), cust["code"], chunk_no)
            did = "DEL-" + truck
            td, ta = at(day, dep), at(day, arrive)
            customer = cust["gln"]
            self._row_event("erp_deliveries", dict(delivery_id=did, customer_gln=customer, truck_id=truck,
                t_goods_issue=td, t_eta=ta, t_delivered=None, t_recorded_issue=td,
                t_recorded_delivered=None, delivery_no=did), td)
            self._row_event("erp_deliveries", dict(t_delivered=ta, t_recorded_delivered=ta),
                            ta, {"delivery_id": did}, True)
            grouped = {}
            for pid, lid, packs, kind in chunk:
                grouped.setdefault((lid, kind), 0)
                grouped[(lid, kind)] += packs
                sscc = self.conn.execute("SELECT sscc FROM wms_handling_units WHERE pallet_id=?", (pid,)).fetchone()[0]
                self._row_event("wms_pallets", dict(pallet_id=pid, lot_id=lid, packs=packs,
                    truck_id=truck, t_load_start=at(day, load), t_recorded=td, sscc=sscc), td)
            for ln, ((lid, kind), packs) in enumerate(grouped.items(), 1):
                prod = self.A["products"][kind]
                self._row_event("erp_delivery_lines", dict(delivery_id=did, line_no=ln,
                    product_code=self.product_code(kind), lot_id=lid, packs=packs, t_recorded=td,
                    material_no=schema.MATERIAL_NO[kind], unit="CS", cases=packs // prod["packs_per_case"],
                    net_kg=packs * prod["pack_grams"] / 1000), td)
                self._row_event("wms_stock_moves", dict(move_id=did + "/" + lid, lot_id=lid,
                    move_type="load", from_loc="COLD", to_loc=truck, qty=packs,
                    t_event=at(day, load), t_recorded=td), td)
            self._transport(day, truck, did, customer, load, dep, arrive, chunk)

    def _transport(self, day, truck, did, customer, load, depart, arrive, pallets):
        td, ta = at(day, depart), at(day, arrive)
        end = arrive + 15 + len(pallets)
        te = at(day, end)
        car = schema.CARRIERS["export" if arrive - depart > 1440 else "domestic"]
        # Dedicated trip identifiers avoid claiming a reused vehicle is in two
        # places at once. Fleet size is not an output of this records twin.
        self._row_event("tms_shipments", dict(shipment_id=truck, shipment_no=truck, delivery_id=did,
            carrier_id=car[0], carrier_name=car[1], vehicle_id="V/" + truck, trailer_id="TRL/" + truck,
            seal_no="SEAL/" + truck, from_location="DK01", setpoint_c=3., band_low_c=2., band_high_c=4.,
            t_planned_depart=plus(td, -5), t_planned_arrive=plus(ta, -5), t_load_start=at(day, load),
            t_depart=None, t_recorded_plan=at(day, load), t_recorded_depart=None), at(day, load))
        self._row_event("tms_shipments", dict(t_depart=td, t_recorded_depart=td), td, {"shipment_id": truck}, True)
        stop = truck + "/1"
        self._row_event("tms_stops", dict(stop_id=stop, shipment_id=truck, stop_no=1, customer_gln=customer,
            delivery_id=did, t_planned_arrive=plus(ta, -5), t_arrive=None, t_unload_end=None, temp_at_door_c=None,
            t_recorded_plan=at(day, load), t_recorded_arrive=None, t_recorded_end=None), at(day, load))
        self._row_event("tms_stops", dict(t_arrive=ta, temp_at_door_c=3., t_recorded_arrive=ta),
                        ta, {"stop_id": stop}, True)
        self._row_event("tms_stops", dict(t_unload_end=te, t_recorded_end=te), te, {"stop_id": stop}, True)
        # Each product's own packs per case (stage 2b point 8).
        cases = sum(p[2] // self.A["products"][p[3]]["packs_per_case"] for p in pallets)
        self._row_event("tms_pod", dict(pod_id="POD/" + truck, stop_id=stop, shipment_id=truck,
            delivery_id=did, cmr_no="CMR/" + truck, t_signed=te, signed_by_role="customer goods-in",
            cases_delivered=cases, cases_received=cases, exceptions="none", note="received",
            temp_at_door_c=3., t_recorded=te), te)
        readings = []
        r = self.rng("temperature:" + truck)
        for minute in range(load // 15 * 15 + 15, end + 1, 15):
            opened = minute < depart or minute >= arrive
            temp = round(r.uniform(3.8, 5.6) if opened else r.uniform(2.7, 3.3), 1)
            readings.append((minute, temp, opened))
            tt = at(day, minute)
            self._row_event("tms_temp_log", dict(shipment_id=truck, t_reading=tt,
                trailer_id="TRL/" + truck, temp_c=temp, door_open=int(opened), t_recorded=tt), tt)
        cuts = list(range(depart + 360, arrive, 360)) + [end]
        previous = load
        for i, cut in enumerate(cuts, 1):
            seg = [x for x in readings if previous < x[0] <= cut]
            previous = cut
            if not seg:
                continue
            opened = [x[1] for x in seg if x[2]]
            closed = [x[1] for x in seg if not x[2]]
            tt = at(day, cut)
            self._row_event("tms_temp_reports", dict(report_id=truck + "/T" + str(i),
                shipment_id=truck, kind="at_delivery" if cut == end else "on_road",
                t_from=at(day, seg[0][0]), t_to=tt, readings=len(seg), temp_min_c=min(x[1] for x in seg),
                temp_max_c=max(x[1] for x in seg), temp_mean_c=round(sum(x[1] for x in seg) / len(seg), 1),
                door_openings=sum(1 for a, b in zip([False] + [x[2] for x in seg], [x[2] for x in seg]) if b and not a),
                door_max_c=max(opened) if opened else None, closed_min_c=min(closed) if closed else None,
                closed_max_c=max(closed) if closed else None, result="in_range", t_recorded=tt), tt)

    @staticmethod
    def _transport_id(payload):
        table, row, key, _ = payload
        values = row | (key or {})
        if table == "wms_pallets":
            return values["truck_id"]
        if table == "wms_stock_moves" and values.get("move_type") == "load":
            return values["to_loc"]
        if table in ("erp_deliveries", "erp_delivery_lines"):
            return values["delivery_id"].removeprefix("DEL-")
        if table == "tms_stops":
            return values.get("shipment_id") or values["stop_id"].rsplit("/", 1)[0]
        if table in ("tms_shipments", "tms_pod", "tms_temp_log", "tms_temp_reports"):
            return values["shipment_id"]
        return None

    def _hold_transport(self, truck, held, when):
        """Remove held stock from a booked trip, without repacking other stock.

        Pallet/load actuals are recorded at departure, so the queue is checked
        both when loading starts and before any departure record can be written.
        A later hold cannot recall a departed trip. Mixed trips retain their
        booked times (including the unloading slot) and original pallet/line IDs.
        """
        if self.conn.execute("SELECT 1 FROM erp_deliveries WHERE truck_id=?", (truck,)).fetchone():
            return False
        if self.conn.execute("SELECT 1 FROM tms_shipments WHERE shipment_id=? "
                             "AND t_recorded_depart IS NOT NULL", (truck,)).fetchone():
            return False
        queued = []
        for eid, due, priority, text in self.conn.execute(
                "SELECT event_id,t_due,priority,payload FROM plant.engine_queue "
                "WHERE kind='row' AND instr(payload,?)>0 ORDER BY t_due,priority,event_id",
                (truck,)).fetchall():
            payload = json.loads(text)
            if self._transport_id(payload) == truck:
                queued.append((eid, due, priority, payload))
        pallets = [payload[1] for _, _, _, payload in queued
                   if payload[0] == "wms_pallets" and payload[1]["t_load_start"] <= when]
        if not any(row["lot_id"] in held for row in pallets):
            return False
        self._ahead = None   # events leave the queue from here on: the step reads the due ones again
        remaining = [row for row in pallets if row["lot_id"] not in held]
        if not remaining:
            for eid, _, _, _ in queued:
                self.conn.execute("DELETE FROM plant.engine_queue WHERE event_id=?", (eid,))
            # Keep already-recorded plans and loading telemetry as historical
            # facts; only future actuals are cancelled. Departure stays NULL.
            return True
        cases = sum(payload[1]["cases"] for _, _, _, payload in queued
                    if payload[0] == "erp_delivery_lines" and payload[1]["lot_id"] not in held)
        for eid, due, priority, payload in queued:
            table, row, _, _ = payload
            if (table in ("wms_pallets", "erp_delivery_lines", "wms_stock_moves")
                    and row.get("lot_id") in held):
                self.conn.execute("DELETE FROM plant.engine_queue WHERE event_id=?", (eid,))
            elif table == "tms_pod":
                row.update(cases_delivered=cases, cases_received=cases)
                self.conn.execute("DELETE FROM plant.engine_queue WHERE event_id=?", (eid,))
                self._enqueue(due, "row", payload, priority)
        return True

    def _apply(self, kind, payload, when):
        if kind == "day":
            self._day(date.fromisoformat(payload))
        elif kind == "production_stop":
            hid, typ, target, start = payload
            self.stop_production((typ, target), start)
            self._set("production_hold:" + hid, when)
        elif kind == "consume":
            lid, mid = payload
            row = self.conn.execute("SELECT kg FROM mes_make_orders WHERE make_lot_id=? AND t_recorded_end<=?",
                                    (mid, when)).fetchone()
            if row is None:
                raise ValueError("A packing run has no completed make-lot: " + mid)
            self._put("mes_consumption", dict(lot_id=lid, input_lot_id=mid, input_type="make_lot",
                qty_kg=row[0] * (1 - self.A["upstream"]["cheese_yield"]["ripening_loss"]),
                t_scanned=when, t_recorded=when))
        elif kind == "put_away":
            self._put_away(payload[0], when)
        elif kind == "sample":
            self._register(payload, when)
        elif kind == "row":
            table, row, key, update = payload
            if update:
                sql = "UPDATE %s SET %s WHERE %s" % (
                    table, ",".join(c + "=?" for c in row), " AND ".join(c + "=?" for c in key))
                cursor = self.conn.execute(sql, tuple(row.values()) + tuple(key.values()))
                if cursor.rowcount != 1:
                    raise ValueError("Transition has no unique source row: " + table + " " + str(key))
            else:
                self._put(table, row)
        else:
            raise ValueError("Unknown operational transition " + kind)

    def stop_production(self, target, at):
        """React to an existing MES stop; never write an action source record.

        ``target`` is ``("line", "LN-n")`` or ``("hall", "HALL-X")``.
        Call within the engine transaction; step schedules this automatically.
        """
        self._ahead = None   # this takes events off the queue: the step reads the due ones again
        typ, name = target
        if typ not in ("line", "hall"):
            raise ValueError("Production stop target must be line or hall")
        if typ == "hall":
            name = name.removeprefix("HALL-")
        column = "line_id" if typ == "line" else "hall"
        lots = {row[0]: row for row in self.conn.execute(
            "SELECT lot_id,line_id,shift,t_start,t_end FROM mes_pack_runs WHERE " + column +
            "=? AND (t_end IS NULL OR t_end>?)", (name, at)).fetchall()}
        events = self.conn.execute(
            "SELECT event_id,t_due,priority,kind,payload FROM plant.engine_queue "
            "ORDER BY t_due,priority,event_id").fetchall()
        for _, _, _, kind, text in events:
            if kind != "row":
                continue
            table, row, key, update = json.loads(text)
            if table == "mes_pack_runs" and not update and row[column] == name:
                lots[row["lot_id"]] = (row["lot_id"], row["line_id"], row["shift"], row["t_start"], None)
        for lid, line_id, shift_id, start, _ in lots.values():
            future = start >= at
            packs = 0
            if not future:
                line = self.lines[int(line_id.removeprefix("LN-"))]
                shift = next(s for s in self.shifts if s["id"] == shift_id)
                day = date.fromisoformat(start[:10])
                plan = self.lot_plan(day, shift, line)
                minute = int((datetime.fromisoformat(at) -
                              datetime.combine(day, datetime.min.time())).total_seconds() // 60)
                cur = plan["start"]
                for a, b in plan["stops"] + [(plan["end"], plan["end"])]:
                    packs += line["packs_per_hour"] * max(0, min(a, minute) - cur) // 60
                    cur = b
                ppc = self.A["products"][line["product"]]["packs_per_case"]
                packs -= packs % ppc
                self.conn.execute("UPDATE mes_pack_runs SET t_end=?,packs=?,t_recorded_end=? WHERE lot_id=?",
                                  (at, packs, at, lid))
                self.conn.execute("UPDATE mes_stops SET t_end=?,t_recorded_end=? "
                                  "WHERE lot_id=? AND t_end IS NULL", (at, at, lid))
            for eid, due, priority, kind, text in events:
                payload = json.loads(text)
                if kind == "consume":
                    if future and payload[0] == lid:
                        self.conn.execute("DELETE FROM plant.engine_queue WHERE event_id=?", (eid,))
                    continue
                if kind == "put_away":
                    if payload[0] == lid:
                        self.conn.execute("DELETE FROM plant.engine_queue WHERE event_id=?", (eid,))
                        if not future:
                            self._enqueue(at, "put_away", payload, priority)
                    continue
                if kind == "sample":
                    # A product sample of a lot not yet sampled when the line stopped is never taken.
                    if (payload["typ"] == "product" and payload["lot"] == lid and payload["taken"] >= at):
                        self.conn.execute("DELETE FROM plant.engine_queue WHERE event_id=?", (eid,))
                    continue
                if kind != "row":
                    continue
                table, row, key, update = payload
                values = row | (key or {})
                if (values.get("lot_id", values.get("batch")) == lid
                        or (table == "mes_stops" and values.get("stop_id", "").startswith(lid + "/"))
                        or (future and table == "forms_offcut_sheets" and values.get("grated_lot_id") == lid)):
                    self.conn.execute("DELETE FROM plant.engine_queue WHERE event_id=?", (eid,))

    def _stock_blocks(self, when):
        latest = {}
        for lot, status in self.conn.execute(
                "SELECT lot_id,status FROM erp_stock_status WHERE t_effective<=? AND t_recorded<=? "
                "ORDER BY t_effective,t_recorded,rowid", (when, when)):
            latest[lot] = status
        return frozenset(lot for lot, status in latest.items() if status in ("hold", "blocked"))

    def _sync(self):
        """Rebuild the source-only projection; IDs depend on facts, not steps.

        The fixture sync has no scenario reads. It is intentionally reused, not
        its World/build/plan functions. Null recorded phases are not records.
        """
        for table in list(schema.L2) + ["trk_dictionary", "trk_equipment", "trk_parties", "trk_farms", "trk_pallets"]:
            self.conn.execute("DROP TABLE IF EXISTS main." + table)

        class NoCommit:
            # The existing pure projection commits at its end; the engine owns
            # the wider source+queue+projection transaction instead.
            def __init__(self, conn):
                object.__setattr__(self, "conn", conn)

            def __getattr__(self, name):
                return getattr(self.conn, name)

            def __setattr__(self, name, value):
                setattr(self.conn, name, value)

            def commit(self):
                pass

        factory = self.conn.row_factory
        try:
            schema.sync(NoCommit(self.conn))
        finally:
            self.conn.row_factory = factory
        # ERP rows are absolute stock states. The older tracking consumer sums
        # hold/release quantities, so project transitions, not repeated holds.
        blocked, latest = {}, {}
        for rid, lot, status, packs, effective, recorded, sequence, pallets in self.conn.execute(
                "SELECT status_id,lot_id,status,packs,t_effective,t_recorded,rowid,pallets "
                "FROM erp_stock_status ORDER BY t_recorded,t_effective,rowid").fetchall():
            before = blocked.get(lot, 0)
            rank = (effective, recorded, sequence)
            after = before
            if lot not in latest or rank > latest[lot]:
                latest[lot] = rank
                after = (packs or 0) if status in ("hold", "blocked") else 0
                blocked[lot] = after
            kind = "hold" if after >= before and status in ("hold", "blocked") else "release"
            self.conn.execute(
                "UPDATE trk_events SET event_type=?,qty=?,detail=? "
                "WHERE source_table='erp_stock_status' AND source_record_id=?",
                (kind, abs(after - before), jd({"pallets": json.loads(pallets)}) if pallets else None, rid))
        for rid, detail, sampler in self.conn.execute(
                "SELECT e.row_id,e.detail,s.sampler_role FROM trk_events e "
                "JOIN lims_samples s ON s.sample_id=e.source_record_id "
                "WHERE e.source_table='lims_samples' AND s.sampler_role<>'QA technician'").fetchall():
            self.conn.execute("UPDATE trk_events SET detail=? WHERE row_id=?",
                              (jd(json.loads(detail) | {"sampler": sampler}), rid))
        self._sync_stage2b()
        # The existing sync assigns positional IDs and emits null unfinished
        # phases. Canonicalize only its projection, never a generated scenario.
        for table in schema.L2:
            self.conn.execute("DELETE FROM " + table + " WHERE t_recorded IS NULL")
            if table == "trk_events":
                # The fixture projection includes a cycle's final result in its
                # start detail. A stepping plant cannot know that result yet.
                for rid, detail in self.conn.execute("SELECT row_id,detail FROM trk_events "
                        "WHERE source_table='cip_cycles' AND event_type='clean_start'").fetchall():
                    data = json.loads(detail)
                    data["result"] = None
                    self.conn.execute("UPDATE trk_events SET detail=? WHERE row_id=?", (jd(data), rid))
            cursor = self.conn.execute("SELECT * FROM " + table)
            width, rows = len(cursor.description), cursor.fetchall()
            self.conn.execute("DELETE FROM " + table)
            # The same rows, under the same ids, inserted in the same order as one by one: only the
            # statement is prepared once (a tuple encodes as the list did).
            rows = [(stable_id(table + jd(row[1:])),) + row[1:] for row in rows]
            if len({row[0] for row in rows}) != len(rows):
                raise ValueError("Duplicate tracking fact or stable-ID collision")
            self.conn.executemany("INSERT INTO %s VALUES (%s)" % (table, ",".join("?" * width)), rows)
        self.conn.execute("CREATE TABLE main.trk_equipment (" + schema.COMMON + "," + EQUIPMENT_DDL + ")")
        for row in self.conn.execute("SELECT * FROM mes_equipment ORDER BY line_id,valid_from").fetchall():
            line, hall, kind, machine, feeders, start, end = row
            rid = line + "@" + start
            self.conn.execute("INSERT INTO trk_equipment VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (stable_id("equipment:" + rid), "MES (production records)", "mes_equipment", rid,
                 start, start, None, line, hall, kind, machine, feeders, start, end))
        self.conn.execute("CREATE TABLE main.trk_parties (" + schema.COMMON + "," + PARTIES_DDL + ")")
        for gln, name, kind, town, recorded in self.conn.execute(
                "SELECT customer_gln,name,channel,town,t_recorded FROM erp_customers "
                "ORDER BY customer_gln").fetchall():
            # Country is absent from the source master; do not infer it from a GLN or town.
            self.conn.execute("INSERT INTO trk_parties VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (stable_id("party:" + gln + "@" + recorded), "ERP (customer master)", "erp_customers",
                 gln, recorded, recorded, None, gln, name, kind, town, None, recorded, None))
        self.conn.execute("CREATE TABLE main.trk_farms (" + schema.COMMON + "," + FARMS_DDL + ")")
        for row in self.conn.execute(
                "SELECT farm_id,name,herd_size,village,municipality,lat,lon,round_id,collection_every_days,"
                "first_collection,valid_from,valid_to,t_recorded FROM mc_farms ORDER BY farm_id").fetchall():
            fid, recorded = row[0], row[-1]
            self.conn.execute("INSERT INTO trk_farms VALUES (" + ",".join("?" * 19) + ")",
                (stable_id("farm:" + fid + "@" + row[10]), schema.SYSTEMS["mc"], "mc_farms", fid,
                 row[10], recorded, None) + tuple(row[:12]))
        # Pallets from put-away (stage 2b): number, SSCC, cold-store bin. A pallet's loading stays an event.
        self.conn.execute("CREATE TABLE main.trk_pallets (" + schema.COMMON + "," + PALLETS_DDL + ")")
        self.conn.execute(
            "INSERT INTO trk_pallets SELECT NULL,?,'wms_handling_units',pallet_id,t_put_away,t_recorded,NULL,"
            "pallet_id,sscc,lot_id,packs,cases,customer_gln,channel,bin,t_put_away FROM wms_handling_units "
            "ORDER BY pallet_id", (schema.SYSTEMS["wms"],))
        self.conn.execute("UPDATE trk_pallets SET row_id=-row_id")
        self.conn.executemany("UPDATE trk_pallets SET row_id=? WHERE row_id=?", [
            (stable_id("pallet:" + pid), rid)
            for rid, pid in self.conn.execute("SELECT row_id,pallet_id FROM trk_pallets").fetchall()])
        self.conn.execute("CREATE INDEX main.ix_trk_pallets_lot ON trk_pallets (lot_id, t_recorded)")
        # Parity build: event-time indexes, so a reading limited to recent days (plant window_days) need not
        # walk the whole history. Indexes only; no row changes.
        for table in schema.L2:
            self.conn.execute("CREATE INDEX main.ix_%s_evt ON %s (t_event)" % (table, table))
        self.conn.execute("CREATE INDEX main.ix_trk_events_type ON trk_events (event_type, t_event)")
        for hold in self.conn.execute("SELECT * FROM mes_production_holds ORDER BY t_start,hold_id").fetchall():
            hid, typ, target, start, recorded, who, reason = hold
            detail = jd(dict(who=who, target_type=typ, reason=reason))
            row = ("MES (production records)", "mes_production_holds", hid, start, recorded, None,
                   "production_hold", "equipment", target, target, "production", "stopped",
                   None, None, hid, detail)
            self.conn.execute("INSERT INTO trk_events VALUES (" + ",".join("?" for _ in range(17)) + ")",
                              (stable_id("production_hold:" + hid),) + row)
        for table, columns in {
            "trk_equipment": {"line_id": "Packing line LN-n", "hall": "Hall A or B", "kind": "sliced or grated",
                "machine_id": "SL-n or GR-n", "offcut_feeders": "JSON array of source LN-n identifiers",
                "valid_from": "Effective validity inclusive", "valid_to": "Effective validity exclusive; NULL open"},
        }.items():
            for column, meaning in columns.items():
                self.conn.execute("INSERT INTO trk_dictionary VALUES (?,?,?,?,?,?)",
                                  (table, column, meaning, None, "mes_equipment." + column, None))
        for column, meaning, origin in (
            ("gln", "Customer delivery-address number", "erp_customers.customer_gln"),
            ("name", "Synthetic customer name", "erp_customers.name"),
            ("kind", "retailer, wholesaler, manufacturer or export", "erp_customers.channel"),
            ("town", "Recorded town; NULL if not recorded", "erp_customers.town"),
            ("country", "NULL: country is not recorded in the source master", None),
            ("valid_from", "Effective validity inclusive", "erp_customers.t_recorded"),
            ("valid_to", "Effective validity exclusive; NULL open", None),
        ):
            self.conn.execute("INSERT INTO trk_dictionary VALUES (?,?,?,?,?,?)",
                              ("trk_parties", column, meaning, None, origin, None))
        for column, meaning, example in (
            ("farm_id", "Farm number in the milk collection system", "F-0101"),
            ("name", "Invented farm name, made from its village; no real farm", "Egtved farm 1"),
            ("herd_size", "Cows in the herd (dairy cows, dry cows included)", "245"),
            ("village", "Real village of the collection area near the farm", "Egtved"),
            ("municipality", "Municipality of the village", "Vejle Kommune"),
            ("lat", "Latitude of the (invented) farm place, WGS84", "55.61"),
            ("lon", "Longitude of the (invented) farm place, WGS84", "9.31"),
            ("round_id", "Collection round: the farms one tanker run visits together", "R04"),
            ("collection_every_days", "Days between two collections of the farm's tank", "2"),
            ("first_collection", "First collection date in this history; then every collection_every_days", "2026-06-15"),
            ("valid_from", "Effective validity inclusive", "2026-06-14T00:00"),
            ("valid_to", "Effective validity exclusive; NULL open", None),
        ):
            self.conn.execute("INSERT INTO trk_dictionary VALUES (?,?,?,?,?,?)",
                              ("trk_farms", column, meaning, example, "mc_farms." + column, None))
        for column, meaning, example in (
            ("pallet_id", "Pallet number, given at put-away and kept when loaded", "P100001"),
            ("sscc", "Serial shipping container code on the pallet label (GS1, 18 digits)", "395210010001000013"),
            ("lot_id", "Pack lot on the pallet", "L263053A"),
            ("packs", "Packs on the pallet", "1200"),
            ("cases", "Cases on the pallet", "60"),
            ("customer_gln", "Customer whose order the pallet was built for", "9521002000108"),
            ("channel", "retailer, wholesaler, manufacturer or export", "retailer"),
            ("bin", "Cold-store bin at put-away: aisle-bay-level", "COLD-A-01-1"),
            ("t_put_away", "Put-away time (also t_event)", "2026-11-01T14:00"),
        ):
            self.conn.execute("INSERT INTO trk_dictionary VALUES (?,?,?,?,?,?)",
                              ("trk_pallets", column, meaning, example, "wms_handling_units." + column, None))
        for table, column, val, meaning, example, origin in (
            ("trk_lots", "lot_type", "silo_lot", "A raw-milk silo's content from its clean to its emptying; qty the litres in",
             "RM-261031-S4", "mes_silo_lots"),
            ("trk_links", "link_type", "unloaded_into", "A whole tanker load unloaded into a silo lot (from the tanker run to the silo lot)",
             "T-1031/2026-10-31/1", "mc_silo_receipts"),
            ("trk_links", "link_type", "drawn_from", "Milk drawn from a silo lot into a make-lot's vat (from the silo lot to the make-lot); qty litres",
             "M2675-14/1", "mes_silo_draws"),
            ("trk_events", "event_type", "silo_emptied", "A silo lot drawn empty; its clean in place follows (ref_id the CIP cycle)",
             "RM-261031-S4", "mes_silo_lots"),
            ("trk_events", "event_type", "goods_receipt", "ERP goods receipt of a batch at put-away: qty packs, detail the stock type (unrestricted) and pallets",
             "4900000001", "erp_goods_receipts"),
            ("trk_events", "subject_type", "silo_lot", "A raw-milk silo lot", "RM-261031-S4", "mes_silo_lots.silo_lot_id"),
        ):
            self.conn.execute("INSERT INTO trk_dictionary VALUES (?,?,?,?,?,?)",
                              (table, column, meaning, example, origin, val))

    def _sync_stage2b(self):
        """Project the stage 2b sources. Copies only, like the fixture sync: silo lots and their links,
        pallets from put-away (replacing the load-time pallet rows), goods receipts, batch quantities."""
        insert = {table: "INSERT INTO %s (%s) VALUES (%s)" % (
            table, ",".join(schema.COMMON_COLS + schema.L2[table]),
            ",".join("?" * (len(schema.COMMON_COLS) + len(schema.L2[table])))) for table in schema.L2}
        execute = self.conn.execute

        def put(table, values):
            execute(insert[table], values)

        mes, mc, wms, erp = (schema.SYSTEMS[k] for k in ("mes", "mc", "wms", "erp"))
        for sl, silo, first, emptied, litres_in, cid, rec_start, rec_end in self.conn.execute(
                "SELECT silo_lot_id,silo_id,t_first_in,t_emptied,litres_in,clean_cycle_id,t_recorded_start,t_recorded_end "
                "FROM mes_silo_lots ORDER BY silo_lot_id").fetchall():
            if rec_end:
                put("trk_lots", (mes, "mes_silo_lots", sl, first, rec_end, None, sl, "silo_lot", "raw milk", litres_in, "L"))
                put("trk_events", (mes, "mes_silo_lots", sl, emptied, rec_end, None, "silo_emptied", "silo_lot", sl,
                                   silo, "production", "done", litres_in, "L", cid, None))
        for rid, run, silo, sl, litres, start, recorded in self.conn.execute(
                "SELECT receipt_id,run_id,silo_id,silo_lot_id,litres,t_start,t_recorded FROM mc_silo_receipts "
                "ORDER BY receipt_id").fetchall():
            put("trk_links", (mc, "mc_silo_receipts", rid, start, recorded, None, run, "tanker_run", sl, "silo_lot",
                              "unloaded_into", litres))
        for did, sl, silo, mid, litres, start, recorded in self.conn.execute(
                "SELECT draw_id,silo_lot_id,silo_id,make_lot_id,litres,t_start,t_recorded FROM mes_silo_draws "
                "ORDER BY draw_id").fetchall():
            put("trk_links", (mes, "mes_silo_draws", did, start, recorded, None, sl, "silo_lot", mid, "make_lot",
                              "drawn_from", litres))
        codes = dict(self.conn.execute("SELECT lot_id,product_code FROM mes_pack_runs").fetchall())
        for pid, sscc, lot, packs, cases, gln, channel, place, put_at, recorded in self.conn.execute(
                "SELECT pallet_id,sscc,lot_id,packs,cases,customer_gln,channel,bin,t_put_away,t_recorded "
                "FROM wms_handling_units ORDER BY pallet_id").fetchall():
            put("trk_lots", (wms, "wms_handling_units", pid, put_at, recorded, None, pid, "pallet", codes.get(lot),
                             packs, "packs"))
            put("trk_links", (wms, "wms_handling_units", pid, put_at, recorded, None, lot, "pack_lot", pid, "pallet",
                              "on_pallet", packs))
        # A pallet is one record from put-away: the load record keeps its own facts (truck, load time)
        # and no longer repeats the pallet and its lot link.
        self.conn.execute("DELETE FROM trk_lots WHERE source_table='wms_pallets' AND lot_id IN "
                          "(SELECT pallet_id FROM wms_handling_units)")
        self.conn.execute("DELETE FROM trk_links WHERE source_table='wms_pallets' AND link_type='on_pallet' AND to_id IN "
                          "(SELECT pallet_id FROM wms_handling_units)")
        for doc, batch, material, location, stock_type, movement, packs, pallets, posted, recorded in self.conn.execute(
                "SELECT material_doc,batch,material_no,storage_location,stock_type,movement_type,packs,pallets,t_posted,"
                "t_recorded FROM erp_goods_receipts ORDER BY material_doc").fetchall():
            put("trk_events", (erp, "erp_goods_receipts", doc, posted, recorded, None, "goods_receipt", "pack_lot", batch,
                               location, "storage", "done", packs, "packs", doc,
                               jd({"stock_type": stock_type, "movement_type": movement, "pallets": pallets,
                                   "material_no": material})))
        for rid, packs in self.conn.execute(
                "SELECT status_id,packs FROM erp_batch_status WHERE packs IS NOT NULL").fetchall():
            self.conn.execute("UPDATE trk_events SET qty=?,unit='packs' WHERE source_table='erp_batch_status' "
                              "AND source_record_id=?", (packs, rid))

    def _pending(self):
        """The source records written since the last projection: (key, rowid or '')."""
        return self.conn.execute("SELECT key,value FROM plant.engine_state WHERE key>=? AND key<? ORDER BY key",
                                 (TOUCHED, TOUCHED[:-1] + ";")).fetchall()

    def _stamp(self, outside=None):
        """A mark of the source tables as the last projection left them: the highest rowid of each.

        ``outside`` gives, per table, the rowids of pending records, which are left out, so that a
        row inserted through a watched connection does not look like an unknown writer. Kept in the
        records file's user_version (transactional; not a table, so no digest sees it). Never 0.
        """
        parts = []
        for table in STAMPED:
            skip = set((outside or {}).get(table, ()))
            if skip:
                top = next((row[0] for row in self.conn.execute(
                    "SELECT rowid FROM %s ORDER BY rowid DESC LIMIT %d" % (table, len(skip) + 1)) if row[0] not in skip), None)
            else:
                top = self.conn.execute("SELECT MAX(rowid) FROM " + table).fetchone()[0]
            parts.append((table, top))
        return (zlib.crc32(repr(parts).encode()) & 0x7FFFFFFF) | 1

    def _rebuild_reason(self, until):
        """Why this step must end in the full rebuild, or None when it may update tracking in place."""
        conn = self.conn
        if not _has_temp(conn, "twin_capture"):
            return "source writes are not captured on this connection"
        have = {row[0] for row in conn.execute("SELECT name FROM main.sqlite_master WHERE type='table'")}
        if not have.issuperset(TRACKING):
            return "a tracking table is missing"
        stamp = conn.execute("PRAGMA main.user_version").fetchone()[0]
        if not stamp:
            return "tracking was never stamped by a projection"
        jump = datetime.fromisoformat(until) - datetime.fromisoformat(self._get("moment"))
        if jump > timedelta(hours=MAX_INCREMENTAL_HOURS):
            return "a jump of more than %d hours" % MAX_INCREMENTAL_HOURS
        outside = {}
        for key, value in self._pending():
            table = key.split(":", 2)[1]
            if table == "*":
                return "a quality-system table was written"
            if value:
                outside.setdefault(table, []).append(int(value))
        if self._stamp(outside) != stamp:
            return "source rows changed without being captured"
        return None

    def _sync_touched(self):
        """Update tracking for the pending source records only. Returns None, or why a full rebuild is needed.

        The records to project again are the pending ones, every record whose projection reads a
        pending one (whatever happened to it: insert, update, delete or change of key), and all rows
        of the two action tables. They are copied, with the rows they look up, into an in-memory
        database with the same source schema; the reference ``_sync`` runs there unchanged; then the
        tracking rows of exactly those records are replaced in this file where they differ.
        Nothing is written to tracking before the last possible fallback has been ruled out.
        """
        main = self.conn
        targets = {}                      # source table -> {source_record_id: rowid, or None when gone}
        for key, value in self._pending():
            _, table, record = key.split(":", 2)
            if table == "*":
                return "a quality-system table was written"
            targets.setdefault(table, {})[record] = int(value) if value else None
        for table in ALWAYS:
            rows = main.execute("SELECT rowid,%s FROM %s" % (SOURCE_ID[table], table)).fetchall()
            known = [row[0] for row in main.execute(
                "SELECT source_record_id FROM trk_events WHERE source_table=? UNION "
                "SELECT source_record_id FROM trk_evidence WHERE source_table=?", (table, table))]
            if rows or known or table in targets:
                records = targets.setdefault(table, {})
                for record in known:
                    records.setdefault(record, None)
                for rowid, record in rows:
                    records[record] = rowid
        if not targets:
            self.projection = dict(mode="none", records=0)
            return None
        if "erp_customers" in targets and main.execute("SELECT 1 FROM erp_delivery_lines LIMIT 1").fetchone():
            return "a customer changed after delivery lines exist"

        def readers(table, record_sql, column, value):
            for rowid, record in main.execute("SELECT rowid,%s FROM %s WHERE %s=?" % (record_sql, table, column),
                                              (value,)).fetchall():
                targets.setdefault(table, {}).setdefault(record, rowid)

        # Readers of a touched record. A clean step is only read by its clean; it has no rows of its own.
        for record in targets.pop("cip_clean_steps", {}):
            clean = record.rsplit("/", 1)[0]
            row = main.execute("SELECT rowid FROM cip_manual_cleans WHERE clean_id=?", (clean,)).fetchone()
            targets.setdefault("cip_manual_cleans", {}).setdefault(clean, row[0] if row else None)
        for record in list(targets.get("lims_samples", {})):
            readers("lims_results", SOURCE_ID["lims_results"], "sample_id", record)
        for record in list(targets.get("erp_deliveries", {})):
            readers("erp_delivery_lines", SOURCE_ID["erp_delivery_lines"], "delivery_id", record)
        for record in list(targets.get("mes_pack_runs", {})):
            readers("wms_handling_units", SOURCE_ID["wms_handling_units"], "lot_id", record)
            readers("wms_pallets", SOURCE_ID["wms_pallets"], "lot_id", record)
        for record in list(targets.get("wms_handling_units", {})):
            readers("wms_pallets", SOURCE_ID["wms_pallets"], "pallet_id", record)

        # Rows the targets look up: copied as context, their own tracking rows are not written.
        context = {}

        def lookup(table, sql, args=()):
            context.setdefault(table, set()).update(row[0] for row in main.execute(sql, args).fetchall())

        for record in targets.get("cip_manual_cleans", {}):
            lookup("cip_clean_steps", "SELECT rowid FROM cip_clean_steps WHERE clean_id=?", (record,))
        for rowid in targets.get("lims_results", {}).values():
            if rowid:
                lookup("lims_samples", "SELECT s.rowid FROM lims_samples s JOIN lims_results r "
                                       "ON r.sample_id=s.sample_id WHERE r.rowid=?", (rowid,))
        if targets.get("erp_delivery_lines"):
            lookup("erp_customers", "SELECT rowid FROM erp_customers")
            for delivery in {record.rsplit("/", 1)[0] for record in targets["erp_delivery_lines"]}:
                lookup("erp_deliveries", "SELECT rowid FROM erp_deliveries WHERE delivery_id=?", (delivery,))
        lots = set()
        for table in ("wms_pallets", "wms_handling_units"):
            for record, rowid in targets.get(table, {}).items():
                if rowid:
                    lots.update(row[0] for row in main.execute(
                        "SELECT lot_id FROM %s WHERE rowid=?" % table, (rowid,)).fetchall())
                    if table == "wms_pallets":
                        lookup("wms_handling_units", "SELECT rowid FROM wms_handling_units WHERE pallet_id=?", (record,))
        for lot in lots:
            lookup("mes_pack_runs", "SELECT rowid FROM mes_pack_runs WHERE lot_id=?", (lot,))

        scratch = sqlite3.connect(":memory:")
        try:
            for name, ddl in main.execute("SELECT name,sql FROM main.sqlite_master WHERE type='table'").fetchall():
                if name in SOURCE_ID:
                    scratch.execute(ddl)
            wanted = {table: {rowid for rowid in records.values() if rowid} for table, records in targets.items()}
            for table, rowids in context.items():
                wanted.setdefault(table, set()).update(rowids)
            for table, rowids in wanted.items():
                names = [row[1] for row in main.execute("PRAGMA main.table_info(%s)" % table)]
                found, rowids = {}, sorted(rowids)
                for i in range(0, len(rowids), 500):
                    chunk = rowids[i:i + 500]
                    rows = [tuple(row) for row in main.execute(
                        "SELECT %s,rowid,* FROM %s WHERE rowid IN (%s)" % (SOURCE_ID[table], table, ",".join("?" * len(chunk))),
                        chunk).fetchall()]
                    found.update((row[1], row[0]) for row in rows)
                    scratch.executemany("INSERT INTO %s (rowid,%s) VALUES (?,%s)" % (
                        table, ",".join(names), ",".join("?" * len(names))), [row[1:] for row in rows])
                for record, rowid in targets.get(table, {}).items():
                    if rowid and found.get(rowid, record) != record:
                        return "a pending record no longer is the row it was"
            own = self.conn
            self.conn = scratch
            try:
                self._sync()              # the reference projection, on the few rows
            finally:
                self.conn = own
            pairs = {(table, record) for table, records in targets.items() for record in records}
            fresh = {}
            for trk in TRACKING:
                if trk != "trk_dictionary":
                    for row in scratch.execute("SELECT * FROM " + trk).fetchall():
                        if (row[2], row[3]) in pairs:
                            fresh.setdefault(trk, {}).setdefault((row[2], row[3]), []).append(row)
        finally:
            scratch.close()

        for trk in schema.L2:
            main.execute("CREATE INDEX IF NOT EXISTS main.ix_%s_src ON %s (source_table, source_record_id)" % (trk, trk))
        by_table = {}
        for table, record in pairs:
            by_table.setdefault(table, []).append(record)
        deleted = inserted = 0
        for trk in TRACKING:
            if trk == "trk_dictionary":
                continue
            new = fresh.get(trk, {})
            for table, records in by_table.items():
                if ONE_SOURCE.get(trk, table) != table:
                    continue
                old = {}
                for i in range(0, len(records), 500):
                    chunk = records[i:i + 500]
                    if trk == "trk_pallets":
                        sql, args = "row_id IN (%s)", [stable_id("pallet:" + record) for record in chunk]
                    else:
                        sql, args = "source_table=? AND source_record_id IN (%s)", [table] + chunk
                    for row in main.execute("SELECT * FROM %s WHERE %s" % (trk, sql % ",".join("?" * len(chunk))), args).fetchall():
                        old.setdefault((row[2], row[3]), []).append(tuple(row))
                for record in records:
                    before, after = old.get((table, record), []), new.get((table, record), [])
                    if sorted(before, key=repr) == sorted(after, key=repr):
                        continue
                    main.executemany("DELETE FROM %s WHERE row_id=?" % trk, [(row[0],) for row in before])
                    if after:
                        try:
                            main.executemany("INSERT INTO %s VALUES (%s)" % (trk, ",".join("?" * len(after[0]))), after)
                        except sqlite3.IntegrityError:
                            raise ValueError("Duplicate tracking fact or stable-ID collision") from None
                    deleted += len(before)
                    inserted += len(after)
        self.projection = dict(mode="incremental", records=len(pairs), deleted=deleted, inserted=inserted)
        return None

    def step(self, until):
        """Advance inclusively; join an existing transaction using a savepoint.

        A caller supplying ``connection=conn`` may attach its ledger and BEGIN
        before this call, then reproject run metadata and commit both together.
        A failure undoes this step, leaving the caller's earlier work intact.
        """
        parsed = datetime.fromisoformat(until)
        if parsed.tzinfo is not None or iso(parsed) != until:
            raise ValueError("until must be minute ISO: YYYY-MM-DDTHH:MM")
        if until < self._get("moment"):
            raise ValueError("The engine cannot rewind; query tracking with as_of instead")
        # Again here, not only when the state was attached: on a new file the source tables did not exist then.
        _watch(self.conn)
        self._put_away_packs = {}     # read again in every step: a step that failed was rolled back
        self._ahead = None
        try:
            return self._step(until)
        finally:
            self._ahead = None        # only valid while the step's loop runs

    def _step(self, until):
        with self._transaction():
            # Decided before anything is written: a step that will end in the full rebuild captures nothing.
            rebuild = self._rebuild_reason(until)
            if _has_temp(self.conn, "twin_capture"):
                self.conn.execute("UPDATE twin_capture SET v=?", (0 if rebuild else 1,))
            for hid, typ, target, start, recorded in self.conn.execute(
                    "SELECT hold_id,target_type,target_id,t_start,t_recorded FROM mes_production_holds "
                    "WHERE t_start<=? AND t_recorded<=? ORDER BY t_start,hold_id", (until, until)).fetchall():
                if not self.conn.execute("SELECT 1 FROM plant.engine_state WHERE key=?",
                                         ("production_hold:" + hid,)).fetchone():
                    # Due when the record exists and the stop has started: never where the previous
                    # step happened to end (stage 2b point 8).
                    self._enqueue(max(start, recorded), "production_stop", [hid, typ, target, start], -1)
            has_stock_status = self.conn.execute("SELECT 1 FROM erp_stock_status LIMIT 1").fetchone()
            checked = set()
            while True:
                # The next due event, without asking the queue table again for every one: the rows due by
                # ``until`` are read once, in the queue's order (t_due, priority, event_id), and every event
                # queued after that joins them (_enqueue). Whatever takes events off the queue elsewhere
                # (_hold_transport, stop_production) drops the list, and it is read again here.
                if self._ahead is None:
                    # Plain tuples: a caller's connection may hand out sqlite3.Row, which has no order.
                    self._ahead = (until, [tuple(row) for row in self.conn.execute(
                        "SELECT t_due,priority,event_id,kind,payload FROM plant.engine_queue "
                        "WHERE t_due<=? ORDER BY t_due,priority,event_id", (until,)).fetchall()])
                due = self._ahead[1]
                if not due:
                    break
                when, _, eid, kind, payload = due[0]
                payload = json.loads(payload)
                if has_stock_status and kind == "row":
                    truck = self._transport_id(payload)
                    held = self._stock_blocks(when)
                    check = (truck, held)
                    if truck and held and check not in checked:
                        checked.add(check)
                        if self._hold_transport(truck, held, when):
                            # Filtering may have removed the event just peeked.
                            continue
                self.conn.execute("DELETE FROM plant.engine_queue WHERE event_id=?", (eid,))
                if self._ahead is not None:
                    heapq.heappop(due)
                self._apply(kind, payload, when)
            self._set("moment", until)
            if rebuild is None:
                rebuild = self._sync_touched()
            if rebuild is not None:
                self._sync()
                # The rebuild dropped the tracking tables and their indexes with them: the read indexes come back here.
                twin_indexes.ensure(self.conn)
                self.projection = dict(mode="full", reason=rebuild)
            # Tracking now is the projection of the source rows: nothing is pending, and the stamp says so.
            self.conn.execute("DELETE FROM plant.engine_state WHERE key>=? AND key<?", (TOUCHED, TOUCHED[:-1] + ";"))
            self.conn.execute("PRAGMA main.user_version=%d" % self._stamp())
            if _has_temp(self.conn, "twin_capture"):
                self.conn.execute("UPDATE twin_capture SET v=1")
        return self.state

    def close(self):
        if self._owns_connection and getattr(self, "conn", None) is not None:
            self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path, help="Working/run database; existing engine databases resume")
    parser.add_argument("--until", default=None)
    parser.add_argument("--days", type=int, default=90, help="Pack-history days before the display week's first day")
    args = parser.parse_args()
    with Engine(args.db, days=args.days) as engine:
        print(jd(engine.step(args.until or engine.end)))


if __name__ == "__main__":
    main()
