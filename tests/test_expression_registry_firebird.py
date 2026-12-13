# tests/test_expression_registry_firebird.py
"""Construct-level checks for Firebird's published expression registry.

No live database: these assert the table's shape and how a value position
renders against the Firebird dialect.
"""

from rhosocial.activerecord.backend.expression.bases.coerce import value_expression
from rhosocial.activerecord.backend.expression.value_types.parameter import Parameter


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
