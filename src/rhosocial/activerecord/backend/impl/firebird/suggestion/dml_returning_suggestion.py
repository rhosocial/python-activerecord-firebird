# src/rhosocial/activerecord/backend/impl/firebird/suggestion/dml_returning_suggestion.py
"""FirebirdDMLReturningSuggestionMixin -- how a write hands its row back.

Firebird 3.0 and later expose a ``RETURNING`` clause on INSERT, UPDATE and
DELETE. Unlike Oracle's bind-variable form, Firebird's ``RETURNING`` produces a
result set, so the dialect answers with the ``RETURNING`` mechanism and never
with ``RETURNING_INTO``.

The answer is operation-aware. On 3.0+ all three writes return their row
immediately. Before 3.0 there is no ``RETURNING`` at all, so a writable table is
read back with a follow-up statement whose timing depends on the operation: an
INSERT or UPDATE is read after the write, while a DELETE must be read before it,
because the row no longer exists afterwards. An INSERT can only be re-read by a
key the caller already has (``PRIMARY_KEY`` or ``NATURAL_KEY``); UPDATE and
DELETE fall back to the write predicate when no caller key was supplied.

Bulk scope is ``PER_ROW`` because the backend writes one INSERT per row when it
needs the returned columns: each statement has its own ``RETURNING`` result
set. No multi-row statement is promised, and a follow-up read is defined for one
row at a time (``SINGLE``), even when the request is bulk.

The answer is assembled from the dialect's version and the request's operation
and key facts; the suggestion layer renders no SQL and reads no database.
"""

from __future__ import annotations

from typing import Optional

from rhosocial.activerecord.backend.suggestion import (
    DMLOperation,
    DMLReturningRequest,
    DMLReturningSuggestion,
    FollowUpKeySource,
    FollowUpTiming,
    ObjectKind,
    ReturningColumns,
    ReturningConsistency,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
    ReturningValueType,
    follow_up_read,
)

__all__ = ["FirebirdDMLReturningSuggestionMixin"]

#: INSERT/UPDATE/DELETE ... RETURNING first appears in Firebird 3.0.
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
    """The RETURNING result-set plan, shared by INSERT, UPDATE and DELETE.

    A single write returns one row (``SINGLE``). When the caller needs rows for
    a bulk write, the backend executes one statement per row, so the read-back
    is per row (``PER_ROW``); a true multi-row statement is never assumed.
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


def _follow_up(key_source: FollowUpKeySource, timing: FollowUpTiming) -> DMLReturningSuggestion:
    """Read the affected row back with a recipe the caller can execute.

    An after-write read only needs the same session to see the write; a
    before-write read must share the explicit transaction so the row is still
    there when it is read.
    """
    consistency = (
        ReturningConsistency.SAME_TRANSACTION
        if timing is FollowUpTiming.BEFORE_WRITE
        else ReturningConsistency.SAME_SESSION
    )
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.FOLLOW_UP,
        result=ReturningResult.ROW,
        columns=ReturningColumns.ANY,
        value_type=ReturningValueType.ANY,
        scope=ReturningScope.SINGLE,
        consistency=consistency,
        follow_up=follow_up_read(key_source, timing=timing, consistency=consistency),
    )


def _insert_follow_up_key(request: DMLReturningRequest) -> Optional[FollowUpKeySource]:
    """Which key identifies a just-inserted row; natural keys need the model."""
    if request.caller_key:
        return FollowUpKeySource.PRIMARY_KEY
    if request.natural_key:
        return FollowUpKeySource.NATURAL_KEY
    return None


class FirebirdDMLReturningSuggestionMixin:
    """Firebird's write-return plan: RETURNING on 3.0+, follow-up otherwise."""

    def suggest_dml_returning(self, request: DMLReturningRequest) -> DMLReturningSuggestion:
        """Answer how the caller obtains the affected row."""
        if request.object_kind is ObjectKind.VIEW:
            return _not_writable()

        if self.version_at_least(RETURNING_VERSION_FLOOR):
            return _returning(request.bulk)

        if request.operation is DMLOperation.INSERT:
            key_source = _insert_follow_up_key(request)
            if key_source is None:
                return _no_return()
            return _follow_up(key_source, FollowUpTiming.AFTER_WRITE)

        key_source = (
            FollowUpKeySource.PRIMARY_KEY
            if request.caller_key
            else FollowUpKeySource.WRITE_PREDICATE
        )
        if request.operation is DMLOperation.UPDATE:
            return _follow_up(key_source, FollowUpTiming.AFTER_WRITE)

        # DELETE (the remaining operation) must be read before the write.
        return _follow_up(key_source, FollowUpTiming.BEFORE_WRITE)
