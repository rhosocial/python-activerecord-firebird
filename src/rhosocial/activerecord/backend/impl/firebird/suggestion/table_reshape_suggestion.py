# src/rhosocial/activerecord/backend/impl/firebird/suggestion/table_reshape_suggestion.py
"""Firebird's table-reshape, table-swap and row-copy answers.

Firebird has no ``ALTER TABLE ... RENAME TO``: a table cannot be renamed in
place.  A shadow reshape therefore cannot finish -- the staging table can never
be published under the target name -- so the swap is refused explicitly for
both a replace and a new-name target.  A plain same-name reshape is answered
natively instead: Firebird can ``ADD``, ``ALTER COLUMN ... TYPE`` and (since 4.0)
rename a column in place, so the mapping and the target declaration are enough
to plan an in-place chain that keeps the table's identity and rows.

Rows themselves can still move: ``INSERT ... SELECT`` is supported and batched
by the ActiveRecord layer from a chunk key and a batch size, which the copy
answer supplies even when the surrounding reshape is refused.  A split or merge
needs new target names, which Firebird cannot make visible without a rename, so
it is refused.
"""

from __future__ import annotations

from ....expression.objects import Table
from ....expression.statements import (
    AddColumnAction,
    AlterTableStatement,
    CreateTableStatement,
    RenameColumnAction,
)
from ....suggestion import (
    ChangePointFallback,
    DataCopyRequest,
    DataCopyRoute,
    DataCopySuggestion,
    IdentityPolicy,
    NativeRebuildPlan,
    ReshapeMode,
    ReshapeRoute,
    ReshapeStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
    SwapStrategy,
    TableReshapeRequest,
    TableReshapeSuggestion,
    TableSwapRequest,
    TableSwapSuggestion,
    suggestion_property_reports,
)

__all__ = ["FirebirdTableReshapeSuggestionMixin"]


class FirebirdTableReshapeSuggestionMixin:
    """Refuse the rename-based routes and answer the row copy Firebird can spell."""

    def suggest_table_swap(self, request: TableSwapRequest) -> TableSwapSuggestion:
        """Refuse every swap: Firebird cannot rename a table."""
        if request.table is not None:
            reason = (
                "Firebird has no ALTER TABLE ... RENAME TO; a replace cannot move "
                "the old table to its backup name and publish the staging table "
                "under the old name"
            )
        else:
            reason = (
                "Firebird has no ALTER TABLE ... RENAME TO; a new-name target "
                "cannot be published from a staging table"
            )
        return TableSwapSuggestion(
            status=SuggestionAnswerStatus.REFUSED,
            state=SuggestionValueState.ABSENT,
            strategy=SwapStrategy.UNSUPPORTED,
            reason=reason,
            alternatives=(
                ChangePointFallback.MIGRATION,
                ChangePointFallback.REBUILD,
            ),
        )

    def suggest_data_copy(self, request: DataCopyRequest) -> DataCopySuggestion:
        """Answer with a batched ``INSERT ... SELECT`` plan, or an explicit refusal."""
        if not isinstance(request.source, Table) or not isinstance(request.target, Table):
            return DataCopySuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                route=DataCopyRoute.UNSUPPORTED,
                reason="a copy needs expression Table references on both sides",
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        if request.online:
            return DataCopySuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                route=DataCopyRoute.UNSUPPORTED,
                reason=(
                    "Firebird has no change-capture stream to keep a table writable "
                    "while its rows are copied"
                ),
                alternatives=(
                    ChangePointFallback.AUTHORISED_PLAN,
                    ChangePointFallback.MIGRATION,
                ),
            )
        if request.target_partition is not None:
            return DataCopySuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                route=DataCopyRoute.UNSUPPORTED,
                reason="Firebird has no table partitioning to exchange or attach",
                alternatives=(ChangePointFallback.MIGRATION,),
            )
        if not request.chunk_key:
            return DataCopySuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                route=DataCopyRoute.UNSUPPORTED,
                reason=(
                    "an INSERT ... SELECT copy needs a chunk key; the caller supplies "
                    "one that identifies each batch"
                ),
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
            )
        return DataCopySuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            route=DataCopyRoute.INSERT_SELECT,
            chunk_key=request.chunk_key,
            batch_limit=request.batch_size,
            order_key=request.order_key or request.chunk_key,
            identity_policy=(
                IdentityPolicy.PRESERVE if request.preserve_identity else IdentityPolicy.RESET
            ),
            requires_quiesce=True,
            requires_data=True,
        )

    def suggest_table_reshape(self, request: TableReshapeRequest) -> TableReshapeSuggestion:
        """Refuse the routes that need a rename; never fake a swap."""
        route = (
            ReshapeRoute.NATIVE
            if request.strategy is ReshapeStrategy.NATIVE and request.mode is ReshapeMode.RESHAPE
            else (
                ReshapeRoute.SPLIT_MERGE
                if request.mode is not ReshapeMode.RESHAPE
                else ReshapeRoute.SHADOW
            )
        )
        requested = tuple(str(item) for item in request.requested)

        if not all(isinstance(item, Table) for item in request.sources) or not all(
            isinstance(item, Table) for item in request.targets
        ):
            reason = "a reshape needs expression Table references for sources and targets"
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason=reason,
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                property_reports=suggestion_property_reports(
                    requested, (), {name: reason for name in requested}
                ),
            )

        if request.mode is not ReshapeMode.RESHAPE:
            reason = (
                "Firebird cannot publish a split branch or a merged target: it has "
                "no table rename, so a staging table can never be made visible "
                "under the target name"
            )
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=ReshapeRoute.SPLIT_MERGE,
                reason=reason,
                alternatives=(
                    ChangePointFallback.MIGRATION,
                    ChangePointFallback.REBUILD,
                ),
                property_reports=suggestion_property_reports(
                    requested, (), {name: reason for name in requested}
                ),
            )

        declaration = (
            request.target_declarations[0] if request.target_declarations else None
        )
        if request.strategy in (
            ReshapeStrategy.AUTO,
            ReshapeStrategy.NATIVE,
        ) and isinstance(declaration, CreateTableStatement) and request.column_mappings:
            source = request.sources[0]
            mapping = request.column_mappings[0] if request.column_mappings else ()
            columns = {column.name: column for column in declaration.columns}
            actions = []
            mapped_targets = set()
            for source_name, target_name in mapping:
                mapped_targets.add(target_name)
                if source_name != target_name:
                    if not self.supports_rename_column():
                        reason = (
                            "this Firebird version cannot rename a column, and the "
                            "shadow route cannot finish without a table rename either"
                        )
                        return TableReshapeSuggestion(
                            status=SuggestionAnswerStatus.REFUSED,
                            state=SuggestionValueState.ABSENT,
                            mode=request.mode,
                            route=ReshapeRoute.NATIVE,
                            reason=reason,
                            alternatives=(
                                ChangePointFallback.REBUILD,
                                ChangePointFallback.MIGRATION,
                            ),
                            property_reports=suggestion_property_reports(
                                requested, (), {name: reason for name in requested}
                            ),
                        )
                    actions.append(
                        AlterTableStatement(
                            self,
                            source,
                            RenameColumnAction(self, source_name, target_name),
                        )
                    )
            for name, column in columns.items():
                if name not in mapped_targets:
                    actions.append(
                        AlterTableStatement(self, source, AddColumnAction(self, column))
                    )
            if actions:
                native = NativeRebuildPlan(
                    statements=tuple(actions),
                    atomic=False,
                    online=False,
                    locks="exclusive DDL lock on the table",
                    space="one rewritten record set per altered column",
                    rollback_statements=(),
                    reason=(
                        "each ALTER is applied in place; Firebird has no "
                        "transactional DDL, so there is no inverse chain"
                    ),
                )
                return TableReshapeSuggestion(
                    status=SuggestionAnswerStatus.SATISFIED,
                    state=SuggestionValueState.VALUED,
                    mode=request.mode,
                    route=ReshapeRoute.NATIVE,
                    native=native,
                    statements=tuple(actions),
                    requires_quiesce=True,
                    requires_data=False,
                    property_reports=suggestion_property_reports(
                        requested,
                        ("route", "native"),
                        {
                            "swap": "an in-place chain needs no swap",
                            "copy": "the rows stay in the table",
                            "identity": "the table keeps its identity",
                            "dependents": "dependent objects are not rebuilt",
                            "validation": "the backend supplies no validation statement",
                        },
                    ),
                )

        if request.strategy is ReshapeStrategy.NATIVE:
            reason = (
                "the request carries no in-place action Firebird can spell: "
                "supply the target declaration and the column mapping"
            )
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=ReshapeRoute.NATIVE,
                reason=reason,
                alternatives=(
                    ChangePointFallback.REBUILD,
                    ChangePointFallback.MIGRATION,
                ),
                property_reports=suggestion_property_reports(
                    requested, (), {name: reason for name in requested}
                ),
            )

        reason = (
            "Firebird has no ALTER TABLE ... RENAME TO, so the shadow route cannot "
            "finish: the staging table can never be published under the target "
            "name; the rewrite must be planned as its own migration"
        )
        return TableReshapeSuggestion(
            status=SuggestionAnswerStatus.REFUSED,
            state=SuggestionValueState.ABSENT,
            mode=request.mode,
            route=ReshapeRoute.SHADOW,
            reason=reason,
            alternatives=(
                ChangePointFallback.MIGRATION,
                ChangePointFallback.REBUILD,
            ),
            property_reports=suggestion_property_reports(
                requested, (), {name: reason for name in requested}
            ),
        )
