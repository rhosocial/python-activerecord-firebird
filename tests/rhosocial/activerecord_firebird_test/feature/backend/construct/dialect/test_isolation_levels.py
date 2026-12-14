# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/dialect/test_isolation_levels.py
"""Firebird answers which isolation levels it can request, and the manager applies it.

``SET TRANSACTION ISOLATION LEVEL`` accepts ``READ COMMITTED`` and
``SNAPSHOT``; the levels Firebird does not have answer ``False`` on their
per-level switches and are refused before a transaction begins.
"""

import pytest
from rhosocial.activerecord.backend.errors import UnsupportedIsolationLevelError
from rhosocial.activerecord.backend.suggestion import (
    IsolationLevelsRequest,
    IsolationVerdict,
)
from rhosocial.activerecord.backend.expression.statements.transaction import (
    SetTransactionStatement,
)
from rhosocial.activerecord.backend.transaction import IsolationLevel, TransactionMode

from rhosocial.activerecord.backend.impl.firebird.backend import FirebirdBackend
from rhosocial.activerecord.backend.impl.firebird.config import FirebirdConnectionConfig
from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect

FIREBIRD_LEVELS = (IsolationLevel.READ_COMMITTED, IsolationLevel.SNAPSHOT)
REFUSED_LEVELS = (
    IsolationLevel.READ_UNCOMMITTED,
    IsolationLevel.REPEATABLE_READ,
    IsolationLevel.SERIALIZABLE,
)


def _backend() -> FirebirdBackend:
    """A backend whose manager can be exercised without opening a connection."""
    return FirebirdBackend(connection_config=FirebirdConnectionConfig(database="unit-test.fdb"))


class TestFirebirdIsolationLevelSwitches:
    def test_firebird_answers_each_level_switch(self):
        dialect = FirebirdDialect()
        assert dialect.supports_isolation_level_read_uncommitted() is False
        assert dialect.supports_isolation_level_read_committed() is True
        assert dialect.supports_isolation_level_repeatable_read() is False
        assert dialect.supports_isolation_level_serializable() is False
        assert dialect.supports_isolation_level_snapshot() is True

    def test_suggestion_lists_read_committed_and_snapshot(self):
        suggestion = FirebirdDialect().suggest_isolation_levels()
        assert suggestion.levels == FIREBIRD_LEVELS

    def test_every_level_has_a_typed_verdict(self):
        suggestion = FirebirdDialect().suggest_isolation_levels()
        for level in FIREBIRD_LEVELS:
            assert suggestion.verdict(level) is IsolationVerdict.LISTED, level
        for level in REFUSED_LEVELS:
            assert suggestion.verdict(level) is IsolationVerdict.UNLISTED, level

    def test_a_supported_preference_is_honoured(self):
        suggestion = FirebirdDialect().suggest_isolation_levels(
            IsolationLevelsRequest(preferred=IsolationLevel.SNAPSHOT)
        )
        assert suggestion.level is IsolationLevel.SNAPSHOT

    def test_a_strict_unsupported_preference_is_refused_with_alternatives(self):
        suggestion = FirebirdDialect().suggest_isolation_levels(
            IsolationLevelsRequest(preferred=IsolationLevel.SERIALIZABLE, strict=True)
        )
        assert suggestion.level is None
        assert suggestion.alternatives == FIREBIRD_LEVELS
        assert suggestion.reason

    def test_snapshot_renders_as_firebirds_snapshot(self):
        dialect = FirebirdDialect()
        expr = SetTransactionStatement(
            dialect,
            isolation_level=IsolationLevel.SNAPSHOT,
            mode=TransactionMode.READ_WRITE,
        )
        sql, _ = dialect.format_set_transaction_statement(expr)
        assert "ISOLATION LEVEL SNAPSHOT" in sql


class TestFirebirdTransactionManagerLevels:
    @pytest.mark.parametrize("level", FIREBIRD_LEVELS)
    def test_setter_accepts_supported_level(self, level):
        manager = _backend().transaction_manager
        manager.isolation_level = level
        assert manager.isolation_level is level

    def test_setter_refuses_serializable_and_keeps_level(self):
        manager = _backend().transaction_manager
        manager.isolation_level = IsolationLevel.SNAPSHOT

        with pytest.raises(UnsupportedIsolationLevelError, match="SERIALIZABLE"):
            manager.isolation_level = IsolationLevel.SERIALIZABLE

        assert manager.isolation_level is IsolationLevel.SNAPSHOT

    def test_transaction_context_refuses_before_beginning(self):
        manager = _backend().transaction_manager
        manager.isolation_level = IsolationLevel.READ_COMMITTED

        with pytest.raises(UnsupportedIsolationLevelError, match="SERIALIZABLE"):
            with manager.transaction(isolation_level=IsolationLevel.SERIALIZABLE):
                pass

        assert manager.isolation_level is IsolationLevel.READ_COMMITTED
        assert manager.is_active is False
