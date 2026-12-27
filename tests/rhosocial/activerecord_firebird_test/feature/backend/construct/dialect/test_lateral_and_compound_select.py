# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/dialect/test_lateral_and_compound_select.py
"""Firebird: one LATERAL probe, and compound clauses that are refused by name.

``supports_lateral_join`` used to be defined twice -- once on the dialect and
once, of all places, on the locking mixin. Both bodies were identical, so the
duplicate could not be *observed*, but it could drift: the version probe that
answers the LATERAL gate has to live beside the other version gates, and a
locking mixin that also answers it is a second source of truth. The duplicate
is gone and this file pins the single definition.

Firebird's compound grammar puts no trailing clause on an arm and the backend
advertises no result-level clause of its own, so an arm carrying one is refused
by name instead of being rendered as if it shaped the compound. INTERSECT and
EXCEPT are not supported at all, and the statement formatter asks the probes
before writing an operator the server would reject.

All assertions are construction-time renders; no database is involved.
"""
import pytest

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression import (
    Column,
    LimitOffsetClause,
    OrderByClause,
    QueryStatement,
    SetOperationStatement,
    Subquery,
    ForUpdateClause,
)
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.query_parts import JoinClause, JoinType
from rhosocial.activerecord.backend.expression.sources import NamedRelationRef
from rhosocial.activerecord.backend.expression.sources.query_sources import (
    LateralExpression,
    SetOperation,
)
from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect
from rhosocial.activerecord.backend.impl.firebird.mixins.locking import (
    FirebirdLockingMixin,
)


@pytest.fixture
def dialect() -> FirebirdDialect:
    return FirebirdDialect((4, 0, 0))


def test_the_lateral_probe_has_one_definition():
    """The locking mixin no longer answers a join capability."""
    assert "supports_lateral_join" not in FirebirdLockingMixin.__dict__
    assert "supports_lateral_join" in FirebirdDialect.__dict__


def test_lateral_probe_follows_version():
    assert FirebirdDialect((3, 0, 0)).supports_lateral_join() is False
    assert FirebirdDialect((4, 0, 0)).supports_lateral_join() is True
    assert FirebirdDialect((5, 0, 0)).supports_lateral_join() is True


def test_lateral_below_fb4_is_refused():
    dialect = FirebirdDialect((3, 0, 0))
    lateral = LateralExpression(dialect, Subquery(dialect, "SELECT 1"), alias="w")

    with pytest.raises(UnsupportedFeatureError, match="LATERAL"):
        lateral.to_sql()


def test_lateral_renders_as_a_plain_source(dialect):
    lateral = LateralExpression(
        dialect, Subquery(dialect, "SELECT item_id FROM order_items"), alias="items"
    )

    sql, params = lateral.to_sql()

    assert sql.startswith("LATERAL (SELECT item_id FROM order_items)")
    assert sql.endswith(' AS "ITEMS"')
    assert params == ()


def test_lateral_joined_with_cross_join(dialect):
    lateral = LateralExpression(
        dialect, Subquery(dialect, "SELECT item_id FROM order_items"), alias="items"
    )
    join = JoinClause(
        dialect,
        left_table=NamedRelationRef(dialect, Table(dialect, "orders")),
        right_table=lateral,
        join_type=JoinType.CROSS,
    )

    sql, params = join.to_sql()

    assert "CROSS JOIN LATERAL" in sql
    assert sql.endswith(' AS "ITEMS"')
    assert params == ()


def test_lateral_sole_from_source_is_refused(dialect):
    lateral = LateralExpression(dialect, Subquery(dialect, "SELECT 1"), alias="w")
    query = QueryStatement(dialect, select=[Column(dialect, "id")], from_=lateral)

    with pytest.raises(ValueError, match="LATERAL"):
        query.to_sql()


def _arm(dialect, table="a", **clauses):
    return QueryStatement(
        dialect, select=[Column(dialect, "id")], from_=table, **clauses
    )


def test_union_and_union_all_render_through_the_shared_formatter(dialect):
    left = _arm(dialect, "a")
    right = _arm(dialect, "b")

    union_sql, _ = SetOperationStatement(dialect, op="union", parts=[left, right]).to_sql()
    all_sql, _ = SetOperationStatement(
        dialect, op="union_all", parts=[left, right]
    ).to_sql()

    assert " UNION " in union_sql
    assert " UNION ALL " in all_sql


def test_intersect_is_refused_by_the_probe(dialect):
    left = _arm(dialect, "a")
    right = _arm(dialect, "b")

    assert dialect.supports_intersect() is False
    with pytest.raises(UnsupportedFeatureError, match="INTERSECT"):
        SetOperationStatement(dialect, op="intersect", parts=[left, right]).to_sql()
    with pytest.raises(UnsupportedFeatureError, match="INTERSECT"):
        SetOperation(dialect, op="intersect", left=left, right=right).to_sql()


def test_except_is_refused_by_the_probe(dialect):
    left = _arm(dialect, "a")
    right = _arm(dialect, "b")

    assert dialect.supports_except() is False
    with pytest.raises(UnsupportedFeatureError, match="EXCEPT"):
        SetOperationStatement(dialect, op="except", parts=[left, right]).to_sql()


def test_trailing_clauses_are_not_advertised(dialect):
    assert dialect.supports_set_operation_order_by() is False
    assert dialect.supports_set_operation_limit_offset() is False
    assert dialect.supports_set_operation_parenthesized_arms() is False


def test_trailing_order_by_is_refused(dialect):
    node = SetOperationStatement(
        dialect,
        op="union_all",
        parts=[_arm(dialect, "a"), _arm(dialect, "b")],
        order_by=OrderByClause(dialect, [Column(dialect, "id")]),
    )

    with pytest.raises(UnsupportedFeatureError, match="ORDER BY"):
        node.to_sql()


def test_trailing_limit_offset_is_refused(dialect):
    node = SetOperationStatement(
        dialect,
        op="union_all",
        parts=[_arm(dialect, "a"), _arm(dialect, "b")],
        limit_offset=LimitOffsetClause(dialect, limit=5),
    )

    with pytest.raises(UnsupportedFeatureError, match="LIMIT/OFFSET"):
        node.to_sql()


def test_arm_order_by_is_refused_with_the_arm_named(dialect):
    left = _arm(dialect, "a", order_by=OrderByClause(dialect, [Column(dialect, "id")]))
    right = _arm(dialect, "b")

    with pytest.raises(ValueError, match=r"arm 0.*ORDER BY"):
        SetOperationStatement(dialect, op="union_all", parts=[left, right]).to_sql()


def test_arm_for_update_is_refused(dialect):
    left = _arm(dialect, "a", for_update=ForUpdateClause(dialect))
    right = _arm(dialect, "b")

    with pytest.raises(ValueError, match=r"arm 0.*FOR UPDATE"):
        SetOperationStatement(dialect, op="union_all", parts=[left, right]).to_sql()
