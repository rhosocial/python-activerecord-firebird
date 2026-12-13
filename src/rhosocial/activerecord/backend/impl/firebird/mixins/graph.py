# src/rhosocial/activerecord/backend/impl/firebird/mixins/graph.py
"""Firebird's refusal of the graph MATCH clause, kept with the graph domain.

Firebird has no SQL/PGQ property-graph query surface at all -- no
``CREATE PROPERTY GRAPH``, no ``MATCH`` clause -- so this backend's whole graph
answer is the refusal. It lives here, beside the graph domain, rather than in a
module named after what it refuses, so ``group_for_provider`` derives
``firebird:graph`` for it.
"""

from typing import Any, Tuple

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

_SUGGESTION_GRAPH_MATCH = "Firebird does not support graph MATCH clause."


class FirebirdUnsupportedGraphMixin:

    #: No group-level master gate: the graph answer is this one refusal.
    __capability_gate__ = False

    def format_match_clause(self, expr: Any) -> Tuple[str, tuple]:
        raise UnsupportedFeatureError(self.name, "graph MATCH clause", _SUGGESTION_GRAPH_MATCH)
