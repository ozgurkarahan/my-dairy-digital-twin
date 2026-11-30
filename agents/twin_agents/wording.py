"""The fixed wording of the notices and the shared title words, read by code (wave 5, tasks 5A and 5D;
docs/plan-incident-supervisor.md).

- NT01: {name: text} of every "Wording `NAME`:" block of procedures/NT-01 (backend/twin/twin_procedures.wordings).
  The two draft agents take their fixed words from here; they no longer write them in code.
- TITLE_WORDS: THE ONE LIST of the words code writes at the start of each kind's draft titles
  (backend/twin/twin_playbook.title_words, from recall_procedure.json): the same words the server's rule
  uses to tell the kinds of draft apart (twin_playbook.draft_kind).
- TITLES: {kind: NT-01's title wording of that kind}.

When this module loads it checks that each NT-01 title begins with the list's words for its kind, and
refuses to load otherwise (RuntimeError, one plain sentence): a draft titled with other words would not be
recognised by the rule, so its approval could never be asked. Read once, at import; no model, no network.
"""
from pathlib import Path
import sys

_TWIN = str(Path(__file__).resolve().parents[2] / "backend" / "twin")
if _TWIN not in sys.path:
    sys.path.append(_TWIN)
import twin_playbook   # noqa: E402
import twin_procedures   # noqa: E402

NT01 = twin_procedures.wordings("NT-01")
TITLE_WORDS = twin_playbook.title_words()
TITLES = {"first_notice": NT01["TITLE_FIRST_NOTICE"], "authority_update": NT01["TITLE_UPDATE"],
          "customer_notices": NT01["TITLE_CUSTOMER_NOTICE"], "consumer_notice": NT01["TITLE_CONSUMER_NOTICE"],
          "customer_instructions": NT01["TITLE_INSTRUCTION"]}


def check(titles, words):
    """RuntimeError, one plain sentence, when a kind's title wording does not begin with the list's words."""
    for kind, start in words.items():
        if kind not in titles or not titles[kind].startswith(start):
            raise RuntimeError("NT-01's title wording of %s does not begin with the words the procedure's rule "
                               "recognises (%r)." % (kind, start))


check(TITLES, TITLE_WORDS)
