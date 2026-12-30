# src/rhosocial/activerecord/backend/impl/firebird/mixins/ordered_set_aggregation.py
"""Firebird's refusal of ordered-set aggregates, kept with their own domain.

Ordered-set aggregation (``WITHIN GROUP``) is a distinct capability domain from
plain aggregate functions: the question "can this dialect spell
``PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY x)``" has its own answer, and on
Firebird that answer is no. The refusal lives here rather than in a module
named after what it refuses, so ``group_for_provider`` derives
``firebird:ordered_set_aggregation`` for it.
"""

from typing import Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.functions import OrderedSetAggregation


_SUGGESTION_ORDERED_SET_AGG = (
    "Firebird does not support ordered-set aggregate functions (WITHIN GROUP)."
)


class FirebirdUnsupportedOrderedSetAggregationMixin:

    #: No group-level master gate: the ordered-set answer is this one refusal.
    __capability_gate__ = False

    def format_ordered_set_aggregation(self, expr: "OrderedSetAggregation") -> Tuple[str, tuple]:
        raise UnsupportedFeatureError(
            self.name, "ordered-set aggregate functions", _SUGGESTION_ORDERED_SET_AGG
        )
