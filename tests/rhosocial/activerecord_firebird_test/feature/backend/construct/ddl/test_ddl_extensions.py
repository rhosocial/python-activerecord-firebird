# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/ddl/test_ddl_extensions.py
"""Offline unit coverage for Firebird DDL extension formatters.

Domain / package / routine DDL previously had no direct tests; the codecov
report showed concentrated misses in these mixins (see
.claude/plan/2026-08-26/coverage-restoration.md).
"""
import pytest

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression.objects import Domain, Sequence, Table
from rhosocial.activerecord.backend.expression.statements import (
    ColumnDefinition,
    CreateTableStatement,
)
from rhosocial.activerecord.backend.expression.types.integer import IntegerType
from rhosocial.activerecord.backend.expression.types.numeric import DecimalType
from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect
from rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.domain import (
    FirebirdAlterDomainExpression,
    FirebirdCreateDomainExpression,
    FirebirdDomainAlterMode,
    FirebirdDropDomainExpression,
)
from rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.package import (
    FirebirdCreatePackageBodyStatement,
    FirebirdCreatePackageStatement,
    FirebirdDropPackageStatement,
)
from rhosocial.activerecord.backend.impl.firebird.expression.ddl import (
    FirebirdSetGeneratorStatement as ExportedFirebirdSetGeneratorStatement,
)
from rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.sequence import (
    FirebirdSetGeneratorStatement,
)


@pytest.fixture(scope="module")
def dialect() -> FirebirdDialect:
    return FirebirdDialect((4, 0))


class TestDomainDDL:
    def test_create_domain_full(self, dialect):
        expr = FirebirdCreateDomainExpression(
            dialect, Domain(dialect, "salary_range"), data_type=DecimalType(precision=10, scale=2),
            default=0, not_null=True, check="VALUE >= 0",
        )
        sql, params = expr.to_sql()
        assert sql == (
            "CREATE DOMAIN \"SALARY_RANGE\" AS DECIMAL(10, 2) "
            "DEFAULT 0 NOT NULL CHECK (VALUE >= 0)"
        )
        assert params == ()

    def test_create_domain_minimal(self, dialect):
        sql, _ = FirebirdCreateDomainExpression(
            dialect, Domain(dialect, "flag"), data_type=IntegerType(dialect)
        ).to_sql()
        assert sql == "CREATE DOMAIN \"FLAG\" AS INTEGER"

    def test_alter_domain_all_modes(self, dialect):
        cases = [
            (FirebirdDomainAlterMode.SET_DEFAULT, 'ALTER DOMAIN "D" SET DEFAULT 7'),
            (FirebirdDomainAlterMode.DROP_DEFAULT, 'ALTER DOMAIN "D" DROP DEFAULT'),
            (FirebirdDomainAlterMode.SET_NOT_NULL, 'ALTER DOMAIN "D" SET NOT NULL'),
            (FirebirdDomainAlterMode.DROP_NOT_NULL, 'ALTER DOMAIN "D" DROP NOT NULL'),
        ]
        extra_kwargs = {FirebirdDomainAlterMode.SET_DEFAULT: {"value": 7}}
        for mode, expected in cases:
            sql, _ = FirebirdAlterDomainExpression(
                dialect, Domain(dialect, "d"), mode=mode, **extra_kwargs.get(mode, {})
            ).to_sql()
            assert sql == expected

        # F1 anchor: SET DEFAULT without a value used to render
        # "SET DEFAULT None"; it must fail loudly instead.
        with pytest.raises(ValueError, match="SET DEFAULT requires a value"):
            FirebirdAlterDomainExpression(
                dialect, Domain(dialect, "d"), mode=FirebirdDomainAlterMode.SET_DEFAULT
            ).to_sql()

    def test_alter_domain_add_constraint(self, dialect):
        sql, _ = FirebirdAlterDomainExpression(
            dialect, Domain(dialect, "d"), mode=FirebirdDomainAlterMode.ADD_CONSTRAINT,
            constraint_sql="VALUE > 0",
        ).to_sql()
        assert sql == 'ALTER DOMAIN "D" ADD CHECK (VALUE > 0)'


    def test_drop_domain(self, dialect):
        sql, _ = FirebirdDropDomainExpression(dialect, Domain(dialect, "obsolete")).to_sql()
        assert sql == 'DROP DOMAIN "OBSOLETE"'


class TestPackageDDL:
    def test_create_package_with_body(self, dialect):
        sql, _ = FirebirdCreatePackageStatement(
            dialect, "pkg_inventory", body="  PROCEDURE p();"
        ).to_sql()
        assert 'CREATE PACKAGE "PKG_INVENTORY"' in sql
        assert "PROCEDURE p();" in sql

    def test_create_package_body(self, dialect):
        sql, _ = FirebirdCreatePackageBodyStatement(
            dialect, "pkg_inventory", body="IMPLEMENTATION"
        ).to_sql()
        assert 'CREATE PACKAGE BODY "PKG_INVENTORY"' in sql
        assert "IMPLEMENTATION" in sql

    def test_drop_package_variants(self, dialect):
        header_sql, _ = FirebirdDropPackageStatement(dialect, "pkg_old").to_sql()
        assert header_sql == 'DROP PACKAGE "PKG_OLD"'
        body_sql, _ = FirebirdDropPackageStatement(dialect, "pkg_old", body=True).to_sql()
        assert body_sql == 'DROP PACKAGE BODY "PKG_OLD"'


class TestTableDDLDeclarations:
    def test_table_declaration_defaults_are_absent(self, dialect):
        expression = CreateTableStatement(
            dialect,
            Table(dialect, "plain_table_defaults"),
            [ColumnDefinition(dialect, "id", IntegerType(dialect))],
        )
        sql, params = expression.to_sql()
        assert expression.inherits == []
        assert expression.tablespace is None
        assert "plain_table_defaults" in sql.lower()
        assert "id" in sql.lower()
        assert params == ()

    def test_table_inherits_is_carried_and_rejected(self, dialect):
        expression = CreateTableStatement(
            dialect,
            Table(dialect, "child"),
            [ColumnDefinition(dialect, "id", IntegerType(dialect))],
            inherits=[Table(dialect, "parent_a"), Table(dialect, "parent_b")],
        )
        assert [parent.name for parent in expression.inherits] == ["parent_a", "parent_b"]
        assert dialect.supports_table_inheritance() is False
        with pytest.raises(UnsupportedFeatureError, match="INHERITS"):
            expression.to_sql()

    def test_table_tablespace_is_carried_and_rejected(self, dialect):
        expression = CreateTableStatement(
            dialect,
            Table(dialect, "spaced"),
            [ColumnDefinition(dialect, "id", IntegerType(dialect))],
            tablespace="ts_data",
        )
        assert expression.tablespace == "ts_data"
        assert dialect.supports_table_tablespace() is False
        with pytest.raises(UnsupportedFeatureError, match="TABLESPACE"):
            expression.to_sql()


class TestSequenceDDL:
    def test_set_generator_statement_renders_and_exports(self, dialect):
        expr = FirebirdSetGeneratorStatement(dialect, "my_gen", 42)
        sql, params = expr.to_sql()
        assert sql == 'SET GENERATOR "MY_GEN" TO 42'
        assert params == ()

    def test_set_generator_statement_accepts_sequence_object(self, dialect):
        expr = FirebirdSetGeneratorStatement(dialect, Sequence(dialect, "seq_orders"), 7)
        sql, params = expr.to_sql()
        assert sql == 'SET GENERATOR "SEQ_ORDERS" TO 7'
        assert params == ()

    def test_set_generator_statement_exported_from_migration_ddl_namespace(self, dialect):
        assert ExportedFirebirdSetGeneratorStatement is FirebirdSetGeneratorStatement
        expr = ExportedFirebirdSetGeneratorStatement(dialect, "g", 0)
        assert expr.to_sql() == ('SET GENERATOR "G" TO 0', ())
