"""Group reads: the read rules and the read-only HTTP answers.

1. tests/twin/stage-2/test_rule_contract.py, which loads stage-1/test_twin_rules.py and
   stage-1/test_contract.py: one suite of the three (19 tests).
2. An in-process twin server on a free port (make_server(0)) in a thread; TWIN_TEST_PORT is
   exported before stage-3/test_api.py is loaded, because that file reads it at load time.
   Then stage-3/test_api.py (8 tests; the eighth, silos, since #224).
3. stage-4/server-tests.py, class PlantReadingTests only (5 tests).
Then the server is shut down and query_records is set back to its default database.
Scratch copies and evidence go to tests/_out/reads.
"""
import importlib.util
import os
from pathlib import Path
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402

EXPECTED = "19 + 8 + 5"
GROUP = "reads"
COUNTS = (19, 8, 5)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def run_suite(suite):
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    return result.testsRun, failed


def run():
    # The in-process server gives its connections a large page cache (twin_server._room). The direct
    # side of these tests reads the same tables through the frozen query layer in this process: it
    # gets the same cache for the whole group. No answer changes (see _support.page_cache).
    import query_records
    with _support.page_cache(query_records):
        return _run()


def _run():
    out = _support.out(GROUP)
    loader = unittest.defaultTestLoader
    ran, failed = [], 0

    contract = load("reg_rule_contract", _support.stage("stage-2") / "test_rule_contract.py")
    contract.STAGE = out
    contract.previous.STAGE = out
    suite = unittest.TestSuite()
    for module in (contract.previous, contract.boundary, contract):
        suite.addTests(loader.loadTestsFromModule(module))
    n, f = run_suite(suite)
    ran.append(n)
    failed += f

    import query_records
    import twin_server
    server = twin_server.make_server(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    os.environ["TWIN_TEST_PORT"] = str(server.server_port)
    print("In-process twin server on 127.0.0.1:%d" % server.server_port, flush=True)
    try:
        api = load("reg_api", _support.stage("stage-3") / "test_api.py")
        api.STAGE = out
        n, f = run_suite(loader.loadTestsFromModule(api))
        ran.append(n)
        failed += f

        plant = load("reg_plant", _support.stage("stage-4") / "server-tests.py")
        plant.STAGE = out
        n, f = run_suite(loader.loadTestsFromTestCase(plant.PlantReadingTests))
        ran.append(n)
        failed += f
    finally:
        server.shutdown()
        thread.join(10)
        server.server_close()
        query_records.use_db()

    print("EXPECTED", EXPECTED, "; ran", " + ".join(map(str, ran)))
    print("RESULT %s ran=%d failed=%d" % (GROUP, sum(ran), failed))
    return 0 if failed == 0 and tuple(ran) == COUNTS else 1


if __name__ == "__main__":
    sys.exit(run())
