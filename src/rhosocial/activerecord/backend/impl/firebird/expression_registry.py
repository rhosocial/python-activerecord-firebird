# src/rhosocial/activerecord/backend/impl/firebird/expression_registry.py
"""Firebird's expression table: core's kinds merged with Firebird's own.

``FIREBIRD_EXPRESSIONS`` is the mapping this backend's expression package
declares. The published table is the merge of core's mapping and that one --
never a sibling backend's, and no dialect takes part.

Both mappings are data (``kind -> fully qualified class name``); resolution
imports a class only when an artifact names its kind.
"""

from rhosocial.activerecord.backend.expression_registry import (
    CORE_EXPRESSIONS,
    ExpressionRegistry,
    collect_expressions,
    merge_expressions,
)

#: The kinds Firebird's own expression package declares.
FIREBIRD_EXPRESSIONS = collect_expressions(
    "rhosocial.activerecord.backend.impl.firebird.expression"
)

#: Firebird's table: core's kinds plus Firebird's own, frozen.
FIREBIRD_EXPRESSION_REGISTRY = ExpressionRegistry(
    merge_expressions(CORE_EXPRESSIONS, FIREBIRD_EXPRESSIONS)
).freeze()

__all__ = ["FIREBIRD_EXPRESSIONS", "FIREBIRD_EXPRESSION_REGISTRY"]
