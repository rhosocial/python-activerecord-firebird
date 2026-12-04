# src/rhosocial/activerecord/backend/impl/firebird/mixins/locking.py
"""Firebird locking mixin.

Wired into the core ``LockingSupport`` protocol: the query path
(``DQLMixin.format_query_statement``) checks ``supports_for_update()`` and
then calls ``format_for_update_clause()``, so both names must match the
protocol exactly or a requested row lock silently degrades to the empty
Protocol stub.
"""

from typing import Tuple, TYPE_CHECKING

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.query_parts import ForUpdateClause


class FirebirdLockingMixin:

    #: No group-level master gate: the row-lock formatter and its option probes
    #: answer separate questions, and DQL owns the row-lock switches themselves.
    __capability_gate__ = False

    def supports_for_update(self) -> bool:
        """Row-level locking (``WITH LOCK``) requires Firebird 3.0+."""
        return self.version_at_least((3, 0, 0))

    def format_for_update_clause(self, expr: "ForUpdateClause") -> Tuple[str, tuple]:
        from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
        from rhosocial.activerecord.backend.expression import LockStrength

        if expr.strength != LockStrength.UPDATE:
            raise UnsupportedFeatureError(
                self.name, f"{expr.strength.value} (unsupported lock strength)"
            )

        # ``WITH LOCK`` locks the whole row; Firebird has no column-scoped
        # form, so a request to restrict the lock to some columns cannot be
        # honoured and must not be silently widened.
        if expr.of_columns:
            raise UnsupportedFeatureError(self.name, "FOR UPDATE OF (Firebird locks the whole row)")

        # Firebird's only row-lock clause is ``WITH LOCK``. The standard
        # ``FOR UPDATE`` spelling is not a lock: an unfetched cursor holds
        # nothing, and even a fetched one does not block other transactions.
        # Rendering it would promise a lock the server never takes, so the
        # clause is always ``WITH LOCK``. NOWAIT has no statement-level
        # spelling either: immediacy on conflict comes from the transaction's
        # ``NO WAIT`` wait mode, so it does not change the clause.
        parts = ["WITH LOCK"]
        params: Tuple = ()

        if expr.skip_locked:
            # Single source of truth for the threshold lives on the dialect
            # (see FirebirdDialect.supports_skip_locked); this mixin only
            # delegates so the gate cannot drift between the two sites. A
            # version without SKIP LOCKED would otherwise block where the
            # caller asked to skip, so the request is refused rather than
            # quietly turned into a plain lock.
            if not self.supports_skip_locked():
                raise UnsupportedFeatureError(self.name, "SKIP LOCKED")
            parts.append("SKIP LOCKED")

        return " ".join(parts), params

    def supports_for_update_with_lock(self) -> bool:
        return self.supports_for_update()

    def supports_for_update_skip_locked(self) -> bool:
        return self.supports_skip_locked()

    def supports_lateral_join(self) -> bool:
        """Firebird 4.0 introduced joins with LATERAL derived tables."""
        return self.version_at_least((4, 0, 0))
