# tests/rhosocial/activerecord_firebird_test/feature/backend/dialect/test_order_by_nulls.py
from rhosocial.activerecord.backend.expression import Column, OrderByItem
from rhosocial.activerecord.backend.expression.query_parts.query_parts import NullsOrder, SortDirection
from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect


def test_firebird_nulls_ordering_capability_and_default():
    d = FirebirdDialect()
    assert d.supports_nulls_first_last() is True
    assert d.default_nulls_order(SortDirection.ASC) == NullsOrder.FIRST
    assert d.default_nulls_order(SortDirection.DESC) == NullsOrder.LAST


def test_firebird_15_default_is_last_for_both_directions():
    d = FirebirdDialect(version=(1, 5))
    assert d.default_nulls_order(SortDirection.ASC) == NullsOrder.LAST
    assert d.default_nulls_order(SortDirection.DESC) == NullsOrder.LAST


def test_firebird_renders_nulls_first_last():
    d = FirebirdDialect()
    sql, _ = OrderByItem(d, Column(d, "id"), "asc", "first").to_sql()
    assert "NULLS FIRST" in sql.upper()
    sql, _ = OrderByItem(d, Column(d, "id"), "asc", "last").to_sql()
    assert "NULLS LAST" in sql.upper()
