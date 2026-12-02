# src/rhosocial/activerecord/backend/impl/firebird/mixins/filter_clause.py
"""Firebird FILTER clause mixin.

The FILTER clause exists from Firebird 3.0. The shared formatter already
calls ``validate_filter_clause_gate`` before it spells anything, so this
backend declares the group's gate here beside its version answer rather than
letting the shared gate decide for the Firebird domain.
"""

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError


class FirebirdFilterClauseMixin:

    #: FILTER is one capability, and ``supports_filter_clause`` is its master probe.
    __capability_gate__ = True

    def supports_filter_clause(self) -> bool:
        return self.version_at_least((3, 0, 0))

    def validate_filter_clause_gate(self, expr: object) -> bool:
        """One check: the FILTER clause is supported. Returns True or raises."""
        if not self.supports_filter_clause():
            raise UnsupportedFeatureError(self.name, "FILTER clause")
        return True
