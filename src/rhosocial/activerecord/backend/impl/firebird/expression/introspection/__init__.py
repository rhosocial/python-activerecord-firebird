# rhosocial/activerecord/backend/impl/firebird/expression/introspection/__init__.py
"""Firebird-specific introspection query expressions.

Names are re-exported lazily (PEP 562): importing this namespace does not
import every declaring module up front, and each name is resolved from the
module that declares it on first access."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'BaseExpression': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'ColumnDataProfileQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdCharsetListQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdCollationListQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdColumnDataProfileQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdConstraintListQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdDependencyQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdDomainInfoQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdDomainListQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdExceptionInfoQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdExceptionListQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdFunctionArgumentQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdFunctionListQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdGeneratorListQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdGeneratorValueQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdPrivilegeQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdProcedureListQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdProcedureParameterQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdPublicationListQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdRoleListQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'FirebirdViewRelationQueryStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'Optional': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'Sequence': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.firebird.expression.introspection.introspection',
}

__all__ = [
    'BaseExpression',
    'ColumnDataProfileQueryStatement',
    'FirebirdCharsetListQueryStatement',
    'FirebirdCollationListQueryStatement',
    'FirebirdColumnDataProfileQueryStatement',
    'FirebirdConstraintListQueryStatement',
    'FirebirdDependencyQueryStatement',
    'FirebirdDomainInfoQueryStatement',
    'FirebirdDomainListQueryStatement',
    'FirebirdExceptionInfoQueryStatement',
    'FirebirdExceptionListQueryStatement',
    'FirebirdFunctionArgumentQueryStatement',
    'FirebirdFunctionListQueryStatement',
    'FirebirdGeneratorListQueryStatement',
    'FirebirdGeneratorValueQueryStatement',
    'FirebirdPrivilegeQueryStatement',
    'FirebirdProcedureListQueryStatement',
    'FirebirdProcedureParameterQueryStatement',
    'FirebirdPublicationListQueryStatement',
    'FirebirdRoleListQueryStatement',
    'FirebirdViewRelationQueryStatement',
    'Optional',
    'Sequence',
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
