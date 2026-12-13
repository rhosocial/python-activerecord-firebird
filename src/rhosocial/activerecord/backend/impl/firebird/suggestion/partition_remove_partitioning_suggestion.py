# src/rhosocial/activerecord/backend/impl/firebird/suggestion/partition_remove_partitioning_suggestion.py
"""Firebird's partition remove-partitioning suggestion.

Firebird has no table partitioning, so there is no in-place partitioning scheme
to remove. The refusal is explicit, not silence.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionProperty,
    PartitionRemovePartitioningRequest,
    PartitionRemovePartitioningSuggestion,
)
from ._common import FirebirdPartitionSuggestionBase, _refused


class FirebirdPartitionRemovePartitioningSuggestionMixin(FirebirdPartitionSuggestionBase):
    """Answer Firebird's lack of partitioning explicitly at remove-partitioning."""

    def suggest_partition_remove_partitioning(
        self, request: PartitionRemovePartitioningRequest
    ) -> PartitionRemovePartitioningSuggestion:
        return _refused(
            request,
            PartitionRemovePartitioningSuggestion,
            reasons={
                PartitionProperty.STRATEGY: "Firebird has no PARTITION BY clause to remove.",
                PartitionProperty.TABLE: "Firebird has no partitioned table to alter.",
                PartitionProperty.COUNT: "Firebird has no partition-count construct.",
            },
        )
