"""Indexes for the twin's tracking tables: the columns the rule and the read layer choose rows by.

The tracking tables are built by the frozen projection (gen_records.sync) with two indexes
each: (source_table, supersedes) for the as-of rule and (t_recorded). Nothing indexes the
columns a reading selects by (event type, subject, lot, link type), so every as-of read
visits the whole table, and SQLite visits it through the t_recorded index: nearly every row,
one by one, in recorded order (measured on the 103-day history: 0.6 to 1.6 s for one read of
trk_events that returns thirty rows).

    import twin_indexes
    twin_indexes.ensure(conn)     # inside the caller's transaction; nothing is committed here

Call it on the connection that has just rebuilt the tracking tables, before that work is
committed. Running it again changes nothing. It changes no answer: every as-of read has its
own ORDER BY, and an index only decides how rows are found.
"""

# (table, columns). The first column is the one a reading always names.
INDEXES = (
    ("trk_events", ("event_type", "location_id")),    # runs, holds, hand cleans of a machine, samples taken
    ("trk_events", ("subject_id", "event_type")),     # one lot's or one sample's events
    ("trk_events", ("ref_id", "event_type")),         # loadings of one lot's pallets
    ("trk_evidence", ("kind", "subject_id")),         # lab results; cleaning records of a machine; a lot's hold word
    ("trk_links", ("link_type", "from_id")),          # a lot's pallets, a pallet's truck, runs on a machine
    ("trk_links", ("link_type", "to_id")),            # what a lot was cut, made or collected from
    ("trk_lots", ("lot_id",)),
    ("trk_lots", ("lot_type",)),
    ("trk_deliveries", ("lot_id",)),
)
# The frozen projection's t_recorded indexes. An as-of read asks for t_recorded <= as_of, which
# near the end of the records is every row; with this index present SQLite still prefers it for
# any read that names no indexed column (the plant view, the upstream links of a trace).
RECORDED = ("trk_lots", "trk_links", "trk_events", "trk_evidence", "trk_deliveries")


def _name(table, columns):
    return "ix_%s_by_%s" % (table, "_".join(columns))


def ensure(conn, drop_recorded=False):
    """Create the reading indexes on the tracking tables of ``conn``'s main database.

    With ``drop_recorded`` the five (t_recorded) indexes are dropped as well: reads that name
    no indexed column then go through the table once, in order, instead of row by row. It is
    off by default because those indexes are made by the frozen projection; see the notes of
    lane P2 for the measured difference.
    Tables that do not exist (an old fixture) are skipped. Returns the names now present.
    """
    present = {r[0] for r in conn.execute("SELECT name FROM main.sqlite_master WHERE type='table'")}
    names = []
    for table, columns in INDEXES:
        if table in present:
            name = _name(table, columns)
            conn.execute("CREATE INDEX IF NOT EXISTS main.%s ON %s (%s)" % (name, table, ", ".join(columns)))
            names.append(name)
    if drop_recorded:
        for table in RECORDED:
            conn.execute("DROP INDEX IF EXISTS main.ix_%s_rec" % table)
    return names
