# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/statements/test_merge_statement.py
"""Tests for the Firebird-specific MERGE statement formatter.

Firebird has two upsert routes: ``UPDATE OR INSERT ... MATCHING`` (2.1+, the
statement this backend has always had) and ``MERGE`` (5.0+ only). ``WHEN
MATCHED`` takes UPDATE SET or DELETE, ``WHEN NOT MATCHED`` takes INSERT only,
and ``WHEN NOT MATCHED BY SOURCE`` takes UPDATE SET or DELETE. There is no
``DO NOTHING``. All tests are pure construction -- no database connection.

Each case constructs the statement it exercises -- ``MergeStatement`` with its
target, source and ``MergeAction`` branches -- at the point of use, so the node
under test is the one written in the test.
"""

import pytest

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression import Column, ComparisonPredicate, Parameter
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.sources import NamedRelationRef
from rhosocial.activerecord.backend.expression.statements import (
    MergeAction,
    MergeActionType,
    MergeStatement,
)
from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect
from rhosocial.activerecord.backend.impl.firebird.expression.statements import (
    FirebirdUpdateOrInsertStatement,
)
from rhosocial.activerecord.backend.impl.firebird.mixins.dml import FirebirdDMLOperationMixin


class TestMergeResolution:
    def test_format_merge_statement_resolves_to_firebird_mixin(self):
        dialect = FirebirdDialect((5, 0, 0))
        resolved = type(dialect).format_merge_statement
        assert resolved == FirebirdDMLOperationMixin.format_merge_statement

    def test_merge_support_declared_at_five(self):
        dialect = FirebirdDialect((5, 0, 0))
        assert dialect.supports_merge_statement() is True
        assert dialect.supports_merge() is True

    def test_merge_support_is_absent_before_five(self):
        for version in ((2, 5, 0), (3, 0, 0), (4, 0, 0)):
            dialect = FirebirdDialect(version)
            assert dialect.supports_merge_statement() is False, version
            assert dialect.supports_merge() is False, version


class TestMergeMatchedBranches:
    def test_matched_update(self):
        dialect = FirebirdDialect((5, 0, 0))
        expr = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_matched=[
                MergeAction(
                    dialect,
                    MergeActionType.UPDATE,
                    assignments={
                        "name": Column(dialect, "name", "src"),
                        "price": Column(dialect, "price", "src"),
                    },
                )
            ],
        )
        sql, params = expr.to_sql()
        assert sql == (
            'MERGE INTO "TGT" USING "SRC" ON "TGT"."ID" = "SRC"."ID" '
            'WHEN MATCHED THEN UPDATE SET "NAME" = "SRC"."NAME", '
            '"PRICE" = "SRC"."PRICE"'
        )
        assert params == ()

    def test_matched_update_with_condition(self):
        dialect = FirebirdDialect((5, 0, 0))
        action = MergeAction(
            dialect,
            MergeActionType.UPDATE,
            assignments={"name": Column(dialect, "name", "src")},
        )
        action.condition = ComparisonPredicate(
            dialect, "=", Column(dialect, "active", "src"), Parameter(dialect, True)
        )  # noqa: E712
        expr = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_matched=[action],
        )
        sql, params = expr.to_sql()
        assert sql == (
            'MERGE INTO "TGT" USING "SRC" ON "TGT"."ID" = "SRC"."ID" '
            'WHEN MATCHED AND "SRC"."ACTIVE" = ? THEN UPDATE SET '
            '"NAME" = "SRC"."NAME"'
        )
        assert params == (True,)

    def test_matched_delete(self):
        dialect = FirebirdDialect((5, 0, 0))
        expr = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_matched=[MergeAction(dialect, MergeActionType.DELETE)],
        )
        sql, params = expr.to_sql()
        assert sql == (
            'MERGE INTO "TGT" USING "SRC" ON "TGT"."ID" = "SRC"."ID" '
            'WHEN MATCHED THEN DELETE'
        )
        assert params == ()

    def test_matched_insert_raises(self):
        dialect = FirebirdDialect((5, 0, 0))
        expr = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_matched=[
                MergeAction(
                    dialect,
                    MergeActionType.INSERT,
                    assignments={"id": Column(dialect, "id", "src")},
                )
            ],
        )
        with pytest.raises(UnsupportedFeatureError, match="WHEN MATCHED branch accepts only"):
            expr.to_sql()

    def test_do_nothing_raises(self):
        dialect = FirebirdDialect((5, 0, 0))
        expr = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_matched=[MergeAction(dialect, MergeActionType.DO_NOTHING)],
        )
        with pytest.raises(UnsupportedFeatureError, match="no DO NOTHING action"):
            expr.to_sql()


class TestMergeNotMatchedBranches:
    def test_not_matched_insert(self):
        dialect = FirebirdDialect((5, 0, 0))
        expr = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_not_matched=[
                MergeAction(
                    dialect,
                    MergeActionType.INSERT,
                    assignments={
                        "id": Column(dialect, "id", "src"),
                        "name": Column(dialect, "name", "src"),
                    },
                )
            ],
        )
        sql, params = expr.to_sql()
        assert sql == (
            'MERGE INTO "TGT" USING "SRC" ON "TGT"."ID" = "SRC"."ID" '
            'WHEN NOT MATCHED THEN INSERT ("ID", "NAME") VALUES '
            '("SRC"."ID", "SRC"."NAME")'
        )
        assert params == ()

    def test_not_matched_delete_raises(self):
        dialect = FirebirdDialect((5, 0, 0))
        expr = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_not_matched=[MergeAction(dialect, MergeActionType.DELETE)],
        )
        with pytest.raises(UnsupportedFeatureError, match="WHEN NOT MATCHED branch accepts only"):
            expr.to_sql()

    def test_not_matched_update_raises(self):
        dialect = FirebirdDialect((5, 0, 0))
        expr = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_not_matched=[
                MergeAction(
                    dialect,
                    MergeActionType.UPDATE,
                    assignments={"name": Column(dialect, "name", "src")},
                )
            ],
        )
        with pytest.raises(UnsupportedFeatureError, match="WHEN NOT MATCHED branch accepts only"):
            expr.to_sql()

    def test_not_matched_insert_default_values_raises(self):
        dialect = FirebirdDialect((5, 0, 0))
        expr = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_not_matched=[MergeAction(dialect, MergeActionType.INSERT)],
        )
        with pytest.raises(UnsupportedFeatureError, match="explicit INSERT column list"):
            expr.to_sql()


class TestMergeBySource:
    def test_by_source_update(self):
        dialect = FirebirdDialect((5, 0, 0))
        expr = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_not_matched_by_source=[
                MergeAction(
                    dialect,
                    MergeActionType.UPDATE,
                    assignments={"name": Column(dialect, "name", "src")},
                )
            ],
        )
        sql, params = expr.to_sql()
        assert sql == (
            'MERGE INTO "TGT" USING "SRC" ON "TGT"."ID" = "SRC"."ID" '
            'WHEN NOT MATCHED BY SOURCE THEN UPDATE SET "NAME" = "SRC"."NAME"'
        )
        assert params == ()

    def test_by_source_delete(self):
        dialect = FirebirdDialect((5, 0, 0))
        expr = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_not_matched_by_source=[MergeAction(dialect, MergeActionType.DELETE)],
        )
        sql, params = expr.to_sql()
        assert sql == (
            'MERGE INTO "TGT" USING "SRC" ON "TGT"."ID" = "SRC"."ID" '
            'WHEN NOT MATCHED BY SOURCE THEN DELETE'
        )
        assert params == ()

    def test_by_source_insert_raises(self):
        dialect = FirebirdDialect((5, 0, 0))
        expr = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_not_matched_by_source=[
                MergeAction(
                    dialect,
                    MergeActionType.INSERT,
                    assignments={"id": Column(dialect, "id", "src")},
                )
            ],
        )
        with pytest.raises(
            UnsupportedFeatureError, match="WHEN NOT MATCHED BY SOURCE branch accepts only"
        ):
            expr.to_sql()

    def test_by_source_before_five_raises_at_the_gate(self):
        dialect = FirebirdDialect((4, 0, 0))
        expr = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_not_matched_by_source=[MergeAction(dialect, MergeActionType.DELETE)],
        )
        with pytest.raises(UnsupportedFeatureError, match="does not support MERGE"):
            expr.to_sql()


class TestMergeVersionBoundaries:
    def test_full_merge_fb5(self):
        dialect = FirebirdDialect((5, 0, 0))
        expr = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_matched=[
                MergeAction(
                    dialect,
                    MergeActionType.UPDATE,
                    assignments={"name": Column(dialect, "name", "src")},
                ),
                MergeAction(dialect, MergeActionType.DELETE),
            ],
            when_not_matched=[
                MergeAction(
                    dialect,
                    MergeActionType.INSERT,
                    assignments={
                        "id": Column(dialect, "id", "src"),
                        "name": Column(dialect, "name", "src"),
                    },
                )
            ],
            when_not_matched_by_source=[MergeAction(dialect, MergeActionType.DELETE)],
        )
        sql, params = expr.to_sql()
        assert sql == (
            'MERGE INTO "TGT" USING "SRC" ON "TGT"."ID" = "SRC"."ID" '
            'WHEN MATCHED THEN UPDATE SET "NAME" = "SRC"."NAME" '
            'WHEN MATCHED THEN DELETE '
            'WHEN NOT MATCHED THEN INSERT ("ID", "NAME") VALUES '
            '("SRC"."ID", "SRC"."NAME") '
            'WHEN NOT MATCHED BY SOURCE THEN DELETE'
        )
        assert params == ()

    def test_merge_on_fb4_raises_at_the_gate(self):
        dialect = FirebirdDialect((4, 0, 0))
        expr = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_matched=[
                MergeAction(
                    dialect,
                    MergeActionType.UPDATE,
                    assignments={"name": Column(dialect, "name", "src")},
                )
            ],
            when_not_matched=[
                MergeAction(
                    dialect,
                    MergeActionType.INSERT,
                    assignments={"id": Column(dialect, "id", "src")},
                )
            ],
        )
        with pytest.raises(UnsupportedFeatureError, match="does not support MERGE"):
            expr.to_sql()


class TestUpdateOrInsert:
    def test_update_or_insert_is_the_pre_five_route(self):
        dialect = FirebirdDialect((2, 5, 0))
        assert dialect.supports_update_or_insert() is True
        expr = FirebirdUpdateOrInsertStatement(
            dialect,
            Table(dialect, "products"),
            ["id", "name", "price"],
            [1, "Product A", 19.99],
            ["id"],
            returning_columns=["id"],
        )
        sql, params = expr.to_sql()
        assert sql.startswith('UPDATE OR INSERT INTO "PRODUCTS"')
        assert "MATCHING" in sql
        assert params == (1, "Product A", 19.99)
