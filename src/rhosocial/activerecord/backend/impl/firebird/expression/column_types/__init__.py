# rhosocial/activerecord/backend/impl/firebird/expression/column_types/__init__.py
"""Firebird-specific column type expressions.

Names are re-exported lazily (PEP 562): importing this namespace does not
import every declaring module up front, and each name is resolved from the
module that declares it on first access."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'FirebirdAlterDomainExpression': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.domain',
    'ColumnDefinition': 'rhosocial.activerecord.backend.impl.firebird.expression.column_types.column',
    'ColumnOptions': 'rhosocial.activerecord.backend.impl.firebird.expression.column_types.column',
    'FirebirdBlobColumnExpression': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.blob',
    'FirebirdColumnDefinition': 'rhosocial.activerecord.backend.impl.firebird.expression.column_types.column',
    'FirebirdColumnOptions': 'rhosocial.activerecord.backend.impl.firebird.expression.column_types.column',
    'Optional': 'rhosocial.activerecord.backend.impl.firebird.expression.column_types.column',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.firebird.expression.column_types.column',
}

__all__ = [
    'ColumnDefinition',
    'ColumnOptions',
    'FirebirdColumnDefinition',
    'FirebirdColumnOptions',
    'Optional',
    'TYPE_CHECKING',
]


def __getattr__(name):
    """Resolve a public name from this namespace lazily (no import cycles)."""
    module_name = _EXPORTS.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module = importlib.import_module(module_name)
    value = vars(module)[name]
    globals()[name] = value
    return value
