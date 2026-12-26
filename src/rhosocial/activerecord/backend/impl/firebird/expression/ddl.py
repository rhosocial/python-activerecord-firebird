# src/rhosocial/activerecord/backend/impl/firebird/expression/ddl.py
"""Firebird migration-facing DDL surface.

Re-exports base DDL statements/actions and Firebird-specific DDL statements.
Import migration DDL from this module so migrations stay bound to the Firebird
backend's own expression namespace.
"""

from rhosocial.activerecord.backend.expression.statements.ddl_table import (
    CreateTableStatement,
    DropTableStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_alter import (
    AlterTableStatement,
    AlterTableAction,
    AlterTableActionType,
    AddColumnAction,
    DropColumnAction,
    AlterColumnAction,
    AddTableConstraintAction,
    DropTableConstraintAction,
    AlterConstraintAction,
    RenameTableAction,
    RenameColumnAction,
    AddIndexAction,
    DropIndexAction,
    ColumnAlterOperation,
)
from rhosocial.activerecord.backend.expression.statements.ddl_index import (
    CreateIndexStatement,
    DropIndexStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_view import (
    CreateViewStatement,
    DropViewStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_trigger import (
    CreateTriggerStatement,
    DropTriggerStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_function import (
    CreateFunctionStatement,
    DropFunctionStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_sequence import (
    CreateSequenceStatement,
    DropSequenceStatement,
    AlterSequenceStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_domain import (
    CreateDomainStatement,
    AlterDomainStatement,
    DropDomainStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_truncate import (
    TruncateStatement,
)

from .statements.create_table import FirebirdCreateTableStatement
from .statements.alter_table import (
    FirebirdSetGeneratedAction,
    FirebirdRestartIdentityAction,
    FirebirdSetIncrementAction,
    FirebirdDropIdentityAction,
    FirebirdSetPositionAction,
    FirebirdSetComputedByAction,
)
from .statements.database import (
    FirebirdCreateDatabaseStatement,
    FirebirdDropDatabaseStatement,
)
from .statements.comment import FirebirdCommentOnStatement
from .statements.ddl.domain import (
    FirebirdCreateDomainExpression,
    FirebirdAlterDomainExpression,
    FirebirdDropDomainExpression,
    FirebirdSetDomainDataTypeAction,
    FirebirdDomainAlterMode,
)
from .statements.ddl.sequence import (
    FirebirdCreateSequenceStatement,
    FirebirdSetGeneratorStatement,
)
from .statements.ddl.routine import (
    FirebirdCreateProcedureStatement,
    FirebirdCreateFunctionStatement,
    FirebirdDropRoutineStatement,
    FirebirdRoutineMode,
    FirebirdRoutineBodyKind,
)
from .statements.ddl.exception import (
    FirebirdCreateExceptionStatement,
    FirebirdAlterExceptionStatement,
    FirebirdDropExceptionStatement,
)
from .statements.ddl.package import (
    FirebirdCreatePackageStatement,
    FirebirdCreatePackageBodyStatement,
    FirebirdDropPackageStatement,
)
from .statements.ddl.external_function import (
    FirebirdCreateExternalFunctionStatement,
    FirebirdAlterExternalFunctionStatement,
    FirebirdDropExternalFunctionStatement,
)

__all__ = [
    "CreateTableStatement",
    "DropTableStatement",
    "TruncateStatement",
    "AlterTableStatement",
    "AlterTableAction",
    "AlterTableActionType",
    "AddColumnAction",
    "DropColumnAction",
    "AlterColumnAction",
    "AddTableConstraintAction",
    "DropTableConstraintAction",
    "AlterConstraintAction",
    "RenameTableAction",
    "RenameColumnAction",
    "AddIndexAction",
    "DropIndexAction",
    "ColumnAlterOperation",
    "CreateIndexStatement",
    "DropIndexStatement",
    "CreateViewStatement",
    "DropViewStatement",
    "CreateTriggerStatement",
    "DropTriggerStatement",
    "CreateFunctionStatement",
    "DropFunctionStatement",
    "CreateSequenceStatement",
    "DropSequenceStatement",
    "AlterSequenceStatement",
    "CreateDomainStatement",
    "AlterDomainStatement",
    "DropDomainStatement",
    "FirebirdCreateTableStatement",
    "FirebirdSetGeneratedAction",
    "FirebirdRestartIdentityAction",
    "FirebirdSetIncrementAction",
    "FirebirdDropIdentityAction",
    "FirebirdSetPositionAction",
    "FirebirdSetComputedByAction",
    "FirebirdCreateDatabaseStatement",
    "FirebirdDropDatabaseStatement",
    "FirebirdCommentOnStatement",
    "FirebirdCreateDomainExpression",
    "FirebirdAlterDomainExpression",
    "FirebirdDropDomainExpression",
    "FirebirdSetDomainDataTypeAction",
    "FirebirdDomainAlterMode",
    "FirebirdCreateSequenceStatement",
    "FirebirdSetGeneratorStatement",
    "FirebirdCreateProcedureStatement",
    "FirebirdCreateFunctionStatement",
    "FirebirdDropRoutineStatement",
    "FirebirdRoutineMode",
    "FirebirdRoutineBodyKind",
    "FirebirdCreateExceptionStatement",
    "FirebirdAlterExceptionStatement",
    "FirebirdDropExceptionStatement",
    "FirebirdCreatePackageStatement",
    "FirebirdCreatePackageBodyStatement",
    "FirebirdDropPackageStatement",
    "FirebirdCreateExternalFunctionStatement",
    "FirebirdAlterExternalFunctionStatement",
    "FirebirdDropExternalFunctionStatement",
]
