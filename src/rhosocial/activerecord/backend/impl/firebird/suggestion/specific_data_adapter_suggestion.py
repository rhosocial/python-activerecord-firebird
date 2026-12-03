# src/rhosocial/activerecord/backend/impl/firebird/suggestion/specific_data_adapter_suggestion.py
"""Firebird's extra adapter table: nothing is backend-owned.

Kept as its own mixin so the sparse extra table has one named owner, as for the
other ``suggest_extra_*`` answers.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    SpecificDataAdapterSuggestion,
)


class FirebirdSpecificDataAdapterSuggestionMixin:
    """No backend-owned extra adapter types."""

    def suggest_specific_data_adapters(self) -> SpecificDataAdapterSuggestion:
        """No backend-owned extra adapter types."""
        return SpecificDataAdapterSuggestion(table={})


__all__ = ["FirebirdSpecificDataAdapterSuggestionMixin"]
