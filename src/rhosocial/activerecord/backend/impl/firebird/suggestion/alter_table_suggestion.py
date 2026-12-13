# src/rhosocial/activerecord/backend/impl/firebird/suggestion/alter_table_suggestion.py
"""Firebird's ALTER TABLE plan.

Firebird can add, drop and rename a column, change a column's type, default and
nullability, create/drop an index (as standalone statements), add/drop a
constraint, comment on a table or column and create/drop a
generator/sequence.  It cannot rename a table in place, has no in-place column
reorder inside this chain and no table options or partitioning; those changes
are refused with the route that can carry them.  DDL joins the transaction, so
a multi-step chain can claim ``ATOMIC``.

Every satisfying answer carries the complete expression chain in
``statements`` (``state=VALUED``).  A column change differs from the shape
alone only as facts; this mixin compares the old and the new declaration's
type, default and nullability and emits one ``AlterTableStatement`` per
property that really differs.  A step with no expression is not executable and
the whole chain is refused rather than applied half-way.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, List

from ....expression.objects import Index, Sequence, Table
from ....suggestion import (
    AlterStep,
    AlterStepRole,
    AlterTableSuggestion,
    ChangePointFallback,
    CommentTarget,
    IndexShape,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableObjectOperation,
    chain_advisories,
    create_index_statements,
    dialect_transactional_ddl,
    failure_policy,
    suggestion_property_reports,
)
from ..expression.statements.comment import (
    FirebirdCommentObjectType,
    FirebirdCommentOnStatement,
)

if TYPE_CHECKING:  # pragma: no cover
    from ....suggestion import AlterTableRequest

__all__ = ["FirebirdAlterTableSuggestionMixin"]


class FirebirdAlterTableSuggestionMixin:
    """Answer Firebird's in-place ALTER chain, or the route it needs instead."""

    def suggest_alter_table(self, request: "AlterTableRequest") -> AlterTableSuggestion:
        if not isinstance(request.table, Table):
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                reason="ALTER TABLE needs an expression Table reference",
            )
        if request.table_options is not None:
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.OTHER_CLAUSE,),
                reason="Firebird table options have no portable ALTER expression",
            )
        if request.partition is not None:
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.MIGRATION,),
                reason="Firebird does not support table partitioning",
            )
        for column in request.columns:
            if column.operation is TableObjectOperation.REORDER:
                return AlterTableSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    alternatives=(ChangePointFallback.MIGRATION,),
                    reason=(
                        "Firebird has no in-place column reorder inside the ALTER "
                        "chain; plan the move as the column-reorder change point "
                        "(ALTER COLUMN ... POSITION)"
                    ),
                )
        if request.rename and not self.supports_rename_table():
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.MIGRATION,),
                reason=(
                    "Firebird has no ALTER TABLE RENAME TO; recreate the table and "
                    "copy its rows to give it the new name"
                ),
            )

        from ....expression.statements import (
            AddColumnAction,
            AddTableConstraintAction,
            AlterColumnAction,
            AlterTableStatement,
            ColumnAlterOperation,
            ColumnConstraint,
            ColumnDefaultConstraint,
            ColumnDefinition,
            ColumnNotNullConstraint,
            ColumnNullableConstraint,
            CreateSequenceStatement,
            DropColumnAction,
            DropIndexStatement,
            DropSequenceStatement,
            DropTableConstraintAction,
            RenameColumnAction,
            RenameTableAction,
            TableConstraint,
        )

        table = request.table
        # Local "no DEFAULT clause" signal.  A real default never is this
        # object, so presence and absence stay distinguishable.
        no_default = object()
        sequence_create: List[AlterStep] = []
        drops: List[AlterStep] = []
        changes: List[AlterStep] = []
        additions: List[AlterStep] = []
        comments: List[AlterStep] = []
        sequence_drop: List[AlterStep] = []
        rename: List[AlterStep] = []

        for sequence in request.sequences:
            target = sequence.new_name or sequence.name
            if sequence.operation is TableObjectOperation.DROP:
                sequence_drop.append(
                    AlterStep(
                        AlterStepRole.SEQUENCE_DROP,
                        DropSequenceStatement(self, Sequence(self, sequence.name)),
                        target=sequence.name,
                    )
                )
            elif sequence.operation is TableObjectOperation.CREATE:
                statement = None
                if sequence.name:
                    statement = CreateSequenceStatement(self, Sequence(self, sequence.name))
                sequence_create.append(
                    AlterStep(AlterStepRole.SEQUENCE_CREATE, statement, target=target)
                )
            else:
                sequence_drop.append(
                    AlterStep(
                        AlterStepRole.SEQUENCE_DROP,
                        DropSequenceStatement(self, Sequence(self, sequence.name)),
                        target=sequence.name,
                    )
                )
                statement = None
                if target:
                    statement = CreateSequenceStatement(self, Sequence(self, target))
                sequence_create.append(
                    AlterStep(AlterStepRole.SEQUENCE_CREATE, statement, target=target)
                )

        for column in request.columns:
            if column.operation is TableObjectOperation.DROP:
                drops.append(
                    AlterStep(
                        AlterStepRole.DROP_COLUMN,
                        AlterTableStatement(self, table, DropColumnAction(self, column.name)),
                        target=column.name,
                    )
                )
            elif column.operation is TableObjectOperation.RENAME:
                statement = None
                if self.supports_rename_column():
                    statement = AlterTableStatement(
                        self,
                        table,
                        RenameColumnAction(
                            self,
                            old_name=column.name,
                            new_name=column.new_name,
                        ),
                    )
                changes.append(
                    AlterStep(AlterStepRole.RENAME_COLUMN, statement, target=column.new_name)
                )
            elif column.operation is TableObjectOperation.CREATE:
                statement = None
                if column.new_declaration is not None:
                    statement = AlterTableStatement(
                        self,
                        table,
                        AddColumnAction(self, column.new_declaration),
                    )
                additions.append(AlterStep(AlterStepRole.ADD_COLUMN, statement, target=column.name))
            else:
                old = column.old_declaration
                new = column.new_declaration
                column_statements = []
                if isinstance(old, ColumnDefinition) and isinstance(new, ColumnDefinition):
                    if old.data_type.to_sql() != new.data_type.to_sql():
                        column_statements.append(
                            AlterTableStatement(
                                self,
                                table,
                                AlterColumnAction(
                                    self,
                                    column.name,
                                    ColumnAlterOperation.SET_DATA_TYPE,
                                    new_value=new.data_type,
                                ),
                            )
                        )

                    old_not_null = False
                    for constraint in old.constraints:
                        branch = constraint.branch
                        if isinstance(branch, ColumnNotNullConstraint):
                            old_not_null = True
                            break
                        if isinstance(branch, ColumnNullableConstraint):
                            break
                    new_not_null = False
                    for constraint in new.constraints:
                        branch = constraint.branch
                        if isinstance(branch, ColumnNotNullConstraint):
                            new_not_null = True
                            break
                        if isinstance(branch, ColumnNullableConstraint):
                            break
                    if old_not_null != new_not_null:
                        operation = (
                            ColumnAlterOperation.SET_NOT_NULL
                            if new_not_null
                            else ColumnAlterOperation.DROP_NOT_NULL
                        )
                        column_statements.append(
                            AlterTableStatement(
                                self,
                                table,
                                AlterColumnAction(self, column.name, operation),
                            )
                        )

                    old_default = no_default
                    for constraint in old.constraints:
                        branch = constraint.branch
                        if isinstance(branch, ColumnDefaultConstraint):
                            old_default = branch.value
                            break
                    new_default = no_default
                    for constraint in new.constraints:
                        branch = constraint.branch
                        if isinstance(branch, ColumnDefaultConstraint):
                            new_default = branch.value
                            break
                    if old_default is no_default and new_default is no_default:
                        default_differs = False
                    elif old_default is no_default or new_default is no_default:
                        default_differs = True
                    else:
                        # Compare the rendered clause: the backend's own
                        # spelling (escaping, quoting, expression rendering)
                        # decides what "the same default" means.
                        old_sql = AlterColumnAction(
                            self,
                            column.name,
                            ColumnAlterOperation.SET_DEFAULT,
                            new_value=old_default,
                        ).to_sql()
                        new_sql = AlterColumnAction(
                            self,
                            column.name,
                            ColumnAlterOperation.SET_DEFAULT,
                            new_value=new_default,
                        ).to_sql()
                        default_differs = old_sql != new_sql
                    if default_differs:
                        if new_default is no_default:
                            column_statements.append(
                                AlterTableStatement(
                                    self,
                                    table,
                                    AlterColumnAction(
                                        self,
                                        column.name,
                                        ColumnAlterOperation.DROP_DEFAULT,
                                    ),
                                )
                            )
                        else:
                            column_statements.append(
                                AlterTableStatement(
                                    self,
                                    table,
                                    AlterColumnAction(
                                        self,
                                        column.name,
                                        ColumnAlterOperation.SET_DEFAULT,
                                        new_value=new_default,
                                    ),
                                )
                            )
                if not column_statements:
                    return AlterTableSuggestion(
                        status=SuggestionAnswerStatus.REFUSED,
                        state=SuggestionValueState.ABSENT,
                        alternatives=(ChangePointFallback.MIGRATION,),
                        reason=(
                            f"column {column.name} differs in a property Firebird's "
                            "ALTER COLUMN cannot express; supply the type, default or "
                            "nullability declaration or plan the change separately"
                        ),
                    )
                for statement in column_statements:
                    changes.append(
                        AlterStep(
                            AlterStepRole.MODIFY_COLUMN,
                            statement,
                            target=column.name,
                        )
                    )

        for index in request.indexes:
            if index.operation is TableObjectOperation.DROP:
                drops.append(
                    AlterStep(
                        AlterStepRole.DROP_INDEX,
                        DropIndexStatement(self, index=Index(self, index.name), table=table),
                        target=index.name,
                    )
                )
                continue
            if index.operation in (
                TableObjectOperation.ALTER,
                TableObjectOperation.RENAME,
            ):
                drops.append(
                    AlterStep(
                        AlterStepRole.DROP_INDEX,
                        DropIndexStatement(self, index=Index(self, index.name), table=table),
                        target=index.name,
                    )
                )
            statement = None
            if index.declaration is not None:
                shape = IndexShape(
                    name=index.declaration.name,
                    declaration=index.declaration,
                )
                built = create_index_statements(self, table, (shape,))
                statement = built[0] if built else None
            additions.append(
                AlterStep(AlterStepRole.ADD_INDEX, statement, target=index.new_name or index.name)
            )

        constraint_changes = list(request.constraints)
        if request.primary_key is not None:
            constraint_changes.append(request.primary_key)
        for constraint in constraint_changes:
            name = constraint.name
            if name is None:
                old_declaration = constraint.old_declaration
                if isinstance(old_declaration, (ColumnConstraint, TableConstraint)):
                    name = old_declaration.name
            target = name or str(constraint.kind)
            if constraint.operation in (
                TableObjectOperation.DROP,
                TableObjectOperation.ALTER,
                TableObjectOperation.RENAME,
            ):
                # Firebird spells drops by name only: a declaration-only
                # address cannot render, so the chain refuses instead of
                # emitting a node that raises at the server.
                if not name:
                    return AlterTableSuggestion(
                        status=SuggestionAnswerStatus.REFUSED,
                        state=SuggestionValueState.ABSENT,
                        alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                        reason=(
                            f"constraint {target} must be named to be dropped; "
                            "Firebird has no DROP CONSTRAINT by kind"
                        ),
                    )
                drops.append(
                    AlterStep(
                        AlterStepRole.DROP_CONSTRAINT,
                        AlterTableStatement(
                            self,
                            table,
                            DropTableConstraintAction(self, constraint_name=name),
                        ),
                        target=name,
                    )
                )
                if constraint.operation is TableObjectOperation.DROP:
                    continue
            statement = None
            if constraint.declaration is not None:
                statement = AlterTableStatement(
                    self, table, AddTableConstraintAction(self, constraint.declaration)
                )
            additions.append(
                AlterStep(
                    AlterStepRole.ADD_CONSTRAINT,
                    statement,
                    target=constraint.new_name or target,
                )
            )

        for comment in request.comments or ():
            target = comment.column or "table"
            if comment.target is CommentTarget.COLUMN:
                object_type = FirebirdCommentObjectType.COLUMN
                object_name = f"{table.name}.{comment.column}"
            else:
                object_type = FirebirdCommentObjectType.TABLE
                object_name = table.name
            text = None if comment.clear else comment.new_text
            comments.append(
                AlterStep(
                    AlterStepRole.COMMENT,
                    FirebirdCommentOnStatement(self, object_type, object_name, text),
                    target=target,
                )
            )
        if request.rename:
            rename.append(
                AlterStep(
                    AlterStepRole.RENAME_TABLE,
                    AlterTableStatement(
                        self,
                        table,
                        RenameTableAction(self, table.name, request.rename),
                    ),
                    target=request.rename,
                )
            )

        steps = tuple(
            sequence_create + drops + changes + additions + comments + sequence_drop + rename
        )
        requires_data = any(
            column.needs_backfill or column.data_change for column in request.columns
        )
        transactional = dialect_transactional_ddl(self)
        honoured = tuple(item.value for item in request.requested)
        payload = tuple(step.statement for step in steps if step.statement is not None)
        if len(payload) != len(steps):
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                reason=(
                    "some planned ALTER TABLE steps have no expression payload; "
                    "supply the missing declaration before applying the chain"
                ),
            )
        return AlterTableSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            steps=steps,
            statements=payload,
            ordered=True,
            failure_policy=failure_policy(transactional, len(steps) or 1),
            advisories=chain_advisories(transactional, len(steps) or 1),
            property_reports=suggestion_property_reports(honoured, honoured),
            requires_data=requires_data,
        )
