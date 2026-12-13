# src/rhosocial/activerecord/backend/impl/firebird/suggestion/partition_split_suggestion.py
"""Firebird's partition split suggestion.

Firebird has no table partitioning, so there is no split-partition mechanism to
suggest for any strategy. The refusal is explicit, not silence.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionProperty,
    PartitionSplitRequest,
    PartitionSplitSuggestion,
)
from ._common import FirebirdPartitionSuggestionBase, _refused


class FirebirdPartitionSplitSuggestionMixin(FirebirdPartitionSuggestionBase):
    """Answer Firebird's lack of partitioning explicitly at partition split."""

    def suggest_partition_split(self, request: PartitionSplitRequest) -> PartitionSplitSuggestion:
        return _refused(
            request,
            PartitionSplitSuggestion,
            reasons={
                PartitionProperty.STRATEGY: "Firebird has no PARTITION BY clause to split within.",
                PartitionProperty.TABLE: "Firebird has no partitioned table to split within.",
                PartitionProperty.NAMES: "Firebird has no named partitions to split.",
                PartitionProperty.DEFINITIONS: "Firebird has no partition-boundary DDL.",
                PartitionProperty.SOURCE: "Firebird has no source partition to split.",
                PartitionProperty.TARGET: "Firebird has no replacement partitions to split into.",
            },
        )
