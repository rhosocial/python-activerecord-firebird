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
and key facts; the suggestion layer renders no SQL and reads no database. Every
answer reports the six request facts (``object_kind``, ``primary_key``,
``natural_key``, ``caller_key``, ``bulk``, ``operation``) as honoured or
refused; an answer with no mechanism also carries its ``reason`` and any
``alternatives``.
"""

from __future__ import annotations

from typing import Optional

from rhosocial.activerecord.backend.suggestion import (
    DMLOperation,
    DMLReturningRequest,
    DMLReturningSuggestion,
    FollowUpKeySource,
    FollowUpLock,
    FollowUpTiming,
    ObjectKind,
    ReturningColumns,
    ReturningConsistency,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
    ReturningValueType,
    follow_up_read,
    suggestion_property_reports,
)

__all__ = ["FirebirdDMLReturningSuggestionMixin"]

#: INSERT/UPDATE/DELETE ... RETURNING first appears in Firebird 3.0.
RETURNING_VERSION_FLOOR = (3, 0, 0)

#: The request facts every answer reports on, in request order.
REQUESTED = (
    "object_kind",
    "primary_key",
    "natural_key",
    "caller_key",
    "bulk",
    "operation",
)


def _reports(honoured, reasons=None):
    """One report per request fact; only ``REQUESTED`` is ever reported."""
    return suggestion_property_reports(REQUESTED, honoured, reasons)


def _not_writable() -> DMLReturningSuggestion:
    """A view is refused outright, with no mechanism attached."""
    reason = "a view is not writable, so no write can hand its row back."
    reasons = {
        "object_kind": "the requested object is a view, and this dialect does not write views.",
    }
    reasons.update(
        {
            name: "not consulted: the view is refused before a mechanism is chosen."
            for name in REQUESTED[1:]
        }
    )
    return DMLReturningSuggestion(
        writable=False,
        mechanism=ReturningMechanism.NONE,
        result=ReturningResult.NONE,
        columns=ReturningColumns.NONE,
        value_type=ReturningValueType.NONE,
        scope=ReturningScope.NONE,
        consistency=ReturningConsistency.NONE,
        alternatives=("write the row through the view's base table",),
        reason=reason,
        property_reports=_reports((), reasons),
    )


def _no_return() -> DMLReturningSuggestion:
    """A writable table with nothing the caller can use to read it back."""
    reason = (
        "Firebird before 3.0 has no RETURNING, and an INSERT cannot be read "
        "back without a caller-supplied or natural key."
    )
    reasons = {
        "primary_key": "the primary-key shape alone does not identify the inserted row.",
        "natural_key": "no natural key was supplied to re-read the inserted row.",
        "caller_key": "no caller-supplied key was supplied to re-read the inserted row.",
        "bulk": "a follow-up read is defined for one row, so a bulk request has no mechanism.",
    }
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.NONE,
        result=ReturningResult.NONE,
        columns=ReturningColumns.NONE,
        value_type=ReturningValueType.NONE,
        scope=ReturningScope.NONE,
        consistency=ReturningConsistency.NONE,
        alternatives=(
            "supply caller_key=True or natural_key=True",
            "use a Firebird 3.0+ server whose RETURNING clause returns the row",
        ),
        reason=reason,
        property_reports=_reports(("object_kind", "operation"), reasons),
    )


def _returning(bulk: bool) -> DMLReturningSuggestion:
    """The RETURNING result-set plan, shared by INSERT, UPDATE and DELETE.

    A single write returns one row (``SINGLE``). When the caller needs rows for
    a bulk write, the backend executes one statement per row, so the read-back
    is per row (``PER_ROW``); a true multi-row statement is never assumed.
    RETURNING returns the whole row without a key, so every request fact is
    honoured.

    The multi-row assumption holds for INSERT (the backend loops its rows) but
    not for DELETE: the delete path emits one statement over an ``IN``
    predicate, and before Firebird 5 that statement rejects ``RETURNING`` when
    it affects more than one row ("multiple rows in singleton select"). The
    caller therefore asks for this plan only for the writes whose shape it
    covers.
    """
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.RETURNING,
        result=ReturningResult.ROW,
        columns=ReturningColumns.ANY,
        value_type=ReturningValueType.ANY,
        scope=ReturningScope.PER_ROW if bulk else ReturningScope.SINGLE,
        consistency=ReturningConsistency.NONE,
        property_reports=_reports(REQUESTED),
    )


def _follow_up(
    key_source: FollowUpKeySource,
    timing: FollowUpTiming,
    request: DMLReturningRequest,
    *,
    lock: FollowUpLock = FollowUpLock.NONE,
) -> DMLReturningSuggestion:
    """Read the affected row back with a recipe the caller can execute.

    A follow-up read always shares the write's transaction: the row it reads
    exists only inside that transaction, before the write for a DELETE, and
    may still be uncommitted after it for an INSERT or UPDATE. A before-write
    read additionally takes a row lock, because between the read and the delete
    another transaction could otherwise replace the row; the after-write reads
    need none, since the write itself holds the row until commit. A follow-up
    read is defined for one row, so a bulk request keeps single-row scope; a
    natural key an operation ignores is reported as not honoured rather than
    silently dropped.
    """
    consistency = ReturningConsistency.SAME_TRANSACTION
    honoured = ["object_kind", "primary_key", "operation", "caller_key"]
    reasons = {}
    if request.bulk:
        reasons["bulk"] = "a follow-up read is single-row, so a bulk request keeps that scope."
    else:
        honoured.append("bulk")
    if key_source is FollowUpKeySource.NATURAL_KEY or not request.natural_key:
        honoured.append("natural_key")
    else:
        reasons["natural_key"] = (
            "this operation re-reads by the write predicate, not the declared natural key."
        )
    return DMLReturningSuggestion(
        writable=True,
        mechanism=ReturningMechanism.FOLLOW_UP,
        result=ReturningResult.ROW,
        columns=ReturningColumns.ANY,
        value_type=ReturningValueType.ANY,
        scope=ReturningScope.SINGLE,
        consistency=consistency,
        follow_up=follow_up_read(key_source, timing=timing, consistency=consistency, lock=lock),
        property_reports=_reports(honoured, reasons),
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

        if request.operation is DMLOperation.DELETE:
            key_source = (
                FollowUpKeySource.PRIMARY_KEY
                if request.caller_key
                else FollowUpKeySource.WRITE_PREDICATE
            )
            if self.version_at_least(RETURNING_VERSION_FLOOR) and (
                not request.bulk or self.version_at_least((5, 0, 0))
            ):
                # A single DELETE returns the row on every RETURNING version.
                # A bulk DELETE is one statement over an IN predicate, and
                # Firebird 3/4 reject RETURNING when it affects several rows.
                return _returning(request.bulk)
            return _follow_up(
                key_source, FollowUpTiming.BEFORE_WRITE, request, lock=FollowUpLock.ROW
            )

        if self.version_at_least(RETURNING_VERSION_FLOOR):
            return _returning(request.bulk)

        if request.operation is DMLOperation.INSERT:
            key_source = _insert_follow_up_key(request)
            if key_source is None:
                return _no_return()
            return _follow_up(key_source, FollowUpTiming.AFTER_WRITE, request)

        key_source = (
            FollowUpKeySource.PRIMARY_KEY
            if request.caller_key
            else FollowUpKeySource.WRITE_PREDICATE
        )
        return _follow_up(key_source, FollowUpTiming.AFTER_WRITE, request)
