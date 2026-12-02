# src/rhosocial/activerecord/backend/impl/firebird/mixins/dml.py
"""Firebird DML operations mixin — INSERT/UPDATE/DELETE with RETURNING."""

from typing import Any, List, Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression.bases import BaseExpression
from rhosocial.activerecord.backend.expression.objects import Table

from .version_boundaries import _norm_version

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.statements import (
        InsertStatement,
        UpdateStatement,
        DeleteStatement,
        MergeStatement,
    )
    from ..expression.statements import (
        FirebirdExecuteStatement,
        FirebirdExecuteBlockStatement,
        FirebirdAutonomousTransactionDoExpression,
        FirebirdUpdateOrInsertStatement,
    )


class FirebirdDMLOperationMixin:

    #: This module aggregates DML statement kinds; it answers no single question.
    __capability_kind__ = "container"

    def format_insert_statement(self, expr: "InsertStatement") -> Tuple[str, tuple]:
        """Render INSERT INTO <target> <columns> <source> [RETURNING ...].

        Raises:
            TypeError: ``InsertStatement.into`` is not a Table. Another object
                kind would have had its own name rendered as the INTO target.
            UnsupportedFeatureError: An ON CONFLICT clause was requested, which
                Firebird has no syntax for and which would otherwise be dropped.
        """
        if not isinstance(expr.into, Table):
            raise TypeError(
                f"InsertStatement.into must be a Table, "
                f"got {type(expr.into).__name__}"
            )
        if expr.on_conflict:
            # Firebird has no ON CONFLICT clause; raise instead of silently
            # dropping the clause via the shared capability gate.
            self.format_on_conflict_clauses(expr)

        all_params: List[Any] = []

        table_sql, table_params = expr.into.to_sql()
        all_params.extend(table_params)

        columns_sql = ""
        if expr.columns:
            columns_sql = "(" + ", ".join(self.format_identifier(c) for c in expr.columns) + ")"

        from rhosocial.activerecord.backend.expression.statements import (
            DefaultValuesSource,
            ValuesSource,
            SelectSource,
        )

        source_sql = ""
        if isinstance(expr.source, DefaultValuesSource):
            source_sql = "DEFAULT VALUES"
        elif isinstance(expr.source, ValuesSource):
            # The values source is the base's to render: it owns the one
            # judgment that matters here -- a cell is either an expression
            # (rendered through its own ``to_sql()``) or a bare host value
            # (bound behind a placeholder) -- and re-implementing the loop
            # here is how a bare value used to crash on ``to_sql``.
            source_sql, source_params = self.format_insert_values_source(expr.source)
            all_params.extend(source_params)
        elif isinstance(expr.source, SelectSource):
            s_sql, s_params = expr.source.select_query.to_sql()
            source_sql = s_sql
            all_params.extend(s_params)

        sql = f"INSERT INTO {table_sql} {columns_sql} {source_sql}".strip()

        if expr.returning:
            returning_sql, returning_params = self.format_returning_clause(expr.returning)
            sql += f" {returning_sql}"
            all_params.extend(returning_params)

        return sql, tuple(all_params)

    def format_update_statement(self, expr: "UpdateStatement") -> Tuple[str, tuple]:
        """Render UPDATE <target> SET ... [WHERE ...] [RETURNING ...].

        Raises:
            TypeError: ``UpdateStatement.table`` is not a Table. Another object
                kind would have had its own name rendered as the UPDATE target.
        """
        if not isinstance(expr.table, Table):
            raise TypeError(
                f"UpdateStatement.table must be a Table, "
                f"got {type(expr.table).__name__}"
            )
        all_params: List[Any] = []

        table_sql, table_params = expr.table.to_sql()
        all_params.extend(table_params)

        set_parts = []
        for col, val in expr.assignments.items():
            col_str = self.format_identifier(col)
            # The question is what the slot holds, answered by the class
            # rather than by probing -- the same judgment the core's
            # ``format_insert_values_source`` makes for a VALUES cell.
            if isinstance(val, BaseExpression):
                val_sql, val_params = val.to_sql()
                set_parts.append(f"{col_str} = {val_sql}")
                all_params.extend(val_params)
            else:
                all_params.append(val)
                set_parts.append(f"{col_str} = {self.get_parameter_placeholder()}")

        sql = f"UPDATE {table_sql} SET {', '.join(set_parts)}"

        if expr.where:
            where_sql, where_params = expr.where.to_sql()
            sql += f" {where_sql}"
            all_params.extend(where_params)

        if expr.returning:
            returning_sql, returning_params = self.format_returning_clause(expr.returning)
            sql += f" {returning_sql}"
            all_params.extend(returning_params)

        return sql, tuple(all_params)

    def format_delete_statement(self, expr: "DeleteStatement") -> Tuple[str, tuple]:
        """Render DELETE FROM <target> [WHERE ...] [RETURNING ...].

        Raises:
            TypeError: An entry of ``DeleteStatement.tables`` is not a Table.
                Another object kind would have had its own name rendered after
                DELETE FROM. Every entry is checked, not just the one this
                renderer reads, so a bad entry cannot hide behind a good one at
                position 0.
        """
        for position, entry in enumerate(expr.tables):
            if not isinstance(entry, Table):
                raise TypeError(
                    f"DeleteStatement.tables must hold Table instances, "
                    f"got {type(entry).__name__} at position {position}"
                )
        all_params: List[Any] = []

        table_sql, table_params = expr.tables[0].to_sql()
        all_params.extend(table_params)

        sql = f"DELETE FROM {table_sql}"

        if expr.where:
            where_sql, where_params = expr.where.to_sql()
            sql += f" {where_sql}"
            all_params.extend(where_params)

        if expr.returning:
            returning_sql, returning_params = self.format_returning_clause(expr.returning)
            sql += f" {returning_sql}"
            all_params.extend(returning_params)

        return sql, tuple(all_params)

    def format_update_or_insert_statement(self, expr: "FirebirdUpdateOrInsertStatement") -> Tuple[str, tuple]:
        table_name = expr.table
        insert_columns = expr.insert_columns
        insert_values = expr.insert_values
        match_columns = expr.match_columns
        returning_columns = expr.returning_columns

        all_params = list(insert_values)

        cols_str = ', '.join(self.format_identifier(c) for c in insert_columns)
        val_strs = ', '.join(self.get_parameter_placeholder() for _ in insert_values)
        match_str = ', '.join(self.format_identifier(c) for c in match_columns)

        parts = [
            f"UPDATE OR INSERT INTO {self.format_table_reference(table_name)}",
            f"({cols_str})",
            f"VALUES ({val_strs})",
            f"MATCHING ({match_str})",
        ]

        if returning_columns:
            ret_str = ', '.join(self.format_identifier(c) for c in returning_columns)
            parts.append(f"RETURNING {ret_str}")

        return ' '.join(parts), tuple(all_params)

    def format_merge_statement(self, expr: "MergeStatement") -> Tuple[str, tuple]:
        """Format MERGE statement using Firebird's supported syntax.

        Firebird supports MERGE since 2.1. The ``WHEN MATCHED THEN
        DELETE`` branch and the SQL:2008 multi-WHEN form require Firebird
        3.0, and ``WHEN NOT MATCHED BY SOURCE`` requires Firebird 5.0.
        DELETE is only legal in the ``WHEN MATCHED`` and ``WHEN NOT
        MATCHED BY SOURCE`` branches; the ``WHEN NOT MATCHED`` branch may
        only INSERT.

        Raises:
            TypeError: ``MergeStatement.target_table`` is not a Table. Another
                object kind would have had its own name rendered as the merge
                target.
            UnsupportedFeatureError: The branch structure is not one Firebird's
                grammar accepts at this engine version.
        """
        from rhosocial.activerecord.backend.expression.statements import MergeActionType

        if not isinstance(expr.target_table, Table):
            raise TypeError(
                f"MergeStatement.target_table must be a Table, "
                f"got {type(expr.target_table).__name__}"
            )

        version = getattr(self, 'version', (2, 5, 0))

        all_params: List[Any] = []
        target_sql, target_params = expr.target_table.to_sql()
        all_params.extend(target_params)
        source_sql, source_params = expr.source.to_sql()
        all_params.extend(source_params)
        on_sql, on_params = expr.on_condition.to_sql()
        all_params.extend(on_params)

        merge_sql_parts = [f"MERGE INTO {target_sql}", f"USING {source_sql}", f"ON {on_sql}"]

        for action in expr.when_matched:
            action_sql_parts = []
            if action.condition:
                cond_sql, cond_params = action.condition.to_sql()
                action_sql_parts.append(f"WHEN MATCHED AND {cond_sql}")
                all_params.extend(cond_params)
            else:
                action_sql_parts.append("WHEN MATCHED")

            if action.action_type == MergeActionType.UPDATE:
                assignments = []
                for col, as_expr in action.assignments.items():
                    as_sql, as_params = as_expr.to_sql()
                    assignments.append(f"{self.format_identifier(col)} = {as_sql}")
                    all_params.extend(as_params)
                action_sql_parts.append(f"THEN UPDATE SET {', '.join(assignments)}")
            elif action.action_type == MergeActionType.DELETE:
                if _norm_version(version) < (3, 0, 0):
                    raise UnsupportedFeatureError(
                        self.name,
                        "MERGE ... WHEN MATCHED THEN DELETE",
                        "Firebird 3.0 or later is required for the DELETE "
                        "branch in a MERGE statement.",
                    )
                action_sql_parts.append("THEN DELETE")
            merge_sql_parts.append(" ".join(action_sql_parts))

        for action in expr.when_not_matched:
            action_sql_parts = []
            if action.condition:
                cond_sql, cond_params = action.condition.to_sql()
                action_sql_parts.append(f"WHEN NOT MATCHED AND {cond_sql}")
                all_params.extend(cond_params)
            else:
                action_sql_parts.append("WHEN NOT MATCHED")

            if action.action_type == MergeActionType.INSERT:
                insert_cols, insert_vals = [], []
                for col, val_expr in action.assignments.items():
                    insert_cols.append(self.format_identifier(col))
                    val_sql, val_params = val_expr.to_sql()
                    insert_vals.append(val_sql)
                    all_params.extend(val_params)
                if not insert_cols:
                    raise UnsupportedFeatureError(
                        self.name,
                        "MERGE ... WHEN NOT MATCHED THEN INSERT DEFAULT VALUES",
                        "Firebird requires an explicit INSERT column list in "
                        "the WHEN NOT MATCHED branch.",
                    )
                action_sql_parts.append(
                    f"THEN INSERT ({', '.join(insert_cols)}) VALUES ({', '.join(insert_vals)})"
                )
            else:
                raise UnsupportedFeatureError(
                    self.name,
                    "MERGE ... WHEN NOT MATCHED THEN DELETE",
                    "Firebird only allows INSERT in the WHEN NOT MATCHED "
                    "branch. Use WHEN NOT MATCHED BY SOURCE THEN DELETE "
                    "(Firebird 5.0) for deletes.",
                )
            merge_sql_parts.append(" ".join(action_sql_parts))

        for action in expr.when_not_matched_by_source:
            if _norm_version(version) < (5, 0, 0):
                raise UnsupportedFeatureError(
                    self.name,
                    "MERGE ... WHEN NOT MATCHED BY SOURCE",
                    "Firebird 5.0 or later is required for WHEN NOT MATCHED "
                    "BY SOURCE.",
                )
            action_sql_parts = []
            if action.condition:
                cond_sql, cond_params = action.condition.to_sql()
                action_sql_parts.append(f"WHEN NOT MATCHED BY SOURCE AND {cond_sql}")
                all_params.extend(cond_params)
            else:
                action_sql_parts.append("WHEN NOT MATCHED BY SOURCE")

            if action.action_type == MergeActionType.UPDATE:
                assignments = []
                for col, as_expr in action.assignments.items():
                    as_sql, as_params = as_expr.to_sql()
                    assignments.append(f"{self.format_identifier(col)} = {as_sql}")
                    all_params.extend(as_params)
                action_sql_parts.append(f"THEN UPDATE SET {', '.join(assignments)}")
            elif action.action_type == MergeActionType.DELETE:
                action_sql_parts.append("THEN DELETE")
            merge_sql_parts.append(" ".join(action_sql_parts))

        return " ".join(merge_sql_parts), tuple(all_params)

    def format_execute_block_statement(self, expr: "FirebirdExecuteBlockStatement") -> Tuple[str, tuple]:
        block = expr.block
        params = expr.params

        all_params = []
        if params:
            param_defs = []
            for name, (param_type, value) in params.items():
                param_defs.append(f"{name} {param_type} = {self.p()}")
                all_params.append(value)
            sql = f"EXECUTE BLOCK ({', '.join(param_defs)})\nAS\nBEGIN\n{block}\nEND"
        else:
            sql = f"EXECUTE BLOCK\nAS\nBEGIN\n{block}\nEND"
        return sql, tuple(all_params)

    def format_execute_statement(self, expr: "FirebirdExecuteStatement") -> Tuple[str, tuple]:
        """Format EXECUTE STATEMENT (dynamic SQL) for Firebird.

        The bare ``EXECUTE STATEMENT`` form is available since Firebird 1.5,
        but the ``WITH {AUTONOMOUS | COMMON} TRANSACTION`` and ``WITH CALLER
        PRIVILEGES`` clauses were added in Firebird 3.0, so the whole
        expression is gated uniformly at ``(3, 0, 0)``.
        """
        version = getattr(self, 'version', (3, 0, 0))
        if _norm_version(version) < (3, 0, 0):
            raise UnsupportedFeatureError(
                self.name,
                "EXECUTE STATEMENT",
                "Firebird 3.0 or later is required for EXECUTE STATEMENT "
                "with WITH TRANSACTION / WITH CALLER PRIVILEGES.",
            )

        all_params: List[Any] = []
        parts = ["EXECUTE STATEMENT"]

        sql_text = expr.sql
        if isinstance(sql_text, BaseExpression):
            sql_sql, sql_params = sql_text.to_sql()
            parts.append(sql_sql)
            all_params.extend(sql_params)
        elif self._is_bind_reference(sql_text):
            parts.append(sql_text)
        else:
            parts.append(self._quote_sql_literal(sql_text))

        if expr.transaction:
            parts.append(f"WITH {expr.transaction.upper()} TRANSACTION")
        if expr.caller_privileges:
            parts.append("WITH CALLER PRIVILEGES")

        bound_params = expr.params
        if bound_params:
            placeholders = ", ".join(self.get_parameter_placeholder() for _ in bound_params)
            parts.append(f"({placeholders})")
            all_params.extend(bound_params)

        return " ".join(parts), tuple(all_params)

    def format_autonomous_transaction_do_expression(
        self, expr: "FirebirdAutonomousTransactionDoExpression"
    ) -> Tuple[str, tuple]:
        """Format IN AUTONOMOUS TRANSACTION DO <statement> (Firebird 3.0+).

        The block is wrapped in ``BEGIN ... END`` unless it already starts
        with ``BEGIN``, mirroring :meth:`format_execute_block_statement`.
        """
        block = expr.block

        version = getattr(self, 'version', (3, 0, 0))
        if _norm_version(version) < (3, 0, 0):
            raise UnsupportedFeatureError(
                self.name,
                "IN AUTONOMOUS TRANSACTION DO",
                "Firebird 3.0 or later is required for autonomous "
                "transaction blocks.",
            )
        stripped = block.strip()
        if self._block_starts_with_begin(stripped):
            body = stripped
        else:
            body = f"BEGIN\n{stripped}\nEND"
        return f"IN AUTONOMOUS TRANSACTION DO {body}", ()

    @staticmethod
    def _is_bind_reference(sql_text: Any) -> bool:
        """Whether a declared dynamic-SQL atom is a bind-parameter reference.

        A colon-prefixed atom names a parameter supplied by the caller; it is
        one declared value, not assembled SQL. The classifier lives here so the
        formatter only concatenates the atoms it has already classified.
        """
        return isinstance(sql_text, str) and sql_text.startswith(":")

    @staticmethod
    def _quote_sql_literal(sql_text: Any) -> str:
        """Quote one developer-authored dynamic-SQL atom with escaped quotes.

        Firebird's EXECUTE STATEMENT takes a SQL string, so a non-parameter
        atom travels as a quoted literal. Doubling the quote here, on the
        declared atom, keeps the formatter free of SQL-text rewriting.
        """
        return "'" + str(sql_text).replace("'", "''") + "'"

    @staticmethod
    def _block_starts_with_begin(block: str) -> bool:
        """Whether a declared statement block already opens with BEGIN."""
        return block.upper().startswith("BEGIN")