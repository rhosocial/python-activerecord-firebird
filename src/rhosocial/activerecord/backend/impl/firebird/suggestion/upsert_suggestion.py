# src/rhosocial/activerecord/backend/impl/firebird/suggestion/upsert_suggestion.py
"""Firebird's upsert answer.

Firebird has no INSERT conflict clause: neither ``ON CONFLICT`` nor ``ON
DUPLICATE KEY`` exists. The conflict-aware write it does have is ``UPDATE OR
INSERT``, which is a separate statement run inside one transaction rather than a
clause appended to an INSERT. Every table request is therefore refused, and the
refusal points at that statement. A view is refused before the mechanism is even
considered, because this dialect does not assume a view is writable.

A refusal is a value, not an exception: ``suggest_upsert`` always returns an
``UpsertSuggestion`` and never raises ``UnsupportedFeatureError``. The model
layer raises from the value it receives, so the caller decides what a refusal
means for the operation it was attempting.
"""

from __future__ import annotations

from rhosocial.activerecord.backend.suggestion import (
    ObjectKind,
    SuggestionAnswerStatus,
    UpsertFallback,
    UpsertRequest,
    UpsertSuggestion,
)

__all__ = ["FirebirdUpsertSuggestionMixin"]

#: A view is not assumed writable, so a conflict clause has no table to act on.
_NOT_WRITABLE = UpsertSuggestion(
    status=SuggestionAnswerStatus.REFUSED,
    alternatives=(UpsertFallback.WRITABLE_OBJECT,),
    reason="a view is not assumed writable",
)

#: Every writable table gets the same refusal: the intent is a statement, not a clause.
_UPSERT_IS_A_STATEMENT = UpsertSuggestion(
    status=SuggestionAnswerStatus.REFUSED,
    alternatives=(UpsertFallback.OTHER_STATEMENT,),
    reason="upsert here is UPDATE OR INSERT, a separate statement, not an INSERT conflict clause",
)


class FirebirdUpsertSuggestionMixin:
    """Refuse the INSERT conflict clause and point at UPDATE OR INSERT."""

    def suggest_upsert(self, request: UpsertRequest) -> UpsertSuggestion:
        """Answer the upsert question; a refusal is the answer.

        The request's action, target, columns and guard do not change the
        answer: Firebird cannot answer any of them with a clause, so there is
        nothing a caller could ask that would make one satisfiable.
        """
        if request.object_kind is ObjectKind.VIEW:
            return _NOT_WRITABLE
        return _UPSERT_IS_A_STATEMENT
