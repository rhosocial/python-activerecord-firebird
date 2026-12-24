# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/ddl/test_routine_expression.py
"""Tests for Firebird PSQL PROCEDURE / FUNCTION / PACKAGE DDL expressions.

Procedures are gated at ``(2, 5, 0)``; stored functions and packages were
introduced in Firebird 3.0. All tests are pure construction — no database
connection.
"""

import pytest

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect
from rhosocial.activerecord.backend.impl.firebird.expression import (
    FirebirdCreateFunctionStatement,
    FirebirdCreatePackageBodyStatement,
    FirebirdCreatePackageStatement,
    FirebirdCreateProcedureStatement,
    FirebirdDropPackageStatement,
    FirebirdDropRoutineStatement,
    FirebirdRoutineBodyKind,
    FirebirdRoutineMode,
)


class TestCreateProcedure:
    def test_create_procedure(self):
        dialect = FirebirdDialect((4, 0, 0))
        expr = FirebirdCreateProcedureStatement(
            dialect,
            "p",
            params=[("x", "INT")],
            returns=[("y", "INT")],
            body="BEGIN y = x * 2; END",
        )
        sql, params = expr.to_sql()
        assert sql == (
            'CREATE PROCEDURE "P" (x INT) RETURNS (y INT) '
            "AS BEGIN y = x * 2; END"
        )
        assert params == ()

    def test_create_or_alter_procedure(self):
        dialect = FirebirdDialect((4, 0, 0))
        expr = FirebirdCreateProcedureStatement(
            dialect,
            "p",
            params=[("x", "INT")],
            returns=[("y", "INT")],
            body="BEGIN y = x * 2; END",
            mode=FirebirdRoutineMode.CREATE_OR_ALTER,
        )
        sql, params = expr.to_sql()
        assert sql.startswith('CREATE OR ALTER PROCEDURE "P" (x INT)')
        assert params == ()

    def test_recreate_procedure(self):
        dialect = FirebirdDialect((4, 0, 0))
        expr = FirebirdCreateProcedureStatement(
            dialect,
            "p",
            params=[("x", "INT")],
            body="BEGIN y = x * 2; END",
            mode=FirebirdRoutineMode.RECREATE,
        )
        sql, params = expr.to_sql()
        assert sql == (
            'RECREATE PROCEDURE "P" (x INT) AS BEGIN y = x * 2; END'
        )
        assert params == ()

    def test_procedure_body_wrapped_when_not_begin(self):
        dialect = FirebirdDialect((4, 0, 0))
        expr = FirebirdCreateProcedureStatement(
            dialect,
            "p",
            params=[("x", "INT")],
            body="y = x * 2;",
        )
        sql, params = expr.to_sql()
        assert sql == 'CREATE PROCEDURE "P" (x INT) AS BEGIN\ny = x * 2;\nEND'
        assert params == ()

    def test_procedure_supports_dict_params(self):
        dialect = FirebirdDialect((4, 0, 0))
        expr = FirebirdCreateProcedureStatement(
            dialect,
            "p",
            params=[{"name": "x", "type": "INT"}],
            body="BEGIN END",
        )
        sql, params = expr.to_sql()
        assert sql == 'CREATE PROCEDURE "P" (x INT) AS BEGIN END'
        assert params == ()


class TestCreateFunction:
    def test_create_function(self):
        dialect = FirebirdDialect((4, 0, 0))
        expr = FirebirdCreateFunctionStatement(
            dialect,
            "f",
            params=[("x", "INT")],
            returns="INT",
            body="BEGIN RETURN x + 1; END",
        )
        sql, params = expr.to_sql()
        assert sql == (
            'CREATE FUNCTION "F" (x INT) RETURNS INT AS BEGIN RETURN x + 1; END'
        )
        assert params == ()


class TestDropRoutine:
    def test_drop_procedure(self):
        dialect = FirebirdDialect((4, 0, 0))
        sql, params = FirebirdDropRoutineStatement(
            dialect, "p", routine_type="PROCEDURE"
        ).to_sql()
        assert sql == 'DROP PROCEDURE "P"'
        assert params == ()

    def test_drop_function(self):
        dialect = FirebirdDialect((4, 0, 0))
        sql, params = FirebirdDropRoutineStatement(
            dialect, "f", routine_type="FUNCTION"
        ).to_sql()
        assert sql == 'DROP FUNCTION "F"'
        assert params == ()

    def test_recreate_via_drop_routine(self):
        dialect = FirebirdDialect((4, 0, 0))
        expr = FirebirdDropRoutineStatement(
            dialect,
            "p",
            routine_type="PROCEDURE",
            mode=FirebirdRoutineMode.RECREATE,
            params=[("x", "INT")],
            body="BEGIN y = x; END",
        )
        sql, params = expr.to_sql()
        assert sql == 'RECREATE PROCEDURE "P" (x INT) AS BEGIN y = x; END'
        assert params == ()


class TestRoutineBodyKind:
    """The body's BEGIN ... END shape is a fact the node carries.

    The formatter compares the member; it never reads the body's spelling.
    """

    def test_inferred_wrapped(self):
        dialect = FirebirdDialect((4, 0, 0))
        expr = FirebirdCreateProcedureStatement(dialect, "p", body="BEGIN y = 1; END")
        assert expr.body_kind is FirebirdRoutineBodyKind.WRAPPED

    def test_inferred_bare(self):
        dialect = FirebirdDialect((4, 0, 0))
        expr = FirebirdCreateProcedureStatement(dialect, "p", body="  y = 1;  ")
        assert expr.body_kind is FirebirdRoutineBodyKind.BARE

    def test_identifier_opening_with_the_letters_is_not_a_block(self):
        dialect = FirebirdDialect((4, 0, 0))
        expr = FirebirdCreateProcedureStatement(dialect, "p", body="BEGINNER often;")
        assert expr.body_kind is FirebirdRoutineBodyKind.BARE

    def test_stated_wrapped_keeps_the_body_unwrapped(self):
        dialect = FirebirdDialect((4, 0, 0))
        sql, params = FirebirdCreateFunctionStatement(
            dialect,
            "f",
            params=[("x", "INT")],
            returns="INT",
            body="y = x + 1;",
            body_kind=FirebirdRoutineBodyKind.WRAPPED,
        ).to_sql()
        assert sql == 'CREATE FUNCTION "F" (x INT) RETURNS INT AS y = x + 1;'
        assert params == ()

    def test_stated_bare_wraps_an_argument_that_spells_a_block(self):
        dialect = FirebirdDialect((4, 0, 0))
        sql, params = FirebirdDropRoutineStatement(
            dialect,
            "p",
            routine_type="PROCEDURE",
            mode=FirebirdRoutineMode.RECREATE,
            body="X",
            body_kind=FirebirdRoutineBodyKind.BARE,
        ).to_sql()
        assert sql == 'RECREATE PROCEDURE "P" AS BEGIN\nX\nEND'
        assert params == ()

    def test_kind_word_is_normalized(self):
        dialect = FirebirdDialect((4, 0, 0))
        expr = FirebirdCreateProcedureStatement(dialect, "p", body="", body_kind="WRAPPED")
        assert expr.body_kind is FirebirdRoutineBodyKind.WRAPPED

    def test_unsupported_kind_is_refused_at_construction(self):
        dialect = FirebirdDialect((4, 0, 0))
        with pytest.raises(ValueError):
            FirebirdCreateProcedureStatement(dialect, "p", body="x", body_kind="NOPE")

    def test_kind_of_the_wrong_type_is_refused_at_construction(self):
        dialect = FirebirdDialect((4, 0, 0))
        with pytest.raises(TypeError):
            FirebirdCreateProcedureStatement(dialect, "p", body="x", body_kind=1)


class TestPackage:
    def test_create_package(self):
        dialect = FirebirdDialect((4, 0, 0))
        expr = FirebirdCreatePackageStatement(
            dialect, "pk", body="BEGIN PROCEDURE p (x INT); END"
        )
        sql, params = expr.to_sql()
        assert sql == 'CREATE PACKAGE "PK" AS BEGIN PROCEDURE p (x INT); END'
        assert params == ()

    def test_create_package_body(self):
        dialect = FirebirdDialect((4, 0, 0))
        expr = FirebirdCreatePackageBodyStatement(
            dialect, "pk", body="BEGIN PROCEDURE p (x INT) AS BEGIN END END"
        )
        sql, params = expr.to_sql()
        assert sql == 'CREATE PACKAGE BODY "PK" AS BEGIN PROCEDURE p (x INT) AS BEGIN END END'
        assert params == ()

    def test_drop_package(self):
        dialect = FirebirdDialect((4, 0, 0))
        sql, params = FirebirdDropPackageStatement(dialect, "pk").to_sql()
        assert sql == 'DROP PACKAGE "PK"'
        assert params == ()

    def test_drop_package_body(self):
        dialect = FirebirdDialect((4, 0, 0))
        sql, params = FirebirdDropPackageStatement(dialect, "pk", body=True).to_sql()
        assert sql == 'DROP PACKAGE BODY "PK"'
        assert params == ()


class TestRoutineVersionGating:
    def test_procedure_ok_on_fb2_5(self):
        dialect = FirebirdDialect((2, 5, 0))
        expr = FirebirdCreateProcedureStatement(
            dialect, "p", params=[("x", "INT")], body="BEGIN END"
        )
        sql, params = expr.to_sql()
        assert sql == 'CREATE PROCEDURE "P" (x INT) AS BEGIN END'

    def test_function_raises_on_fb2_5(self):
        dialect = FirebirdDialect((2, 5, 0))
        expr = FirebirdCreateFunctionStatement(
            dialect, "f", params=[("x", "INT")], returns="INT", body="BEGIN END"
        )
        with pytest.raises(UnsupportedFeatureError):
            expr.to_sql()

    def test_package_raises_on_fb2_5(self):
        dialect = FirebirdDialect((2, 5, 0))
        with pytest.raises(UnsupportedFeatureError):
            FirebirdCreatePackageStatement(dialect, "pk", body="BEGIN END").to_sql()

    def test_drop_function_raises_on_fb2_5(self):
        dialect = FirebirdDialect((2, 5, 0))
        with pytest.raises(UnsupportedFeatureError):
            FirebirdDropRoutineStatement(dialect, "f", routine_type="FUNCTION").to_sql()

    def test_function_and_package_ok_on_fb3(self):
        dialect = FirebirdDialect((3, 0, 0))
        FirebirdCreateFunctionStatement(
            dialect, "f", params=[("x", "INT")], returns="INT", body="BEGIN END"
        ).to_sql()
        FirebirdCreatePackageStatement(dialect, "pk", body="BEGIN END").to_sql()

    def test_supports_packages_gated(self):
        assert FirebirdDialect((3, 0, 0)).supports_packages() is True
        assert FirebirdDialect((2, 5, 0)).supports_packages() is False


class TestRoutineDispatch:
    def test_format_create_function_resolves_to_firebird_mixin(self):
        from rhosocial.activerecord.backend.impl.firebird.mixins.routine import FirebirdRoutineMixin

        dialect = FirebirdDialect((4, 0, 0))
        assert type(dialect).format_create_function_statement == FirebirdRoutineMixin.format_create_function_statement
        assert type(dialect).format_create_procedure_statement == FirebirdRoutineMixin.format_create_procedure_statement
        assert type(dialect).format_drop_routine_statement == FirebirdRoutineMixin.format_drop_routine_statement
