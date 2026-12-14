# src/rhosocial/activerecord/backend/impl/firebird/suggestion/specific_column_type_suggestion.py
"""Firebird's backend-owned specific column types: there are none.

The generic table answers every framework-committed type, so Firebird models no
Python type of its own beyond the common ones; the empty table is the whole
answer rather than an omission -- an empty specific table is a legitimate
``satisfied/absent`` answer.
"""

from rhosocial.activerecord.backend.suggestion.definitions.column_types import (
    SpecificColumnTypeRequest,
    SpecificColumnTypeSuggestion,
)

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_SPECIFIC_COLUMN_TYPE_REQUEST = SpecificColumnTypeRequest()


class FirebirdSpecificColumnTypeSuggestionMixin:
    """Firebird's extra column-type answer."""

    def suggest_specific_column_types(
        self, request: SpecificColumnTypeRequest = _DEFAULT_SPECIFIC_COLUMN_TYPE_REQUEST
    ) -> SpecificColumnTypeSuggestion:
        """No backend-owned specific column types."""
        return SpecificColumnTypeSuggestion.from_table({}, request)


__all__ = ["FirebirdSpecificColumnTypeSuggestionMixin"]
