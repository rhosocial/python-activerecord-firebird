# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/dialect/test_dml_returning_suggestion.py
"""Firebird DML-returning suggestion tests.

The suggestion answers *how* an INSERT hands the new row or identity back. It
does not render SQL: Firebird 3.0+ returns rows through ``RETURNING``; older
versions can only read back by a unique key inside the same transaction.
"""

import pytest

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect
from rhosocial.activerecord.backend.suggestion import (
    DMLReturningRequest,
    DMLReturningSuggestion,
    DMLReturningSuggestionSupport,
    ObjectKind,
    PrimaryKeyShape,
    ReturningColumns,
    ReturningConsistency,
    ReturningMechanism,
    ReturningResult,
    ReturningScope,
    ReturningValueType,
)

pytestmark = [pytest.mark.feature, pytest.mark.backend]

SUGGESTION_MODULE = (
    "rhosocial.activerecord.backend.impl.firebird.suggestion.dml_returning_suggestion"
)

INTEGER_KEY = PrimaryKeyShape(columns=("id",), integer=True, database_generated=True)
STRING_KEY = PrimaryKeyShape(columns=("code",), integer=False, database_generated=False)
COMPOSITE_KEY = PrimaryKeyShape(
    columns=("tenant_id", "code"), integer=False, database_generated=False
)


@pytest.fixture
def fb3_dialect():
    return FirebirdDialect(version=(3, 0, 0))


@pytest.fixture
def fb25_dialect():
    return FirebirdDialect(version=(2, 5, 0))


def _request(
    *,
    object_kind=ObjectKind.TABLE,
    primary_key=None,
    natural_key=False,
    caller_key=False,
    bulk=False,
):
    return DMLReturningRequest(
        object_kind=object_kind,
        primary_key=primary_key,
        natural_key=natural_key,
        caller_key=caller_key,
        bulk=bulk,
    )


def _assert_none(result, *, writable):
    assert result.writable is writable
    assert result.mechanism is ReturningMechanism.NONE
    assert result.result is ReturningResult.NONE
    assert result.columns is ReturningColumns.NONE
    assert result.value_type is ReturningValueType.NONE
    assert result.scope is ReturningScope.NONE
    assert result.consistency is ReturningConsistency.NONE


def _assert_returning(result):
    assert result.writable is True
    assert result.mechanism is ReturningMechanism.RETURNING
    assert result.result is ReturningResult.ROW
    assert result.columns is ReturningColumns.ANY
    assert result.value_type is ReturningValueType.ANY
    assert result.scope is ReturningScope.SINGLE
    assert result.consistency is ReturningConsistency.NONE


def _assert_follow_up(result):
    assert result.writable is True
    assert result.mechanism is ReturningMechanism.FOLLOW_UP
    assert result.result is ReturningResult.ROW
    assert result.columns is ReturningColumns.ANY
    assert result.value_type is ReturningValueType.ANY
    assert result.scope is ReturningScope.SINGLE
    assert result.consistency is ReturningConsistency.SAME_TRANSACTION


class TestProtocolConformance:
    def test_dialect_implements_support(self, fb3_dialect, fb25_dialect):
        assert isinstance(fb3_dialect, DMLReturningSuggestionSupport)
        assert isinstance(fb25_dialect, DMLReturningSuggestionSupport)

    def test_return_kind_is_the_shared_value(self, fb3_dialect):
        result = fb3_dialect.suggest_dml_returning(_request())
        assert isinstance(result, DMLReturningSuggestion)

    def test_method_lives_in_backend_suggestion_namespace(self, fb3_dialect):
        assert fb3_dialect.suggest_dml_returning.__module__ == SUGGESTION_MODULE


class TestViewsAreNeverWritable:
    @pytest.mark.parametrize("version", [(3, 0, 0), (2, 5, 0), (5, 0, 0)])
    def test_view_is_refused(self, version):
        dialect = FirebirdDialect(version=version)
        result = dialect.suggest_dml_returning(_request(object_kind=ObjectKind.VIEW))
        _assert_none(result, writable=False)

    def test_view_with_key_is_still_refused(self, fb3_dialect):
        result = fb3_dialect.suggest_dml_returning(
            _request(object_kind=ObjectKind.VIEW, natural_key=True, caller_key=True)
        )
        _assert_none(result, writable=False)


class TestFirebird3Returning:
    @pytest.mark.parametrize("primary_key", [None, INTEGER_KEY, STRING_KEY, COMPOSITE_KEY])
    def test_table_uses_returning(self, fb3_dialect, primary_key):
        result = fb3_dialect.suggest_dml_returning(_request(primary_key=primary_key))
        _assert_returning(result)
        # A key does not change the answer: RETURNING wins over any follow-up.
        assert result.mechanism is not ReturningMechanism.FOLLOW_UP

    def test_single_row_scope(self, fb3_dialect):
        result = fb3_dialect.suggest_dml_returning(_request(bulk=False))
        assert result.scope is ReturningScope.SINGLE

    def test_bulk_stays_single_row(self, fb3_dialect):
        """No per-row guarantee is established for multi-row RETURNING."""
        result = fb3_dialect.suggest_dml_returning(_request(bulk=True))
        _assert_returning(result)
        assert result.scope is not ReturningScope.PER_ROW

    def test_version_floor_is_three_zero(self, fb3_dialect):
        assert fb3_dialect.version_at_least((3, 0, 0)) is True

    def test_newer_version_also_returns(self):
        dialect = FirebirdDialect(version=(5, 0, 0))
        _assert_returning(dialect.suggest_dml_returning(_request()))


class TestPreFirebird3FollowUp:
    @pytest.mark.parametrize(
        "primary_key", [None, INTEGER_KEY, STRING_KEY, COMPOSITE_KEY]
    )
    def test_natural_key_follows_up(self, fb25_dialect, primary_key):
        result = fb25_dialect.suggest_dml_returning(
            _request(primary_key=primary_key, natural_key=True)
        )
        _assert_follow_up(result)

    def test_caller_key_follows_up(self, fb25_dialect):
        result = fb25_dialect.suggest_dml_returning(_request(caller_key=True))
        _assert_follow_up(result)

    def test_bulk_follow_up_is_single(self, fb25_dialect):
        result = fb25_dialect.suggest_dml_returning(_request(natural_key=True, bulk=True))
        _assert_follow_up(result)
        assert result.scope is ReturningScope.SINGLE

    @pytest.mark.parametrize("primary_key", [None, INTEGER_KEY, STRING_KEY, COMPOSITE_KEY])
    def test_no_key_has_no_mechanism(self, fb25_dialect, primary_key):
        result = fb25_dialect.suggest_dml_returning(_request(primary_key=primary_key))
        _assert_none(result, writable=True)

    def test_no_key_bulk_has_no_mechanism(self, fb25_dialect):
        result = fb25_dialect.suggest_dml_returning(_request(bulk=True))
        _assert_none(result, writable=True)
