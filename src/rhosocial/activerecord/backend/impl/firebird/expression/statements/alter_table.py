# src/rhosocial/activerecord/backend/impl/firebird/expression/statements/alter_table.py
"""Firebird-specific ALTER TABLE ALTER COLUMN action expressions.

These action classes extend the core ``AlterTableAction`` hierarchy so the
generic ``AlterTableStatement`` / ``format_alter_table_statement`` formatter
can drive Firebird-only identity and column-ordering clauses:
  - SET GENERATED {ALWAYS | BY DEFAULT}
  - RESTART [WITH value]
  - SET INCREMENT [BY] n
  - DROP IDENTITY
  - POSITION n

Each action delegates SQL generation to the dialect's ``format_*_action``
method, following the Expression-Dialect separation pattern.  The class names
carry the ``Action`` suffix so the kind derived from the class name is the same
word the formatter is named after -- the same repair core made to its own
``AddColumn`` / ``DropColumn`` family (kind is always computed from the class
name, never stored, so a suffix that only lives in ``format_method`` is a kind
the three identity sources disagree about).
"""

from typing import TYPE_CHECKING, Any

from rhosocial.activerecord.backend.expression.statements.ddl_alter import (
    AlterTableAction,
    AlterTableActionType,
)

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.dialect import SQLDialectBase


class FirebirdSetGeneratedAction(AlterTableAction):
    """ALTER TABLE ... ALTER COLUMN ... SET GENERATED {ALWAYS | BY DEFAULT}."""

    action_type = AlterTableActionType.SET_GENERATED

    def __init__(self, dialect: "SQLDialectBase", column_name: str, generated: str = "BY DEFAULT"):
        super().__init__(dialect)
        self.column_name: str = column_name
        self.generated: str = generated

    @property
    def format_method(self) -> str:
        return "format_set_generated_action"


class FirebirdRestartIdentityAction(AlterTableAction):
    """ALTER TABLE ... ALTER COLUMN ... RESTART [WITH value]."""

    action_type = AlterTableActionType.RESTART_IDENTITY

    def __init__(
        self, dialect: "SQLDialectBase", column_name: str, restart_with: Any = None
    ):
        super().__init__(dialect)
        self.column_name: str = column_name
        self.restart_with: Any = restart_with

    @property
    def format_method(self) -> str:
        return "format_restart_identity_action"


class FirebirdSetIncrementAction(AlterTableAction):
    """ALTER TABLE ... ALTER COLUMN ... SET INCREMENT [BY] n."""

    action_type = AlterTableActionType.SET_INCREMENT

    def __init__(self, dialect: "SQLDialectBase", column_name: str, increment: Any):
        super().__init__(dialect)
        self.column_name: str = column_name
        self.increment: Any = increment

    @property
    def format_method(self) -> str:
        return "format_set_increment_action"


class FirebirdDropIdentityAction(AlterTableAction):
    """ALTER TABLE ... ALTER COLUMN ... DROP IDENTITY."""

    action_type = AlterTableActionType.DROP_IDENTITY

    def __init__(self, dialect: "SQLDialectBase", column_name: str):
        super().__init__(dialect)
        self.column_name: str = column_name

    @property
    def format_method(self) -> str:
        return "format_drop_identity_action"


class FirebirdSetPositionAction(AlterTableAction):
    """ALTER TABLE ... ALTER COLUMN ... POSITION n."""

    action_type = AlterTableActionType.SET_POSITION

    def __init__(self, dialect: "SQLDialectBase", column_name: str, position: Any):
        super().__init__(dialect)
        self.column_name: str = column_name
        self.position: Any = position

    @property
    def format_method(self) -> str:
        return "format_set_position_action"


class FirebirdSetComputedByAction(AlterTableAction):
    """ALTER TABLE ... ALTER COLUMN ... COMPUTED BY (<expression>).

    Firebird allows replacing a computed column's expression with a new one via
    ``ALTER COLUMN <col> COMPUTED BY (<expr>)``. Dropping computedness is not
    expressed as a standalone Firebird ALTER COLUMN clause, so only the
    set/replace form is provided here.
    """

    action_type = AlterTableActionType.SET_COMPUTED_BY

    def __init__(self, dialect: "SQLDialectBase", column_name: str, computed_by: str):
        super().__init__(dialect)
        self.column_name: str = column_name
        self.computed_by: str = computed_by

    @property
    def format_method(self) -> str:
        return "format_set_computed_by_action"


__all__ = [
    "FirebirdSetGeneratedAction",
    "FirebirdRestartIdentityAction",
    "FirebirdSetIncrementAction",
    "FirebirdDropIdentityAction",
    "FirebirdSetPositionAction",
    "FirebirdSetComputedByAction",
]
