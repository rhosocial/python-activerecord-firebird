# src/rhosocial/activerecord/backend/impl/firebird/suggestion/general_suggestions.py
"""Firebird's general (non-type) suggestion answers."""

from rhosocial.activerecord.backend.suggestion.definitions.create_table_layout import (
    CreateTableLayoutProperty,
    CreateTableLayoutRequest,
    CreateTableLayoutStrategy,
    CreateTableLayoutSuggestion,
)
from rhosocial.activerecord.backend.suggestion.definitions.property import (
    suggestion_property_reports,
)
from rhosocial.activerecord.backend.suggestion.definitions.state import (
    SuggestionAnswerStatus,
    SuggestionValueState,
)
from rhosocial.activerecord.backend.suggestion.definitions.string_concatenation import (
    StringConcatenationRequest,
    StringConcatenationSuggestion,
    concatenation_answer,
)

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_CREATE_TABLE_LAYOUT_REQUEST = CreateTableLayoutRequest()
_DEFAULT_STRING_CONCATENATION_REQUEST = StringConcatenationRequest()


class FirebirdCreateTableLayoutSuggestionMixin:
    """Firebird formats neither inline indexes nor inline comments in CREATE TABLE.

    The answer is assembled from the dialect's own capability probes so it cannot
    drift from what the formatter actually accepts: both probes default to False
    on Firebird, which yields a split layout with separate statements.
    """

    def suggest_create_table_layout(
        self, request: CreateTableLayoutRequest = _DEFAULT_CREATE_TABLE_LAYOUT_REQUEST
    ) -> CreateTableLayoutSuggestion:
        inline_index = self.supports_inline_index()
        inline_comment = self.supports_table_comment()
        honoured = []
        reasons = {}
        if inline_index:
            honoured.append(CreateTableLayoutProperty.INLINE_INDEX.value)
        else:
            reasons[CreateTableLayoutProperty.INLINE_INDEX.value] = (
                "Firebird cannot inline index definitions into CREATE TABLE"
            )
        if inline_comment:
            honoured.append(CreateTableLayoutProperty.INLINE_COMMENT.value)
        else:
            reasons[CreateTableLayoutProperty.INLINE_COMMENT.value] = (
                "Firebird cannot inline a table comment into CREATE TABLE"
            )
        return CreateTableLayoutSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            strategy=(
                CreateTableLayoutStrategy.SINGLE
                if inline_index and inline_comment
                else CreateTableLayoutStrategy.SPLIT
            ),
            inline_index=inline_index,
            inline_comment=inline_comment,
            property_reports=suggestion_property_reports(
                [property_.value for property_ in request.requested],
                honoured,
                reasons,
            ),
        )


class FirebirdStringConcatenationSuggestionMixin:
    """Firebird spells string concatenation with the ``||`` operator.

    There is no ``CONCAT`` function: ``||`` is the only mechanism, so a
    preference for a function is refused under ``strict`` and downgraded with a
    trace otherwise.
    """

    #: Firebird concatenates with ``||``; no named function is formatted.
    STRING_CONCATENATION = None

    def suggest_string_concatenation(
        self,
        request: StringConcatenationRequest = _DEFAULT_STRING_CONCATENATION_REQUEST,
    ) -> StringConcatenationSuggestion:
        return concatenation_answer(self.STRING_CONCATENATION, request, type(self).__name__)


__all__ = [
    "FirebirdCreateTableLayoutSuggestionMixin",
    "FirebirdStringConcatenationSuggestionMixin",
]
