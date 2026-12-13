# tests/rhosocial/activerecord_firebird_test/feature/backend/execute/connection/test_reconnect_guards_unit.py
"""Database-free tests for the Firebird reconnect and disconnect guards.

The core helper under test:

- ``ensure_reconnect_allowed`` refuses to replace a connection that an active
  transaction owns (``ConnectionLostError``).

The fakes below model a session that died: every cursor operation raises, and
``close()`` is recorded so a test can prove the old connection was not torn
down. No Firebird server is needed.
"""

import asyncio
import threading

import pytest

pytest.importorskip("firebird.driver")

from rhosocial.activerecord.backend.errors import ConnectionLostError
from rhosocial.activerecord.backend.impl.firebird.async_transaction import (
    AsyncFirebirdTransactionManager,
)
from rhosocial.activerecord.backend.impl.firebird.backend import (
    AsyncFirebirdBackend,
    FirebirdBackend,
)
from rhosocial.activerecord.backend.impl.firebird.config import FirebirdConnectionConfig
from rhosocial.activerecord.backend.impl.firebird.transaction import (
    FirebirdTransactionManager,
)


def _make_backend() -> FirebirdBackend:
    """Build a sync backend without opening a connection."""
    return FirebirdBackend(
        connection_config=FirebirdConnectionConfig(database="reconnect_guard_db")
    )


def _make_async_backend() -> AsyncFirebirdBackend:
    """Build an async backend without opening a connection."""
    return AsyncFirebirdBackend(
        connection_config=FirebirdConnectionConfig(database="reconnect_guard_db")
    )


class _DeadCursor:
    """Cursor whose every statement fails like a dead session."""

    def __init__(self, error: Exception):
        self.error = error
        self.closed = False

    def execute(self, *args):
        raise self.error

    def fetchone(self):
        raise self.error

    def close(self):
        self.closed = True


class _DeadConnection:
    """Connection that is no longer usable."""

    def __init__(self, error: Exception = None):
        self.error = error or RuntimeError("connection lost")
        self.closed = False

    def cursor(self):
        return _DeadCursor(self.error)

    def close(self):
        self.closed = True


class _UnyieldingConnection(_DeadConnection):
    """Connection whose ``close()`` itself fails."""

    def close(self):
        raise RuntimeError("cannot close a broken connection")


class _LiveCursor:
    def __init__(self):
        self.closed = False

    def execute(self, *args):
        pass

    def fetchone(self):
        return (1,)

    def close(self):
        self.closed = True


class _LiveConnection:
    def __init__(self):
        self.closed = False

    def cursor(self):
        return _LiveCursor()

    def close(self):
        self.closed = True


class _Manager:
    """Transaction manager double with an explicit active flag."""

    def __init__(self, is_active: bool = False, is_failed: bool = False, rollback_error: Exception = None):
        self.is_active = is_active
        self.is_failed = is_failed
        self.rollback_error = rollback_error
        self.rollback_calls = 0

    def rollback(self):
        self.rollback_calls += 1
        if self.rollback_error is not None:
            raise self.rollback_error


class _AsyncManager(_Manager):
    async def rollback(self):
        self.rollback_calls += 1
        if self.rollback_error is not None:
            raise self.rollback_error


class TestPingReconnectGuard:
    """The ping must never replace a transaction's connection."""

    def test_ping_refuses_reconnect_inside_transaction(self):
        backend = _make_backend()
        connection = _DeadConnection()
        backend._connection = connection
        backend._cursor = _DeadCursor(connection.error)
        backend._is_connected = True
        backend._transaction_manager = _Manager(is_active=True)

        with pytest.raises(ConnectionLostError):
            backend.ping(reconnect=True)

        # The dead connection is still installed: replacing it would split
        # the caller's transaction across two sessions.
        assert backend._connection is connection
        assert connection.closed is False

    def test_ping_refuses_reconnect_inside_failed_transaction(self):
        backend = _make_backend()
        connection = _DeadConnection()
        backend._connection = connection
        backend._cursor = _DeadCursor(connection.error)
        backend._is_connected = True
        backend._transaction_manager = _Manager(is_active=True, is_failed=True)

        with pytest.raises(ConnectionLostError):
            backend.ping(reconnect=True)

        assert backend._connection is connection

    def test_ping_without_connection_refuses_reconnect_inside_transaction(self):
        backend = _make_backend()
        backend._transaction_manager = _Manager(is_active=True)

        with pytest.raises(ConnectionLostError):
            backend.ping(reconnect=True)

        assert backend._connection is None

    def test_ping_reconnect_false_reports_dead_connection(self):
        backend = _make_backend()
        connection = _DeadConnection()
        backend._connection = connection
        backend._cursor = _DeadCursor(connection.error)
        backend._is_connected = True

        assert backend.ping(reconnect=False) is False
        assert backend._connection is connection

    def test_ping_reconnects_when_idle(self):
        backend = _make_backend()
        dead = _DeadConnection()
        backend._connection = dead
        backend._cursor = _DeadCursor(dead.error)
        backend._is_connected = True
        live = _LiveConnection()

        def fake_connect():
            backend._connection = live
            backend._cursor = live.cursor()
            backend._is_connected = True

        backend.connect = fake_connect

        assert backend.ping(reconnect=True) is True
        assert backend._connection is live
        assert dead.closed is True

    def test_reconnect_refuses_inside_transaction(self):
        backend = _make_backend()
        connection = _DeadConnection()
        backend._connection = connection
        backend._transaction_manager = _Manager(is_active=True)

        with pytest.raises(ConnectionLostError):
            backend._reconnect()

        assert backend._connection is connection
        assert connection.closed is False

    def test_connect_refuses_inside_transaction(self):
        backend = _make_backend()
        backend._transaction_manager = _Manager(is_active=True)

        with pytest.raises(ConnectionLostError):
            backend.connect()

        assert backend._connection is None


class TestDisconnectClearsState:
    """A failed rollback must not leave the dead connection installed."""

    def test_disconnect_rolls_back_and_clears_after_rollback_failure(self):
        backend = _make_backend()
        connection = _DeadConnection()
        manager = _Manager(is_active=True, rollback_error=RuntimeError("session is gone"))
        backend._connection = connection
        backend._cursor = _DeadCursor(connection.error)
        backend._is_connected = True
        backend._transaction_manager = manager

        backend.disconnect()

        assert manager.rollback_calls == 1
        assert connection.closed is True
        assert backend._connection is None
        assert backend._cursor is None
        assert backend._transaction_manager is None
        assert backend._is_connected is False

    def test_disconnect_does_not_roll_back_an_idle_transaction(self):
        backend = _make_backend()
        connection = _DeadConnection()
        manager = _Manager(is_active=False)
        backend._connection = connection
        backend._transaction_manager = manager

        backend.disconnect()

        assert manager.rollback_calls == 0
        assert backend._transaction_manager is None

    def test_disconnect_clears_state_even_when_close_fails(self):
        backend = _make_backend()
        connection = _UnyieldingConnection()
        backend._connection = connection
        backend._is_connected = True

        backend.disconnect()

        assert backend._connection is None
        assert backend._cursor is None
        assert backend._transaction_manager is None
        assert backend._is_connected is False

    def test_transaction_manager_is_recreated_after_disconnect(self):
        backend = _make_backend()

        backend.disconnect()
        manager = backend.transaction_manager

        assert isinstance(manager, FirebirdTransactionManager)
        assert backend._transaction_manager is manager

    def test_connection_lock_is_reentrant(self):
        backend = _make_backend()

        assert isinstance(backend._connection_lock, type(threading.RLock()))
        assert backend._connection_lock.acquire(blocking=False) is True
        assert backend._connection_lock.acquire(blocking=False) is True
        backend._connection_lock.release()
        backend._connection_lock.release()


class TestAsyncPingReconnectGuard:
    """Async counterpart of the ping guard."""

    async def test_ping_refuses_reconnect_inside_transaction(self):
        backend = _make_async_backend()
        connection = _DeadConnection()
        backend._connection = connection
        backend._cursor = _DeadCursor(connection.error)
        backend._is_connected = True
        backend._transaction_manager = _AsyncManager(is_active=True)

        with pytest.raises(ConnectionLostError):
            await backend.ping(reconnect=True)

        assert backend._connection is connection
        assert connection.closed is False

    async def test_ping_without_connection_refuses_reconnect_inside_transaction(self):
        backend = _make_async_backend()
        backend._transaction_manager = _AsyncManager(is_active=True)

        with pytest.raises(ConnectionLostError):
            await backend.ping(reconnect=True)

        assert backend._connection is None

    async def test_ping_reconnect_false_reports_dead_connection(self):
        backend = _make_async_backend()
        connection = _DeadConnection()
        backend._connection = connection
        backend._cursor = _DeadCursor(connection.error)
        backend._is_connected = True

        assert await backend.ping(reconnect=False) is False
        assert backend._connection is connection

    async def test_ping_reconnects_when_idle(self):
        backend = _make_async_backend()
        dead = _DeadConnection()
        backend._connection = dead
        backend._cursor = _DeadCursor(dead.error)
        backend._is_connected = True
        live = _LiveConnection()

        async def fake_connect_locked():
            backend._connection = live
            backend._cursor = live.cursor()
            backend._is_connected = True

        backend._connect_locked = fake_connect_locked

        assert await backend.ping(reconnect=True) is True
        assert backend._connection is live
        assert dead.closed is True


class TestAsyncDisconnectClearsState:
    """Async counterpart of the disconnect contract."""

    async def test_disconnect_rolls_back_and_clears_after_rollback_failure(self):
        backend = _make_async_backend()
        connection = _DeadConnection()
        manager = _AsyncManager(is_active=True, rollback_error=RuntimeError("session is gone"))
        backend._connection = connection
        backend._cursor = _DeadCursor(connection.error)
        backend._is_connected = True
        backend._transaction_manager = manager

        await backend.disconnect()

        assert manager.rollback_calls == 1
        assert connection.closed is True
        assert backend._connection is None
        assert backend._cursor is None
        assert backend._transaction_manager is None
        assert backend._is_connected is False

    async def test_disconnect_does_not_roll_back_an_idle_transaction(self):
        backend = _make_async_backend()
        connection = _DeadConnection()
        manager = _AsyncManager(is_active=False)
        backend._connection = connection
        backend._transaction_manager = manager

        await backend.disconnect()

        assert manager.rollback_calls == 0
        assert backend._transaction_manager is None

    async def test_transaction_manager_is_recreated_after_disconnect(self):
        backend = _make_async_backend()

        await backend.disconnect()
        manager = backend.transaction_manager

        assert isinstance(manager, AsyncFirebirdTransactionManager)
        assert backend._transaction_manager is manager


class TestAsyncConnectionLock:
    """The asyncio lock is created inside the running loop, never in __init__."""

    def test_init_does_not_create_the_lock(self):
        backend = _make_async_backend()

        assert backend._connection_lock is None

    async def test_lock_is_created_lazily_and_reused(self):
        backend = _make_async_backend()

        lock = backend._lock()

        assert isinstance(lock, asyncio.Lock)
        assert backend._lock() is lock
