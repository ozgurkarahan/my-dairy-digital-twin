"""The server answers on one thread per connection: does every answer still come from its own database?

    python -B tests/twin/stage-3/test_parallel.py

One server in this process (make_server(0)), two runs made for the test (different clocks, one with
alarm A taken in) and the history. Reference answers are taken one at a time. Then:

1. Eight threads ask the reads of the two runs and of the history, mixed, at the same time:
   every answer must be the reference bytes of its own address (an answer from another
   database would differ: the selection it names, its cursor, its records).
2. While those reads run, two threads advance the two runs step by step (writes). answer() and
   write() are wrapped so that the test sees every entry and exit: never two pieces of database work
   at the same time, in any thread. During the writes the history still gives its reference bytes
   and each run's answers name their own run and one of its own cursors. After the writes each
   run's cursor is where its own writer left it, and the mixed reads, at once again, all give the
   bytes of their own run at its new cursor.
3. A connection that says nothing does not hold the others: a read is answered while it is open.

Runs go to tests/_out/parallel/runs (the server's runs folder is pointed there for the test).
"""
from pathlib import Path
import shutil
import socket
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402

OUT = _support.out("parallel")
RUNS = OUT / "runs"
import twin_server as server  # noqa: E402
import twin_state  # noqa: E402

EMAIL = "Sample: S-26-1159\nResult: detected\nReport: Synthetic lab report for the parallel test."
CLOCKS = {"par-a": "2026-11-03T15:00", "par-b": "2026-10-29T09:00", None: "2026-11-02T10:00"}
READS = [("alarms", {}), ("customers", {}), ("moves", {"days": "4"}), ("lab", {"days": "3"}),
         ("cold-pallets", {}), ("dairy", {"days": "2"})]
RUN_READS = [("cases", {}), ("proposals", {}), ("decisions", {}), ("agent-runs", {}), ("inbox", {})]


def address(run, name, args):
    query = dict(args, as_of=CLOCKS[run], **({"run": run} if run else {"db": "twin"}))
    return "/api/%s?%s" % (name, "&".join("%s=%s" % (k, v.replace(":", "%3A")) for k, v in sorted(query.items())))


class ParallelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if RUNS.exists():
            shutil.rmtree(RUNS)
        RUNS.mkdir(parents=True)
        cls.original_runs, twin_state.RUNS = twin_state.RUNS, RUNS
        # Every entry into the database work, seen by the test: how many at once, at most.
        cls.inside, cls.most, cls.entries, cls.guard = 0, 0, 0, threading.Lock()
        cls.real = (server.answer, server.write)

        def watched(function):
            def call(*args, **kwargs):
                with cls.guard:
                    cls.inside += 1
                    cls.entries += 1
                    cls.most = max(cls.most, cls.inside)
                try:
                    time.sleep(0.002)          # a wider window for another thread to slip in, were it possible
                    return function.__wrapped__(*args, **kwargs)   # the function itself, without its lock ...
                finally:
                    with cls.guard:
                        cls.inside -= 1
            return call
        # ... so that the only thing keeping two apart is the lock the HTTP handler takes (_work).
        server.answer, server.write = watched(server.answer), watched(server.write)
        cls.http = server.make_server(0)
        cls.base = "http://127.0.0.1:%d" % cls.http.server_port
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()
        for run in ("par-a", "par-b"):
            cls.post("runs", {"run": run, "as_of": CLOCKS[run]})
        cls.post("intake", {"run": "par-a", "as_of": CLOCKS["par-a"], "email": EMAIL})
        cls.addresses = [address(run, name, args) for run in CLOCKS
                         for name, args in READS + (RUN_READS if run else [])]
        cls.reference = {a: cls.get(a) for a in cls.addresses}

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()
        server.answer, server.write = cls.real
        server.records.use_db()
        twin_state.RUNS = cls.original_runs

    @classmethod
    def get(cls, path):
        try:
            with urllib.request.urlopen(cls.base + path, timeout=120) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    @classmethod
    def post(cls, endpoint, body):
        req = urllib.request.Request(cls.base + "/api/" + endpoint, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            return json.loads(r.read())

    def hammer(self, rounds, threads=8, same=None):
        wrong, count, lock = [], [0], threading.Lock()
        same = same or (lambda a, got: got == self.reference[a])

        def reader(offset):
            for n in range(rounds):
                for i in range(len(self.addresses)):
                    a = self.addresses[(i * 7 + offset * 5 + n) % len(self.addresses)]   # each thread its own order
                    got = self.get(a)
                    with lock:
                        count[0] += 1
                        if not same(a, got):
                            wrong.append((a, got[0], got[1][:200]))
        pool = [threading.Thread(target=reader, args=(k,)) for k in range(threads)]
        for t in pool:
            t.start()
        return pool, wrong, count

    def test_01_references_name_their_own_database(self):
        for a, (status, body) in self.reference.items():
            self.assertEqual(status, 200, a)
            data = json.loads(body)
            if "run=par-" in a:
                run = a.split("run=")[1].split("&")[0]
                self.assertEqual((data["run"], data["cursor"]), (run, CLOCKS[run]), a)
            else:
                self.assertEqual(data["db"], "twin", a)
        # The three databases do not answer alike: a mix-up would show.
        for name, args in READS[4:6]:
            bodies = {self.reference[address(run, name, args)][1].split(b'"data"', 1)[1] for run in CLOCKS}
            self.assertEqual(len(bodies), 3, name)
        print("PASS %d reference reads; the two runs and the history answer differently" % len(self.reference), flush=True)

    def test_02_mixed_reads_at_once_never_answer_from_another_database(self):
        pool, wrong, count = self.hammer(rounds=1)
        for t in pool:
            t.join()
        self.assertEqual(wrong, [])
        self.assertEqual(count[0], 8 * len(self.addresses))
        self.assertEqual(type(self).most, 1, "two pieces of database work ran at the same time")
        print("PASS %d reads on 8 threads over two runs and the history: every answer the reference bytes; "
              "at most %d piece of database work at a time" % (count[0], type(self).most), flush=True)

    def test_03_writes_stay_serialised_beside_reads(self):
        steps = {"par-a": ["2026-11-03T15:%02d" % m for m in (10, 20, 30, 40)],
                 "par-b": ["2026-10-29T09:%02d" % m for m in (10, 20, 30, 40)]}
        cursors, failed = {}, []

        def writer(run):
            try:
                for at in steps[run]:
                    cursors[run] = self.post("advance", {"run": run, "as_of": at})["cursor"]
            except Exception as exc:
                failed.append((run, repr(exc)))
        writers = [threading.Thread(target=writer, args=(run,)) for run in steps]
        before = type(self).entries
        parsed = {a: json.loads(body) for a, (_, body) in self.reference.items()}

        def same(a, got):
            # The history must give the reference bytes whatever the runs do. A run's answer states
            # its cursor, and the cursor moves with the writes: it must be one its own run has had,
            # under its own name and clock. Its records are not compared while it advances: some
            # answers of a run at an old clock change when the run moves on (plant events, alarms
            # evidence, moves; seen on the one-request-at-a-time server too, 16 Nov 2026, noted for
            # the lead). They are compared once the writes are done, below.
            if "run=par-" not in a:
                return got == self.reference[a]
            data, run = json.loads(got[1]), parsed[a]["run"]
            return (got[0] == 200 and data["cursor"] in [CLOCKS[run]] + steps[run]
                    and (data["run"], data["as_of"]) == (run, CLOCKS[run]))
        pool, wrong, count = self.hammer(rounds=1, same=same)
        for t in writers:
            t.start()
        for t in writers + pool:
            t.join()
        self.assertEqual(failed, [])
        self.assertEqual(wrong, [], "a read answered from the wrong place while the runs advanced")
        self.assertEqual(cursors, {run: steps[run][-1] for run in steps})
        for run in steps:
            data = json.loads(self.get(address(run, "alarms", {}))[1])
            self.assertEqual((data["run"], data["cursor"]), (run, steps[run][-1]))
        self.assertEqual(type(self).most, 1, "two pieces of database work ran at the same time")
        self.assertGreaterEqual(type(self).entries - before, count[0] + 8)
        # The writes are done: new references, one at a time, twice (the same bytes), then the
        # mixed reads again. Every answer must be the bytes of its own run at its new cursor.
        after = {a: self.get(a) for a in self.addresses}
        self.assertEqual(after, {a: self.get(a) for a in self.addresses})
        for a in self.addresses:
            self.assertEqual(after[a][0], 200, a)
        pool, wrong, again = self.hammer(rounds=1, same=lambda a, got: got == after[a])
        for t in pool:
            t.join()
        self.assertEqual(wrong, [], "after the writes a read answered from the wrong place")
        self.assertEqual(type(self).most, 1, "two pieces of database work ran at the same time")
        print("PASS 8 advances on two runs beside %d reads: cursors %s; then %d reads, every answer the bytes of its "
              "own run at its new cursor; at most %d piece of database work at a time"
              % (count[0], cursors, again[0], type(self).most), flush=True)

    def test_04_a_silent_connection_does_not_hold_the_others(self):
        with socket.create_connection(("127.0.0.1", self.http.server_port)) as silent:
            began = time.perf_counter()
            a = address(None, "customers", {})
            self.assertEqual(self.get(a), self.reference[a])
            took = time.perf_counter() - began
            silent.sendall(b"GET /twin.html HTTP/1.0\r\nHost: 127.0.0.1:%d\r\n\r\n" % self.http.server_port)
            self.assertTrue(silent.recv(64).startswith(b"HTTP/1.0 200"))
        self.assertLess(took, server.TIMEOUT / 2)
        print("PASS a read is answered in %.2f s while a connection that says nothing is open" % took, flush=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
