# src/rhosocial/activerecord/backend/impl/firebird/suggestion/partition_table_alter_suggestion.py
"""Firebird's partition table-alter suggestion.

Firebird has no table partitioning, so there is no table-alter mechanism to
suggest for any strategy. The answer is the explicit "unsupported" state
(``operations is False``), not silence: the caller can report it as unavailable
rather than guessing at SQL the server rejects. Unconditional, consults no probe.
"""

from typing import TYPE_CHECKING

from rhosocial.activerecord.backend.suggestion import (
    PartitionTableAlterSuggestion,
    PartitionProperty,
    partition_property_reports,
)

from ._common import FirebirdPartitionSuggestionBase

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.suggestion import PartitionRequest


class FirebirdPartitionTableAlterSuggestionMixin(FirebirdPartitionSuggestionBase):
    """Answer Firebird's lack of partitioning explicitly at partition table alter."""

    def suggest_partition_table_alter(
        self, request: "PartitionRequest"
    ) -> PartitionTableAlterSuggestion:
        reason = "Firebird has no table partitioning; no ALTER TABLE ... PARTITION BY DDL."
        report_reasons = {
            PartitionProperty.STRATEGY: "Firebird has no PARTITION BY clause to alter.",
            PartitionProperty.TABLE: "Firebird has no partitioned table to alter.",
            PartitionProperty.DEFINITIONS: "Firebird has no partition-boundary DDL.",
            PartitionProperty.COUNT: "Firebird has no partition-count construct to alter.",
            PartitionProperty.MODE: "Firebird has no partitioning mode to alter.",
        }
        return PartitionTableAlterSuggestion(
            False,
            reason=reason,
            property_reports=partition_property_reports(
                request.requested,
                (),
                {name: report_reasons.get(name, reason) for name in request.requested},
            ),
        )
