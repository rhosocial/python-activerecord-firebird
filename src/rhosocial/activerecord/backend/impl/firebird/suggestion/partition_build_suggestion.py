# src/rhosocial/activerecord/backend/impl/firebird/suggestion/partition_build_suggestion.py
"""Firebird's partition build suggestion.

Firebird has no table partitioning, so there is no mechanism to suggest for any
strategy. The answer is the explicit "unsupported" state (``operations is
False``), not silence: the caller can report it as unavailable rather than
guessing at SQL the server rejects. Unconditional, consults no probe.
"""

from typing import TYPE_CHECKING

from rhosocial.activerecord.backend.suggestion import (
    PartitionBuildSuggestion,
    PartitionProperty,
    partition_property_reports,
)

from ._common import FirebirdPartitionSuggestionBase

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.suggestion import PartitionRequest


class FirebirdPartitionBuildSuggestionMixin(FirebirdPartitionSuggestionBase):
    """Answer Firebird's lack of partitioning explicitly at partition build."""

    def suggest_partition_build(self, request: "PartitionRequest") -> PartitionBuildSuggestion:
        reason = "Firebird has no table partitioning; no CREATE TABLE ... PARTITION BY DDL."
        report_reasons = {
            PartitionProperty.STRATEGY: "Firebird has no PARTITION BY clause.",
            PartitionProperty.TABLE: "Firebird has no partitioned-table construct.",
            PartitionProperty.KEYS: "Firebird has no partition-key concept.",
            PartitionProperty.DEFINITIONS: "Firebird has no partition-boundary DDL.",
            PartitionProperty.COUNT: "Firebird has no partition-count construct.",
        }
        return PartitionBuildSuggestion(
            False,
            reason=reason,
            property_reports=partition_property_reports(
                request.requested,
                (),
                {name: report_reasons.get(name, reason) for name in request.requested},
            ),
        )
