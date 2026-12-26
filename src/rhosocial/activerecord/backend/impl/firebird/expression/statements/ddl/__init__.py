# src/rhosocial/activerecord/backend/impl/firebird/expression/statements/ddl/__init__.py
"""Firebird-specific DDL statement expressions.

Names are re-exported lazily (PEP 562): importing this namespace does not
import every DDL module up front, and each name is resolved from the module
that declares it on first access.
"""

import importlib
from typing import Any, Dict, List

_RE_EXPORTS: Dict[str, str] = {
    "FirebirdAlterDomainExpression": ".domain",
    "FirebirdCreateDomainExpression": ".domain",
    "FirebirdDomainAlterMode": ".domain",
    "FirebirdDropDomainExpression": ".domain",
    "FirebirdSetDomainDataTypeAction": ".domain",
    "FirebirdAlterExceptionStatement": ".exception",
    "FirebirdCreateExceptionStatement": ".exception",
    "FirebirdDropExceptionStatement": ".exception",
    "FirebirdAlterExternalFunctionStatement": ".external_function",
    "FirebirdCreateExternalFunctionStatement": ".external_function",
    "FirebirdDropExternalFunctionStatement": ".external_function",
    "FirebirdCreatePackageBodyStatement": ".package",
    "FirebirdCreatePackageStatement": ".package",
    "FirebirdDropPackageStatement": ".package",
    "FirebirdCreateFunctionStatement": ".routine",
    "FirebirdCreateProcedureStatement": ".routine",
    "FirebirdDropRoutineStatement": ".routine",
    "FirebirdRoutineBodyKind": ".routine",
    "FirebirdRoutineMode": ".routine",
    "FirebirdAlterRoleStatement": ".role",
    "FirebirdCreateRoleStatement": ".role",
    "FirebirdDropRoleStatement": ".role",
    "FirebirdRoleAlterClause": ".role",
    "FirebirdCreateSequenceStatement": ".sequence",
    "FirebirdSetGeneratorStatement": ".sequence",
    "FirebirdAlterUserStatement": ".user",
    "FirebirdCreateUserStatement": ".user",
    "FirebirdDropUserStatement": ".user",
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
