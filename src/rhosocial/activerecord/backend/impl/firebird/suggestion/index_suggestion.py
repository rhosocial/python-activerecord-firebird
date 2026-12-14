# src/rhosocial/activerecord/backend/impl/firebird/suggestion/index_suggestion.py
"""Firebird's index-type suggestion.

Firebird creates B-tree indexes only and its ``CREATE INDEX`` grammar has no
``USING`` access-method clause; what a column of an index may declare is its
ordering, ``ASC`` or ``DESC`` (``RDB$INDEX_TYPE`` 0 and 1). Those two words are
therefore the catalogue this dialect publishes, and the ``using_clause``
property is answered as not honoured: there is no clause to render.
"""

from rhosocial.activerecord.backend.suggestion.definitions.index_type import (
    IndexTypeRequest,
    IndexTypeSuggestion,
)
from rhosocial.activerecord.backend.suggestion.definitions.property import (
    suggestion_property_reports,
)
from rhosocial.activerecord.backend.suggestion.definitions.state import (
    SuggestionAnswerStatus,
    SuggestionValueState,
)

#: The index ordering words Firebird's CREATE INDEX accepts per column.
FIREBIRD_INDEX_TYPES = ("ASC", "DESC")

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_INDEX_TYPE_REQUEST = IndexTypeRequest()


class FirebirdIndexSuggestionMixin:
    """Firebird's answer to "which index types does this dialect offer"."""

    def suggest_index_types(
        self, request: IndexTypeRequest = _DEFAULT_INDEX_TYPE_REQUEST
    ) -> IndexTypeSuggestion:
        types = FIREBIRD_INDEX_TYPES
        reports = suggestion_property_reports(
            [property_.value for property_ in request.requested],
            ["types"],
            {"using_clause": "Firebird's CREATE INDEX has no USING clause"},
        )
        if request.preferred is None:
            return IndexTypeSuggestion(
                SuggestionAnswerStatus.SATISFIED,
                SuggestionValueState.ABSENT,
                types,
                property_reports=reports,
            )
        preferred = request.preferred.upper()
        if preferred in types:
            return IndexTypeSuggestion(
                SuggestionAnswerStatus.SATISFIED,
                SuggestionValueState.VALUED,
                types,
                type=preferred,
                property_reports=reports,
            )
        if request.strict:
            return IndexTypeSuggestion(
                SuggestionAnswerStatus.REFUSED,
                SuggestionValueState.ABSENT,
                types,
                alternatives=types,
                reason=f"Firebird has no {preferred} index type",
                property_reports=suggestion_property_reports(
                    [property_.value for property_ in request.requested],
                    [],
                    {
                        "types": f"Firebird has no {preferred} index type",
                        "using_clause": "no USING clause can be rendered without a type",
                    },
                ),
            )
        return IndexTypeSuggestion(
            SuggestionAnswerStatus.SATISFIED,
            SuggestionValueState.ABSENT,
            types,
            reason=f"{preferred} is unavailable; the dialect keeps its default",
            property_reports=suggestion_property_reports(
                [property_.value for property_ in request.requested],
                [],
                {
                    "types": f"Firebird has no {preferred} index type",
                    "using_clause": "no USING clause is rendered for the default",
                },
            ),
        )


__all__ = ["FirebirdIndexSuggestionMixin", "FIREBIRD_INDEX_TYPES"]
