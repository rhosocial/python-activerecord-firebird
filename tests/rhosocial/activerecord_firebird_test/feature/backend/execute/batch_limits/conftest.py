# tests/rhosocial/activerecord_firebird_test/feature/backend/execute/batch_limits/conftest.py
"""Batch-limit cases use this directory's own database.

They create the shared ``TEST_CRUD`` table and a model on it through the
backend-owned fixtures, so the directory is pinned to one worker per scenario
and its database is cleared once before the first case connects.
"""

from rhosocial.activerecord.testsuite.pytest_plugin import Declaration

DECLARATION = Declaration(
    uses_database=True,
    parallel=True,
    purpose=(
        "Bulk create/delete chunking against the directory-owned database: "
        "the cases assert the SQL statements carry no more parameters than the "
        "declared budget."
    ),
    passes_means="The declared Firebird batch budget bounds every bulk statement.",
    fails_means="A bulk statement exceeded the declared parameter budget.",
)
