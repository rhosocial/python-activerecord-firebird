# src/rhosocial/activerecord/backend/impl/firebird/suggestion/partition_add_suggestion.py
"""Firebird's partition add suggestion.

Firebird has no table partitioning, so there is no add-partition mechanism to
suggest for any strategy. The refusal is explicit, not silence.
"""

from __future__ import annotations

from ....suggestion import (
    PartitionAddRequest,
    PartitionAddSuggestion,
    PartitionProperty,
)
from ._common import FirebirdPartitionSuggestionBase, _refused


class FirebirdPartitionAddSuggestionMixin(FirebirdPartitionSuggestionBase):
    """Answer Firebird's lack of partitioning explicitly at partition add."""

    def suggest_partition_add(self, request: PartitionAddRequest) -> PartitionAddSuggestion:
        return _refused(
            request,
            PartitionAddSuggestion,
            reasons={
                PartitionProperty.STRATEGY: "Firebird has no PARTITION BY clause to add to.",
                PartitionProperty.TABLE: "Firebird has no partitioned table to add to.",
                PartitionProperty.DEFINITIONS: "Firebird has no partition-boundary DDL.",
            },
        )
