# src/rhosocial/activerecord/backend/impl/firebird/mixins/truncate.py
"""Firebird TRUNCATE mixin."""

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError


class FirebirdTruncateMixin:

    #: TRUNCATE is one capability: the shared formatter gates on the existing
    #: one-check validator, which this backend declares beside its answer.
    __capability_gate__ = "validate_truncate_support"

    def validate_truncate_support(self, expr: object) -> bool:
        """One check: TRUNCATE is supported. Returns True or raises."""
        if not self.supports_truncate():
            raise UnsupportedFeatureError(
                self.name,
                "TRUNCATE",
                f"{self.name} does not support TRUNCATE.",
            )
        return True

    def supports_truncate(self) -> bool:
        """Firebird has no ``TRUNCATE`` statement.

        Measured on 5.0.4 and 6.0.0: ``TRUNCATE TABLE t`` is answered with
        ``Token unknown - TRUNCATE`` on both, including the ``RESTART
        IDENTITY`` / ``CASCADE`` / ``RESTRICT`` variants. The core TRUNCATE
        formatter refuses the statement by name rather than emitting a token
        the parser rejects; ``DELETE FROM`` is the replacement.
        """
        return False

    def supports_truncate_table_keyword(self) -> bool:
        return False

    def supports_truncate_restart_identity(self) -> bool:
        return False

    def supports_truncate_cascade(self) -> bool:
        return False
