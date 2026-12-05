# src/rhosocial/activerecord/backend/impl/firebird/suggestion/partition_merge_suggestion.py
"""Firebird's partition merge suggestion.

Firebird has no table partitioning, so there is no merge-partition mechanism to
suggest for any strategy. The answer is the explicit "unsupported" state
(``operations is False``), not silence: the caller can report it as unavailable
rather than guessing at SQL the server rejects. Unconditional, consults no probe.
"""

from typing import TYPE_CHECKING

from rhosocial.activerecord.backend.suggestion import (
    PartitionMergeSuggestion,
    PartitionProperty,
    partition_property_reports,
)

from ._common import FirebirdPartitionSuggestionBase

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.suggestion import PartitionRequest


class FirebirdPartitionMergeSuggestionMixin(FirebirdPartitionSuggestionBase):
    """Answer Firebird's lack of partitioning explicitly at partition merge."""

    def suggest_partition_merge(self, request: "PartitionRequest") -> PartitionMergeSuggestion:
        reason = "Firebird has no table partitioning; no MERGE PARTITION DDL."
        report_reasons = {
            PartitionProperty.STRATEGY: "Firebird has no PARTITION BY clause to merge within.",
            PartitionProperty.TABLE: "Firebird has no partitioned table to merge within.",
            PartitionProperty.PARTITIONS: "Firebird has no adjacent partitions to merge.",
            PartitionProperty.SOURCE: "Firebird has no source partitions to merge.",
            PartitionProperty.TARGET: "Firebird has no merged partition to produce.",
        }
        return PartitionMergeSuggestion(
            False,
            reason=reason,
            property_reports=partition_property_reports(
                request.requested,
                (),
                {name: report_reasons.get(name, reason) for name in request.requested},
            ),
        )
