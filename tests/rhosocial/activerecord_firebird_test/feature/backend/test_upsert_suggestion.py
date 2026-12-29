# tests/rhosocial/activerecord_firebird_test/feature/backend/test_upsert_suggestion.py
"""Firebird's upsert answer: the clause is absent, the statement is the route.

The whole file is database-free: it constructs the dialect only. A refusal is a
value here, so every case asserts the returned ``UpsertSuggestion`` -- none may
raise ``UnsupportedFeatureError``.
"""

import pytest

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect
from rhosocial.activerecord.backend.suggestion import (
    ConflictAction,
    ObjectKind,
    SuggestionAnswerStatus,
    UpsertFallback,
    UpsertRequest,
    UpsertSuggestion,
    UpsertSuggestionSupport,
)


@pytest.fixture
def dialect():
    """A Firebird dialect; the answer does not depend on the version."""
    return FirebirdDialect((4, 0, 0))


def test_the_dialect_implements_the_upsert_protocol(dialect):
    assert isinstance(dialect, UpsertSuggestionSupport)


def test_a_table_do_nothing_is_refused_with_the_statement_route(dialect):
    answer = dialect.suggest_upsert(UpsertRequest(action=ConflictAction.DO_NOTHING))

    assert isinstance(answer, UpsertSuggestion)
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.alternatives == (UpsertFallback.OTHER_STATEMENT,)
    assert "UPDATE OR INSERT" in answer.reason
    assert answer.mechanism is None
    assert answer.target_mode is None


def test_a_table_do_update_is_refused_the_same_way(dialect):
    answer = dialect.suggest_upsert(
        UpsertRequest(
            action=ConflictAction.DO_UPDATE,
            target=("id",),
            update_columns=("name",),
            guarded_update=True,
        )
    )

    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.alternatives == (UpsertFallback.OTHER_STATEMENT,)
    assert "UPDATE OR INSERT" in answer.reason
    assert answer.mechanism is None


def test_a_bulk_table_request_is_refused_rather_than_raised(dialect):
    answer = dialect.suggest_upsert(
        UpsertRequest(action=ConflictAction.DO_UPDATE, update_columns=("name",), bulk=True)
    )

    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.alternatives == (UpsertFallback.OTHER_STATEMENT,)


def test_a_view_is_refused_as_not_writable(dialect):
    answer = dialect.suggest_upsert(
        UpsertRequest(action=ConflictAction.DO_NOTHING, object_kind=ObjectKind.VIEW)
    )

    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.alternatives == (UpsertFallback.WRITABLE_OBJECT,)
    assert "view" in answer.reason
    assert answer.mechanism is None
