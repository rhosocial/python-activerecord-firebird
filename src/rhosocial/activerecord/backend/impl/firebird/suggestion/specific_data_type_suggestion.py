# src/rhosocial/activerecord/backend/impl/firebird/suggestion/specific_data_type_suggestion.py
"""Firebird's backend-owned specific data types: there are none.

The generic storage table answers every framework-committed type, so the empty
extra table is the whole answer rather than an omission.
"""

from rhosocial.activerecord.backend.suggestion.definitions.data_types import (
    SpecificDataTypeRequest,
    SpecificDataTypeSuggestion,
    data_type_answer,
)

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_SPECIFIC_DATA_TYPE_REQUEST = SpecificDataTypeRequest()


class FirebirdSpecificDataTypeSuggestionMixin:
    """Firebird's extra storage-declaration answer."""

    def suggest_specific_data_types(
        self, request: SpecificDataTypeRequest = _DEFAULT_SPECIFIC_DATA_TYPE_REQUEST
    ) -> SpecificDataTypeSuggestion:
        """No backend-owned specific data types."""
        return data_type_answer({}, request, SpecificDataTypeSuggestion)


__all__ = ["FirebirdSpecificDataTypeSuggestionMixin"]
