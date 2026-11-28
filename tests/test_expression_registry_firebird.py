# tests/test_expression_registry_firebird.py
"""Construct-level checks for Firebird's published expression registry.

No live database: these assert the table's shape and how a value position
renders against the Firebird dialect.
"""

import pytest

from rhosocial.activerecord.backend.expression.coerce import value_expression
from rhosocial.activerecord.backend.expression.core import Parameter
from rhosocial.activerecord.backend.expression_registry import (
    CORE_EXPRESSIONS,
    RegistryError,
    RegistryReason,
)
from rhosocial.activerecord.backend.impl.firebird.expression_registry import (
    FIREBIRD_EXPRESSIONS,
    FIREBIRD_EXPRESSION_REGISTRY,
)


def test_registry_is_frozen_and_refuses_mutation() -> None:
    assert FIREBIRD_EXPRESSION_REGISTRY.is_frozen
    with pytest.raises(RegistryError) as exc:
        FIREBIRD_EXPRESSION_REGISTRY.register_node(Parameter)
    assert exc.value.reason is RegistryReason.REGISTRY_FROZEN


def test_kinds_are_core_union_firebird_owned() -> None:
    assert set(FIREBIRD_EXPRESSION_REGISTRY.node_kinds()) == (
        set(CORE_EXPRESSIONS) | set(FIREBIRD_EXPRESSIONS)
    )


def test_no_sibling_backend_only_kind() -> None:
    sibling = pytest.importorskip(
        "rhosocial.activerecord.backend.impl.sqlite.expression_registry"
    )
    sibling_only = set(sibling.SQLITE_EXPRESSIONS) - set(CORE_EXPRESSIONS)
    assert sibling_only, "the sibling contributes kinds core lacks"
    assert not (sibling_only & set(FIREBIRD_EXPRESSION_REGISTRY.node_kinds()))


def test_parameter_kind_resolves_to_core_parameter() -> None:
    assert FIREBIRD_EXPRESSION_REGISTRY.resolve_node("parameter") is Parameter


def test_firebird_owned_kind_resolves_to_its_class() -> None:
    kind = "firebird_gen_id_expression"
    assert kind in FIREBIRD_EXPRESSIONS
    resolved = FIREBIRD_EXPRESSION_REGISTRY.resolve_node(kind)
    assert f"{resolved.__module__}.{resolved.__qualname__}" == FIREBIRD_EXPRESSIONS[kind]
    assert resolved.kind() == kind


def test_parameter_binds_by_default(dialect) -> None:
    sql, params = Parameter(dialect, "abc").to_sql()
    assert sql == dialect.get_parameter_placeholder() == "?"
    assert params == ("abc",)


def test_parameter_inline_renders_backend_sql_text_with_no_params(dialect) -> None:
    sql, params = Parameter(dialect, "abc", inline=True).to_sql()
    assert sql == dialect.format_literal("abc") == "'abc'"
    assert params == ()


def test_raw_value_coerces_to_bound_parameter(dialect) -> None:
    expr = value_expression(dialect, 42)
    assert isinstance(expr, Parameter)
    sql, params = expr.to_sql()
    assert sql == dialect.get_parameter_placeholder() == "?"
    assert "42" not in sql
    assert params == (42,)
