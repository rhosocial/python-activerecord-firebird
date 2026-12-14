# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/statements/test_change_point_suggestions.py
"""Focused contract tests for Firebird's four migration change-point answers.

No server is required. Each answer is exercised on a real FirebirdDialect with a
frozen request built the way core's change planner builds it, and the returned
operations are real expression nodes that render through the dialect's own
formatters. Exact SQL strings pin the Firebird spelling of every supported
chain; the unsupported answers carry their evidence in the mixin docstrings.
"""

import pytest
from rhosocial.activerecord.backend.dialect.exceptions import (
    DialectNotAdaptedException,
    UnsupportedFeatureError,
)
from rhosocial.activerecord.backend.expression import Column
from rhosocial.activerecord.backend.expression.bases.bases import BaseExpression
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import (
    AlterTableStatement,
    IndexDefinition,
    PartitionClause,
)
from rhosocial.activerecord.backend.expression.statements.ddl_alter import (
    AddIndexAction,
    AddTableConstraintAction,
    DropIndexAction,
    DropTableConstraintAction,
)
from rhosocial.activerecord.backend.expression.statements.ddl_index import (
    CreateIndexStatement,
    DropIndexStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_table import (
    TableConstraint,
    TableUniqueConstraint,
)
from rhosocial.activerecord.backend.suggestion import (
    ChangePointFallback,
    ColumnReorderRequest,
    ColumnReorderSuggestion,
    PartitionSchemeChangeRequest,
    PartitionSchemeChangeSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableConstraintChangeRequest,
    TableConstraintChangeSuggestion,
    TableIndexChangeRequest,
    TableIndexChangeSuggestion,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    ColumnReorderSuggestionSupport,
    PartitionSchemeChangeSuggestionSupport,
    TableConstraintChangeSuggestionSupport,
    TableIndexChangeSuggestionSupport,
)

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect
from rhosocial.activerecord.backend.impl.firebird.expression import FirebirdSetPositionAction
from rhosocial.activerecord.backend.impl.firebird.suggestion._change_points import projection
from rhosocial.activerecord.backend.impl.firebird.suggestion.column_reorder_suggestion import (
    POSITION_VERSION_FLOOR,
)

CASES = [
    (
        ColumnReorderSuggestionSupport,
        ColumnReorderRequest,
        ColumnReorderSuggestion,
        "suggest_column_reorder",
    ),
    (
        TableConstraintChangeSuggestionSupport,
        TableConstraintChangeRequest,
        TableConstraintChangeSuggestion,
        "suggest_table_constraint_change",
    ),
    (
        TableIndexChangeSuggestionSupport,
        TableIndexChangeRequest,
        TableIndexChangeSuggestion,
        "suggest_table_index_change",
    ),
    (
        PartitionSchemeChangeSuggestionSupport,
        PartitionSchemeChangeRequest,
        PartitionSchemeChangeSuggestion,
        "suggest_partition_scheme_change",
    ),
]


def _dialect(version=(5, 0, 0)):
    return FirebirdDialect(version) if version is not None else FirebirdDialect()


def _constraint(dialect, name="uq_created", column="created_at"):
    return TableConstraint(dialect, branch=TableUniqueConstraint(dialect, [column]), name=name)


def _index(dialect, name="idx_created", column="created_at", **kwargs):
    return IndexDefinition(dialect, name=name, columns=[column], **kwargs)


def _partition(dialect, word="HASH", column="id"):
    return PartitionClause(dialect, word, [Column(dialect, column)])


def _sql(operations):
    return [operation.to_sql()[0] for operation in operations]


def _assert_refusal(answer, request, *, alternatives=False):
    """A refusal is absent, explains every point fact and names alternatives."""
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.operations == ()
    assert answer.reason
    assert [report.name for report in answer.property_reports] == [
        item.value for item in request.requested
    ]
    assert all(report.reason for report in answer.property_reports if not report.honoured)
    # ``alternatives`` is a closed vocabulary: every entry is a member.
    assert all(isinstance(entry, ChangePointFallback) for entry in answer.alternatives)
    if alternatives:
        assert answer.alternatives


def _assert_absent(answer):
    """A satisfied answer with no action carries no chain and no refusal."""
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.operations == ()
    assert answer.alternatives == ()


# --------------------------------------------------------------- registration


def test_dialect_satisfies_all_four_change_point_protocols():
    import dataclasses

    dialect = _dialect()
    for protocol, request_class, answer_class, method in CASES:
        assert isinstance(dialect, protocol), protocol.__name__
        request = request_class(table_name="events")
        answer = getattr(dialect, method)(request)
        assert isinstance(answer, answer_class), protocol.__name__
        assert dataclasses.is_dataclass(answer)
        assert request.label == request_class().label
        # The answer carries no request facts: the caller keeps the request.
        assert not hasattr(answer, "table_name")


# --------------------------------------------------------------- column reorder


def test_column_reorder_chain_renders_native_firebird_position_statements():
    dialect = _dialect()
    request = ColumnReorderRequest(
        table_name="events",
        old_order=("id", "created_at", "code"),
        new_order=("created_at", "code", "id"),
        reordered_columns=("id", "created_at", "code"),
    )
    operations = dialect.suggest_column_reorder(request).operations
    assert isinstance(operations, tuple) and len(operations) == 2
    assert all(isinstance(operation, AlterTableStatement) for operation in operations)
    assert all(operation.action is not None for operation in operations)
    assert all(isinstance(operation.action, FirebirdSetPositionAction) for operation in operations)
    # Slots are filled from the left, so each step keeps the prefix fixed.
    assert _sql(operations) == [
        'ALTER TABLE "EVENTS" ALTER COLUMN "CREATED_AT" POSITION 1',
        'ALTER TABLE "EVENTS" ALTER COLUMN "CODE" POSITION 2',
    ]


def test_column_reorder_single_move_uses_one_position_statement():
    dialect = _dialect()
    request = ColumnReorderRequest(
        table_name="events",
        old_order=("id", "created_at"),
        new_order=("created_at", "id"),
        reordered_columns=("id", "created_at"),
    )
    answer = dialect.suggest_column_reorder(request)
    assert answer.state is SuggestionValueState.VALUED
    assert _sql(answer.operations) == ['ALTER TABLE "EVENTS" ALTER COLUMN "CREATED_AT" POSITION 1']


@pytest.mark.parametrize("version", [None, (2, 5, 0), (3, 0, 0), (4, 0, 0), (5, 0, 0)])
def test_position_version_floor_is_pinned_at_firebird_3(version):
    """POSITION first appears in FB 3.0; the renderer and the answer agree."""
    assert POSITION_VERSION_FLOOR == (3, 0, 0)
    dialect = _dialect(version)
    request = ColumnReorderRequest(
        table_name="events",
        old_order=("id", "created_at"),
        new_order=("created_at", "id"),
        reordered_columns=("id", "created_at"),
    )
    answer = dialect.suggest_column_reorder(request)
    action = FirebirdSetPositionAction(dialect, "created_at", 1)
    if version is not None and version >= POSITION_VERSION_FLOOR:
        assert answer.state is SuggestionValueState.VALUED
        assert action.to_sql() == ('ALTER COLUMN "CREATED_AT" POSITION 1', ())
    else:
        _assert_refusal(answer, request, alternatives=True)
        assert answer.alternatives == (ChangePointFallback.MIGRATION,)
        assert "upgrade to Firebird 3.0 or later" in answer.reason
        # A pre-3.0 server is refused for the clause; an unadapted dialect has
        # no version to gate against and is refused just as strictly.
        expected = DialectNotAdaptedException if version is None else UnsupportedFeatureError
        with pytest.raises(expected):
            action.to_sql()
    assert "3.0" in dialect.suggest_column_reorder.__doc__


def test_column_reorder_no_action_and_changed_column_set():
    dialect = _dialect()
    same = ColumnReorderRequest(
        table_name="events",
        old_order=("id", "created_at"),
        new_order=("id", "created_at"),
        reordered_columns=("id", "created_at"),
    )
    _assert_absent(dialect.suggest_column_reorder(same))

    added = ColumnReorderRequest(
        table_name="events",
        old_order=("id", "created_at"),
        new_order=("id", "created_at", "code"),
        reordered_columns=("id", "created_at"),
    )
    # POSITION cannot add a column; the planner emits that as its own statement.
    answer = dialect.suggest_column_reorder(added)
    _assert_refusal(answer, added, alternatives=True)
    assert answer.alternatives == (ChangePointFallback.REBUILD,)
    # The dropped prose survives in ``reason``.
    assert "rebuild the table with the declared column order" in answer.reason


def test_a_non_refusal_answer_leaves_the_refusal_fields_empty():
    """Only a refusal explains itself; no-action answers stay clean."""
    dialect = _dialect()
    request = ColumnReorderRequest(
        table_name="events",
        old_order=("id",),
        new_order=("id",),
        reordered_columns=("id",),
    )
    answer = dialect.suggest_column_reorder(request)
    _assert_absent(answer)
    assert [report.name for report in answer.property_reports] == [
        item.value for item in request.requested
    ]
    assert all(report.honoured for report in answer.property_reports)


# ------------------------------------------------------------------ constraints


def test_constraint_drop_chain_renders_alter_table_drop_constraint():
    dialect = _dialect()
    request = TableConstraintChangeRequest(
        table_name="events",
        old_constraints=(projection(_constraint(dialect)),),
        new_constraints=(),
    )
    operations = dialect.suggest_table_constraint_change(request).operations
    assert isinstance(operations, tuple) and len(operations) == 1
    statement = operations[0]
    assert isinstance(statement, AlterTableStatement)
    assert statement.action is not None
    assert isinstance(statement.action, DropTableConstraintAction)
    # Firebird has no DROP CONSTRAINT IF EXISTS on any supported release.
    assert dialect.supports_drop_constraint_if_exists() is False
    assert _sql(operations) == ['ALTER TABLE "EVENTS" DROP CONSTRAINT "UQ_CREATED"']


def test_constraint_add_reuses_live_table_constraint_node():
    dialect = _dialect()
    live = _constraint(dialect)
    request = TableConstraintChangeRequest(
        table_name="events", old_constraints=(), new_constraints=(live,)
    )
    operations = dialect.suggest_table_constraint_change(request).operations
    assert isinstance(operations, tuple) and len(operations) == 1
    assert isinstance(operations[0].action, AddTableConstraintAction)
    assert operations[0].action.constraint is live
    assert _sql(operations) == [
        'ALTER TABLE "EVENTS" ADD CONSTRAINT "UQ_CREATED" UNIQUE ("CREATED_AT")'
    ]


def test_constraint_change_renders_drop_before_add():
    dialect = _dialect()
    old = _constraint(dialect)
    new = _constraint(dialect, name="uq_code", column="code")
    request = TableConstraintChangeRequest(
        table_name="events", old_constraints=(projection(old),), new_constraints=(new,)
    )
    assert _sql(dialect.suggest_table_constraint_change(request).operations) == [
        'ALTER TABLE "EVENTS" DROP CONSTRAINT "UQ_CREATED"',
        'ALTER TABLE "EVENTS" ADD CONSTRAINT "UQ_CODE" UNIQUE ("CODE")',
    ]


def test_constraint_add_from_frozen_projection_is_refused():
    """A frozen projection cannot distinguish PRIMARY KEY from UNIQUE."""
    dialect = _dialect()
    request = TableConstraintChangeRequest(
        table_name="events",
        old_constraints=(),
        new_constraints=(projection(_constraint(dialect)),),
    )
    answer = dialect.suggest_table_constraint_change(request)
    _assert_refusal(answer, request, alternatives=True)
    assert answer.alternatives == (ChangePointFallback.SUPPLY_DECLARATION,)
    assert "supply the live TableConstraint declaration" in answer.reason
    doc = dialect.suggest_table_constraint_change.__doc__
    assert "PRIMARY KEY" in doc and "UNIQUE" in doc


def test_constraint_change_with_no_difference_is_absent():
    dialect = _dialect()
    frozen = projection(_constraint(dialect))
    request = TableConstraintChangeRequest(
        table_name="events", old_constraints=(frozen,), new_constraints=(frozen,)
    )
    _assert_absent(dialect.suggest_table_constraint_change(request))


def test_constraint_change_without_a_name_is_refused():
    dialect = _dialect()
    unnamed = _constraint(dialect)
    unnamed.name = None
    request = TableConstraintChangeRequest(
        table_name="events", old_constraints=(projection(unnamed),), new_constraints=()
    )
    answer = dialect.suggest_table_constraint_change(request)
    _assert_refusal(answer, request, alternatives=True)
    assert answer.alternatives == (ChangePointFallback.SUPPLY_FIELD,)
    assert "supply a named constraint declaration" in answer.reason


def test_constraint_change_is_gated_by_capability_probes():
    class NoConstraintDDL(FirebirdDialect):
        def supports_add_constraint(self) -> bool:
            return False

    dialect = NoConstraintDDL((5, 0, 0))
    request = TableConstraintChangeRequest(
        table_name="events",
        old_constraints=(projection(_constraint(dialect)),),
        new_constraints=(),
    )
    _assert_refusal(dialect.suggest_table_constraint_change(request), request, alternatives=True)


# ---------------------------------------------------------------------- indexes


def test_index_drop_chain_renders_standalone_drop_index():
    dialect = _dialect()
    request = TableIndexChangeRequest(
        table_name="events", old_indexes=(projection(_index(dialect)),), new_indexes=()
    )
    operations = dialect.suggest_table_index_change(request).operations
    assert isinstance(operations, tuple) and len(operations) == 1
    assert isinstance(operations[0], DropIndexStatement)
    assert _sql(operations) == ['DROP INDEX "IDX_CREATED"']


def test_index_create_chain_renders_standalone_create_index():
    dialect = _dialect()
    request = TableIndexChangeRequest(
        table_name="events", old_indexes=(), new_indexes=(projection(_index(dialect)),)
    )
    operations = dialect.suggest_table_index_change(request).operations
    assert isinstance(operations, tuple) and len(operations) == 1
    assert isinstance(operations[0], CreateIndexStatement)
    assert isinstance(operations[0].table, Table) and operations[0].table.name == "events"
    assert _sql(operations) == ['CREATE INDEX "IDX_CREATED" ON "EVENTS" ("CREATED_AT")']


def test_index_change_creates_unique_index_in_dialect_format():
    dialect = _dialect()
    request = TableIndexChangeRequest(
        table_name="events",
        old_indexes=(),
        new_indexes=(projection(_index(dialect, unique=True)),),
    )
    assert _sql(dialect.suggest_table_index_change(request).operations) == [
        'CREATE UNIQUE INDEX "IDX_CREATED" ON "EVENTS" ("CREATED_AT")'
    ]


def test_alter_table_index_actions_are_never_used():
    dialect = _dialect()
    assert dialect.supports_alter_table_index_actions() is False
    request = TableIndexChangeRequest(
        table_name="events", old_indexes=(), new_indexes=(projection(_index(dialect)),)
    )
    operations = dialect.suggest_table_index_change(request).operations
    assert all(
        not isinstance(op, (AlterTableStatement, AddIndexAction, DropIndexAction))
        for op in operations
    )
    assert all(isinstance(op, BaseExpression) for op in operations)


def test_index_change_with_no_difference_is_absent():
    dialect = _dialect()
    frozen = projection(_index(dialect))
    request = TableIndexChangeRequest(
        table_name="events", old_indexes=(frozen,), new_indexes=(frozen,)
    )
    _assert_absent(dialect.suggest_table_index_change(request))


def test_index_change_with_frozen_expression_column_or_predicate_is_refused():
    dialect = _dialect()
    expression_index = IndexDefinition(dialect, "idx_expr", [Column(dialect, "a")])
    partial_index = IndexDefinition(
        dialect, "idx_partial", ["a"], partial_condition=Column(dialect, "a").is_not_null()
    )
    assert dialect.supports_functional_index() is False
    assert dialect.supports_partial_index() is False
    for index in (expression_index, partial_index):
        request = TableIndexChangeRequest(
            table_name="events", old_indexes=(), new_indexes=(projection(index),)
        )
        _assert_refusal(dialect.suggest_table_index_change(request), request, alternatives=True)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"type": "BTREE"},
        {"include_columns": ["b"]},
        {"tablespace": "fast"},
        {"if_not_exists": True},
        {"if_exists": True},
        {"concurrent": True},
    ],
)
def test_index_options_firebird_cannot_render_are_refused(kwargs):
    dialect = _dialect()
    index = _index(dialect, **kwargs)
    field = "old_indexes" if "if_exists" in kwargs or "concurrent" in kwargs else "new_indexes"
    request = TableIndexChangeRequest(table_name="events", **{field: (projection(index),)})
    answer = dialect.suggest_table_index_change(request)
    _assert_refusal(answer, request, alternatives=True)
    if kwargs.get("if_exists"):
        # No conditional drop: the caller must consult the catalogue itself.
        assert answer.alternatives == (ChangePointFallback.MIGRATION,)
        assert "check RDB$INDICES for the index before dropping it" in answer.reason
    elif kwargs.get("if_not_exists"):
        # No conditional create: the caller must consult the catalogue itself.
        assert answer.alternatives == (ChangePointFallback.MIGRATION,)
        assert "check RDB$INDICES for the index before creating it" in answer.reason
    elif kwargs.get("concurrent"):
        assert answer.alternatives == (ChangePointFallback.MIGRATION,)
    else:
        assert answer.alternatives == (ChangePointFallback.OTHER_CLAUSE,)


def test_index_change_without_a_name_is_refused():
    dialect = _dialect()
    unnamed = _index(dialect)
    unnamed.name = None
    request = TableIndexChangeRequest(
        table_name="events", old_indexes=(projection(unnamed),), new_indexes=()
    )
    answer = dialect.suggest_table_index_change(request)
    _assert_refusal(answer, request, alternatives=True)
    assert answer.alternatives == (ChangePointFallback.SUPPLY_FIELD,)
    assert "supply a named index declaration" in answer.reason


# ------------------------------------------------------------- partition scheme


@pytest.mark.parametrize("old,new", [(None, True), (True, None)])
def test_a_partition_scheme_change_is_refused_with_real_alternatives(old, new):
    dialect = _dialect()
    frozen = projection(_partition(dialect))
    request = PartitionSchemeChangeRequest(
        table_name="events",
        old_partition=frozen if old else None,
        new_partition=frozen if new else None,
    )
    answer = dialect.suggest_partition_scheme_change(request)
    _assert_refusal(answer, request, alternatives=True)
    assert answer.alternatives == (
        ChangePointFallback.REBUILD,
        ChangePointFallback.MIGRATION,
    )
    doc = dialect.suggest_partition_scheme_change.__doc__
    assert "partition" in doc.lower()
    assert "PARTITION BY" in doc


def test_an_unchanged_partition_scheme_is_absent_not_refused():
    dialect = _dialect()
    frozen = projection(_partition(dialect))
    request = PartitionSchemeChangeRequest(
        table_name="events", old_partition=frozen, new_partition=frozen
    )
    _assert_absent(dialect.suggest_partition_scheme_change(request))
