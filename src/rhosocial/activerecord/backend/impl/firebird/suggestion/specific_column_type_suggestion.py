# src/rhosocial/activerecord/backend/impl/firebird/suggestion/specific_column_type_suggestion.py
"""Firebird's backend-owned specific column types: there are none.

The generic table answers every framework-committed type, so Firebird models no
Python type of its own beyond the common ones; the empty table is the whole
answer rather than an omission.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    SpecificColumnTypeSuggestion,
)


class FirebirdSpecificColumnTypeSuggestionMixin:
    """Firebird's extra column-type answer."""

    def suggest_specific_column_types(self) -> SpecificColumnTypeSuggestion:
        """No backend-owned specific column types."""
        return SpecificColumnTypeSuggestion(table={})


__all__ = ["FirebirdSpecificColumnTypeSuggestionMixin"]
