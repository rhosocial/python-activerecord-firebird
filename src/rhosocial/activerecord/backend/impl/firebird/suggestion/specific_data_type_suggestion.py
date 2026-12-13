# src/rhosocial/activerecord/backend/impl/firebird/suggestion/specific_data_type_suggestion.py
"""Firebird's backend-owned specific data types: there are none.

The generic storage table answers every framework-committed type, so the empty
extra table is the whole answer rather than an omission.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    SpecificDataTypeSuggestion,
)


class FirebirdSpecificDataTypeSuggestionMixin:
    """Firebird's extra storage-declaration answer."""

    def suggest_specific_data_types(self) -> SpecificDataTypeSuggestion:
        """No backend-owned specific data types."""
        return SpecificDataTypeSuggestion(table={})


__all__ = ["FirebirdSpecificDataTypeSuggestionMixin"]
