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
    partition_property_reports,
)

from ._common import FirebirdPartitionSuggestionBase

if TYPE_CHECKING:  # pragma: no cover
    from ._common import PartitionByClause


class FirebirdPartitionSplitSuggestionMixin(FirebirdPartitionSuggestionBase):
    """Answer Firebird's lack of partitioning explicitly at partition split."""

    def suggest_partition_split(
        self, strategy: "PartitionByClause", plan: object
    ) -> PartitionSplitSuggestion:
        return PartitionSplitSuggestion(
            False,
            reason="Firebird has no table partitioning; no SPLIT PARTITION DDL.",
            property_reports=partition_property_reports(
                ("strategy", "table", "partition", "definitions"),
                (),
                {
                    "strategy": "Firebird has no PARTITION BY clause to split within.",
                    "table": "Firebird has no partitioned table to split within.",
                    "partition": "Firebird has no named partitions to split.",
                    "definitions": "Firebird has no partition-boundary DDL.",
                },
            ),
        )
