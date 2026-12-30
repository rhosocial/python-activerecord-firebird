# src/rhosocial/activerecord/backend/impl/firebird/expression/statements/create_table.py
"""Firebird-specific CREATE TABLE expression.

Firebird adds two table-creation clauses with no generic equivalent:

* ``on_commit_delete`` -- ``ON COMMIT DELETE ROWS`` (``True``) or
  ``ON COMMIT PRESERVE ROWS`` (``False``) for global temporary tables.
* ``external_file`` -- ``EXTERNAL FILE '<path>'`` for external tables.

They live on ``FirebirdCreateTableStatement`` (deriving the generic
``CreateTableStatement``) and are formatted by the Firebird
``format_create_table_statement`` override, which accepts both the generic and
the Firebird-specific instance and reads the table off ``expr.table``.
"""

from typing import TYPE_CHECKING, List, Optional

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements.ddl_table import (
    CreateTableStatement,
)

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.dialect import SQLDialectBase
    from rhosocial.activerecord.backend.expression.statements.ddl_table import (
        ColumnDefinition,
        CreateTableOptions,
        IndexDefinition,
        StorageOptionsExpression,
        TableConstraint,
    )
    from rhosocial.activerecord.backend.expression.statements.ddl_partition import (
        PartitionClause,
    )


class FirebirdCreateTableStatement(CreateTableStatement):
    """A Firebird CREATE TABLE statement extending the generic one.

    Adds the Firebird-only ``on_commit_delete`` / ``external_file`` table
    clauses.

    ``table`` is the same :class:`Table` object the generic expression takes,
    not ``Any``. The previous ``Any`` annotation said nothing while the formatter
    quietly used only ``expr.table_name``, which is how a reference's
    ``schema_name`` could be dropped without anyone noticing. The Firebird
    formatter reads ``expr.table`` and the object formats itself, so the
    annotation describes what is actually consumed.
    """

    def __init__(
        self,
        dialect: "SQLDialectBase",
        table: "Table",
        columns: List["ColumnDefinition"],
        indexes: Optional[List["IndexDefinition"]] = None,
        table_constraints: Optional[List["TableConstraint"]] = None,
        temporary: bool = False,
        if_not_exists: bool = False,
        inherits: Optional[List[str]] = None,
        tablespace: Optional[str] = None,
        storage_options: Optional["StorageOptionsExpression"] = None,
        *,
        partition: Optional["PartitionClause"] = None,
        table_options: Optional["CreateTableOptions"] = None,
        on_commit_delete: Optional[bool] = None,
        external_file: Optional[str] = None,
    ):
        super().__init__(
            dialect,
            table,
            columns,
            indexes=indexes,
            table_constraints=table_constraints,
            temporary=temporary,
            if_not_exists=if_not_exists,
            inherits=inherits,
            tablespace=tablespace,
            storage_options=storage_options,
            partition=partition,
            table_options=table_options,
        )
        self.on_commit_delete = on_commit_delete
        self.external_file = external_file


__all__ = [
    "FirebirdCreateTableStatement",
]
