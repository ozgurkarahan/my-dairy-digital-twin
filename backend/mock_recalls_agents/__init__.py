"""The agents on the mock recalls (#45): the driver (run.py) and the scoring (scores.py).

A package of its own on purpose: backend/mock_recalls (the contamination model, the truth, the rule-only
runner) imports nothing of the agents, and the agents know nothing of mock recalls. This package is the
one place that uses both: it runs the agents through the Supervisor as separate processes and reads the
truth only to score their saved records afterwards.
"""
