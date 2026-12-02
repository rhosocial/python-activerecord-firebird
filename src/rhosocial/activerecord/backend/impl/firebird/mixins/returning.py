# src/rhosocial/activerecord/backend/impl/firebird/mixins/returning.py
"""Firebird RETURNING clause mixin."""


class FirebirdReturningMixin:

    #: No group-level master gate: insert/update/delete/alias/single-row are
    #: separate questions. ``supports_returning`` lives on the dialect skeleton
    #: (the ``firebird:dialect`` container), not in this group, so it is not a
    #: gate here.
    __capability_gate__ = False

    def supports_returning_insert(self) -> bool:
        return True

    def supports_returning_update(self) -> bool:
        return True

    def supports_returning_delete(self) -> bool:
        return True

    def supports_returning_alias(self) -> bool:
        """Firebird RETURNING does not support a clause-level alias."""
        return False

    def supports_returning_single_row(self) -> bool:
        """Firebird RETURNING is inherently single-row."""
        return True
