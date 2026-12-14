# src/rhosocial/activerecord/backend/impl/firebird/suggestion/function_suggestion.py
"""Firebird's function-catalogue suggestion.

The version table (``_FIREBIRD_FUNCTION_VERSIONS``) and the per-name lookup
(``_is_firebird_function_supported``) stay with
:class:`~...impl.firebird.mixins.function.FirebirdFunctionMixin`; this module
holds only the protocol method that reports the catalogue, and it reaches both
through ``self`` so the table is not duplicated here.
"""

from rhosocial.activerecord.backend.suggestion.definitions.functions import (
    FunctionEntry,
    FunctionRequest,
    FunctionSuggestion,
    function_answer,
)
from rhosocial.activerecord.backend.suggestion.definitions.state import (
    SuggestionAnswerStatus,
    SuggestionValueState,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    type_property_reports,
)

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_FUNCTION_REQUEST = FunctionRequest()


class FirebirdFunctionSuggestionMixin:
    """Firebird's answer to "which function names does this dialect render"."""

    def suggest_functions(
        self, request: FunctionRequest = _DEFAULT_FUNCTION_REQUEST
    ) -> FunctionSuggestion:
        """Return the SQL-function catalogue this dialect renders.

        Firebird has no SQL/XML functions, so the expression constructors the
        core lists under their XML names are not catalogue entries here. Every
        other core name is offered, and the names Firebird gates by version are
        answered from ``_FIREBIRD_FUNCTION_VERSIONS``. The answer holds only
        the names this version renders: an old server's gated function is
        absent instead of being listed with a ``False`` flag, and a name the
        request asks about that is absent gets an entry with a reason.
        """
        from rhosocial.activerecord.backend.expression.functions import __all__ as core_functions

        expression_constructors = {
            "xmlagg",
            "xmlattributes",
            "xmlcomment",
            "xmlconcat",
            "xmlelement",
            "xmlexists",
            "xmlforest",
            "xmlparse",
            "xmlpi",
            "xmlquery",
            "xmlroot",
            "xmlserialize",
            "xmltable",
        }
        supported = {
            func_name for func_name in core_functions if func_name not in expression_constructors
        }
        for func_name in self._FIREBIRD_FUNCTION_VERSIONS:
            if self._is_firebird_function_supported(func_name):
                supported.add(func_name)

        entries = {}
        for name in request.functions:
            if name in supported:
                entries[name] = FunctionEntry(
                    SuggestionAnswerStatus.SATISFIED,
                    SuggestionValueState.VALUED,
                )
            else:
                entries[name] = FunctionEntry(
                    SuggestionAnswerStatus.SATISFIED,
                    SuggestionValueState.ABSENT,
                    reason=(
                        "not rendered by this Firebird version (a version "
                        "window, or no such function here)"
                    ),
                )
        reports = type_property_reports(request.requested, request.requested)
        return function_answer(supported, entries, request, reports)


__all__ = ["FirebirdFunctionSuggestionMixin"]
