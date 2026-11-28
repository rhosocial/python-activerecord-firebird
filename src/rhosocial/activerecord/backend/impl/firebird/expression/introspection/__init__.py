# src/rhosocial/activerecord/backend/impl/firebird/expression/introspection/__init__.py
"""Firebird-specific introspection query expressions.

Names are re-exported lazily (PEP 562): importing this namespace does not
import every declaring module up front, and each name is resolved from the
module that declares it on first access.
"""

import importlib
from typing import Any, Dict, List

_RE_EXPORTS: Dict[str, str] = {
    "FirebirdCharsetListQueryStatement": ".introspection",
    "FirebirdCollationListQueryStatement": ".introspection",
    "FirebirdColumnDataProfileQueryStatement": ".introspection",
    "FirebirdConstraintListQueryStatement": ".introspection",
    "FirebirdDependencyQueryStatement": ".introspection",
    "FirebirdDomainInfoQueryStatement": ".introspection",
    "FirebirdDomainListQueryStatement": ".introspection",
    "FirebirdExceptionInfoQueryStatement": ".introspection",
    "FirebirdExceptionListQueryStatement": ".introspection",
    "FirebirdFunctionArgumentQueryStatement": ".introspection",
    "FirebirdFunctionListQueryStatement": ".introspection",
    "FirebirdGeneratorListQueryStatement": ".introspection",
    "FirebirdGeneratorValueQueryStatement": ".introspection",
    "FirebirdPrivilegeQueryStatement": ".introspection",
    "FirebirdProcedureListQueryStatement": ".introspection",
    "FirebirdProcedureParameterQueryStatement": ".introspection",
    "FirebirdPublicationListQueryStatement": ".introspection",
    "FirebirdRoleListQueryStatement": ".introspection",
    "FirebirdViewRelationQueryStatement": ".introspection",
}

__all__: List[str] = sorted(_RE_EXPORTS)


def __getattr__(name: str) -> Any:
    """Resolve a re-exported name from its declaring module on first access."""
    try:
        module_name = _RE_EXPORTS[name]
    except KeyError:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from None
    module = importlib.import_module(module_name, __name__)
    value = vars(module)[name]
    globals()[name] = value
    return value


def __dir__() -> List[str]:
    return sorted(set(globals()) | set(_RE_EXPORTS))
