"""Small trial: the alarm A recall case of the mock quality system, held in Dynamics 365 Customer Service.

Plan of record: docs/plan-dynamics-case-trial.md.

    spec.py         the one table and column spec (names live only here)
    client.py       a small Dataverse Web API client (token from `az`, no secret stored)
    schema.py       creates the publisher, solution, columns, tables, keys; publishes (safe to run twice)
    load_case.py    loads the alarm A case from records.sqlite (upsert by alternate key; safe to run twice)
    case_source.py  reads it back in exactly the shape of query_records.qms.* (read only)
"""
