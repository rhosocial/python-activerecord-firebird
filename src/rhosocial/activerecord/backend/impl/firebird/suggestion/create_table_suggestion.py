# src/rhosocial/activerecord/backend/impl/firebird/suggestion/create_table_suggestion.py
"""Firebird's CREATE TABLE declaration suggestion.

Firebird DDL is transactional, so a multi-step chain is promised ``ATOMIC``.
The table statement carries the columns and the constraints (primary key,
unique, check, foreign key); indexes and comments are separate statements
because Firebird renders neither inline.  A generated key is either an
identity column (3.0+) or a standalone sequence, so a named sequence plan is
ordered before the table.  Firebird has no table partitioning, so no partition
child is ever planned.
"""

from __future__ import annotations

from ....expression.objects import Table
from ....suggestion import (
    ConstraintKind,
    CreateTableSuggestion,
    PartitionProperty,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableStepRole,
    chain_advisories,
    constraint_step_statements,
    create_index_statements,
    create_table_steps,
    failure_policy,
    generated_key_object,
    has_plan_facts,
    partition_property_reports,
    supplied_properties,
)
from ....suggestion.protocols import GeneratedKeySuggestionSupport

__all__ = ["FirebirdCreateTableSuggestionMixin"]


class FirebirdCreateTableSuggestionMixin:
    """Absorb a table declaration into Firebird's transactional CREATE TABLE."""

    #: Constraints travel with CREATE TABLE in the single-statement default;
    #: Firebird can also add them later, but the plan keeps them inline.
    defers_foreign_keys = False

    def suggest_create_table(self, request) -> CreateTableSuggestion:
        table = request.table
        supported = isinstance(table, Table) and self.supports_create_table()
        partition_names = {str(item) for item in PartitionProperty}
        honoured = (
            (PartitionProperty.TABLE,) if isinstance(table, Table) else ()
        ) + supplied_properties(request)
        if not self.supports_partitioned_table_creation():
            honoured = tuple(item for item in honoured if str(item) != "partition")
        reasons = {}
        for name in request.requested:
            text = str(name)
            if text in partition_names:
                reasons[name] = "CREATE TABLE needs an expression Table reference"
            elif text == "partition":
                reasons[name] = "Firebird does not support table partitioning"
            else:
                reasons[name] = "the requested CREATE TABLE property was not supplied"
        reports = partition_property_reports(request.requested, honoured, reasons)
        transactional = getattr(self, "supports_transactional_ddl", lambda: False)()
        steps = ()
        layout = None
        generated_key = None
        if supported and has_plan_facts(request):
            layout = self.suggest_create_table_layout()
            generated_key_request = getattr(request, "generated_key", None)
            if generated_key_request is not None and isinstance(
                self, GeneratedKeySuggestionSupport
            ):
                generated_key = self.suggest_generated_key(generated_key_request)
            comments = getattr(request, "comments", None)
            indexes = tuple(getattr(request, "indexes", ()) or ())
            constraints = tuple(getattr(request, "constraints", ()) or ())
            foreign_keys = tuple(
                constraint
                for constraint in constraints
                if constraint.kind is ConstraintKind.FOREIGN_KEY
            )
            steps = create_table_steps(
                inline_index=layout.inline_index,
                inline_comment=layout.inline_comment,
                index_count=len(indexes),
                comment_count=(
                    (1 if getattr(comments, "table", False) else 0)
                    + len(getattr(comments, "columns", ()))
                ),
                foreign_key_count=(len(foreign_keys) if self.defers_foreign_keys else 0),
                generated_key_object=generated_key_object(self, generated_key),
                index_statements=create_index_statements(self, table, indexes),
                comment_statements=self._comment_statements(table, comments),
                foreign_key_statements=(
                    constraint_step_statements(self, table, foreign_keys)
                    if self.defers_foreign_keys
                    else ()
                ),
            )
        step_count = len(steps) if steps else 1
        single_table_step = len(steps) == 1 and steps[0].role is TableStepRole.TABLE
        return CreateTableSuggestion(
            status=(
                SuggestionAnswerStatus.SATISFIED if supported else SuggestionAnswerStatus.REFUSED
            ),
            state=SuggestionValueState.ABSORBED if supported else SuggestionValueState.ABSENT,
            inline=supported and (not steps or single_table_step),
            transactional_ddl=transactional,
            property_reports=reports,
            steps=steps,
            failure_policy=failure_policy(transactional, step_count),
            advisories=chain_advisories(transactional, step_count),
            layout=layout,
            generated_key=generated_key,
            partition=getattr(request, "partition", None),
        )

    def _comment_statements(self, table, comments):
        """Firebird's own COMMENT ON steps.

        Firebird's formatter renders :class:`FirebirdCommentOnStatement`
        (object name as text); the core comment expression's ``object`` slot is
        not its contract, so the native expression is what keeps the plan
        executable.
        """
        from ..expression.statements import (
            FirebirdCommentObjectType,
            FirebirdCommentOnStatement,
        )

        if comments is None:
            return ()
        statements = []
        table_text = getattr(comments, "table_text", None)
        if getattr(comments, "table", False) and table_text is not None:
            statements.append(
                FirebirdCommentOnStatement(
                    self, FirebirdCommentObjectType.TABLE, table.name, table_text
                )
            )
        for column, text in zip(
            getattr(comments, "columns", ()),
            getattr(comments, "column_texts", ()),
            strict=False,
        ):
            if text is not None:
                statements.append(
                    FirebirdCommentOnStatement(
                        self,
                        FirebirdCommentObjectType.COLUMN,
                        f"{table.name}.{column}",
                        text,
                    )
                )
        return tuple(statements)
