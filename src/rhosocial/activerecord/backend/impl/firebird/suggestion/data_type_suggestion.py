# src/rhosocial/activerecord/backend/impl/firebird/suggestion/data_type_suggestion.py
"""Firebird's generic **suggested data types**: the declaration a bare field gets.

The table this mixin answers (``FIREBIRD_DATA_TYPE_SUGGESTIONS``) and the
measurements behind it live in :mod:`.data_type_suggestions`, which stays the
compatibility module; this module carries the protocol method. The plural-name
aggregate is kept here too, so ``FirebirdDataTypeSuggestionsMixin`` remains the
single class the dialect composes.
"""

from rhosocial.activerecord.backend.adapters import (
    AwareDatetime,
)
from rhosocial.activerecord.backend.expression.types import (
    TimestampType,
)
from rhosocial.activerecord.backend.suggestion.definitions.data_types import (
    DataTypeEntry,
    DataTypeRequest,
    DataTypeSuggestion,
    data_type_answer,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    type_property_reports,
)

from .specific_data_type_suggestion import (
    FirebirdSpecificDataTypeSuggestionMixin,
)

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_DATA_TYPE_REQUEST = DataTypeRequest()


class FirebirdDataTypeSuggestionMixin:
    """Firebird's answer to "what declaration does a bare field get here"."""

    def suggest_data_types(
        self, request: DataTypeRequest = _DEFAULT_DATA_TYPE_REQUEST
    ) -> DataTypeSuggestion:
        from .data_type_suggestions import FIREBIRD_DATA_TYPE_SUGGESTIONS

        table = dict(FIREBIRD_DATA_TYPE_SUGGESTIONS)
        # TIMESTAMP WITH TIME ZONE is a Firebird 4.0 type. If this dialect
        # targets 3.x, the zoned declaration cannot be formatted, but a bare
        # field must still get a declaration -- fall back to the unzoned
        # timestamp rather than promising SQL the formatter cannot keep.
        if not self.version_at_least((4, 0, 0)):
            table[AwareDatetime] = TimestampType(precision=4)
        entries = {
            python_type: DataTypeEntry.valued(data_type)
            for python_type, data_type in table.items()
            if data_type is not None
        }
        reports = type_property_reports(request.requested, request.requested)
        return data_type_answer(entries, request, DataTypeSuggestion, reports)


class FirebirdDataTypeSuggestionsMixin(
    FirebirdDataTypeSuggestionMixin, FirebirdSpecificDataTypeSuggestionMixin
):
    """The plural-name aggregate the dialect composes; declares no methods.

    It exists so the long-standing composed name keeps resolving to both halves
    while each answer lives in its own module.
    """


__all__ = [
    "FirebirdDataTypeSuggestionMixin",
    "FirebirdDataTypeSuggestionsMixin",
]
