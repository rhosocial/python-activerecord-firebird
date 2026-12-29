# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/statements/test_insert_on_conflict_clauses.py
"""Tests for Firebird ON CONFLICT clause capability.

Firebird expresses upsert via UPDATE OR INSERT, not the ON CONFLICT
clause form. Covers:
- Capability switches: both on_conflict switches False.
- Any ON CONFLICT clause raises UnsupportedFeatureError instead of being
  silently dropped by format_insert_statement.
"""

import pytest

from rhosocial.activerecord.backend.dialect import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression import (
    InsertStatement,
    Parameter,
    OnConflictClause,
    ValuesSource,
)
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect


@pytest.fixture
def dialect():
    return FirebirdDialect(version=(4, 0, 0))


class TestOnConflictCapabilities:
    """Capability switch tests."""

    def test_upsert_is_update_or_insert_not_a_conflict_clause(self, dialect):
        assert dialect.supports_upsert() is True
        assert dialect.supports_on_conflict_clause() is False
        assert dialect.supports_on_conflict_target() is False
        assert dialect.supports_on_conflict_do_nothing() is False
        assert dialect.supports_on_conflict_do_update() is False
        assert dialect.supports_on_conflict_update_where() is False

    def test_supports_on_conflict_clause_false(self, dialect):
        assert dialect.supports_on_conflict_clause() is False
        assert dialect.supports_multiple_on_conflict_clauses() is False

    def test_on_conflict_clause_rejected_not_dropped(self, dialect):
        """Regression: on_conflict used to be silently dropped; now it raises."""
        source = ValuesSource(dialect, values_list=[[Parameter(dialect, 1)]])
        clause = OnConflictClause(dialect, conflict_target=["id"], do_nothing=True)
        expr = InsertStatement(dialect, into=Table(dialect, "users"), source=source, on_conflict=clause)

        with pytest.raises(UnsupportedFeatureError, match="does not support ON CONFLICT"):
            expr.to_sql()

    def test_multiple_on_conflict_clauses_rejected(self, dialect):
        source = ValuesSource(dialect, values_list=[[Parameter(dialect, 1)]])
        clause1 = OnConflictClause(dialect, conflict_target=["a"], do_nothing=True)
        clause2 = OnConflictClause(dialect, conflict_target=["b"], do_nothing=True)
        expr = InsertStatement(dialect, into=Table(dialect, "t"), source=source, on_conflict=[clause1, clause2])

        with pytest.raises(UnsupportedFeatureError):
            expr.to_sql()

    def test_plain_insert_still_works(self, dialect):
        """An INSERT without on_conflict renders normally."""
        source = ValuesSource(dialect, values_list=[[Parameter(dialect, 1)]])
        expr = InsertStatement(dialect, into=Table(dialect, "users"), columns=["id"], source=source)
        sql, params = expr.to_sql()
        assert "INSERT INTO" in sql
        assert params == (1,)
