"""Live parity test of the Dynamics case trial: the real environment against the mock reader. Read only.

    set DYNAMICS_URL=https://<name>.crm4.dynamics.com
    python -B tests/twin/dynamics/test_dynamics_live.py

Needs `az login` by the owner, schema.py and load_case.py run first. Skipped when DYNAMICS_URL is unset.
"""
import os
from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend" / "twin"))
import twin_paths  # noqa: E402,F401  (puts the frozen deck/sim on the import path)
import query_records as q  # noqa: E402

AS_OF = ["2026-11-03T14:59", "2026-11-04T09:00", "2026-11-06T00:00"]
CASE = "QC-26-0001"
URL = os.environ.get("DYNAMICS_URL")


@unittest.skipUnless(URL, "DYNAMICS_URL is not set: no live Dynamics environment to test against")
class TestDynamicsLive(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        from backend.dynamics import case_source
        from backend.dynamics.client import DataverseClient
        q.use_db(None)
        cls.client = DataverseClient(URL)
        cls.cs = case_source
        case_source.use_client(cls.client)

    def test_01_whoami(self):
        self.assertIn("UserId", self.client.whoami())

    def test_02_counts(self):
        from backend.dynamics import load_case
        self.assertEqual({"case": 1, "status": 3, "decision": 3, "lot": 40, "notice": 7, "notice_lines": 164,
                          "reply": 7, "reply_lines": 94}, load_case.counts(self.client))

    def test_03_parity_with_the_mock(self):
        for as_of in AS_OF:
            self.assertEqual(q.qms.cases(as_of), self.cs.cases(as_of), as_of)
            for case in (None, CASE):
                for fn in ("decisions", "notices", "replies"):
                    self.assertEqual(getattr(q.qms, fn)(case, as_of), getattr(self.cs, fn)(case, as_of),
                                     "%s(%r, %s)" % (fn, case, as_of))


if __name__ == "__main__":
    unittest.main(verbosity=2)
