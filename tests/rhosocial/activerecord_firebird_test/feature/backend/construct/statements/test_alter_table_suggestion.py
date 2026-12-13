# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/statements/test_alter_table_suggestion.py
"""Firebird's ALTER TABLE answer carries a complete, executable statement chain.

No server is required: every request is built from real expression declarations
and answered by a real ``FirebirdDialect``, and the returned nodes render
through the backend's own formatters.  Exact SQL pins what Firebird spells; the
refusals name the route the change needs instead.
"""

import pytest
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import (
    AlterTableStatement,
    ColumnConstraint,
    ColumnDefaultConstraint,
    ColumnDefinition,
    ColumnNotNullConstraint,
    ColumnNullableConstraint,
    IndexDefinition,
    TableConstraint,
    TableUniqueConstraint,
)
from rhosocial.activerecord.backend.expression.types import IntegerType, VarCharType
from rhosocial.activerecord.backend.suggestion import (
    AlterStepRole,
    AlterTableRequest,
    ChangePointFallback,
    ColumnChangeShape,
    ColumnPosition,
    ColumnPositionKind,
    CommentChangeShape,
    CommentTarget,
    ConstraintChangeShape,
    ConstraintKind,
    IndexChangeShape,
    PartitionBuildRequest,
    PartitionSchemeChangeSuggestion,
    PartitionStrategy,
    SequenceChangeShape,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableObjectOperation,
    TableOptionsChangeShape,
)

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect

EVENTS = "EVENTS"

NO_DEFAULT = object()


def _dialect():
    return FirebirdDialect((5, 0, 4))


def _table(dialect):
    return Table(dialect, "events")


def _column(dialect, name, data_type, *, not_null=False, nullable=False, default=NO_DEFAULT):
    constraints = []
    if not_null:
        constraints.append(ColumnConstraint(dialect, branch=ColumnNotNullConstraint(dialect)))
    if nullable:
        constraints.append(ColumnConstraint(dialect, branch=ColumnNullableConstraint(dialect)))
    if default is not NO_DEFAULT:
        constraints.append(
            ColumnConstraint(dialect, branch=ColumnDefaultConstraint(dialect, default))
        )
    return ColumnDefinition(dialect, name, data_type, constraints=constraints)


def _sql(answer):
    return [statement.to_sql()[0] for statement in answer.statements]


def _assert_valued(answer):
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.VALUED
    assert answer.ordered
    assert answer.statements
    assert len(answer.statements) == len(answer.steps)
    assert all(step.statement is not None for step in answer.steps)
    assert answer.plan_or_none() == answer.statements


# ------------------------------------------------------------------- column type


def test_type_change_emits_the_firebird_type_clause():
    dialect = _dialect()
    request = AlterTableRequest(
        table=_table(dialect),
        columns=(
            ColumnChangeShape(
                "code",
                TableObjectOperation.ALTER,
                old_declaration=_column(dialect, "code", IntegerType(dialect)),
                new_declaration=_column(dialect, "code", VarCharType(dialect, length=20)),
            ),
        ),
    )
    answer = dialect.suggest_alter_table(request)
    _assert_valued(answer)
    assert _sql(answer) == [f'ALTER TABLE "{EVENTS}" ALTER COLUMN "CODE" TYPE VARCHAR(20)']
    assert answer.step_roles == (AlterStepRole.MODIFY_COLUMN,)
    assert answer.requires_data is False


def test_a_column_that_does_not_really_differ_is_refused():
    """A MODIFY shape whose declarations agree has no executable property."""
    dialect = _dialect()
    decl = _column(dialect, "code", IntegerType(dialect))
    request = AlterTableRequest(
        table=_table(dialect),
        columns=(
            ColumnChangeShape(
                "code",
                TableObjectOperation.ALTER,
                old_declaration=decl,
                new_declaration=decl,
            ),
        ),
    )
    answer = dialect.suggest_alter_table(request)
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.alternatives == (ChangePointFallback.MIGRATION,)
    assert "column code" in answer.reason


# -------------------------------------------------------------------- nullability


@pytest.mark.parametrize(
    ("old_kwargs", "new_kwargs", "expected"),
    [
        ({}, {"not_null": True}, "SET NOT NULL"),
        ({"not_null": True}, {}, "DROP NOT NULL"),
    ],
)
def test_nullability_change_emits_set_or_drop_not_null(old_kwargs, new_kwargs, expected):
    dialect = _dialect()
    request = AlterTableRequest(
        table=_table(dialect),
        columns=(
            ColumnChangeShape(
                "code",
                TableObjectOperation.ALTER,
                old_declaration=_column(dialect, "code", IntegerType(dialect), **old_kwargs),
                new_declaration=_column(dialect, "code", IntegerType(dialect), **new_kwargs),
            ),
        ),
    )
    answer = dialect.suggest_alter_table(request)
    _assert_valued(answer)
    assert _sql(answer) == [f'ALTER TABLE "{EVENTS}" ALTER COLUMN "CODE" {expected}']


def test_nullability_does_not_change_when_only_the_default_does():
    """The chain carries one statement, not a spurious nullability clause."""
    dialect = _dialect()
    request = AlterTableRequest(
        table=_table(dialect),
        columns=(
            ColumnChangeShape(
                "code",
                TableObjectOperation.ALTER,
                old_declaration=_column(dialect, "code", IntegerType(dialect), default="x"),
                new_declaration=_column(dialect, "code", IntegerType(dialect), default="y"),
            ),
        ),
    )
    answer = dialect.suggest_alter_table(request)
    _assert_valued(answer)
    assert _sql(answer) == [f'ALTER TABLE "{EVENTS}" ALTER COLUMN "CODE" SET DEFAULT \'y\'']


# ------------------------------------------------------------------------ default


@pytest.mark.parametrize(
    ("old_default", "new_default", "expected"),
    [
        (NO_DEFAULT, "x", "SET DEFAULT 'x'"),
        ("x", "y", "SET DEFAULT 'y'"),
        ("x", NO_DEFAULT, "DROP DEFAULT"),
    ],
)
def test_default_add_change_and_drop_emit_their_own_clause(old_default, new_default, expected):
    dialect = _dialect()
    old_kwargs = {} if old_default is NO_DEFAULT else {"default": old_default}
    new_kwargs = {} if new_default is NO_DEFAULT else {"default": new_default}
    request = AlterTableRequest(
        table=_table(dialect),
        columns=(
            ColumnChangeShape(
                "code",
                TableObjectOperation.ALTER,
                old_declaration=_column(dialect, "code", IntegerType(dialect), **old_kwargs),
                new_declaration=_column(dialect, "code", IntegerType(dialect), **new_kwargs),
            ),
        ),
    )
    answer = dialect.suggest_alter_table(request)
    _assert_valued(answer)
    assert _sql(answer) == [f'ALTER TABLE "{EVENTS}" ALTER COLUMN "CODE" {expected}']


def test_an_equal_default_is_not_emitted():
    dialect = _dialect()
    request = AlterTableRequest(
        table=_table(dialect),
        columns=(
            ColumnChangeShape(
                "code",
                TableObjectOperation.ALTER,
                old_declaration=_column(dialect, "code", IntegerType(dialect), default="x"),
                new_declaration=_column(
                    dialect, "code", VarCharType(dialect, length=10), default="x"
                ),
            ),
        ),
    )
    answer = dialect.suggest_alter_table(request)
    _assert_valued(answer)
    assert _sql(answer) == [f'ALTER TABLE "{EVENTS}" ALTER COLUMN "CODE" TYPE VARCHAR(10)']


# --------------------------------------------------------- add / drop / rename


def test_add_drop_and_rename_columns_carry_alter_table_statements():
    dialect = _dialect()
    request = AlterTableRequest(
        table=_table(dialect),
        columns=(
            ColumnChangeShape("legacy", TableObjectOperation.DROP),
            ColumnChangeShape("old_name", TableObjectOperation.RENAME, new_name="name"),
            ColumnChangeShape(
                "added",
                TableObjectOperation.CREATE,
                new_declaration=_column(dialect, "added", IntegerType(dialect)),
            ),
        ),
    )
    answer = dialect.suggest_alter_table(request)
    _assert_valued(answer)
    assert _sql(answer) == [
        f'ALTER TABLE "{EVENTS}" DROP "LEGACY"',
        f'ALTER TABLE "{EVENTS}" ALTER COLUMN "OLD_NAME" TO "NAME"',
        f'ALTER TABLE "{EVENTS}" ADD "ADDED" INTEGER',
    ]
    assert answer.step_roles == (
        AlterStepRole.DROP_COLUMN,
        AlterStepRole.RENAME_COLUMN,
        AlterStepRole.ADD_COLUMN,
    )


def test_add_column_without_a_declaration_is_refused():
    dialect = _dialect()
    request = AlterTableRequest(
        table=_table(dialect),
        columns=(ColumnChangeShape("added", TableObjectOperation.CREATE),),
    )
    answer = dialect.suggest_alter_table(request)
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.alternatives == (ChangePointFallback.SUPPLY_DECLARATION,)
    assert "no expression payload" in answer.reason


# ------------------------------------------------------------------------ indexes


def test_index_drop_and_create_are_standalone_firebird_statements():
    dialect = _dialect()
    request = AlterTableRequest(
        table=_table(dialect),
        indexes=(
            IndexChangeShape("idx_old", TableObjectOperation.DROP),
            IndexChangeShape(
                "idx_code",
                TableObjectOperation.CREATE,
                declaration=IndexDefinition(dialect, name="idx_code", columns=["code"]),
            ),
        ),
    )
    answer = dialect.suggest_alter_table(request)
    _assert_valued(answer)
    assert _sql(answer) == [
        'DROP INDEX "IDX_OLD"',
        'CREATE INDEX "IDX_CODE" ON "EVENTS" ("CODE")',
    ]
    # Firebird never wraps an index in ALTER TABLE ADD/DROP INDEX.
    assert all(not isinstance(statement, AlterTableStatement) for statement in answer.statements)


# -------------------------------------------------------------------- constraints


def test_constraint_drop_and_add_render_alter_table_clauses():
    dialect = _dialect()
    old = TableConstraint(dialect, branch=TableUniqueConstraint(dialect, ["code"]), name="uq_code")
    request = AlterTableRequest(
        table=_table(dialect),
        constraints=(
            ConstraintChangeShape(
                ConstraintKind.UNIQUE,
                TableObjectOperation.DROP,
                name="uq_code",
                old_declaration=old,
            ),
            ConstraintChangeShape(
                ConstraintKind.UNIQUE,
                TableObjectOperation.CREATE,
                name="uq_code",
                columns=("code",),
                declaration=old,
            ),
        ),
    )
    answer = dialect.suggest_alter_table(request)
    _assert_valued(answer)
    assert _sql(answer) == [
        f'ALTER TABLE "{EVENTS}" DROP CONSTRAINT "UQ_CODE"',
        f'ALTER TABLE "{EVENTS}" ADD CONSTRAINT "UQ_CODE" UNIQUE ("CODE")',
    ]


def test_constraint_drop_by_name_needs_no_old_declaration():
    dialect = _dialect()
    request = AlterTableRequest(
        table=_table(dialect),
        constraints=(
            ConstraintChangeShape(
                ConstraintKind.UNIQUE,
                TableObjectOperation.DROP,
                name="uq_code",
            ),
        ),
    )
    answer = dialect.suggest_alter_table(request)
    _assert_valued(answer)
    assert _sql(answer) == [f'ALTER TABLE "{EVENTS}" DROP CONSTRAINT "UQ_CODE"']


def test_constraint_drop_without_an_address_is_refused():
    """Firebird cannot spell a kind address, so an unnamed drop is refused."""
    dialect = _dialect()
    request = AlterTableRequest(
        table=_table(dialect),
        constraints=(ConstraintChangeShape(ConstraintKind.UNIQUE, TableObjectOperation.DROP),),
    )
    answer = dialect.suggest_alter_table(request)
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.alternatives == (ChangePointFallback.SUPPLY_FIELD,)
    assert "must be named" in answer.reason


# ---------------------------------------------------------------------- comments


def test_comments_are_carried_as_firebird_comment_on_statements():
    dialect = _dialect()
    request = AlterTableRequest(
        table=_table(dialect),
        comments=(
            CommentChangeShape(CommentTarget.TABLE, TableObjectOperation.ALTER, new_text="demo"),
            CommentChangeShape(
                CommentTarget.COLUMN,
                TableObjectOperation.ALTER,
                column="code",
                clear=True,
            ),
        ),
    )
    answer = dialect.suggest_alter_table(request)
    _assert_valued(answer)
    assert _sql(answer) == [
        "COMMENT ON TABLE \"EVENTS\" IS 'demo'",
        'COMMENT ON COLUMN "EVENTS"."CODE" IS NULL',
    ]


# --------------------------------------------------------------------- sequences


def test_sequence_create_and_drop_are_ordered_around_the_chain():
    dialect = _dialect()
    request = AlterTableRequest(
        table=_table(dialect),
        columns=(ColumnChangeShape("legacy", TableObjectOperation.DROP),),
        sequences=(
            SequenceChangeShape(TableObjectOperation.CREATE, name="gen_code"),
            SequenceChangeShape(TableObjectOperation.DROP, name="gen_old"),
        ),
    )
    answer = dialect.suggest_alter_table(request)
    _assert_valued(answer)
    assert _sql(answer) == [
        'CREATE SEQUENCE "GEN_CODE"',
        f'ALTER TABLE "{EVENTS}" DROP "LEGACY"',
        'DROP SEQUENCE "GEN_OLD"',
    ]


# --------------------------------------------------------------------- refusals


def test_reorder_is_refused_with_the_position_route():
    dialect = _dialect()
    position = ColumnPosition(ColumnPositionKind.FIRST)
    request = AlterTableRequest(
        table=_table(dialect),
        columns=(
            ColumnChangeShape(
                "code",
                TableObjectOperation.REORDER,
                position=position,
            ),
        ),
    )
    answer = dialect.suggest_alter_table(request)
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.alternatives == (ChangePointFallback.MIGRATION,)
    assert "POSITION" in answer.reason


def test_table_rename_is_refused_because_firebird_has_no_rename_to():
    dialect = _dialect()
    request = AlterTableRequest(table=_table(dialect), rename="events_v2")
    answer = dialect.suggest_alter_table(request)
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.alternatives == (ChangePointFallback.MIGRATION,)
    assert "RENAME TO" in answer.reason
    assert dialect.supports_rename_table() is False


def test_table_options_are_refused_without_an_expression():
    dialect = _dialect()
    request = AlterTableRequest(
        table=_table(dialect),
        table_options=TableOptionsChangeShape(changed=("engine",)),
    )
    answer = dialect.suggest_alter_table(request)
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.alternatives == (ChangePointFallback.OTHER_CLAUSE,)
    assert "table options" in answer.reason


def test_partition_is_refused():
    dialect = _dialect()
    request = AlterTableRequest(
        table=_table(dialect),
        partition=PartitionBuildRequest(PartitionStrategy.RANGE),
    )
    answer = dialect.suggest_alter_table(request)
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.alternatives == (ChangePointFallback.MIGRATION,)
    assert "partitioning" in answer.reason


def test_a_request_without_a_table_reference_is_refused():
    dialect = _dialect()
    request = AlterTableRequest(
        table=None,  # type: ignore[arg-type]
        columns=(ColumnChangeShape("code", TableObjectOperation.CREATE),),
    )
    answer = dialect.suggest_alter_table(request)
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.alternatives == (ChangePointFallback.SUPPLY_DECLARATION,)


def test_the_partition_change_point_remains_unsupported():
    """The ALTER refusal is consistent with the dedicated change point."""
    dialect = _dialect()
    point = PartitionSchemeChangeSuggestion(table_name="events")
    assert dialect.suggest_partition_scheme_change(point).operations is False
