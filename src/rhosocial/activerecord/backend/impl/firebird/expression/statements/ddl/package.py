# src/rhosocial/activerecord/backend/impl/firebird/expression/statements/ddl/package.py
"""Firebird PACKAGE statement expressions.

Packages group stored procedures and functions; they were introduced in
Firebird 3.0.  A package has a header (``CREATE PACKAGE`` declaring the
prototypes) and a body (``CREATE PACKAGE BODY`` implementing them).  Each
expression delegates SQL generation to the dialect's ``format_*_package_statement``
methods, following the Expression-Dialect separation pattern.
"""

from typing import TYPE_CHECKING

from rhosocial.activerecord.backend.expression.bases.bases import BaseExpression

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.dialect import SQLDialectBase


class FirebirdCreatePackageStatement(BaseExpression):
    """CREATE PACKAGE name AS <declarations>."""

    def __init__(self, dialect: "SQLDialectBase", package_name: str, body: str = ""):
        super().__init__(dialect)
        self.package_name: str = package_name
        self.body: str = body

    @property
    def format_method(self) -> str:
        return "format_create_package_statement"


class FirebirdCreatePackageBodyStatement(BaseExpression):
    """CREATE PACKAGE BODY name AS <implementations>."""

    def __init__(self, dialect: "SQLDialectBase", package_name: str, body: str = ""):
        super().__init__(dialect)
        self.package_name: str = package_name
        self.body: str = body

    @property
    def format_method(self) -> str:
        return "format_create_package_body_statement"


class FirebirdDropPackageStatement(BaseExpression):
    """DROP PACKAGE [BODY] name."""

    def __init__(self, dialect: "SQLDialectBase", package_name: str, body: bool = False):
        super().__init__(dialect)
        self.package_name: str = package_name
        self.body: bool = body

    @property
    def format_method(self) -> str:
        return "format_drop_package_statement"


__all__ = [
    "FirebirdCreatePackageStatement",
    "FirebirdCreatePackageBodyStatement",
    "FirebirdDropPackageStatement",
]
