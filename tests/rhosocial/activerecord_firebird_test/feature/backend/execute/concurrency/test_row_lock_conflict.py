# tests/rhosocial/activerecord_firebird_test/feature/backend/execute/concurrency/test_row_lock_conflict.py
"""Live ``WITH LOCK`` conflicts: a real lock, not a missing row.

The rendering tests pin that ``.for_update()`` emits ``WITH LOCK``. Those are
offline facts about the SQL. This module pins the behaviour that follows from
them: two sessions asking for the same row cannot both hold it.

Firebird reports the conflict as ``deadlock`` with SQLCODE ``-913`` and
SQLSTATE ``40001`` on the versions measured here (3.0.14, 4.0.7, 5.0.4 and
6.0.0). The backend maps that SQLSTATE to :class:`DeadlockError`, which is also
a :class:`LockError`; the failure must never arrive as an empty result or as
:class:`RecordNotFound`, because either would tell the caller the row does not
exist when in fact it is held by another transaction.

The second session opens its transaction with the driver's ``NO WAIT``
transaction parameter buffer. ``SET TRANSACTION NO WAIT`` cannot be used here:
firebird-driver has already started a transaction by the time it prepares that
statement, and Firebird answers ``-901 invalid transaction handle``. The TPB is
Firebird's spelling of the same option, and it keeps the conflict immediate so
no test waits on another session's lock. Owner A is always rolled back in
``finally``.
"""

from typing import ClassVar

import pytest
from firebird.driver import TPB

from rhosocial.activerecord.backend.errors import DeadlockError, LockError, RecordNotFound
from rhosocial.activerecord.backend.impl.firebird.backend import FirebirdBackend
from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect
from rhosocial.activerecord.backend.suggestion import (
    DMLOperation,
    DMLReturningRequest,
    FollowUpKeySource,
    FollowUpLock,
    FollowUpTiming,
    ObjectKind,
    PrimaryKeyShape,
    ReturningMechanism,
)
from rhosocial.activerecord.base.field_proxy import FieldProxy
from rhosocial.activerecord.field import IntegerPKMixin
from rhosocial.activerecord.model import ActiveRecord

#: The table ``setup_test_table`` creates in this directory's database.
TABLE = "TEST_CRUD"

#: Measured on Firebird 3.0.14, 4.0.7, 5.0.4 and 6.0.0.
LOCK_CONFLICT_SQLCODE = -913
LOCK_CONFLICT_SQLSTATE = "40001"


class LockedRecord(IntegerPKMixin, ActiveRecord):
    """The subset of ``TEST_CRUD`` these cases address by primary key."""

    @classmethod
    def table_name(cls) -> str:
        return TABLE

    c: ClassVar[FieldProxy] = FieldProxy()

    name: str


@pytest.fixture
def locked_record_class(fb_backend, setup_test_table):
    """Configure a model on its own connection to the directory's database.

    The holder (``fb_backend``) and the contender (the model's backend) must be
    separate connections: a row lock held by one session cannot be observed by
    the same session.
    """
    LockedRecord.configure(fb_backend.config, FirebirdBackend)
    yield LockedRecord
    backend = LockedRecord.__backend__
    if backend is not None:
        backend.disconnect()


def _require_with_lock(backend):
    """Skip the live case with a readable reason below Firebird 3.0."""
    if backend.dialect.version_or_none is None:
        backend.introspect_and_adapt()
    if not backend.dialect.supports_for_update():
        version = ".".join(str(part) for part in backend.dialect.version)
        pytest.skip(
            f"Firebird {version} has no WITH LOCK row lock; " "the live conflict needs 3.0 or later"
        )


def _begin_without_wait(monkeypatch, backend):
    """Make the backend's next transaction a ``NO WAIT`` one.

    ``FirebirdTransactionManager._do_begin`` starts the driver's default
    transaction, which waits indefinitely on a held row. Patching that one
    hook keeps the manager's level/state bookkeeping intact while the real
    transaction gets the driver's no-wait TPB.
    """
    buffer = TPB(lock_timeout=0).get_buffer()
    connection = backend._connection
    monkeypatch.setattr(
        backend.transaction_manager,
        "_do_begin",
        lambda: connection.begin(buffer),
    )


def _lock_row(backend, row_id):
    """Read one row ``WITH LOCK`` through this backend's own connection."""
    dialect = backend.dialect
    table = dialect.format_table_reference(TABLE)
    id_column = dialect.format_identifier("id")
    name_column = dialect.format_identifier("name")
    return backend.execute(
        f"SELECT {id_column}, {name_column} FROM {table} " f"WHERE {id_column} = ? WITH LOCK",
        (row_id,),
        fetch=True,
    )


class TestForUpdateRendering:
    def test_query_for_update_renders_with_lock_not_for_update(self, locked_record_class):
        """``.for_update()`` itself emits the Firebird clause, not the standard one.

        A bare ``FOR UPDATE`` is not a lock on Firebird: an unfetched cursor
        holds nothing, and a fetched one does not block another transaction.
        The query API therefore has to replace the clause at its source, not
        merely pass ``WITH LOCK`` through a raw-SQL caller.
        """
        _require_with_lock(locked_record_class.backend())
        sql, params = locked_record_class.query().for_update().to_sql()
        assert "WITH LOCK" in sql
        assert "FOR UPDATE" not in sql
        assert params == ()


class TestWithLockConflict:
    def test_second_with_lock_is_a_deadlock_not_a_missing_row(
        self, fb_backend, setup_test_table, locked_record_class, monkeypatch
    ):
        """Two sessions cannot hold the same row; the loser gets a lock error.

        The row exists and the first reader holds it. An empty result or
        ``RecordNotFound`` would both be false statements about the row, so the
        backend must surface the server's deadlock instead.
        """
        _require_with_lock(fb_backend)
        contender = locked_record_class.backend()

        record = locked_record_class(name="lock-conflict")
        record.save()
        assert record.id is not None

        holder = fb_backend
        holder.begin_transaction()
        try:
            _lock_row(holder, record.id)
            _begin_without_wait(monkeypatch, contender)
            contender.begin_transaction()
            with pytest.raises((DeadlockError, LockError)) as info:
                _lock_row(contender, record.id)

            error = info.value
            assert isinstance(error, DeadlockError)
            assert not isinstance(error, RecordNotFound)
            assert error.sqlstate == LOCK_CONFLICT_SQLSTATE
            assert error.driver_code == LOCK_CONFLICT_SQLCODE
            assert error.transient is True
        finally:
            if contender.in_transaction:
                contender.rollback_transaction()
            holder.rollback_transaction()

        # A conflict is not a delete: the locked row is still readable.
        assert locked_record_class.find_one(record.id) is not None


class TestDeleteSnapshotLockConflict:
    def test_locked_pre_read_refuses_the_delete_without_a_snapshot(
        self, fb_backend, setup_test_table, locked_record_class, monkeypatch
    ):
        """A delete whose plan locks before writing fails at the pre-read.

        The plan is forced here: it is the shape Firebird needs before 3.0
        (``FOLLOW_UP``, ``BEFORE_WRITE``, ``lock=ROW``). Normally the dialect
        serves 3.0+ with ``RETURNING``, so the stub is what makes ActiveRecord
        execute the locked pre-read on every version under test.
        """
        _require_with_lock(fb_backend)
        contender = locked_record_class.backend()

        plan = FirebirdDialect((2, 5, 0)).suggest_dml_returning(
            DMLReturningRequest(
                object_kind=ObjectKind.TABLE,
                primary_key=PrimaryKeyShape(columns=("id",), integer=True, database_generated=True),
                natural_key=False,
                caller_key=True,
                bulk=False,
                operation=DMLOperation.DELETE,
            )
        )
        assert plan.mechanism is ReturningMechanism.FOLLOW_UP
        assert plan.follow_up.timing is FollowUpTiming.BEFORE_WRITE
        assert plan.follow_up.lock is FollowUpLock.ROW
        assert plan.follow_up.key_source is FollowUpKeySource.PRIMARY_KEY

        record = locked_record_class(name="lock-delete")
        record.save()
        assert record.id is not None
        loaded = locked_record_class.find_one(record.id)
        assert loaded is not None and not loaded.is_new_record

        # The dialect class is the stub target: the model may take a fresh
        # dialect instance, so an instance attribute would not reach the call.
        monkeypatch.setattr(
            type(contender.dialect),
            "suggest_dml_returning",
            lambda self, request: plan,
        )

        holder = fb_backend
        holder.begin_transaction()
        try:
            _lock_row(holder, record.id)
            _begin_without_wait(monkeypatch, contender)
            with pytest.raises((DeadlockError, LockError)) as info:
                loaded.delete(keep_snapshot=True)

            assert isinstance(info.value, DeadlockError)
            assert not isinstance(info.value, RecordNotFound)
            assert info.value.sqlstate == LOCK_CONFLICT_SQLSTATE
            assert info.value.driver_code == LOCK_CONFLICT_SQLCODE
        finally:
            holder.rollback_transaction()

        # Nothing was deleted: no snapshot, the key is intact, the row remains.
        assert loaded.deleted_snapshot is None
        assert loaded.id == record.id
        assert locked_record_class.find_one(record.id) is not None
