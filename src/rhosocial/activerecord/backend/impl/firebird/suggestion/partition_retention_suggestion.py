# src/rhosocial/activerecord/backend/impl/firebird/suggestion/partition_retention_suggestion.py
"""Firebird's partition retention suggestion.

Firebird has no table partitioning, so there is no retention mechanism to
suggest for any strategy. The refusal is explicit, not silence.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionProperty,
    PartitionRetentionRequest,
    PartitionRetentionSuggestion,
)
from ._common import FirebirdPartitionSuggestionBase, _refused


class FirebirdPartitionRetentionSuggestionMixin(FirebirdPartitionSuggestionBase):
    """Answer Firebird's lack of partitioning explicitly at partition retention."""

    def suggest_partition_retention(
        self, request: PartitionRetentionRequest
    ) -> PartitionRetentionSuggestion:
        return _refused(
            request,
            PartitionRetentionSuggestion,
            reasons={
                PartitionProperty.STRATEGY: "Firebird has no PARTITION BY clause to retire from.",
                PartitionProperty.TABLE: "Firebird has no partitioned table to retire from.",
                PartitionProperty.CUTOFF: "Firebird has no partition-retention mechanism.",
                PartitionProperty.DEFINITIONS: "Firebird has no partition-boundary DDL to retire.",
            },
        )
