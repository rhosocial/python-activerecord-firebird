# src/rhosocial/activerecord/backend/impl/firebird/suggestion/alter_table_suggestion.py
"""Firebird's per-operation ALTER TABLE suggestion answers.

Firebird can add, drop and rename a column, change a column's type, default and
nullability, create/drop an index (as standalone statements), add/drop a
constraint, comment on a table or column and create/drop a generator/sequence.
It cannot rename a table in place, has no in-place column reorder inside this
chain and no table options or partitioning; those changes are refused with the
route that can carry them. DDL joins the transaction, so a multi-step chain can
claim ``ATOMIC``.

One operation, one protocol, one method: each answer below takes the
operation's own typed request and returns its own typed value. A satisfying
answer carries the complete expression chain in ``steps`` (``state=VALUED``); a
refusal is ``REFUSED``/``ABSENT`` with a typed alternative or fallback and a
reason. Firebird has no other partition operation to offer, so an ALTER
partition refusal points at ``MIGRATION``.

A column change differs from the shape alone only as facts; the modify answer
compares the old and the new declaration's type, default and nullability and
emits one ``AlterTableStatement`` per property that really differs. A step with
no expression is not executable and the whole operation is refused rather than
applied half-way.
"""

from __future__ import annotations

from typing import Any, List, Optional, Tuple

from ....expression.objects import Index, Sequence, Table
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
    IndexDefinition,
    RenameColumnAction,
    RenameTableAction,
    TableConstraint,
)
from ....suggestion import (
    AlterAddColumnRequest,
    AlterAddColumnSuggestion,
    AlterAddConstraintRequest,
    AlterAddConstraintSuggestion,
    AlterAddIndexRequest,
    AlterAddIndexSuggestion,
    AlterAddPrimaryKeyRequest,
    AlterAddPrimaryKeySuggestion,
    AlterAlterSequenceRequest,
    AlterAlterSequenceSuggestion,
    AlterCommentRequest,
    AlterCommentSuggestion,
    AlterCreateSequenceRequest,
    AlterCreateSequenceSuggestion,
    AlterDropColumnRequest,
    AlterDropColumnSuggestion,
    AlterDropConstraintRequest,
    AlterDropConstraintSuggestion,
    AlterDropIndexRequest,
    AlterDropIndexSuggestion,
    AlterDropPrimaryKeyRequest,
    AlterDropPrimaryKeySuggestion,
    AlterDropSequenceRequest,
    AlterDropSequenceSuggestion,
    AlterModifyColumnRequest,
    AlterModifyColumnSuggestion,
    AlterPartitionRequest,
    AlterPartitionSuggestion,
    AlterRenameColumnRequest,
    AlterRenameColumnSuggestion,
    AlterRenameConstraintRequest,
    AlterRenameConstraintSuggestion,
    AlterRenameIndexRequest,
    AlterRenameIndexSuggestion,
    AlterRenameTableRequest,
    AlterRenameTableSuggestion,
    AlterReorderColumnRequest,
    AlterReorderColumnSuggestion,
    AlterStep,
    AlterStepRole,
    AlterTableOperation,
    AlterTableOptionsRequest,
    AlterTableOptionsSuggestion,
    ChangePointFallback,
    ColumnPositionKind,
    CommentTarget,
    IndexShape,
    SuggestionAnswerStatus,
    SuggestionValueState,
    chain_advisories,
    create_index_statements,
    dialect_transactional_ddl,
    failure_policy,
    suggestion_property_reports,
)
from ..expression import FirebirdSetPositionAction
from ..expression.statements.comment import (
    FirebirdCommentObjectType,
    FirebirdCommentOnStatement,
)
from .column_reorder_suggestion import POSITION_VERSION_FLOOR

__all__ = [
    "FirebirdAlterColumnSuggestionMixin",
    "FirebirdAlterIndexSuggestionMixin",
    "FirebirdAlterConstraintSuggestionMixin",
    "FirebirdAlterCommentSuggestionMixin",
    "FirebirdAlterSequenceSuggestionMixin",
    "FirebirdAlterPartitionSuggestionMixin",
    "FirebirdAlterTableOptionsSuggestionMixin",
    "FirebirdAlterRenameTableSuggestionMixin",
]


class FirebirdAlterSuggestionBase:
    """Shared value helpers for Firebird's per-operation ALTER answers."""

    __slots__ = ()

    def _reports(self, request: Any, honoured: Any = (), reason: str = "") -> Tuple[Any, ...]:
        """One report per requested property, in request order."""
        if honoured:
            return suggestion_property_reports(request.requested, honoured)
        reasons = {name: reason for name in request.requested} if reason else {}
        return suggestion_property_reports(request.requested, (), reasons)

    def _refused(
        self,
        request: Any,
        suggestion_class: Any,
        reason: str,
        *,
        alternatives: Any = (),
        fallbacks: Any = (),
    ) -> Any:
        """A refusal that names a typed route and explains itself."""
        return suggestion_class(
            status=SuggestionAnswerStatus.REFUSED,
            state=SuggestionValueState.ABSENT,
            alternatives=tuple(alternatives),
            fallbacks=tuple(fallbacks),
            reason=reason,
            property_reports=self._reports(request, reason=reason),
        )

    def _valued(
        self,
        request: Any,
        suggestion_class: Any,
        steps: Any,
        *,
        requires_data: bool = False,
    ) -> Any:
        """A satisfying answer carrying its complete executable chain."""
        steps = tuple(steps)
        transactional = dialect_transactional_ddl(self)
        return suggestion_class(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            steps=steps,
            failure_policy=failure_policy(transactional, len(steps)),
            advisories=chain_advisories(transactional, len(steps)),
            property_reports=self._reports(request, honoured=request.requested),
            requires_data=requires_data,
        )

    def _table_refusal(self, request: Any, suggestion_class: Any) -> Optional[Any]:
        """The shared table-reference refusal, or ``None`` when it is a Table."""
        if isinstance(request.table, Table):
            return None
        return self._refused(
            request,
            suggestion_class,
            "ALTER TABLE needs an expression Table reference",
            fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
        )


class FirebirdAlterColumnSuggestionMixin(FirebirdAlterSuggestionBase):
    """Answer the five column ALTER operations."""

    def suggest_alter_add_column(self, request: AlterAddColumnRequest) -> AlterAddColumnSuggestion:
        """Add one column, optionally at a typed position.

        Firebird spells ``ALTER TABLE t ADD col <type>``; a position is a
        second ``ALTER COLUMN ... POSITION`` step (Firebird 3.0+). ``AFTER``
        needs the table's current column order, which the request does not
        carry, so it is refused instead of guessed.
        """
        refusal = self._table_refusal(request, AlterAddColumnSuggestion)
        if refusal is not None:
            return refusal
        declaration = request.declaration
        if not isinstance(declaration, ColumnDefinition):
            return self._refused(
                request,
                AlterAddColumnSuggestion,
                "ADD COLUMN needs a column declaration; supply the missing declaration",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        if request.if_not_exists and not self.supports_add_column_if_not_exists():
            return self._refused(
                request,
                AlterAddColumnSuggestion,
                "Firebird has no ADD COLUMN IF NOT EXISTS; pre-check RDB$RELATION_FIELDS "
                "or use EXECUTE STATEMENT with WHEN ANY DO BEGIN END",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        steps: List[AlterStep] = [
            AlterStep(
                AlterStepRole.ADD_COLUMN,
                AlterTableStatement(self, request.table, AddColumnAction(self, declaration)),
                target=declaration.name,
            )
        ]
        position = request.position
        if position is not None:
            if not self.version_at_least(POSITION_VERSION_FLOOR):
                return self._refused(
                    request,
                    AlterAddColumnSuggestion,
                    "ALTER COLUMN ... POSITION requires Firebird 3.0 or later: "
                    "upgrade to Firebird 3.0 or later",
                    fallbacks=(ChangePointFallback.MIGRATION,),
                )
            if position.kind is ColumnPositionKind.FIRST:
                steps.append(
                    AlterStep(
                        AlterStepRole.REORDER_COLUMN,
                        AlterTableStatement(
                            self,
                            request.table,
                            FirebirdSetPositionAction(self, declaration.name, 1),
                        ),
                        target=declaration.name,
                    )
                )
            else:
                return self._refused(
                    request,
                    AlterAddColumnSuggestion,
                    f"placing the column AFTER {position.after} needs the table's current "
                    "column order, which the request does not carry; use the "
                    "column-reorder change point",
                    fallbacks=(ChangePointFallback.MIGRATION,),
                )
        return self._valued(request, AlterAddColumnSuggestion, steps)

    def suggest_alter_drop_column(
        self, request: AlterDropColumnRequest
    ) -> AlterDropColumnSuggestion:
        """Drop one column, or refuse when the modifier cannot be spelled."""
        refusal = self._table_refusal(request, AlterDropColumnSuggestion)
        if refusal is not None:
            return refusal
        if not self.supports_drop_column():
            return self._refused(
                request,
                AlterDropColumnSuggestion,
                "this dialect cannot drop a column with ALTER TABLE",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if request.if_exists and not self.supports_drop_column_if_exists():
            return self._refused(
                request,
                AlterDropColumnSuggestion,
                "Firebird has no DROP COLUMN IF EXISTS; pre-check RDB$RELATION_FIELDS",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        return self._valued(
            request,
            AlterDropColumnSuggestion,
            [
                AlterStep(
                    AlterStepRole.DROP_COLUMN,
                    AlterTableStatement(self, request.table, DropColumnAction(self, request.name)),
                    target=request.name,
                )
            ],
        )

    def suggest_alter_rename_column(
        self, request: AlterRenameColumnRequest
    ) -> AlterRenameColumnSuggestion:
        """Rename one column with Firebird's ``ALTER COLUMN old TO new``."""
        refusal = self._table_refusal(request, AlterRenameColumnSuggestion)
        if refusal is not None:
            return refusal
        if not self.supports_rename_column():
            return self._refused(
                request,
                AlterRenameColumnSuggestion,
                "this dialect cannot rename a column with ALTER TABLE",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        return self._valued(
            request,
            AlterRenameColumnSuggestion,
            [
                AlterStep(
                    AlterStepRole.RENAME_COLUMN,
                    AlterTableStatement(
                        self,
                        request.table,
                        RenameColumnAction(self, old_name=request.name, new_name=request.new_name),
                    ),
                    target=request.new_name,
                )
            ],
        )

    def suggest_alter_modify_column(
        self, request: AlterModifyColumnRequest
    ) -> AlterModifyColumnSuggestion:
        """Emit one ``ALTER COLUMN`` clause per property that really differs.

        Firebird spells type, nullability and default changes as separate
        clauses, so a declaration change becomes an ordered chain. A change
        with no expressible difference is refused rather than silently applied.
        """
        refusal = self._table_refusal(request, AlterModifyColumnSuggestion)
        if refusal is not None:
            return refusal
        old = request.old_declaration
        new = request.new_declaration
        if not isinstance(old, ColumnDefinition) or not isinstance(new, ColumnDefinition):
            return self._refused(
                request,
                AlterModifyColumnSuggestion,
                f"column {request.name} needs both the old and the new declaration to "
                "compare; supply the type, default or nullability declaration",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        table = request.table
        statements: List[Any] = []
        if old.data_type.to_sql() != new.data_type.to_sql():
            if not self.supports_alter_column_type():
                return self._refused(
                    request,
                    AlterModifyColumnSuggestion,
                    "this dialect cannot change a column's data type",
                    fallbacks=(ChangePointFallback.MIGRATION,),
                )
            statements.append(
                AlterTableStatement(
                    self,
                    table,
                    AlterColumnAction(
                        self,
                        request.name,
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
            if not self.supports_alter_column_nullability():
                return self._refused(
                    request,
                    AlterModifyColumnSuggestion,
                    "this dialect cannot change a column's nullability",
                    fallbacks=(ChangePointFallback.MIGRATION,),
                )
            operation = (
                ColumnAlterOperation.SET_NOT_NULL
                if new_not_null
                else ColumnAlterOperation.DROP_NOT_NULL
            )
            statements.append(
                AlterTableStatement(self, table, AlterColumnAction(self, request.name, operation))
            )

        # Local "no DEFAULT clause" signal.  A real default never is this
        # object, so presence and absence stay distinguishable.
        no_default = object()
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
            # Compare the formatted clause: the backend's own spelling
            # (escaping, quoting, expression formatting) decides what "the same
            # default" means.
            old_sql = AlterColumnAction(
                self,
                request.name,
                ColumnAlterOperation.SET_DEFAULT,
                new_value=old_default,
            ).to_sql()
            new_sql = AlterColumnAction(
                self,
                request.name,
                ColumnAlterOperation.SET_DEFAULT,
                new_value=new_default,
            ).to_sql()
            default_differs = old_sql != new_sql
        if default_differs:
            if not self.supports_alter_column_default():
                return self._refused(
                    request,
                    AlterModifyColumnSuggestion,
                    "this dialect cannot change a column's default",
                    fallbacks=(ChangePointFallback.MIGRATION,),
                )
            if new_default is no_default:
                statements.append(
                    AlterTableStatement(
                        self,
                        table,
                        AlterColumnAction(self, request.name, ColumnAlterOperation.DROP_DEFAULT),
                    )
                )
            else:
                statements.append(
                    AlterTableStatement(
                        self,
                        table,
                        AlterColumnAction(
                            self,
                            request.name,
                            ColumnAlterOperation.SET_DEFAULT,
                            new_value=new_default,
                        ),
                    )
                )

        if not statements:
            return self._refused(
                request,
                AlterModifyColumnSuggestion,
                f"column {request.name} differs in a property Firebird's ALTER COLUMN "
                "cannot express; supply the type, default or nullability declaration "
                "or plan the change separately",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        return self._valued(
            request,
            AlterModifyColumnSuggestion,
            [
                AlterStep(AlterStepRole.MODIFY_COLUMN, statement, target=request.name)
                for statement in statements
            ],
            requires_data=request.needs_backfill or request.data_change,
        )

    def suggest_alter_reorder_column(
        self, request: AlterReorderColumnRequest
    ) -> AlterReorderColumnSuggestion:
        """Refuse, pointing at the dedicated column-reorder change point."""
        refusal = self._table_refusal(request, AlterReorderColumnSuggestion)
        if refusal is not None:
            return refusal
        return self._refused(
            request,
            AlterReorderColumnSuggestion,
            "Firebird has no in-place column reorder inside the ALTER chain; plan "
            "the move as the column-reorder change point (ALTER COLUMN ... POSITION)",
            fallbacks=(ChangePointFallback.MIGRATION,),
        )


class FirebirdAlterIndexSuggestionMixin(FirebirdAlterSuggestionBase):
    """Answer the three index ALTER operations with standalone statements."""

    def suggest_alter_add_index(self, request: AlterAddIndexRequest) -> AlterAddIndexSuggestion:
        """Create the declared index, or refuse an option Firebird cannot spell."""
        refusal = self._table_refusal(request, AlterAddIndexSuggestion)
        if refusal is not None:
            return refusal
        if not self.supports_create_index():
            return self._refused(
                request,
                AlterAddIndexSuggestion,
                "this dialect cannot create an index",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        declaration = request.declaration
        if not isinstance(declaration, IndexDefinition):
            return self._refused(
                request,
                AlterAddIndexSuggestion,
                "ADD INDEX needs an index declaration; supply the missing declaration",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        if declaration.if_not_exists and not self.supports_index_if_not_exists():
            return self._refused(
                request,
                AlterAddIndexSuggestion,
                "Firebird has no CREATE INDEX IF NOT EXISTS: check RDB$INDICES for "
                "the index before creating it",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if declaration.partial_condition is not None and not self.supports_partial_index():
            return self._refused(
                request,
                AlterAddIndexSuggestion,
                "Firebird has no partial-index predicate",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if declaration.include_columns and not self.supports_index_include():
            return self._refused(
                request,
                AlterAddIndexSuggestion,
                "Firebird has no INCLUDE column list on an index",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if declaration.tablespace and not self.supports_index_tablespace():
            return self._refused(
                request,
                AlterAddIndexSuggestion,
                "Firebird has no index tablespace clause",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if declaration.type and not self.supports_index_type():
            return self._refused(
                request,
                AlterAddIndexSuggestion,
                "Firebird has no index-type clause",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if declaration.concurrent and not self.supports_concurrent_index():
            return self._refused(
                request,
                AlterAddIndexSuggestion,
                "Firebird has no concurrent index creation",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if not all(isinstance(column, str) for column in declaration.columns):
            return self._refused(
                request,
                AlterAddIndexSuggestion,
                "Firebird has no functional index; an index over an expression "
                "cannot be rendered",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        statements = create_index_statements(
            self,
            request.table,
            (IndexShape(name=declaration.name, declaration=declaration),),
        )
        if not statements:
            return self._refused(
                request,
                AlterAddIndexSuggestion,
                "the index declaration produced no CREATE INDEX statement",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        return self._valued(
            request,
            AlterAddIndexSuggestion,
            [AlterStep(AlterStepRole.ADD_INDEX, statements[0], target=declaration.name)],
        )

    def suggest_alter_drop_index(self, request: AlterDropIndexRequest) -> AlterDropIndexSuggestion:
        """Drop the named index, or refuse a conditional drop."""
        refusal = self._table_refusal(request, AlterDropIndexSuggestion)
        if refusal is not None:
            return refusal
        if not self.supports_drop_index():
            return self._refused(
                request,
                AlterDropIndexSuggestion,
                "this dialect cannot drop an index",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if request.if_exists and not self.supports_index_if_exists():
            return self._refused(
                request,
                AlterDropIndexSuggestion,
                "Firebird has no DROP INDEX IF EXISTS: check RDB$INDICES for the "
                "index before dropping it",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        return self._valued(
            request,
            AlterDropIndexSuggestion,
            [
                AlterStep(
                    AlterStepRole.DROP_INDEX,
                    DropIndexStatement(self, index=Index(self, request.name)),
                    target=request.name,
                )
            ],
        )

    def suggest_alter_rename_index(
        self, request: AlterRenameIndexRequest
    ) -> AlterRenameIndexSuggestion:
        """Refuse: Firebird has no index rename, and no declaration to recreate."""
        refusal = self._table_refusal(request, AlterRenameIndexSuggestion)
        if refusal is not None:
            return refusal
        return self._refused(
            request,
            AlterRenameIndexSuggestion,
            "Firebird has no ALTER INDEX RENAME; drop the old index and create it "
            "under the new name (the request carries no declaration to recreate it)",
            alternatives=(AlterTableOperation.DROP_INDEX, AlterTableOperation.ADD_INDEX),
            fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
        )


class FirebirdAlterConstraintSuggestionMixin(FirebirdAlterSuggestionBase):
    """Answer constraint and primary-key ALTER operations."""

    def suggest_alter_add_constraint(
        self, request: AlterAddConstraintRequest
    ) -> AlterAddConstraintSuggestion:
        """Add the declared table constraint."""
        refusal = self._table_refusal(request, AlterAddConstraintSuggestion)
        if refusal is not None:
            return refusal
        if not self.supports_add_constraint():
            return self._refused(
                request,
                AlterAddConstraintSuggestion,
                "this dialect cannot add a constraint with ALTER TABLE",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        declaration = request.declaration
        if not isinstance(declaration, TableConstraint):
            return self._refused(
                request,
                AlterAddConstraintSuggestion,
                "ADD CONSTRAINT needs a table-constraint declaration; supply the "
                "missing declaration",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        return self._valued(
            request,
            AlterAddConstraintSuggestion,
            [
                AlterStep(
                    AlterStepRole.ADD_CONSTRAINT,
                    AlterTableStatement(
                        self, request.table, AddTableConstraintAction(self, declaration)
                    ),
                    target=declaration.name,
                )
            ],
        )

    def _drop_constraint_step(self, request: Any, name: str) -> AlterStep:
        return AlterStep(
            AlterStepRole.DROP_CONSTRAINT,
            AlterTableStatement(
                self, request.table, DropTableConstraintAction(self, constraint_name=name)
            ),
            target=name,
        )

    def _constraint_name(self, name: Optional[str], declaration: Any) -> Optional[str]:
        """The address a drop can use: the request name, else the declaration's."""
        if name:
            return name
        if isinstance(declaration, (ColumnConstraint, TableConstraint)):
            return declaration.name
        return None

    def suggest_alter_drop_constraint(
        self, request: AlterDropConstraintRequest
    ) -> AlterDropConstraintSuggestion:
        """Drop a constraint by name; Firebird has no kind-addressed drop."""
        refusal = self._table_refusal(request, AlterDropConstraintSuggestion)
        if refusal is not None:
            return refusal
        if not self.supports_drop_constraint():
            return self._refused(
                request,
                AlterDropConstraintSuggestion,
                "this dialect cannot drop a constraint with ALTER TABLE",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        name = self._constraint_name(request.name, request.old_declaration)
        if not name:
            return self._refused(
                request,
                AlterDropConstraintSuggestion,
                "the constraint must be named to be dropped; Firebird has no DROP "
                "CONSTRAINT by kind",
                fallbacks=(ChangePointFallback.SUPPLY_FIELD,),
            )
        return self._valued(
            request,
            AlterDropConstraintSuggestion,
            [self._drop_constraint_step(request, name)],
        )

    def suggest_alter_rename_constraint(
        self, request: AlterRenameConstraintRequest
    ) -> AlterRenameConstraintSuggestion:
        """Refuse: a rename is a drop plus an add, and no declaration is carried."""
        refusal = self._table_refusal(request, AlterRenameConstraintSuggestion)
        if refusal is not None:
            return refusal
        return self._refused(
            request,
            AlterRenameConstraintSuggestion,
            "Firebird has no constraint rename; drop the old constraint and add the "
            "renamed one (the request carries no declaration to re-add)",
            alternatives=(
                AlterTableOperation.DROP_CONSTRAINT,
                AlterTableOperation.ADD_CONSTRAINT,
            ),
            fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
        )

    def suggest_alter_add_primary_key(
        self, request: AlterAddPrimaryKeyRequest
    ) -> AlterAddPrimaryKeySuggestion:
        """Add the declared primary key."""
        refusal = self._table_refusal(request, AlterAddPrimaryKeySuggestion)
        if refusal is not None:
            return refusal
        if not (self.supports_primary_key_constraint() and self.supports_add_constraint()):
            return self._refused(
                request,
                AlterAddPrimaryKeySuggestion,
                "this dialect cannot add a primary key with ALTER TABLE",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        declaration = request.declaration
        if not isinstance(declaration, TableConstraint):
            return self._refused(
                request,
                AlterAddPrimaryKeySuggestion,
                "ADD PRIMARY KEY needs a table-constraint declaration; supply the "
                "missing declaration",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        return self._valued(
            request,
            AlterAddPrimaryKeySuggestion,
            [
                AlterStep(
                    AlterStepRole.ADD_CONSTRAINT,
                    AlterTableStatement(
                        self, request.table, AddTableConstraintAction(self, declaration)
                    ),
                    target=declaration.name,
                )
            ],
        )

    def suggest_alter_drop_primary_key(
        self, request: AlterDropPrimaryKeyRequest
    ) -> AlterDropPrimaryKeySuggestion:
        """Drop the primary key by name; Firebird cannot address it by kind."""
        refusal = self._table_refusal(request, AlterDropPrimaryKeySuggestion)
        if refusal is not None:
            return refusal
        if not self.supports_primary_key_constraint():
            return self._refused(
                request,
                AlterDropPrimaryKeySuggestion,
                "this dialect cannot drop a primary key with ALTER TABLE",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        name = self._constraint_name(request.name, request.old_declaration)
        if not name:
            return self._refused(
                request,
                AlterDropPrimaryKeySuggestion,
                "the primary key must be named; Firebird has no DROP PRIMARY KEY",
                fallbacks=(ChangePointFallback.SUPPLY_FIELD,),
            )
        return self._valued(
            request,
            AlterDropPrimaryKeySuggestion,
            [self._drop_constraint_step(request, name)],
        )


class FirebirdAlterCommentSuggestionMixin(FirebirdAlterSuggestionBase):
    """Answer the comment ALTER operation with Firebird's COMMENT ON."""

    def suggest_alter_comment(self, request: AlterCommentRequest) -> AlterCommentSuggestion:
        """Format a table or column comment, or its explicit clearing."""
        refusal = self._table_refusal(request, AlterCommentSuggestion)
        if refusal is not None:
            return refusal
        table = request.table
        if request.target is CommentTarget.COLUMN:
            object_type = FirebirdCommentObjectType.COLUMN
            object_name = f"{table.name}.{request.column}"
            target = request.column
        else:
            object_type = FirebirdCommentObjectType.TABLE
            object_name = table.name
            target = "table"
        text = None if request.clear else request.new_text
        return self._valued(
            request,
            AlterCommentSuggestion,
            [
                AlterStep(
                    AlterStepRole.COMMENT,
                    FirebirdCommentOnStatement(self, object_type, object_name, text),
                    target=target,
                )
            ],
        )


class FirebirdAlterSequenceSuggestionMixin(FirebirdAlterSuggestionBase):
    """Answer the three sequence ALTER operations.

    A generator is a standalone object, so these answers do not require a table
    reference. ALTER SEQUENCE is composed: Firebird has no rename clause, so a
    new name is created first and the old object dropped after it.
    """

    def suggest_alter_create_sequence(
        self, request: AlterCreateSequenceRequest
    ) -> AlterCreateSequenceSuggestion:
        """Create the named generator."""
        if not self.supports_create_sequence():
            return self._refused(
                request,
                AlterCreateSequenceSuggestion,
                "this dialect cannot create a sequence",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if not request.name:
            return self._refused(
                request,
                AlterCreateSequenceSuggestion,
                "CREATE SEQUENCE needs a name; supply the missing declaration",
                fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        if request.owned_by and not self.supports_sequence_owned_by():
            return self._refused(
                request,
                AlterCreateSequenceSuggestion,
                "Firebird's CREATE SEQUENCE has no OWNED BY clause",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        return self._valued(
            request,
            AlterCreateSequenceSuggestion,
            [
                AlterStep(
                    AlterStepRole.SEQUENCE_CREATE,
                    CreateSequenceStatement(
                        self,
                        Sequence(self, request.name),
                        owned_by=request.owned_by,
                    ),
                    target=request.name,
                )
            ],
        )

    def suggest_alter_drop_sequence(
        self, request: AlterDropSequenceRequest
    ) -> AlterDropSequenceSuggestion:
        """Drop the named generator, or refuse a conditional drop."""
        if not self.supports_drop_sequence():
            return self._refused(
                request,
                AlterDropSequenceSuggestion,
                "this dialect cannot drop a sequence",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if request.if_exists and not self.supports_sequence_if_exists():
            return self._refused(
                request,
                AlterDropSequenceSuggestion,
                "Firebird has no DROP SEQUENCE IF EXISTS: check RDB$GENERATORS for "
                "the generator before dropping it",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        return self._valued(
            request,
            AlterDropSequenceSuggestion,
            [
                AlterStep(
                    AlterStepRole.SEQUENCE_DROP,
                    DropSequenceStatement(self, Sequence(self, request.name)),
                    target=request.name,
                )
            ],
        )

    def suggest_alter_alter_sequence(
        self, request: AlterAlterSequenceRequest
    ) -> AlterAlterSequenceSuggestion:
        """Rename a generator by creating the new object, then dropping the old."""
        if not (self.supports_create_sequence() and self.supports_drop_sequence()):
            return self._refused(
                request,
                AlterAlterSequenceSuggestion,
                "this dialect cannot create and drop a sequence, so it cannot rename one",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        if not request.new_name or request.new_name == request.name:
            # Nothing but the name is carried, and it is unchanged: there is no
            # property to alter, and recreating would lose the current value.
            return AlterAlterSequenceSuggestion(
                status=SuggestionAnswerStatus.SATISFIED,
                state=SuggestionValueState.ABSENT,
                property_reports=self._reports(request, honoured=request.requested),
            )
        return self._valued(
            request,
            AlterAlterSequenceSuggestion,
            [
                AlterStep(
                    AlterStepRole.SEQUENCE_CREATE,
                    CreateSequenceStatement(self, Sequence(self, request.new_name)),
                    target=request.new_name,
                ),
                AlterStep(
                    AlterStepRole.SEQUENCE_DROP,
                    DropSequenceStatement(self, Sequence(self, request.name)),
                    target=request.name,
                ),
            ],
        )


class FirebirdAlterPartitionSuggestionMixin(FirebirdAlterSuggestionBase):
    """Refuse ALTER partition maintenance: Firebird has no partitioning."""

    def suggest_alter_partition(self, request: AlterPartitionRequest) -> AlterPartitionSuggestion:
        """Refuse explicitly; there is no partition mechanism to alter."""
        refusal = self._table_refusal(request, AlterPartitionSuggestion)
        if refusal is not None:
            return refusal
        return self._refused(
            request,
            AlterPartitionSuggestion,
            "Firebird does not support table partitioning",
            fallbacks=(ChangePointFallback.MIGRATION,),
        )


class FirebirdAlterTableOptionsSuggestionMixin(FirebirdAlterSuggestionBase):
    """Refuse table-options changes: Firebird has no portable ALTER expression."""

    def suggest_alter_table_options(
        self, request: AlterTableOptionsRequest
    ) -> AlterTableOptionsSuggestion:
        """Refuse with the other-clause route."""
        refusal = self._table_refusal(request, AlterTableOptionsSuggestion)
        if refusal is not None:
            return refusal
        return self._refused(
            request,
            AlterTableOptionsSuggestion,
            "Firebird table options have no portable ALTER expression",
            fallbacks=(ChangePointFallback.OTHER_CLAUSE,),
        )


class FirebirdAlterRenameTableSuggestionMixin(FirebirdAlterSuggestionBase):
    """Answer table rename natively only where the dialect supports it."""

    def suggest_alter_rename_table(
        self, request: AlterRenameTableRequest
    ) -> AlterRenameTableSuggestion:
        """Rename the table, or refuse when the dialect has no RENAME clause."""
        refusal = self._table_refusal(request, AlterRenameTableSuggestion)
        if refusal is not None:
            return refusal
        if not self.supports_rename_table():
            return self._refused(
                request,
                AlterRenameTableSuggestion,
                "Firebird has no ALTER TABLE RENAME TO; recreate the table and copy "
                "its rows to give it the new name",
                fallbacks=(ChangePointFallback.MIGRATION,),
            )
        return self._valued(
            request,
            AlterRenameTableSuggestion,
            [
                AlterStep(
                    AlterStepRole.RENAME_TABLE,
                    AlterTableStatement(
                        self,
                        request.table,
                        RenameTableAction(self, request.table.name, request.new_name),
                    ),
                    target=request.new_name,
                )
            ],
        )
