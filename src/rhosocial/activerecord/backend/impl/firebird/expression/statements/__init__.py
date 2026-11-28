# src/rhosocial/activerecord/backend/impl/firebird/expression/statements/__init__.py
"""Firebird-specific statement expressions.

Names are re-exported lazily (PEP 562): importing this namespace does not
import every statement module up front, and each name is resolved from the
module that declares it on first access.
"""

import importlib
from typing import Any, Dict, List

_RE_EXPORTS: Dict[str, str] = {
    "FirebirdSetGeneratedAction": ".alter_table",
    "FirebirdRestartIdentityAction": ".alter_table",
    "FirebirdSetIncrementAction": ".alter_table",
    "FirebirdDropIdentityAction": ".alter_table",
    "FirebirdSetPositionAction": ".alter_table",
    "FirebirdBlobColumnExpression": ".blob",
    "FirebirdBlobLiteralExpression": ".blob",
    "FirebirdCommentObjectType": ".comment",
    "FirebirdCommentOnStatement": ".comment",
    "FirebirdCreateTableStatement": ".create_table",
    "FirebirdDatabaseSecurityMode": ".database",
    "FirebirdCreateDatabaseStatement": ".database",
    "FirebirdDropDatabaseStatement": ".database",
    "FirebirdAlterDomainExpression": ".ddl.domain",
    "FirebirdAlterExceptionStatement": ".ddl.exception",
    "FirebirdAlterExternalFunctionStatement": ".ddl.external_function",
    "FirebirdAlterRoleStatement": ".ddl.role",
    "FirebirdAlterUserStatement": ".ddl.user",
    "FirebirdCreateDomainExpression": ".ddl.domain",
    "FirebirdCreateExceptionStatement": ".ddl.exception",
    "FirebirdCreateExternalFunctionStatement": ".ddl.external_function",
    "FirebirdCreateFunctionStatement": ".ddl.routine",
    "FirebirdCreatePackageBodyStatement": ".ddl.package",
    "FirebirdCreatePackageStatement": ".ddl.package",
    "FirebirdCreateProcedureStatement": ".ddl.routine",
    "FirebirdCreateRoleStatement": ".ddl.role",
    "FirebirdCreateUserStatement": ".ddl.user",
    "FirebirdDomainAlterMode": ".ddl.domain",
    "FirebirdDropDomainExpression": ".ddl.domain",
    "FirebirdSetDomainDataTypeAction": ".ddl.domain",
    "FirebirdDropExceptionStatement": ".ddl.exception",
    "FirebirdDropExternalFunctionStatement": ".ddl.external_function",
    "FirebirdDropPackageStatement": ".ddl.package",
    "FirebirdDropRoleStatement": ".ddl.role",
    "FirebirdDropRoutineStatement": ".ddl.routine",
    "FirebirdDropUserStatement": ".ddl.user",
    "FirebirdRoleAlterClause": ".ddl.role",
    "FirebirdRoutineMode": ".ddl.routine",
    "FirebirdCreateSequenceStatement": ".ddl.sequence",
    "FirebirdAutonomousTransactionDoExpression": ".dml",
    "FirebirdExecuteBlockStatement": ".dml",
    "FirebirdUpdateOrInsertStatement": ".dml",
    "FirebirdExecuteStatement": ".execute_statement",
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
