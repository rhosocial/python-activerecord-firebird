# tests/rhosocial/activerecord_firebird_test/feature/backend/dialect/test_having_without_group_by.py
"""Firebird forbids HAVING without GROUP BY (Firebird 5.0 language reference)."""

import pytest

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression import (
    Column,
    ComparisonPredicate,
    GroupByHavingClause,
    Parameter,
    count,
)
from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect


def test_firebird_rejects_having_without_group_by():
    dialect = FirebirdDialect()

    assert dialect.supports_having_without_group_by() is False

    having = ComparisonPredicate(dialect, ">", count(dialect, Column(dialect, "id")), Parameter(dialect, 1))
    with pytest.raises(UnsupportedFeatureError, match="HAVING without GROUP BY"):
        GroupByHavingClause(dialect, group_by=[], having=having)