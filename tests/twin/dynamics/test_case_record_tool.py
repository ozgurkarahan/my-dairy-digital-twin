#!/usr/bin/env python
"""The reading tool twin_case_record gives the same answer from the mock quality system and from Dynamics.

    python -B tests/twin/dynamics/test_case_record_tool.py

Not in tests/run_all.py. No server, no network, no model. The Dynamics mode is exercised with a stand-in
module put in sys.modules as backend.dynamics.case_source: it hands each call to query_records.qms
on the alarm A records file, so both modes read the same data and must give the same bytes. The real
reader and its parity with the mock are checked in step 4 of docs/plan-dynamics-case-trial.md.
"""
import asyncio
import json
import os
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend" / "twin"))
for _name in ("TWIN_CASE_SOURCE", "DYNAMICS_URL"):
    os.environ.pop(_name, None)

import twin_server as api  # noqa: E402
import twin_mcp  # noqa: E402

records = api.records
STAND_IN = "backend.dynamics.case_source"
TOOL = "twin_case_record"
AT = "2026-11-06T00:00"                       # after the last record of the case (2026-11-05T15:35)
CLOCKS = ("2026-11-03T14:59", "2026-11-03T15:00", "2026-11-03T15:35", "2026-11-04T09:00", AT)
QUESTIONS = [{"db": "A", "as_of": at} for at in CLOCKS] + [
    {"db": "twin", "as_of": AT},
    {"db": "A", "as_of": AT, "case": "QC-26-0001"},
    {"db": "A", "as_of": AT, "case": "QC-26-9999"},
    {"db": "A", "as_of": AT, "part": "QN-26-0003"},
    {"db": "A", "as_of": AT, "part": "QR-26-0007"},
    {"db": "A", "as_of": "2026-11-03T15:35", "part": "QN-26-0006"},
]


def stand_in():
    """A Dynamics reader that returns what the mock returns (the same four functions, same arguments)."""
    module = types.ModuleType(STAND_IN)
    module.calls = []

    def reader(name):
        def read(*args):
            module.calls.append(name)
            records.use_db(api.paths.RECORDS_A)          # the stand-in's own data: the mock's file
            return getattr(records.qms, name)(*args)
        return read

    for name in ("cases", "decisions", "notices", "replies"):
        setattr(module, name, reader(name))
    return module


def ask(arguments):
    """The tool's answer as the agent receives it: the text of the door's result."""
    result = asyncio.run(twin_mcp.call_tool(TOOL, dict(arguments)))
    return result.isError, result.content[0].text


class Mode:
    """Set TWIN_CASE_SOURCE (and DYNAMICS_URL, the stand-in) for a block, then restore."""

    def __init__(self, value, url="https://example.invalid", module=None):
        self.value, self.url, self.module = value, url, module

    def __enter__(self):
        self.saved = {k: os.environ.get(k) for k in ("TWIN_CASE_SOURCE", "DYNAMICS_URL")}
        for key, value in (("TWIN_CASE_SOURCE", self.value), ("DYNAMICS_URL", self.url)):
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        if self.module is not None:
            sys.modules[STAND_IN] = self.module
        return self

    def __exit__(self, *exc):
        for key, value in self.saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        sys.modules.pop(STAND_IN, None)


class CaseRecordTool(unittest.TestCase):
    def test_01_default_is_mock_and_imports_nothing_of_dynamics(self):
        for value in (None, "", "  ", "mock"):
            with Mode(value, url=None):
                self.assertEqual(api.case_source()[0], "mock")
                error, text = ask({"db": "A", "as_of": AT})
                self.assertFalse(error, text)
        self.assertFalse([m for m in sys.modules if m == "backend.dynamics" or m.startswith("backend.dynamics.")])

    def test_02_same_answer_in_both_modes(self):
        for question in QUESTIONS:
            with Mode(None, url=None):
                mock = ask(question)
            module = stand_in()
            with Mode("dynamics", module=module):
                dynamics = ask(question)
            self.assertTrue(module.calls, question)
            self.assertEqual(mock, dynamics, question)
            self.assertFalse(mock[0], (question, mock[1]))
            self.assertNotIn("dynamics", mock[1].lower())      # nothing in the answer names the source

    def test_03_counts_after_the_last_record(self):
        data = json.loads(ask({"db": "A", "as_of": AT})[1])["data"]
        self.assertEqual([len(data[k]) for k in ("cases", "decisions", "notices", "replies")], [1, 3, 7, 7])
        self.assertEqual(sum(len(d["lots"]) for d in data["decisions"]), 40)
        self.assertEqual(sum(x["line_count"] for x in data["notices"]), 104)
        self.assertTrue(all("lines" not in x for x in data["notices"] + data["replies"]))
        whole = json.loads(ask({"db": "A", "as_of": AT, "part": "QN-26-0003"})[1])["data"]
        self.assertEqual((len(whole["notices"]), whole["replies"]), (1, []))
        self.assertEqual(len(whole["notices"][0]["lines"]), whole["notices"][0]["line_count"])
        before = json.loads(ask({"db": "A", "as_of": "2026-11-03T14:59"})[1])["data"]
        self.assertEqual(before, {"cases": [], "decisions": [], "notices": [], "replies": []})

    def test_04_same_answer_for_any_db(self):
        a = json.loads(ask({"db": "A", "as_of": AT})[1])
        twin = json.loads(ask({"db": "twin", "as_of": AT})[1])
        self.assertEqual(a["data"], twin["data"])

    def test_05_size_under_the_limit(self):
        for question in QUESTIONS:
            text = ask(question)[1]
            self.assertLess(len(text), api.AGENT_TOOL_ANSWER_LIMIT, question)
        print("sizes: whole case %d characters, notice QN-26-0003 with its lines %d, limit %d"
              % (len(ask({"db": "A", "as_of": AT})[1]),
                 len(ask({"db": "A", "as_of": AT, "part": "QN-26-0003"})[1]), api.AGENT_TOOL_ANSWER_LIMIT))

    def test_06_bad_values_are_refused(self):
        for value in ("sharepoint", "Dynamics", "MOCK"):
            with Mode(value):
                with self.assertRaises(ValueError) as caught:
                    api.case_source()
                self.assertIn("mock or dynamics", str(caught.exception))
                error, text = ask({"db": "A", "as_of": AT})
                self.assertTrue(error)
                self.assertIn("mock or dynamics", text)
        with Mode("dynamics", url=None, module=stand_in()):
            error, text = ask({"db": "A", "as_of": AT})
            self.assertTrue(error)
            self.assertIn("DYNAMICS_URL", text)
        for question in ({"db": "A", "as_of": AT, "part": "QN-26-9999"},
                         {"db": "A", "as_of": "2026-11-03T15:00", "part": "QR-26-0001"}):
            error, text = ask(question)
            self.assertTrue(error, question)
            self.assertEqual(json.loads(text)["status"], 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
