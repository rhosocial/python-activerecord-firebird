# src/rhosocial/activerecord/backend/impl/firebird/suggestion/partition_drop_suggestion.py
"""Firebird's partition drop suggestion.

Firebird has no table partitioning, so there is no drop-partition mechanism to
suggest for any strategy. The refusal is explicit, not silence.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionDropRequest,
    PartitionDropSuggestion,
    PartitionProperty,
)
from ._common import FirebirdPartitionSuggestionBase, _refused


class FirebirdPartitionDropSuggestionMixin(FirebirdPartitionSuggestionBase):
    """Answer Firebird's lack of partitioning explicitly at partition drop."""

    def suggest_partition_drop(self, request: PartitionDropRequest) -> PartitionDropSuggestion:
        return _refused(
            request,
            PartitionDropSuggestion,
            reasons={
                PartitionProperty.STRATEGY: "Firebird has no PARTITION BY clause to drop from.",
                PartitionProperty.TABLE: "Firebird has no partitioned table to drop from.",
                PartitionProperty.NAMES: "Firebird has no named partitions to detach.",
            },
        )
