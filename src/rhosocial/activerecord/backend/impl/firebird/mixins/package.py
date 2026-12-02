# src/rhosocial/activerecord/backend/impl/firebird/mixins/package.py
"""Firebird PACKAGE statement formatting mixin.

Packages were introduced in Firebird 3.0; both the header
(``CREATE PACKAGE``) and the implementation body (``CREATE PACKAGE BODY``)
are gated at ``(3, 0, 0)``.
"""

from typing import Tuple, TYPE_CHECKING

from .version_boundaries import _norm_version
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from ..expression.statements.ddl.package import (
        FirebirdCreatePackageStatement,
        FirebirdCreatePackageBodyStatement,
        FirebirdDropPackageStatement,
    )


class FirebirdPackageMixin:

    #: This module aggregates package DDL statement kinds; it answers no single question.
    __capability_kind__ = "container"

    def format_create_package_statement(self, expr: "FirebirdCreatePackageStatement") -> Tuple[str, tuple]:
        """Format CREATE PACKAGE name AS <declarations>."""
        self._check_package_version("CREATE PACKAGE")
        parts = ["CREATE PACKAGE", self.format_identifier(expr.package_name)]
        if expr.body:
            parts.append(f"AS {expr.body}")
        return " ".join(parts), ()

    def format_create_package_body_statement(self, expr: "FirebirdCreatePackageBodyStatement") -> Tuple[str, tuple]:
        """Format CREATE PACKAGE BODY name AS <implementations>."""
        self._check_package_version("CREATE PACKAGE BODY")
        parts = ["CREATE PACKAGE BODY", self.format_identifier(expr.package_name)]
        if expr.body:
            parts.append(f"AS {expr.body}")
        return " ".join(parts), ()

    def format_drop_package_statement(self, expr: "FirebirdDropPackageStatement") -> Tuple[str, tuple]:
        """Format DROP PACKAGE [BODY] name."""
        self._check_package_version("DROP PACKAGE")
        if expr.body:
            return (
                f"DROP PACKAGE BODY {self.format_identifier(expr.package_name)}",
                (),
            )
        return f"DROP PACKAGE {self.format_identifier(expr.package_name)}", ()

    def _check_package_version(self, feature: str) -> None:
        version = getattr(self, 'version', (3, 0, 0))
        if _norm_version(version) < (3, 0, 0):
            raise UnsupportedFeatureError(
                self.name,
                feature,
                "Firebird 3.0 or later is required for PACKAGE statements.",
            )
