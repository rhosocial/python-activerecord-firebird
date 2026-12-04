# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/dialect/test_dml_returning_suggestion.py
"""Firebird DML-returning suggestion tests.

The suggestion answers *how* a write hands the affected row or identity back. It
does not render SQL: Firebird 3.0+ returns rows through ``RETURNING`` for
INSERT, UPDATE and a single DELETE. A bulk DELETE is one statement over an
``IN`` predicate, and Firebird 3/4 reject ``RETURNING`` when it affects more
than one row, so those versions read the rows before the write instead. Older
versions can only read back with a follow-up statement whose timing depends on
the operation: after the write for INSERT/UPDATE, before it for DELETE. Every
follow-up answer carries the executable recipe (timing, key source, scope,
consistency, lock), never a bare promise.
"""

import pytest

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect
from rhosocial.activerecord.backend.suggestion import (
    DMLOperation,
    DMLReturningRequest,
    DMLReturningSuggestion,
    DMLReturningSuggestionSupport,
    FollowUpKeySource,
    FollowUpLock,
    FollowUpReadPlan,
    FollowUpTiming,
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
ALL_OPERATIONS = (DMLOperation.INSERT, DMLOperation.UPDATE, DMLOperation.DELETE)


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
    operation=DMLOperation.INSERT,
):
    return DMLReturningRequest(
        object_kind=object_kind,
        primary_key=primary_key,
        natural_key=natural_key,
        caller_key=caller_key,
        bulk=bulk,
        operation=operation,
    )


def _expected_lock(timing):
    """Only a before-write read must hold the row until the delete lands."""
    return FollowUpLock.ROW if timing is FollowUpTiming.BEFORE_WRITE else FollowUpLock.NONE


def _assert_none(result, *, writable):
    assert result.writable is writable
    assert result.mechanism is ReturningMechanism.NONE
    assert result.result is ReturningResult.NONE
    assert result.columns is ReturningColumns.NONE
    assert result.value_type is ReturningValueType.NONE
    assert result.scope is ReturningScope.NONE
    assert result.consistency is ReturningConsistency.NONE
    # Only FOLLOW_UP carries a recipe; NONE must not.
    assert result.follow_up is None


def _assert_returning(result, *, scope=ReturningScope.SINGLE):
    assert result.writable is True
    assert result.mechanism is ReturningMechanism.RETURNING
    assert result.result is ReturningResult.ROW
    assert result.columns is ReturningColumns.ANY
    assert result.value_type is ReturningValueType.ANY
    assert result.scope is scope
    assert result.consistency is ReturningConsistency.NONE
    # RETURNING is immediate: no follow-up recipe is attached.
    assert result.follow_up is None


def _assert_follow_up(result, *, key_source, timing):
    consistency = ReturningConsistency.SAME_TRANSACTION
    lock = _expected_lock(timing)
    assert result.writable is True
    assert result.mechanism is ReturningMechanism.FOLLOW_UP
    assert result.result is ReturningResult.ROW
    assert result.columns is ReturningColumns.ANY
    assert result.value_type is ReturningValueType.ANY
    assert result.scope is ReturningScope.SINGLE
    assert result.consistency is consistency

    plan = result.follow_up
    assert isinstance(plan, FollowUpReadPlan)
    assert plan.timing is timing
    assert plan.key_source is key_source
    assert plan.columns is ReturningColumns.ANY
    assert plan.scope is ReturningScope.SINGLE
    assert plan.consistency is consistency
    assert plan.lock is lock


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
    @pytest.mark.parametrize("operation", ALL_OPERATIONS)
    def test_view_is_refused(self, version, operation):
        dialect = FirebirdDialect(version=version)
        result = dialect.suggest_dml_returning(
            _request(object_kind=ObjectKind.VIEW, operation=operation)
        )
        _assert_none(result, writable=False)

    def test_view_with_keys_is_still_refused(self, fb3_dialect):
        result = fb3_dialect.suggest_dml_returning(
            _request(
                object_kind=ObjectKind.VIEW,
                operation=DMLOperation.DELETE,
                natural_key=True,
                caller_key=True,
            )
        )
        _assert_none(result, writable=False)


class TestFirebird3Returning:
    @pytest.mark.parametrize("operation", ALL_OPERATIONS)
    @pytest.mark.parametrize("primary_key", [None, INTEGER_KEY, STRING_KEY, COMPOSITE_KEY])
    def test_every_operation_uses_returning(self, fb3_dialect, operation, primary_key):
        result = fb3_dialect.suggest_dml_returning(
            _request(operation=operation, primary_key=primary_key)
        )
        _assert_returning(result)
        # A key does not change the answer: RETURNING wins over any follow-up.
        assert result.mechanism is not ReturningMechanism.FOLLOW_UP

    @pytest.mark.parametrize("operation", ALL_OPERATIONS)
    def test_single_row_scope(self, fb3_dialect, operation):
        result = fb3_dialect.suggest_dml_returning(_request(operation=operation, bulk=False))
        assert result.scope is ReturningScope.SINGLE

    @pytest.mark.parametrize("operation", (DMLOperation.INSERT, DMLOperation.UPDATE))
    def test_bulk_is_per_row(self, fb3_dialect, operation):
        """The backend writes one statement per row when rows are requested.

        DELETE is excluded: the delete path is one statement over an IN
        predicate, which Firebird 3/4 cannot pair with RETURNING.
        """
        result = fb3_dialect.suggest_dml_returning(_request(operation=operation, bulk=True))
        _assert_returning(result, scope=ReturningScope.PER_ROW)

    def test_version_floor_is_three_zero(self, fb3_dialect):
        assert fb3_dialect.version_at_least((3, 0, 0)) is True

    @pytest.mark.parametrize("operation", ALL_OPERATIONS)
    def test_newer_version_also_returns(self, operation):
        dialect = FirebirdDialect(version=(5, 0, 0))
        _assert_returning(dialect.suggest_dml_returning(_request(operation=operation)))


class TestPreFirebird3InsertFollowUp:
    @pytest.mark.parametrize("primary_key", [None, INTEGER_KEY, STRING_KEY, COMPOSITE_KEY])
    def test_caller_key_reads_after_write_by_primary_key(self, fb25_dialect, primary_key):
        result = fb25_dialect.suggest_dml_returning(
            _request(operation=DMLOperation.INSERT, primary_key=primary_key, caller_key=True)
        )
        _assert_follow_up(
            result,
            key_source=FollowUpKeySource.PRIMARY_KEY,
            timing=FollowUpTiming.AFTER_WRITE,
        )

    def test_caller_key_wins_over_natural_key(self, fb25_dialect):
        result = fb25_dialect.suggest_dml_returning(
            _request(operation=DMLOperation.INSERT, natural_key=True, caller_key=True)
        )
        _assert_follow_up(
            result,
            key_source=FollowUpKeySource.PRIMARY_KEY,
            timing=FollowUpTiming.AFTER_WRITE,
        )

    def test_natural_key_reads_after_write_by_natural_key(self, fb25_dialect):
        result = fb25_dialect.suggest_dml_returning(
            _request(operation=DMLOperation.INSERT, natural_key=True)
        )
        _assert_follow_up(
            result,
            key_source=FollowUpKeySource.NATURAL_KEY,
            timing=FollowUpTiming.AFTER_WRITE,
        )

    @pytest.mark.parametrize("primary_key", [None, INTEGER_KEY, STRING_KEY, COMPOSITE_KEY])
    def test_no_key_has_no_mechanism(self, fb25_dialect, primary_key):
        result = fb25_dialect.suggest_dml_returning(
            _request(operation=DMLOperation.INSERT, primary_key=primary_key)
        )
        _assert_none(result, writable=True)

    def test_bulk_follow_up_is_single(self, fb25_dialect):
        result = fb25_dialect.suggest_dml_returning(
            _request(operation=DMLOperation.INSERT, natural_key=True, bulk=True)
        )
        _assert_follow_up(
            result,
            key_source=FollowUpKeySource.NATURAL_KEY,
            timing=FollowUpTiming.AFTER_WRITE,
        )
        assert result.scope is ReturningScope.SINGLE

    def test_bulk_without_key_has_no_mechanism(self, fb25_dialect):
        result = fb25_dialect.suggest_dml_returning(
            _request(operation=DMLOperation.INSERT, bulk=True)
        )
        _assert_none(result, writable=True)


class TestPreFirebird3UpdateFollowUp:
    def test_caller_key_reads_after_write_by_primary_key(self, fb25_dialect):
        result = fb25_dialect.suggest_dml_returning(
            _request(operation=DMLOperation.UPDATE, caller_key=True)
        )
        _assert_follow_up(
            result,
            key_source=FollowUpKeySource.PRIMARY_KEY,
            timing=FollowUpTiming.AFTER_WRITE,
        )

    def test_no_caller_key_reads_after_write_by_predicate(self, fb25_dialect):
        result = fb25_dialect.suggest_dml_returning(_request(operation=DMLOperation.UPDATE))
        _assert_follow_up(
            result,
            key_source=FollowUpKeySource.WRITE_PREDICATE,
            timing=FollowUpTiming.AFTER_WRITE,
        )

    def test_natural_key_does_not_choose_the_read_key(self, fb25_dialect):
        """UPDATE re-reads by the write predicate, not by a natural key."""
        result = fb25_dialect.suggest_dml_returning(
            _request(operation=DMLOperation.UPDATE, natural_key=True)
        )
        _assert_follow_up(
            result,
            key_source=FollowUpKeySource.WRITE_PREDICATE,
            timing=FollowUpTiming.AFTER_WRITE,
        )

    def test_bulk_follow_up_is_single(self, fb25_dialect):
        result = fb25_dialect.suggest_dml_returning(
            _request(operation=DMLOperation.UPDATE, caller_key=True, bulk=True)
        )
        _assert_follow_up(
            result,
            key_source=FollowUpKeySource.PRIMARY_KEY,
            timing=FollowUpTiming.AFTER_WRITE,
        )
        assert result.scope is ReturningScope.SINGLE


class TestBulkedDeleteAcrossVersions:
    """A multi-row DELETE cannot use RETURNING before Firebird 5."""

    @pytest.mark.parametrize("version", [(3, 0, 0), (4, 0, 0)])
    def test_bulk_delete_reads_before_the_write(self, version):
        dialect = FirebirdDialect(version=version)
        result = dialect.suggest_dml_returning(
            _request(
                operation=DMLOperation.DELETE,
                caller_key=True,
                bulk=True,
            )
        )
        _assert_follow_up(
            result,
            key_source=FollowUpKeySource.PRIMARY_KEY,
            timing=FollowUpTiming.BEFORE_WRITE,
        )

    @pytest.mark.parametrize("version", [(3, 0, 0), (4, 0, 0)])
    def test_a_single_delete_still_returns(self, version):
        dialect = FirebirdDialect(version=version)
        result = dialect.suggest_dml_returning(_request(operation=DMLOperation.DELETE))
        _assert_returning(result)

    def test_firebird5_bulk_delete_returns_every_row(self):
        dialect = FirebirdDialect(version=(5, 0, 0))
        result = dialect.suggest_dml_returning(
            _request(operation=DMLOperation.DELETE, caller_key=True, bulk=True)
        )
        _assert_returning(result, scope=ReturningScope.PER_ROW)


class TestPreFirebird3DeleteFollowUp:
    def test_caller_key_reads_before_write_by_primary_key(self, fb25_dialect):
        result = fb25_dialect.suggest_dml_returning(
            _request(operation=DMLOperation.DELETE, caller_key=True)
        )
        _assert_follow_up(
            result,
            key_source=FollowUpKeySource.PRIMARY_KEY,
            timing=FollowUpTiming.BEFORE_WRITE,
        )

    def test_no_caller_key_reads_before_write_by_predicate(self, fb25_dialect):
        result = fb25_dialect.suggest_dml_returning(_request(operation=DMLOperation.DELETE))
        _assert_follow_up(
            result,
            key_source=FollowUpKeySource.WRITE_PREDICATE,
            timing=FollowUpTiming.BEFORE_WRITE,
        )

    def test_natural_key_does_not_choose_the_read_key(self, fb25_dialect):
        """DELETE re-reads by the write predicate, not by a natural key."""
        result = fb25_dialect.suggest_dml_returning(
            _request(operation=DMLOperation.DELETE, natural_key=True)
        )
        _assert_follow_up(
            result,
            key_source=FollowUpKeySource.WRITE_PREDICATE,
            timing=FollowUpTiming.BEFORE_WRITE,
        )

    def test_bulk_follow_up_is_single(self, fb25_dialect):
        result = fb25_dialect.suggest_dml_returning(
            _request(operation=DMLOperation.DELETE, caller_key=True, bulk=True)
        )
        _assert_follow_up(
            result,
            key_source=FollowUpKeySource.PRIMARY_KEY,
            timing=FollowUpTiming.BEFORE_WRITE,
        )
        assert result.scope is ReturningScope.SINGLE


class TestFollowUpLockContract:
    """A follow-up read shares the write's transaction, and locks only the
    pre-read.

    A read after the write sees the row because the write and the read share
    one transaction; the write itself already holds the row, so no extra lock
    is asked for. A DELETE reads *before* the write, so between the read and
    the delete another transaction could replace the row: that read must take
    a row lock, and Firebird's only lock clause is ``WITH LOCK``.
    """

    @pytest.mark.parametrize("operation", (DMLOperation.INSERT, DMLOperation.UPDATE))
    def test_after_write_read_takes_no_lock(self, fb25_dialect, operation):
        result = fb25_dialect.suggest_dml_returning(
            _request(operation=operation, natural_key=True, caller_key=True)
        )
        assert result.consistency is ReturningConsistency.SAME_TRANSACTION
        assert result.follow_up.lock is FollowUpLock.NONE

    def test_delete_pre_read_takes_a_row_lock(self, fb25_dialect):
        result = fb25_dialect.suggest_dml_returning(
            _request(operation=DMLOperation.DELETE, caller_key=True)
        )
        assert result.consistency is ReturningConsistency.SAME_TRANSACTION
        assert result.follow_up.lock is FollowUpLock.ROW

    @pytest.mark.parametrize("version", [(3, 0, 0), (4, 0, 0)])
    def test_bulk_delete_pre_read_takes_a_row_lock(self, version):
        dialect = FirebirdDialect(version)
        result = dialect.suggest_dml_returning(
            _request(operation=DMLOperation.DELETE, caller_key=True, bulk=True)
        )
        assert result.consistency is ReturningConsistency.SAME_TRANSACTION
        assert result.follow_up.lock is FollowUpLock.ROW

    def test_same_session_is_not_offered(self):
        """``SAME_SESSION`` is gone from the shared vocabulary.

        A follow-up read that cannot share the write's transaction is not a
        usable plan at all: the row it reads may never be visible, and the
        suggestion type refuses the combination. Requiring the plan to carry
        ``SAME_TRANSACTION`` is what keeps the recipe executable.
        """
        assert not hasattr(ReturningConsistency, "SAME_SESSION")


class TestFollowUpRecipeInvariant:
    @pytest.mark.parametrize("version", [(2, 5, 0), (3, 0, 0)])
    @pytest.mark.parametrize("operation", ALL_OPERATIONS)
    def test_only_follow_up_carries_a_plan(self, version, operation):
        dialect = FirebirdDialect(version=version)
        result = dialect.suggest_dml_returning(
            _request(operation=operation, natural_key=True, caller_key=True)
        )
        if result.mechanism is ReturningMechanism.FOLLOW_UP:
            assert result.follow_up is not None
        else:
            assert result.follow_up is None


class TestRequestReports:
    """Every answer reports the six request facts it was asked with.

    A report exists for each of ``object_kind``, ``primary_key``,
    ``natural_key``, ``caller_key``, ``bulk`` and ``operation``, in request
    order. An answer with no mechanism also carries its reason and the
    alternatives the caller can take.
    """

    PROPERTIES = (
        "object_kind",
        "primary_key",
        "natural_key",
        "caller_key",
        "bulk",
        "operation",
    )

    @staticmethod
    def _report(result, name):
        return next(report for report in result.property_reports if report.name == name)

    @pytest.mark.parametrize("version", [(2, 5, 0), (3, 0, 0)])
    @pytest.mark.parametrize("object_kind", [ObjectKind.TABLE, ObjectKind.VIEW])
    @pytest.mark.parametrize("operation", ALL_OPERATIONS)
    def test_every_answer_covers_the_six_request_facts(
        self, version, object_kind, operation
    ):
        dialect = FirebirdDialect(version=version)
        result = dialect.suggest_dml_returning(
            _request(
                object_kind=object_kind,
                operation=operation,
                primary_key=INTEGER_KEY,
                natural_key=True,
                caller_key=True,
                bulk=True,
            )
        )
        assert [report.name for report in result.property_reports] == list(
            self.PROPERTIES
        )
        assert all(isinstance(report.reason, str) for report in result.property_reports)

    def test_state_separates_valued_from_absent(self, fb3_dialect, fb25_dialect):
        assert fb3_dialect.suggest_dml_returning(_request()).state == "valued"
        assert (
            fb25_dialect.suggest_dml_returning(
                _request(operation=DMLOperation.INSERT, natural_key=True)
            ).state
            == "valued"
        )
        assert fb25_dialect.suggest_dml_returning(_request()).state == "absent"
        assert (
            fb3_dialect.suggest_dml_returning(
                _request(object_kind=ObjectKind.VIEW)
            ).state
            == "absent"
        )

    @pytest.mark.parametrize("operation", (DMLOperation.INSERT, DMLOperation.UPDATE))
    def test_returning_honours_every_request_fact(self, fb3_dialect, operation):
        """RETURNING returns the whole row, so nothing in the request is refused.

        A bulk DELETE is not part of this claim: Firebird 3/4 answer it with a
        before-write read, where the bulk scope is reported as not honoured.
        """
        """RETURNING returns the whole row, so nothing in the request is refused."""
        result = fb3_dialect.suggest_dml_returning(
            _request(operation=operation, bulk=True, natural_key=True, caller_key=True)
        )
        assert all(report.honoured is True for report in result.property_reports)
        assert all(not report.reason for report in result.property_reports)
        assert result.reason == ""
        assert result.alternatives == ()

    def test_view_refusal_is_explained(self, fb3_dialect):
        result = fb3_dialect.suggest_dml_returning(
            _request(object_kind=ObjectKind.VIEW)
        )
        assert result.reason
        assert result.alternatives
        assert self._report(result, "object_kind").honoured is False
        assert all(
            report.honoured is False
            for report in result.property_reports
            if report.name != "object_kind"
        )

    def test_no_return_is_explained(self, fb25_dialect):
        """Pre-3.0 INSERT with no usable key names what the caller can do."""
        result = fb25_dialect.suggest_dml_returning(_request())
        assert result.mechanism is ReturningMechanism.NONE
        assert result.state == "absent"
        assert result.reason
        assert result.alternatives
        refused = {
            report.name for report in result.property_reports if not report.honoured
        }
        assert refused == {"primary_key", "natural_key", "caller_key", "bulk"}
        assert all(self._report(result, name).reason for name in refused)

    def test_follow_up_reports_bulk_and_ignored_natural_key(self, fb25_dialect):
        """A bulk UPDATE re-reads one row by the predicate, ignoring a natural key."""
        result = fb25_dialect.suggest_dml_returning(
            _request(operation=DMLOperation.UPDATE, natural_key=True, bulk=True)
        )
        assert self._report(result, "bulk").honoured is False
        assert self._report(result, "natural_key").honoured is False
        assert self._report(result, "natural_key").reason
        assert self._report(result, "object_kind").honoured is True
        assert self._report(result, "operation").honoured is True
