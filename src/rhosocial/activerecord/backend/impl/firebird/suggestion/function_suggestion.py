# src/rhosocial/activerecord/backend/impl/firebird/suggestion/function_suggestion.py
"""Firebird's function-catalogue suggestion.

The version table (``_FIREBIRD_FUNCTION_VERSIONS``) and the per-name lookup
(``_is_firebird_function_supported``) stay with
:class:`~...impl.firebird.mixins.function.FirebirdFunctionMixin`; this module
holds only the protocol method that reports the catalogue, and it reaches both
through ``self`` so the table is not duplicated here.
"""

from rhosocial.activerecord.backend.suggestion.definitions import FunctionSuggestion


class FirebirdFunctionSuggestionMixin:
    """Firebird's answer to "which function names does this dialect render"."""

    def suggest_functions(self) -> FunctionSuggestion:
        """Return the SQL-function catalogue this dialect renders.

        Firebird has no SQL/XML functions, so the expression constructors the
        core lists under their XML names are not catalogue entries here. Every
        other core name is offered, and the names Firebird gates by version are
        answered from ``_FIREBIRD_FUNCTION_VERSIONS``. The answer holds only
        the names this version renders: an old server's gated function is
        absent instead of being listed with a ``False`` flag.
        """
        from rhosocial.activerecord.backend.expression.functions import (
            __all__ as core_functions,
        )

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
            func_name
            for func_name in core_functions
            if func_name not in expression_constructors
        }
        for func_name in self._FIREBIRD_FUNCTION_VERSIONS:
            if self._is_firebird_function_supported(func_name):
                supported.add(func_name)
        return FunctionSuggestion(frozenset(supported), state="actions")


__all__ = ["FirebirdFunctionSuggestionMixin"]
