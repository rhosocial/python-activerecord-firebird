# src/rhosocial/activerecord/backend/impl/firebird/suggestion/partition_scheme_change_suggestion.py
"""Firebird's partition-scheme change answer.

Firebird has no table partitioning at all: the Firebird 5.0 Language Reference
``CREATE TABLE`` grammar has no ``PARTITION BY`` clause and ``ALTER TABLE`` has
no partition maintenance operation. Every ``supports_*_partition*`` probe on
this dialect is False, and all eight partition-lifecycle suggestions in this
package refuse for the same reason.

A scheme change therefore has no real statement or node to return. A change
between two different schemes is an explicit refusal that names the alternatives
Firebird really has -- rebuild the table with the target shape, or migrate the
data outside this statement. A request with no change is ``satisfied/absent``,
never a refusal.
"""

from __future__ import annotations

from rhosocial.activerecord.backend.suggestion.definitions.change_plan import (
    ChangePointFallback,
    PartitionSchemeChangeRequest,
    PartitionSchemeChangeSuggestion,
)

from ._change_points import refused, satisfied

__all__ = ["FirebirdPartitionSchemeChangeSuggestionMixin"]

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_PARTITION_SCHEME_CHANGE_REQUEST = PartitionSchemeChangeRequest()


class FirebirdPartitionSchemeChangeSuggestionMixin:
    """Answer the partition-scheme-change decision point as unsupported."""

    def suggest_partition_scheme_change(
        self, request: PartitionSchemeChangeRequest = _DEFAULT_PARTITION_SCHEME_CHANGE_REQUEST
    ) -> PartitionSchemeChangeSuggestion:
        """Refuse a real change with rebuild/migration alternatives.

        Firebird's ``CREATE TABLE`` grammar has no ``PARTITION BY`` clause and
        its ``ALTER TABLE`` grammar has no partition maintenance operation. The
        request's old/new partition projections are deliberately not decoded:
        even a perfectly readable declaration has no DDL that could adopt,
        remove or switch a scheme. Delegating to the eight partition
        suggestions would give the same answer; stating it here makes the
        scheme request self-contained. The refusal carries its reason and a
        report for every requested fact, so the caller can explain it.
        """
        unchanged = (
            request.old_partition == request.new_partition
            and request.old_partition_declaration == request.new_partition_declaration
        )
        if unchanged:
            return satisfied(
                PartitionSchemeChangeSuggestion,
                request,
                reason="no partition scheme change was requested",
            )
        return refused(
            PartitionSchemeChangeSuggestion,
            request,
            "Firebird has no table partitioning: no CREATE TABLE ... PARTITION "
            "BY clause and no partition-maintenance DDL.",
            (ChangePointFallback.REBUILD, ChangePointFallback.MIGRATION),
        )
