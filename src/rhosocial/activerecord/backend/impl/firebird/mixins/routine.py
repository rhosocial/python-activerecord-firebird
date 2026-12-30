# src/rhosocial/activerecord/backend/impl/firebird/mixins/routine.py
"""Firebird PSQL PROCEDURE / FUNCTION statement formatting mixin.

Procedures exist since Firebird 1.0 and are gated here at ``(2, 5, 0)``;
stored functions were introduced in Firebird 3.0.  The PSQL body is
received as a string, and whether that string already carries its
``BEGIN ... END`` block is a :class:`FirebirdRoutineBodyKind` member fixed
on the node when it was created.  The formatter compares the member -- a body
that does not already have the block is wrapped in one (mirroring
``FirebirdDMLOperationMixin.format_execute_block_statement``) -- and never
reads the body's spelling.
"""

from typing import Any, List, Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression.bases import BaseExpression
from rhosocial.activerecord.backend.expression.objects import Function, Procedure

from ..expression.statements.ddl.routine import FirebirdRoutineBodyKind, FirebirdRoutineMode

if TYPE_CHECKING:
    from ..expression.statements.ddl.routine import (
        FirebirdCreateProcedureStatement,
        FirebirdCreateFunctionStatement,
        FirebirdDropRoutineStatement,
    )


class FirebirdRoutineMixin:

    #: This module aggregates routine DDL statement kinds; it answers no single question.
    __capability_kind__ = "container"

    def format_create_procedure_statement(self, expr: "FirebirdCreateProcedureStatement") -> Tuple[str, tuple]:
        """Format CREATE [OR ALTER | RECREATE] PROCEDURE ... AS <body>."""
        self._check_routine_version("CREATE PROCEDURE", (2, 5, 0))

        parts = [expr.mode.value, "PROCEDURE", Procedure(self, expr.procedure_name).to_sql()[0]]
        if expr.params:
            parts.append(f"({self._format_routine_params(expr.params)})")
        if expr.returns:
            parts.append(f"RETURNS ({self._format_routine_params(expr.returns)})")
        parts.append("AS")
        parts.append(self._format_psql_body(expr.body, expr.body_kind))
        return " ".join(parts), ()

    def format_create_function_statement(self, expr: "FirebirdCreateFunctionStatement") -> Tuple[str, tuple]:
        """Format CREATE [OR ALTER | RECREATE] FUNCTION ... RETURNS type AS <body>.

        Overrides the core ``FunctionMixin`` formatter so the Firebird PSQL
        function syntax (``AS`` + raw body, no ``LANGUAGE``/``$$``) is
        produced.  Stored functions require Firebird 3.0 or later.
        """
        self._check_routine_version("CREATE FUNCTION", (3, 0, 0))

        parts = [expr.mode.value, "FUNCTION", Function(self, expr.function_name).to_sql()[0]]
        if expr.params:
            parts.append(f"({self._format_routine_params(expr.params)})")
        if expr.returns:
            parts.append(f"RETURNS {self._format_routine_return_type(expr.returns)}")
        parts.append("AS")
        parts.append(self._format_psql_body(expr.body, expr.body_kind))
        return " ".join(parts), ()

    def format_drop_routine_statement(self, expr: "FirebirdDropRoutineStatement") -> Tuple[str, tuple]:
        """Format DROP / CREATE OR ALTER / RECREATE for a PROCEDURE or FUNCTION."""
        minimum = (3, 0, 0) if expr.routine_type == "FUNCTION" else (2, 5, 0)
        self._check_routine_version(f"{expr.routine_type} routine DDL", minimum)

        # The statement knows which kind it is; name the object accordingly so
        # the object says PROCEDURE rather than "some routine".
        name_renderer = self._routine_name_renderer(expr.routine_type)

        if expr.mode == FirebirdRoutineMode.DROP:
            return f"DROP {expr.routine_type} {name_renderer(expr.routine_name)}", ()

        if expr.routine_type == "FUNCTION":
            parts = [expr.mode.value, "FUNCTION", name_renderer(expr.routine_name)]
            if expr.params:
                parts.append(f"({self._format_routine_params(expr.params)})")
            if expr.returns:
                parts.append(f"RETURNS {self._format_routine_return_type(expr.returns)}")
        else:
            parts = [expr.mode.value, "PROCEDURE", name_renderer(expr.routine_name)]
            if expr.params:
                parts.append(f"({self._format_routine_params(expr.params)})")
            if expr.returns:
                parts.append(f"RETURNS ({self._format_routine_params(expr.returns)})")
        parts.append("AS")
        parts.append(self._format_psql_body(expr.body, expr.body_kind))
        return " ".join(parts), ()

    def _routine_name_renderer(self, routine_type: str):
        """The formatter for a routine name, chosen by the kind the caller named.

        Firebird spells a procedure and a function the same way, but the object
        still says which it is, so a caller reading a formatted name back out of
        a statement cannot mistake one for the other.
        """
        kind = Function if routine_type == "FUNCTION" else Procedure
        return lambda name: kind(self, name).to_sql()[0]

    def _format_routine_params(self, params: List[Any]) -> str:
        """Format a parameter list as 'name type, name type'."""
        formatted = []
        for param in params:
            if isinstance(param, dict):
                formatted.append(f"{param.get('name', '')} {param.get('type', '')}".strip())
            else:
                formatted.append(" ".join(str(part) for part in param).strip())
        return ", ".join(formatted)

    def _format_routine_return_type(self, returns: Any) -> str:
        """Format a single return type (str or DataType)."""
        # The question is what the slot holds, answered by the class rather
        # than by probing: a DataType (or any other expression) formats as
        # itself, and anything else is a type name spelled as a string.
        if isinstance(returns, BaseExpression):
            type_sql, _ = returns.to_sql()
            return type_sql
        return str(returns)

    def _format_psql_body(self, body: str, body_kind: FirebirdRoutineBodyKind) -> str:
        """Format a PSQL body, adding a BEGIN ... END block unless it has one.

        Whether the body already carries its block is the node's fact, carried
        as a :class:`FirebirdRoutineBodyKind` member; this strips the tidy-up
        whitespace and concatenates, and never inspects the text's spelling.
        """
        stripped = body.strip()
        if body_kind == FirebirdRoutineBodyKind.WRAPPED:
            return stripped
        return f"BEGIN\n{stripped}\nEND"

    def _check_routine_version(self, feature: str, minimum) -> None:
        version = self.version_or_none or minimum
        if version < minimum:
            boundary = "Firebird 3.0" if minimum >= (3, 0, 0) else "Firebird 2.5"
            raise UnsupportedFeatureError(
                self.name,
                feature,
                f"{boundary} or later is required for {feature}.",
            )
