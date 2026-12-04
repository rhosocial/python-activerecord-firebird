# src/rhosocial/activerecord/backend/impl/firebird/suggestion/partition_scheme_change_suggestion.py
"""Firebird's partition-scheme change answer.

Firebird has no table partitioning at all: the Firebird 5.0 Language Reference
``CREATE TABLE`` grammar has no ``PARTITION BY`` clause and ``ALTER TABLE`` has
no partition maintenance operation. Every ``supports_*_partition*`` probe on
this dialect is False, and all eight partition-lifecycle suggestions in this
package answer ``operations is False`` for the same reason.

A scheme change therefore has no real statement or node to return. The answer
is the explicit "unsupported" tri-state, never a fabricated build/drop/alter
chain and never silence that a caller could mistake for "no action".
"""
from __future__ import annotations

import dataclasses

from rhosocial.activerecord.backend.suggestion import (
    PartitionSchemeChangeSuggestion,
    suggestion_property_reports,
)

__all__ = ["FirebirdPartitionSchemeChangeSuggestionMixin"]

#: The point facts a scheme answer reads; a refusal reports on exactly these.
REQUESTED = ("table_name", "old_partition_declaration", "new_partition_declaration")


def _refuse(point: PartitionSchemeChangeSuggestion) -> PartitionSchemeChangeSuggestion:
    """Record the unconditional refusal without touching the tri-state rules."""
    reason = (
        "Firebird has no table partitioning: no CREATE TABLE ... PARTITION BY "
        "clause and no partition-maintenance DDL."
    )
    return dataclasses.replace(
        point,
        operations=False,
        alternatives=(),
        reason=reason,
        property_reports=suggestion_property_reports(
            REQUESTED, (), {name: reason for name in REQUESTED}
        ),
    )


class FirebirdPartitionSchemeChangeSuggestionMixin:
    """Answer the partition-scheme-change decision point as unsupported."""

    def suggest_partition_scheme_change(
        self, point: PartitionSchemeChangeSuggestion
    ) -> PartitionSchemeChangeSuggestion:
        """Return ``point`` with ``operations=False`` (unaddressable).

        Firebird's ``CREATE TABLE`` grammar has no ``PARTITION BY`` clause and
        its ``ALTER TABLE`` grammar has no partition maintenance operation. The
        point's old/new partition projections are deliberately not decoded:
        even a perfectly readable declaration has no DDL that could adopt,
        remove or switch a scheme. Delegating to the eight partition suggestions
        would give the same answer; stating it here makes the scheme point
        self-contained. The refusal carries its reason and a report for every
        requested fact, so the caller can explain it.
        """
        return _refuse(point)
