# src/rhosocial/activerecord/backend/impl/firebird/suggestion/partition_retention_suggestion.py
"""Firebird's partition retention suggestion.

Firebird has no table partitioning, so there is no retention mechanism to
suggest for any strategy. The answer is the explicit "unsupported" state
(``operations is False``), not silence: the caller can report it as unavailable
rather than guessing at SQL the server rejects. Unconditional, consults no probe.
"""

from typing import TYPE_CHECKING

from rhosocial.activerecord.backend.suggestion import (
    PartitionRetentionSuggestion,
    PartitionProperty,
    partition_property_reports,
)

from ._common import FirebirdPartitionSuggestionBase

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.suggestion import PartitionRequest


class FirebirdPartitionRetentionSuggestionMixin(FirebirdPartitionSuggestionBase):
    """Answer Firebird's lack of partitioning explicitly at partition retention."""

    def suggest_partition_retention(
        self, request: "PartitionRequest"
    ) -> PartitionRetentionSuggestion:
        reason = "Firebird has no table partitioning; no partition-retention DDL."
        report_reasons = {
            PartitionProperty.STRATEGY: "Firebird has no PARTITION BY clause to retire from.",
            PartitionProperty.TABLE: "Firebird has no partitioned table to retire from.",
            PartitionProperty.CUTOFF: "Firebird has no partition-retention mechanism.",
            PartitionProperty.DEFINITIONS: "Firebird has no partition-boundary DDL to retire.",
        }
        return PartitionRetentionSuggestion(
            False,
            reason=reason,
            property_reports=partition_property_reports(
                request.requested,
                (),
                {name: report_reasons.get(name, reason) for name in request.requested},
            ),
        )
