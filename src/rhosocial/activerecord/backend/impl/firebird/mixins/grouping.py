# src/rhosocial/activerecord/backend/impl/firebird/mixins/grouping.py
"""Firebird grouping mixin: ROLLUP, CUBE and GROUPING SETS.

Firebird spells ROLLUP natively and has no CUBE or GROUPING SETS, so the
domain owns all four members -- the three probes and the formatter -- rather
than leaving the formatter in the shared grouping mixin while only one probe
is answered here. That keeps one capability domain in one place: a group
whose members are declared by different classes cannot be classified as a
whole.
"""

from typing import TYPE_CHECKING, Tuple

from rhosocial.activerecord.backend.dialect.mixins.advanced_grouping_mixin import (
    AdvancedGroupingMixin,
)

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.expression import bases


class FirebirdGroupingMixin:

    #: No group-level master gate: ROLLUP, CUBE and GROUPING SETS are three
    #: separate questions, each answered by its own probe.
    __capability_gate__ = False

    def supports_rollup(self) -> bool:
        return True

    def supports_cube(self) -> bool:
        """Firebird has no ``CUBE`` grouping operation."""
        return False

    def supports_grouping_sets(self) -> bool:
        """Firebird has no ``GROUPING SETS`` grouping operation."""
        return False

    def format_grouping_clause(self, expr: "bases.BaseExpression") -> Tuple[str, tuple]:
        """Format a grouping clause, refusing the operations Firebird lacks.

        The shared formatter already consults each probe before spelling, so
        Firebird declares the member here and delegates the formatting rather
        than copying the implementation.
        """
        return AdvancedGroupingMixin.format_grouping_clause(self, expr)
