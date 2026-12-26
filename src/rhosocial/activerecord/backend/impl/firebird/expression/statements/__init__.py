# rhosocial/activerecord/backend/impl/firebird/expression/statements/__init__.py
"""Firebird-specific statement expressions.

Names are re-exported lazily (PEP 562): importing this namespace does not
import every statement module up front, and each name is resolved from the
module that declares it on first access."""

import importlib

# Public name -> defining module. Private names here stay reachable
# through this package but are not part of __all__.
_EXPORTS = {
    'AlterTableAction': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.alter_table',
    'Any': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.alter_table',
    'BaseExpression': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.blob',
    'CreateTableStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.create_table',
    'Dict': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.dml',
    'Enum': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.comment',
    'FirebirdAlterDomainExpression': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.domain',
    'FirebirdAlterExceptionStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.exception',
    'FirebirdAlterExternalFunctionStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.external_function',
    'FirebirdAlterRoleStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.role',
    'FirebirdAlterUserStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.user',
    'FirebirdAutonomousTransactionDoExpression': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.dml',
    'FirebirdBlobColumnExpression': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.blob',
    'FirebirdBlobLiteralExpression': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.blob',
    'FirebirdCommentMemberName': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.comment',
    'FirebirdCommentObjectType': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.comment',
    'FirebirdCommentOnStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.comment',
    'FirebirdCreateDatabaseStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.database',
    'FirebirdCreateDomainExpression': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.domain',
    'FirebirdCreateExceptionStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.exception',
    'FirebirdCreateExternalFunctionStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.external_function',
    'FirebirdCreateFunctionStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.routine',
    'FirebirdCreatePackageBodyStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.package',
    'FirebirdCreatePackageStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.package',
    'FirebirdCreateProcedureStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.routine',
    'FirebirdCreateRoleStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.role',
    'FirebirdCreateTableStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.create_table',
    'FirebirdCreateUserStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.user',
    'FirebirdDatabaseSecurityMode': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.database',
    'FirebirdDomainAlterMode': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.domain',
    'FirebirdDropDatabaseStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.database',
    'FirebirdDropDomainExpression': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.domain',
    'FirebirdDropExceptionStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.exception',
    'FirebirdDropExternalFunctionStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.external_function',
    'FirebirdDropIdentityAction': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.alter_table',
    'FirebirdDropPackageStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.package',
    'FirebirdDropRoleStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.role',
    'FirebirdDropRoutineStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.routine',
    'FirebirdDropUserStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.user',
    'FirebirdExecuteBlockStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.dml',
    'FirebirdExecuteStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.execute_statement',
    'FirebirdRestartIdentityAction': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.alter_table',
    'FirebirdRoleAlterClause': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.role',
    'FirebirdRoutineBodyKind': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.routine',
    'FirebirdRoutineMode': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.routine',
    'FirebirdSetComputedByAction': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.alter_table',
    'FirebirdSetDomainDataTypeAction': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.domain',
    'FirebirdSetGeneratedAction': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.alter_table',
    'FirebirdSetGeneratorStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.ddl.sequence',
    'FirebirdSetIncrementAction': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.alter_table',
    'FirebirdSetPositionAction': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.alter_table',
    'FirebirdUpdateOrInsertStatement': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.dml',
    'List': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.create_table',
    'Optional': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.blob',
    'Sequence': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.execute_statement',
    'TYPE_CHECKING': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.alter_table',
    'Table': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.create_table',
    'Union': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.database',
    '_normalize_comment_object_type': 'rhosocial.activerecord.backend.impl.firebird.expression.statements.comment',
}

__all__ = [
    'AlterTableAction',
    'Any',
    'BaseExpression',
    'CreateTableStatement',
    'Dict',
    'Enum',
    'FirebirdAutonomousTransactionDoExpression',
    'FirebirdBlobColumnExpression',
    'FirebirdBlobLiteralExpression',
    'FirebirdCommentMemberName',
    'FirebirdCommentObjectType',
    'FirebirdCommentOnStatement',
    'FirebirdCreateDatabaseStatement',
    'FirebirdCreateTableStatement',
    'FirebirdDatabaseSecurityMode',
    'FirebirdDropDatabaseStatement',
    'FirebirdDropIdentityAction',
    'FirebirdExecuteBlockStatement',
    'FirebirdExecuteStatement',
    'FirebirdRestartIdentityAction',
    'FirebirdSetComputedByAction',
    'FirebirdSetGeneratedAction',
    'FirebirdSetIncrementAction',
    'FirebirdSetPositionAction',
    'FirebirdUpdateOrInsertStatement',
    'List',
    'Optional',
    'Sequence',
    'TYPE_CHECKING',
    'Table',
    'Union',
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
