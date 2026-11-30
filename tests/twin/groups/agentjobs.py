"""Group agentjobs: the page starts one agent run (POST/GET /api/agent-jobs), with a stub
Supervisor and no model, plus the small fixes of the same wave (agent-runs order and cap, agent
names, cross-site API requests, frame headers) (tests/twin/agents/test_agent_jobs.py), and the chain
of the investigation, its log and its stop (tests/twin/agents/test_agent_chain.py, 18 tests; one of its
two classes starts the server as a process on TWIN_CHAIN_PORT, default 8856).

The test starts its own server with make_server(0). Its runs, job logs and the stub's --out go to
tests/_out/lane-jobs. Creating its one run replays history.
"""
import importlib.util
from pathlib import Path
import sys
import unittest

TESTS = Path(__file__).resolve().parents[1]           # tests/twin
# Drop this script's own folder from the import path: group files such as mcp.py would
# otherwise shadow real packages (the mcp package that twin_mcp imports).
sys.path[:] = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]
sys.path.insert(0, str(TESTS))
import _support  # noqa: E402

GROUP = "agentjobs"
FILES = [TESTS / "agents" / "test_agent_jobs.py", TESTS / "agents" / "test_agent_chain.py",
         TESTS / "agents" / "test_planned_actions.py",
         TESTS / "agents" / "test_mail_check.py"]
EXPECTED = "54/54"      # 12 of test_agent_jobs.py + 18 of test_agent_chain.py + 8 of test_planned_actions.py
                        # + 16 of test_mail_check.py (review 5F: test_planned_actions 08 for #122; #113: chain 18)


def run():
    _support.out("lane-jobs")   # the test takes its folder from _support.out("lane-jobs") itself
    suite = unittest.TestSuite()
    for file in FILES:
        spec = importlib.util.spec_from_file_location(file.stem, file)
        module = importlib.util.module_from_spec(spec)
        sys.modules[file.stem] = module        # unittest finds setUpModule through sys.modules
        spec.loader.exec_module(module)
        suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    print("RESULT %s ran=%d failed=%d" % (GROUP, result.testsRun, failed), flush=True)
    return 0 if failed == 0 and "%d/%d" % (result.testsRun, result.testsRun) == EXPECTED else 1


if __name__ == "__main__":
    sys.exit(run())
