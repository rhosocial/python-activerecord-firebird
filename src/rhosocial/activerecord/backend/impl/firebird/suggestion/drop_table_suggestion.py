# src/rhosocial/activerecord/backend/impl/firebird/suggestion/drop_table_suggestion.py
"""Firebird's DROP TABLE suggestion.

The drop is the reverse of the create plan: dependent foreign keys first, then
the table, then sequences that outlive it.  Firebird generators (sequences) are
standalone objects -- the engine never drops one with its table -- so an owned
sequence is reported as ``kept`` and an externally owned one as
``external_owner``; the latter gets an explicit DROP SEQUENCE step after the
table.

Firebird DDL is transactional, so a multi-step chain is promised ``ATOMIC``.
Firebird has no table partitioning, so a partitioned flag is reported as not
honoured rather than planned.
"""

from __future__ import annotations

from typing import Union

from ....expression.objects import Sequence, Table
from ....expression.statements import DropSequenceStatement, DropTableStatement
from ....suggestion import (
    DropTableRequest,
    DropTableSuggestion,
    PartitionProperty,
    PartitionTableDropRequest,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableStepRole,
    chain_advisories,
    dependent_constraint_statements,
    dialect_transactional_ddl,
    drop_table_steps,
    failure_policy,
    has_plan_facts,
    partition_property_reports,
    sequence_dispositions,
    supplied_properties,
)

__all__ = ["FirebirdDropTableSuggestionMixin"]


class FirebirdDropTableSuggestionMixin:
    """Render the supplied table reference as a DROP TABLE plan."""

    def suggest_drop_table(
        self, request: Union[DropTableRequest, PartitionTableDropRequest]
    ) -> DropTableSuggestion:
        # The partition table-drop adapter reuses this method with a
        # PartitionTableDropRequest, which declares none of the DROP TABLE
        # options.
        table = request.table
        if isinstance(request, DropTableRequest):
            if_exists = request.if_exists
            cascade = request.cascade
            restrict = request.restrict
            purge = request.purge
        else:
            if_exists = cascade = restrict = purge = False
        statement = (
            DropTableStatement(
                self,
                table,
                if_exists=if_exists,
                cascade=cascade,
                restrict=restrict,
                purge=purge,
            )
            if isinstance(table, Table)
            else None
        )
        supported = statement is not None and self.supports_drop_table()
        partition_names = {str(item) for item in PartitionProperty}
        honoured = ((PartitionProperty.TABLE,) if table is not None else ()) + supplied_properties(
            request
        )
        if not self.supports_table_partitioning():
            honoured = tuple(item for item in honoured if str(item) != "partition")
        reasons = {}
        for name in request.requested:
            text = str(name)
            if text in partition_names:
                reasons[name] = "DROP TABLE needs an expression Table reference"
            elif text == "partition":
                reasons[name] = "Firebird does not support table partitioning"
            else:
                reasons[name] = "the requested DROP TABLE property was not supplied"
        reports = partition_property_reports(request.requested, honoured, reasons)
        transactional = dialect_transactional_ddl(self)
        if isinstance(request, DropTableRequest):
            owned_sequences = tuple(request.owned_sequences)
            external_sequences = tuple(request.external_sequences)
        else:
            owned_sequences = ()
            external_sequences = ()
        dispositions = (
            sequence_dispositions(self, owned_sequences, external_sequences) if supported else ()
        )
        steps = ()
        if supported and has_plan_facts(request):
            dependent = (
                tuple(request.inbound_foreign_keys) if isinstance(request, DropTableRequest) else ()
            )
            sequences = tuple(
                (name, DropSequenceStatement(self, Sequence(self, name)))
                for name in external_sequences
            )
            steps = drop_table_steps(
                dependent_constraints=dependent,
                dependent_statements=dependent_constraint_statements(self, dependent),
                table_statement=statement,
                sequences=sequences,
            )
        step_count = len(steps) if steps else 1
        single_table_step = len(steps) == 1 and steps[0].role is TableStepRole.TABLE
        statements = (
            tuple(step.statement for step in steps if step.statement is not None)
            if steps
            else ((statement,) if supported else ())
        )
        return DropTableSuggestion(
            status=(
                SuggestionAnswerStatus.SATISFIED if supported else SuggestionAnswerStatus.REFUSED
            ),
            state=SuggestionValueState.VALUED if supported else SuggestionValueState.ABSENT,
            statements=statements,
            inline=supported and (not steps or single_table_step),
            transactional_ddl=transactional,
            property_reports=reports,
            steps=steps,
            failure_policy=failure_policy(transactional, step_count),
            advisories=chain_advisories(transactional, step_count),
            owned_sequences=owned_sequences,
            external_sequences=external_sequences,
            sequence_dispositions=dispositions,
        )
