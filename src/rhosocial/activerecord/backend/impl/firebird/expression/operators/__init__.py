# rhosocial/activerecord/backend/impl/firebird/expression/operators/__init__.py
"""Firebird-specific operator/action expressions.

Names are re-exported lazily (PEP 562): importing this namespace does not
import every declaring module up front, and each name is resolved from the
module that declares it on first access."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'FirebirdDropIdentityAction': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.alter_table',
    'FirebirdRestartIdentityAction': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.alter_table',
    'FirebirdSetComputedByAction': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.alter_table',
    'FirebirdSetGeneratedAction': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.alter_table',
    'FirebirdSetIncrementAction': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.alter_table',
    'FirebirdSetPositionAction': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.alter_table',
}

__all__ = [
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
