# src/rhosocial/activerecord/backend/impl/firebird/suggestion/partition_merge_suggestion.py
"""Firebird's partition merge suggestion.

Firebird has no table partitioning, so there is no merge-partition mechanism to
suggest for any strategy. The refusal is explicit, not silence.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionMergeRequest,
    PartitionMergeSuggestion,
    PartitionProperty,
)
from ._common import FirebirdPartitionSuggestionBase, _refused


class FirebirdPartitionMergeSuggestionMixin(FirebirdPartitionSuggestionBase):
    """Answer Firebird's lack of partitioning explicitly at partition merge."""

    def suggest_partition_merge(self, request: PartitionMergeRequest) -> PartitionMergeSuggestion:
        return _refused(
            request,
            PartitionMergeSuggestion,
            reasons={
                PartitionProperty.STRATEGY: "Firebird has no PARTITION BY clause to merge within.",
                PartitionProperty.TABLE: "Firebird has no partitioned table to merge within.",
                PartitionProperty.SOURCE: "Firebird has no source partitions to merge.",
                PartitionProperty.TARGET: "Firebird has no merged partition to produce.",
            },
        )
