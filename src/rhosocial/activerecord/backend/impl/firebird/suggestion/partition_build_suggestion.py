# src/rhosocial/activerecord/backend/impl/firebird/suggestion/partition_build_suggestion.py
"""Firebird's partition suggestion.

Firebird has no table partitioning, so there is no mechanism to suggest for any
strategy. The refusal is explicit, not silence: the caller can report it as
unavailable rather than guessing at SQL the server rejects.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionBuildRequest,
    PartitionBuildSuggestion,
    PartitionProperty,
)
from ._common import FirebirdPartitionSuggestionBase, _refused


class FirebirdPartitionBuildSuggestionMixin(FirebirdPartitionSuggestionBase):
    """Answer Firebird's lack of partitioning explicitly, when a partition is requested."""

    def suggest_partition_build(self, request: PartitionBuildRequest) -> PartitionBuildSuggestion:
        return _refused(
            request,
            PartitionBuildSuggestion,
            reasons={
                PartitionProperty.STRATEGY: "Firebird has no PARTITION BY clause.",
                PartitionProperty.TABLE: "Firebird has no partitioned-table construct.",
                PartitionProperty.KEYS: "Firebird has no partition-key concept.",
                PartitionProperty.DEFINITIONS: "Firebird has no partition-boundary DDL.",
                PartitionProperty.COUNT: "Firebird has no partition-count construct.",
            },
        )
