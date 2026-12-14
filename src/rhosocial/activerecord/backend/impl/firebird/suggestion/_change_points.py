# src/rhosocial/activerecord/backend/impl/firebird/suggestion/_change_points.py
"""Readers for the frozen projections carried by migration change points.

Core's ``ChangePlan`` hands the backend dialect-neutral projections made by its
``_freeze`` helper: primitives are left alone, expression nodes become
``("params", tuple-of-pairs)`` and everything else becomes ``("repr", text)``.
These readers expose only facts a projection actually states -- a constraint
or index name, a list of plain column names, a boolean option -- so a
suggestion can decline instead of guessing an expression kind or a predicate
that the projection no longer carries. A caller may also pass the original
expression node; its ``get_params()`` is the same fact surface.

The answer builders fill the shared ``ChangePointAnswerBase`` shape: a
satisfied answer is valued exactly when it carries an operation chain, and a
refusal is absent, names its alternatives and explains itself.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, Mapping, Optional, Tuple

from rhosocial.activerecord.backend.expression import BaseExpression
from rhosocial.activerecord.backend.suggestion.definitions.change_plan import (
    ChangePointAnswerBase,
    ChangePointFallback,
    ChangePointProperty,
    change_point_reports,
)
from rhosocial.activerecord.backend.suggestion.definitions.property import (
    SuggestionPropertyReport,
)
from rhosocial.activerecord.backend.suggestion.definitions.state import (
    SuggestionAnswerStatus,
    SuggestionValueState,
)

__all__ = [
    "declaration_params",
    "frozen_params",
    "projection",
    "refused",
    "reports_for",
    "reusable_expression",
    "satisfied",
]


def reports_for(
    request: Any,
    honoured: Iterable[Any] = (),
    reasons: Optional[Mapping[Any, str]] = None,
) -> Tuple[SuggestionPropertyReport, ...]:
    """One report per requested change-point property, in request order."""
    return change_point_reports(request.requested, honoured, reasons)


def satisfied(
    answer_cls: type,
    request: Any,
    operations: Iterable[Any] = (),
    reason: str = "",
) -> ChangePointAnswerBase:
    """A satisfied answer: valued when it carries a chain, absent otherwise."""
    chain = tuple(operations)
    return answer_cls(
        status=SuggestionAnswerStatus.SATISFIED,
        state=(SuggestionValueState.VALUED if chain else SuggestionValueState.ABSENT),
        operations=chain,
        reason=reason,
        property_reports=reports_for(request, request.requested),
    )


def refused(
    answer_cls: type,
    request: Any,
    reason: str,
    alternatives: Iterable[ChangePointFallback],
) -> ChangePointAnswerBase:
    """A refusal that names a closed-vocabulary alternative and explains why."""
    return answer_cls(
        status=SuggestionAnswerStatus.REFUSED,
        state=SuggestionValueState.ABSENT,
        alternatives=tuple(alternatives),
        reason=reason,
        property_reports=reports_for(
            request,
            honored_table_name(request),
            {property_.value: reason for property_ in request.requested},
        ),
    )


def honored_table_name(request: Any) -> Tuple[Any, ...]:
    """The properties a refusal could still read: the table name, if asked."""
    if ChangePointProperty.TABLE_NAME in request.requested and request.table_name:
        return (ChangePointProperty.TABLE_NAME,)
    return ()


def frozen_params(value: Any) -> Optional[Dict[str, Any]]:
    """The parameter mapping of a frozen ``("params", ...)`` projection."""
    if not isinstance(value, tuple) or len(value) != 2 or value[0] != "params":
        return None
    pairs = value[1]
    if not isinstance(pairs, tuple) or not all(
        isinstance(pair, tuple) and len(pair) == 2 for pair in pairs
    ):
        return None
    return dict(pairs)


def declaration_params(value: Any) -> Optional[Dict[str, Any]]:
    """Parameters of a frozen projection or of a live expression node."""
    params = frozen_params(value)
    if params is not None:
        return params
    if not isinstance(value, BaseExpression):
        return None
    try:
        return dict(value.get_params())
    except (AttributeError, TypeError, ValueError):  # pragma: no cover - malformed node
        return None


def projection(value: Any) -> Any:
    """Comparable projection of a declaration value, without rendering SQL.

    This mirrors core's ``_freeze`` so an old/new pair can be compared by the
    same facts the change planner used to decide that the point exists.
    """
    if value is None or isinstance(value, (str, int, float, bool, bytes, tuple)):
        return value
    if isinstance(value, BaseExpression):
        try:
            params = value.get_params()
            return (
                "params",
                tuple(sorted((str(key), projection(item)) for key, item in params.items())),
            )
        except (AttributeError, TypeError, ValueError):  # pragma: no cover - malformed node
            pass
    if isinstance(value, (list, set, frozenset)):
        return tuple(projection(item) for item in value)
    if isinstance(value, dict):
        return tuple(sorted((str(key), projection(item)) for key, item in value.items()))
    return ("repr", repr(value))


def reusable_expression(value: Any) -> bool:
    """Whether ``value`` is a live node a statement can render directly."""
    return isinstance(value, BaseExpression)
