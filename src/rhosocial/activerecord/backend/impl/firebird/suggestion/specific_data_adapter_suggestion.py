# src/rhosocial/activerecord/backend/impl/firebird/suggestion/specific_data_adapter_suggestion.py
"""Firebird's extra adapter table: nothing is backend-owned.

Kept as its own mixin so the sparse extra table has one named owner, as for the
other ``suggest_specific_*`` answers.
"""

from rhosocial.activerecord.backend.suggestion.definitions.data_adapters import (
    SpecificDataAdapterRequest,
    SpecificDataAdapterSuggestion,
    data_adapter_answer,
)

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_SPECIFIC_DATA_ADAPTER_REQUEST = SpecificDataAdapterRequest()


class FirebirdSpecificDataAdapterSuggestionMixin:
    """No backend-owned extra adapter types."""

    def suggest_specific_data_adapters(
        self, request: SpecificDataAdapterRequest = _DEFAULT_SPECIFIC_DATA_ADAPTER_REQUEST
    ) -> SpecificDataAdapterSuggestion:
        """No backend-owned extra adapter types."""
        return data_adapter_answer({}, request, SpecificDataAdapterSuggestion)


__all__ = ["FirebirdSpecificDataAdapterSuggestionMixin"]
