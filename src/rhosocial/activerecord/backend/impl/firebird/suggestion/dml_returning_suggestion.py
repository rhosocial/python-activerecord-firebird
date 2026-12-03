# src/rhosocial/activerecord/backend/impl/firebird/suggestion/dml_returning_suggestion.py
"""FirebirdDMLReturningSuggestionMixin -- how an INSERT returns the new record.

Firebird 3.0 and later expose a ``RETURNING`` clause on INSERT, UPDATE and
DELETE. Unlike Oracle's bind-variable form, Firebird's ``RETURNING`` produces a
result set, so the dialect answers with the ``RETURNING`` mechanism and never
with ``RETURNING_INTO``.

Bulk scope is ``PER_ROW`` because the caller writes one INSERT per row when it
needs the returned columns: each statement has its own ``RETURNING`` result
set. No multi-row statement is promised, and a caller that sends a true
``executemany`` batch gets no per-row guarantee.

The answer is assembled from the dialect's version and the request's key facts;
the suggestion layer renders no SQL and reads no database.
"""

from __future__ import annotations

from rhosocial.activerecord.backend.suggestion import (
    DMLReturningRequest,
    DMLReturningSuggestion,
    ObjectKind,
    ReturningColumns,
    ReturningConsistency,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
    ReturningValueType,
)

__all__ = ["FirebirdDMLReturningSuggestionMixin"]

#: INSERT ... RETURNING first appears in Firebird 3.0.
RETURNING_VERSION_FLOOR = (3, 0, 0)


def _not_writable() -> DMLReturningSuggestion:
    """A view is refused outright, with no mechanism attached."""
    return DMLReturningSuggestion(
        writable=False,
        mechanism=ReturningMechanism.NONE,
        result=ReturningResult.NONE,
        columns=ReturningColumns.NONE,
        value_type=ReturningValueType.NONE,
        scope=ReturningScope.NONE,
        consistency=ReturningConsistency.NONE,
    )


def _no_return() -> DMLReturningSuggestion:
    """A writable table with nothing the caller can use to read it back."""
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.NONE,
        result=ReturningResult.NONE,
        columns=ReturningColumns.NONE,
        value_type=ReturningValueType.NONE,
        scope=ReturningScope.NONE,
        consistency=ReturningConsistency.NONE,
    )


def _returning(bulk: bool) -> DMLReturningSuggestion:
    """The RETURNING result-set plan.

    A single INSERT returns one row (``SINGLE``). When the caller needs rows for
    a bulk write, the backend executes one INSERT per row, so the read-back is
    per row (``PER_ROW``); a true multi-row statement is never assumed.
    """
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.RETURNING,
        result=ReturningResult.ROW,
        columns=ReturningColumns.ANY,
        value_type=ReturningValueType.ANY,
        scope=ReturningScope.PER_ROW if bulk else ReturningScope.SINGLE,
        consistency=ReturningConsistency.NONE,
    )


def _follow_up() -> DMLReturningSuggestion:
    """Read the new row back inside the same transaction, by a unique key."""
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.FOLLOW_UP,
        result=ReturningResult.ROW,
        columns=ReturningColumns.ANY,
        value_type=ReturningValueType.ANY,
        scope=ReturningScope.SINGLE,
        consistency=ReturningConsistency.SAME_TRANSACTION,
    )


class FirebirdDMLReturningSuggestionMixin:
    """Firebird's insert-return plan: RETURNING on 3.0+, follow-up otherwise."""

    def suggest_dml_returning(self, request: DMLReturningRequest) -> DMLReturningSuggestion:
        """Answer how the caller obtains the new record or identity."""
        if request.object_kind is ObjectKind.VIEW:
            return _not_writable()

        if self.version_at_least(RETURNING_VERSION_FLOOR):
            return _returning(request.bulk)

        if request.natural_key or request.caller_key:
            return _follow_up()

        return _no_return()
