# src/rhosocial/activerecord/backend/impl/firebird/mixins/exception.py
"""Firebird EXCEPTION statement formatting mixin.

EXCEPTION is a user-defined error message available since Firebird 1.0;
the formatting here is gated at ``(2, 5, 0)`` to match the oldest
supported server version.
"""

from typing import Tuple, TYPE_CHECKING

from .version_boundaries import _norm_version
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from ..expression.statements.ddl.exception import (
        FirebirdCreateExceptionStatement,
        FirebirdAlterExceptionStatement,
        FirebirdDropExceptionStatement,
    )


class FirebirdExceptionMixin:

    #: This module aggregates exception DDL statement kinds; it answers no single question.
    __capability_kind__ = "container"

    def supports_exception(self) -> bool:
        """Whether EXCEPTION statements are supported (Firebird 2.5+)."""
        return self.version_at_least((2, 5, 0))

    def supports_create_exception(self) -> bool:
        """Whether CREATE EXCEPTION is supported (Firebird 2.5+)."""
        return self.supports_exception()

    def format_create_exception_statement(self, expr: "FirebirdCreateExceptionStatement") -> Tuple[str, tuple]:
        """Format CREATE EXCEPTION name 'message'."""
        self._check_exception_version("CREATE EXCEPTION")
        return (
            f"CREATE EXCEPTION {self.format_identifier(expr.exception_name)} "
            f"'{self._escape_exception_message(expr.message)}'",
            (),
        )

    def format_alter_exception_statement(self, expr: "FirebirdAlterExceptionStatement") -> Tuple[str, tuple]:
        """Format ALTER EXCEPTION name 'message'."""
        self._check_exception_version("ALTER EXCEPTION")
        return (
            f"ALTER EXCEPTION {self.format_identifier(expr.exception_name)} "
            f"'{self._escape_exception_message(expr.message)}'",
            (),
        )

    def format_drop_exception_statement(self, expr: "FirebirdDropExceptionStatement") -> Tuple[str, tuple]:
        """Format DROP EXCEPTION name."""
        self._check_exception_version("DROP EXCEPTION")
        return f"DROP EXCEPTION {self.format_identifier(expr.exception_name)}", ()

    @staticmethod
    def _escape_exception_message(message: str) -> str:
        """Escape the declared message atom before the formatter concatenates it.

        EXCEPTION's message is one developer-authored value; doubling its
        single quotes here keeps the ``format_*`` bodies pure concatenation.
        """
        return message.replace(chr(39), chr(39) * 2)

    def _check_exception_version(self, feature: str) -> None:
        version = getattr(self, 'version', (2, 5, 0))
        if _norm_version(version) < (2, 5, 0):
            raise UnsupportedFeatureError(
                self.name,
                feature,
                "Firebird 2.5 or later is required for EXCEPTION statements.",
            )
