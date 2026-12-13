# src/rhosocial/activerecord/backend/impl/firebird/mixins/qualify_clause.py
"""Firebird's refusal of the QUALIFY clause, kept with its own domain.

QUALIFY is a distinct capability domain from filtering: the question "can this
dialect filter on the result of a window function inside the same SELECT" has
its own answer, and on Firebird that answer is no. The refusal lives here
rather than in a module named after what it refuses, so
``group_for_provider`` derives ``firebird:qualify_clause`` for it.
"""

from typing import TYPE_CHECKING, Tuple

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.expression.query_parts import QualifyClause

_SUGGESTION_QUALIFY = "Firebird does not support QUALIFY clause. Use subquery or CTE."


class FirebirdUnsupportedQualifyClauseMixin:

    #: No group-level master gate: the QUALIFY answer is this one refusal.
    __capability_gate__ = False

    def format_qualify_clause(self, expr: "QualifyClause") -> Tuple[str, tuple]:
        raise UnsupportedFeatureError(self.name, "QUALIFY clause", _SUGGESTION_QUALIFY)
