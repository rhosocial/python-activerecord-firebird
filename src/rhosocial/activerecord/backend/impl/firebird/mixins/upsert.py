# src/rhosocial/activerecord/backend/impl/firebird/mixins/upsert.py
"""Firebird upsert mixin."""

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError


class FirebirdUpsertMixin:

    #: UPSERT is one capability: the shared formatter gates on this one-check
    #: validator, which this backend declares beside its answer.
    __capability_gate__ = True

    def validate_upsert_gate(self, expr: object) -> bool:
        """One check: UPSERT is supported. Returns True or raises."""
        if not self.supports_upsert():
            raise UnsupportedFeatureError(self.name, "UPSERT")
        return True

    def supports_upsert(self) -> bool:
        return True

    def supports_on_conflict_clause(self) -> bool:
        """Firebird has no ON CONFLICT clause form; upsert is UPDATE OR INSERT."""
        return False

    def supports_on_conflict_target(self) -> bool:
        return False

    def supports_on_conflict_do_nothing(self) -> bool:
        return False

    def supports_on_conflict_do_update(self) -> bool:
        return False

    def supports_on_conflict_update_where(self) -> bool:
        return False

    def supports_multiple_on_conflict_clauses(self) -> bool:
        return False
