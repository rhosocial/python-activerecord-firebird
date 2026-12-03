# src/rhosocial/activerecord/backend/impl/firebird/suggestion/extra_data_adapter_suggestion.py
"""Firebird's extra adapter table: nothing is backend-owned.

Kept as its own mixin so the sparse extra table has one named owner, as for the
other ``suggest_extra_*`` answers.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    ExtraDataAdapterSuggestion,
)


class FirebirdExtraDataAdapterSuggestionMixin:
    """No backend-owned extra adapter types."""

    def suggest_extra_data_adapters(self) -> ExtraDataAdapterSuggestion:
        """No backend-owned extra adapter types."""
        return ExtraDataAdapterSuggestion(table={})


__all__ = ["FirebirdExtraDataAdapterSuggestionMixin"]
