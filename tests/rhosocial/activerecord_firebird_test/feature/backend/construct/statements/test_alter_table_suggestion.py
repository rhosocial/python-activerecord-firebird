# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/statements/test_alter_table_suggestion.py
"""Firebird's per-operation ALTER TABLE answers carry executable chains.

No server is required: every request is built from real expression declarations
and answered by a real ``FirebirdDialect``, and the returned nodes render
through the backend's own formatters.  Exact SQL pins what Firebird spells; the
refusals name the route the change needs instead.
"""

import pytest
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import (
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
    AlterAddColumnRequest,
    AlterAddConstraintRequest,
    AlterAddIndexRequest,
    AlterCommentRequest,
    AlterCreateSequenceRequest,
    AlterDropColumnRequest,
    AlterDropConstraintRequest,
    AlterDropIndexRequest,
    AlterDropSequenceRequest,
    AlterModifyColumnRequest,
    AlterPartitionRequest,
    AlterRenameColumnRequest,
    AlterRenameTableRequest,
    AlterReorderColumnRequest,
    AlterStepRole,
    AlterTableOperation,
    AlterTableOptionsRequest,
    ChangePointFallback,
    ColumnPosition,
    ColumnPositionKind,
    CommentTarget,
    PartitionBuildRequest,
    PartitionSchemeChangeRequest,
    PartitionStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
    definitions,
    protocols,
    resolve_alter_suggestion,
)

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect

EVENTS = "EVENTS"

NO_DEFAULT = object()

#: Facts an operation needs before its request is semantically complete.
_REQUIRED = {
    AlterTableOperation.DROP_COLUMN: {"name": "legacy"},
    AlterTableOperation.RENAME_COLUMN: {"name": "legacy", "new_name": "current"},
    AlterTableOperation.MODIFY_COLUMN: {"name": "amount"},
    AlterTableOperation.REORDER_COLUMN: {"name": "amount"},
    AlterTableOperation.DROP_INDEX: {"name": "ix_amount"},
    AlterTableOperation.RENAME_INDEX: {"name": "ix_amount", "new_name": "ix_value"},
    AlterTableOperation.RENAME_CONSTRAINT: {"name": "uq_amount", "new_name": "uq_value"},
    AlterTableOperation.DROP_SEQUENCE: {"name": "amount_seq"},
    AlterTableOperation.ALTER_SEQUENCE: {"name": "amount_seq"},
    AlterTableOperation.RENAME_TABLE: {"new_name": "orders_v2"},
}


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
    assert answer.statements
    assert len(answer.statements) == len(answer.steps)
    assert all(step.statement is not None for step in answer.steps)
    assert answer.plan_or_none() == answer.statements


def _camel(operation):
    return "".join(part.capitalize() for part in operation.value.split("_"))


def _request(operation):
    request_class = vars(definitions)["Alter" + _camel(operation) + "Request"]
    return request_class(**_REQUIRED.get(operation, {}))


def test_every_operation_has_one_protocol_and_one_typed_answer():
    """The dialect answers every ALTER decision point with its own value class."""
    dialect = _dialect()
    for operation in AlterTableOperation:
        stem = "Alter" + _camel(operation)
        protocol = vars(protocols)[stem + "SuggestionSupport"]
        value_class = vars(definitions)[stem + "Suggestion"]
        assert isinstance(dialect, protocol), protocol.__name__
        request = _request(operation)
        answer = resolve_alter_suggestion(dialect, request).answer
        assert isinstance(answer, value_class), value_class.__name__
        assert answer.reports_cover(request.requested)


# ------------------------------------------------------------------- column type


def test_type_change_emits_the_firebird_type_clause():
    dialect = _dialect()
    request = AlterModifyColumnRequest(
        table=_table(dialect),
        name="code",
        old_declaration=_column(dialect, "code", IntegerType(dialect)),
        new_declaration=_column(dialect, "code", VarCharType(dialect, length=20)),
    )
    answer = dialect.suggest_alter_modify_column(request)
    _assert_valued(answer)
    assert _sql(answer) == [f'ALTER TABLE "{EVENTS}" ALTER COLUMN "CODE" TYPE VARCHAR(20)']
    assert answer.step_roles == (AlterStepRole.MODIFY_COLUMN,)
    assert answer.requires_data is False


def test_a_column_that_does_not_really_differ_is_refused():
    """A MODIFY request whose declarations agree has no executable property."""
    dialect = _dialect()
    decl = _column(dialect, "code", IntegerType(dialect))
    request = AlterModifyColumnRequest(
        table=_table(dialect),
        name="code",
        old_declaration=decl,
        new_declaration=decl,
    )
    answer = dialect.suggest_alter_modify_column(request)
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.fallbacks == (ChangePointFallback.MIGRATION,)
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
    request = AlterModifyColumnRequest(
        table=_table(dialect),
        name="code",
        old_declaration=_column(dialect, "code", IntegerType(dialect), **old_kwargs),
        new_declaration=_column(dialect, "code", IntegerType(dialect), **new_kwargs),
    )
    answer = dialect.suggest_alter_modify_column(request)
    _assert_valued(answer)
    assert _sql(answer) == [f'ALTER TABLE "{EVENTS}" ALTER COLUMN "CODE" {expected}']


def test_nullability_does_not_change_when_only_the_default_does():
    """The chain carries one statement, not a spurious nullability clause."""
    dialect = _dialect()
    request = AlterModifyColumnRequest(
        table=_table(dialect),
        name="code",
        old_declaration=_column(dialect, "code", IntegerType(dialect), default="x"),
        new_declaration=_column(dialect, "code", IntegerType(dialect), default="y"),
    )
    answer = dialect.suggest_alter_modify_column(request)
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
    request = AlterModifyColumnRequest(
        table=_table(dialect),
        name="code",
        old_declaration=_column(dialect, "code", IntegerType(dialect), **old_kwargs),
        new_declaration=_column(dialect, "code", IntegerType(dialect), **new_kwargs),
    )
    answer = dialect.suggest_alter_modify_column(request)
    _assert_valued(answer)
    assert _sql(answer) == [f'ALTER TABLE "{EVENTS}" ALTER COLUMN "CODE" {expected}']


def test_an_equal_default_is_not_emitted():
    dialect = _dialect()
    request = AlterModifyColumnRequest(
        table=_table(dialect),
        name="code",
        old_declaration=_column(dialect, "code", IntegerType(dialect), default="x"),
        new_declaration=_column(dialect, "code", VarCharType(dialect, length=10), default="x"),
    )
    answer = dialect.suggest_alter_modify_column(request)
    _assert_valued(answer)
    assert _sql(answer) == [f'ALTER TABLE "{EVENTS}" ALTER COLUMN "CODE" TYPE VARCHAR(10)']


# --------------------------------------------------------- add / drop / rename


def test_add_drop_and_rename_columns_carry_alter_table_statements():
    dialect = _dialect()
    table = _table(dialect)
    dropped = dialect.suggest_alter_drop_column(AlterDropColumnRequest(table=table, name="legacy"))
    renamed = dialect.suggest_alter_rename_column(
        AlterRenameColumnRequest(table=table, name="old_name", new_name="name")
    )
    added = dialect.suggest_alter_add_column(
        AlterAddColumnRequest(
            table=table,
            declaration=_column(dialect, "added", IntegerType(dialect)),
        )
    )
    for answer in (dropped, renamed, added):
        _assert_valued(answer)
    assert _sql(dropped) == [f'ALTER TABLE "{EVENTS}" DROP "LEGACY"']
    assert _sql(renamed) == [f'ALTER TABLE "{EVENTS}" ALTER COLUMN "OLD_NAME" TO "NAME"']
    assert _sql(added) == [f'ALTER TABLE "{EVENTS}" ADD "ADDED" INTEGER']
    assert dropped.step_roles == (AlterStepRole.DROP_COLUMN,)
    assert renamed.step_roles == (AlterStepRole.RENAME_COLUMN,)
    assert added.step_roles == (AlterStepRole.ADD_COLUMN,)


def test_add_column_without_a_declaration_is_refused():
    dialect = _dialect()
    answer = dialect.suggest_alter_add_column(AlterAddColumnRequest(table=_table(dialect)))
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.fallbacks == (ChangePointFallback.SUPPLY_DECLARATION,)
    assert "supply the missing declaration" in answer.reason


# ------------------------------------------------------------------------ indexes


def test_index_drop_and_create_are_standalone_firebird_statements():
    dialect = _dialect()
    table = _table(dialect)
    dropped = dialect.suggest_alter_drop_index(AlterDropIndexRequest(table=table, name="idx_old"))
    created = dialect.suggest_alter_add_index(
        AlterAddIndexRequest(
            table=table,
            declaration=IndexDefinition(dialect, name="idx_code", columns=["code"]),
        )
    )
    for answer in (dropped, created):
        _assert_valued(answer)
    assert _sql(dropped) == ['DROP INDEX "IDX_OLD"']
    assert _sql(created) == ['CREATE INDEX "IDX_CODE" ON "EVENTS" ("CODE")']


# -------------------------------------------------------------------- constraints


def test_constraint_drop_and_add_render_alter_table_clauses():
    dialect = _dialect()
    table = _table(dialect)
    old = TableConstraint(dialect, branch=TableUniqueConstraint(dialect, ["code"]), name="uq_code")
    dropped = dialect.suggest_alter_drop_constraint(
        AlterDropConstraintRequest(table=table, name="uq_code", old_declaration=old)
    )
    added = dialect.suggest_alter_add_constraint(
        AlterAddConstraintRequest(table=table, declaration=old)
    )
    for answer in (dropped, added):
        _assert_valued(answer)
    assert _sql(dropped) == [f'ALTER TABLE "{EVENTS}" DROP CONSTRAINT "UQ_CODE"']
    assert _sql(added) == [f'ALTER TABLE "{EVENTS}" ADD CONSTRAINT "UQ_CODE" UNIQUE ("CODE")']


def test_constraint_drop_by_name_needs_no_old_declaration():
    dialect = _dialect()
    answer = dialect.suggest_alter_drop_constraint(
        AlterDropConstraintRequest(table=_table(dialect), name="uq_code")
    )
    _assert_valued(answer)
    assert _sql(answer) == [f'ALTER TABLE "{EVENTS}" DROP CONSTRAINT "UQ_CODE"']


def test_constraint_drop_without_an_address_is_refused():
    """Firebird cannot spell a kind address, so an unnamed drop is refused."""
    dialect = _dialect()
    answer = dialect.suggest_alter_drop_constraint(
        AlterDropConstraintRequest(table=_table(dialect))
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.fallbacks == (ChangePointFallback.SUPPLY_FIELD,)
    assert "must be named" in answer.reason


# ---------------------------------------------------------------------- comments


def test_comments_are_carried_as_firebird_comment_on_statements():
    dialect = _dialect()
    table = _table(dialect)
    table_answer = dialect.suggest_alter_comment(
        AlterCommentRequest(table=table, target=CommentTarget.TABLE, new_text="demo")
    )
    column_answer = dialect.suggest_alter_comment(
        AlterCommentRequest(
            table=table,
            target=CommentTarget.COLUMN,
            column="code",
            clear=True,
        )
    )
    _assert_valued(table_answer)
    _assert_valued(column_answer)
    assert _sql(table_answer) == ["COMMENT ON TABLE \"EVENTS\" IS 'demo'"]
    assert _sql(column_answer) == ['COMMENT ON COLUMN "EVENTS"."CODE" IS NULL']


# --------------------------------------------------------------------- sequences


def test_sequence_create_and_drop_are_standalone_generator_statements():
    dialect = _dialect()
    created = dialect.suggest_alter_create_sequence(AlterCreateSequenceRequest(name="gen_code"))
    dropped = dialect.suggest_alter_drop_sequence(AlterDropSequenceRequest(name="gen_old"))
    _assert_valued(created)
    _assert_valued(dropped)
    assert _sql(created) == ['CREATE SEQUENCE "GEN_CODE"']
    assert _sql(dropped) == ['DROP SEQUENCE "GEN_OLD"']


# --------------------------------------------------------------------- refusals


def test_reorder_is_refused_with_the_position_route():
    dialect = _dialect()
    position = ColumnPosition(ColumnPositionKind.FIRST)
    answer = dialect.suggest_alter_reorder_column(
        AlterReorderColumnRequest(table=_table(dialect), name="code", position=position)
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.fallbacks == (ChangePointFallback.MIGRATION,)
    assert "POSITION" in answer.reason


def test_table_rename_is_refused_because_firebird_has_no_rename_to():
    dialect = _dialect()
    answer = dialect.suggest_alter_rename_table(
        AlterRenameTableRequest(table=_table(dialect), new_name="events_v2")
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.fallbacks == (ChangePointFallback.MIGRATION,)
    assert "RENAME TO" in answer.reason
    assert dialect.supports_rename_table() is False


def test_table_options_are_refused_without_an_expression():
    dialect = _dialect()
    answer = dialect.suggest_alter_table_options(
        AlterTableOptionsRequest(table=_table(dialect), new=object())
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.fallbacks == (ChangePointFallback.OTHER_CLAUSE,)
    assert "table options" in answer.reason


def test_partition_is_refused():
    dialect = _dialect()
    answer = dialect.suggest_alter_partition(
        AlterPartitionRequest(
            table=_table(dialect),
            change=PartitionBuildRequest(PartitionStrategy.RANGE),
        )
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.fallbacks == (ChangePointFallback.MIGRATION,)
    assert "partitioning" in answer.reason


def test_a_request_without_a_table_reference_is_refused():
    dialect = _dialect()
    answer = dialect.suggest_alter_add_column(
        AlterAddColumnRequest(
            table=None,  # type: ignore[arg-type]
            declaration=_column(dialect, "code", IntegerType(dialect)),
        )
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.fallbacks == (ChangePointFallback.SUPPLY_DECLARATION,)


def test_the_partition_change_point_remains_unsupported():
    """The ALTER refusal is consistent with the dedicated change point."""
    dialect = _dialect()
    request = PartitionSchemeChangeRequest(
        table_name="events",
        old_partition=("repr", "range(id)"),
        new_partition=None,
    )
    answer = dialect.suggest_partition_scheme_change(request)
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.alternatives
