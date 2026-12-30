# src/rhosocial/activerecord/backend/impl/firebird/suggestion/_common.py
"""Shared base and value helpers for Firebird's partition suggestion mixins.

Firebird has no native table partitioning and no partition-maintenance
mechanism; every ``supports_*_partitioning`` / maintenance probe is False (see
:class:`FirebirdPartitionMixin`). Each ``suggest_partition_<x>`` mixin in this
package therefore refuses explicitly rather than staying silent, so a caller can
report partitioning as unavailable instead of guessing at SQL Firebird would
reject. A refusal names the request's own operation as its alternative: Firebird
has no other partition operation to offer, and that default means "ask again
with corrected input". The reason for an unhonoured property travels on that
property's report, never on the value.

The one shared type (``PartitionByClause``) and the common base class live here;
each concrete mixin contributes exactly one suggestion method and inherits
:class:`FirebirdPartitionSuggestionBase` so the contract is stated in one place.
Firebird is a pseudo-async backend (firebird-driver has no real async), so only
synchronous suggestions are meaningful; there is no async counterpart.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ....suggestion import (
    PartitionOperation,
    SuggestionAnswerStatus,
    SuggestionValueState,
    partition_property_reports,
)

if TYPE_CHECKING:  # pragma: no cover
    from ....expression import PartitionByClause as PartitionByClause

__all__ = [
    "FirebirdPartitionSuggestionBase",
    "_no_action",
    "_refused",
    "_valued",
]


class FirebirdPartitionSuggestionBase:
    """Common base for Firebird's partition-lifecycle suggestion mixins."""

    __slots__ = ()


def _valued(
    request: Any,
    suggestion_class: Any,
    operations: Any,
    honoured: Any = (),
    reasons: Any = None,
) -> Any:
    """Create one operation's satisfied, valued answer."""
    return suggestion_class(
        status=SuggestionAnswerStatus.SATISFIED,
        state=SuggestionValueState.VALUED,
        operations=tuple(operations),
        property_reports=partition_property_reports(request.requested, honoured, reasons),
    )


def _no_action(
    request: Any,
    suggestion_class: Any,
    honoured: Any = (),
    reasons: Any = None,
) -> Any:
    """Create a satisfied answer for which no statement is necessary."""
    return suggestion_class(
        status=SuggestionAnswerStatus.SATISFIED,
        state=SuggestionValueState.ABSENT,
        property_reports=partition_property_reports(request.requested, honoured, reasons),
    )


def _refused(
    request: Any,
    suggestion_class: Any,
    alternatives: Any = None,
    honoured: Any = (),
    reasons: Any = None,
) -> Any:
    """Create an absent refusal whose alternatives are partition operations."""
    if alternatives is None:
        alternatives = (request.operation,)
    report_reasons = {
        name: "Firebird cannot honour this property for the requested operation"
        for name in request.requested
    }
    report_reasons.update(reasons or {})
    return suggestion_class(
        status=SuggestionAnswerStatus.REFUSED,
        state=SuggestionValueState.ABSENT,
        alternatives=tuple(PartitionOperation(item) for item in alternatives),
        property_reports=partition_property_reports(request.requested, honoured, report_reasons),
    )
