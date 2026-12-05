# src/rhosocial/activerecord/backend/impl/firebird/suggestion/partition_split_suggestion.py
"""Firebird's partition split suggestion.

Firebird has no table partitioning, so there is no split-partition mechanism to
suggest for any strategy. The answer is the explicit "unsupported" state
(``operations is False``), not silence: the caller can report it as unavailable
rather than guessing at SQL the server rejects. Unconditional, consults no probe.
"""

from typing import TYPE_CHECKING

from rhosocial.activerecord.backend.suggestion import (
    PartitionSplitSuggestion,
    PartitionProperty,
    partition_property_reports,
)

from ._common import FirebirdPartitionSuggestionBase

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.suggestion import PartitionRequest


class FirebirdPartitionSplitSuggestionMixin(FirebirdPartitionSuggestionBase):
    """Answer Firebird's lack of partitioning explicitly at partition split."""

    def suggest_partition_split(self, request: "PartitionRequest") -> PartitionSplitSuggestion:
        reason = "Firebird has no table partitioning; no SPLIT PARTITION DDL."
        report_reasons = {
            PartitionProperty.STRATEGY: "Firebird has no PARTITION BY clause to split within.",
            PartitionProperty.TABLE: "Firebird has no partitioned table to split within.",
            PartitionProperty.NAMES: "Firebird has no named partitions to split.",
            PartitionProperty.DEFINITIONS: "Firebird has no partition-boundary DDL.",
            PartitionProperty.SOURCE: "Firebird has no source partition to split.",
            PartitionProperty.TARGET: "Firebird has no replacement partitions to split into.",
        }
        return PartitionSplitSuggestion(
            False,
            reason=reason,
            property_reports=partition_property_reports(
                request.requested,
                (),
                {name: report_reasons.get(name, reason) for name in request.requested},
            ),
        )
