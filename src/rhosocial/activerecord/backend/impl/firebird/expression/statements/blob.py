# src/rhosocial/activerecord/backend/impl/firebird/expression/statements/blob.py
"""Firebird BLOB column and literal expressions.

``FirebirdBlobColumnExpression`` generates a ``BLOB SUB_TYPE …`` column definition
suitable for DDL.  ``FirebirdBlobLiteralExpression`` renders an inline hex literal
for DML (``X'…'``).
"""

from typing import TYPE_CHECKING, Any, Optional

from rhosocial.activerecord.backend.expression.bases.bases import BaseExpression

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.dialect import SQLDialectBase


class FirebirdBlobColumnExpression(BaseExpression):
    """Expression for ``BLOB SUB_TYPE n [SEGMENT SIZE n] [CHARACTER SET …]``."""

    def __init__(
        self,
        dialect: "SQLDialectBase",
        column_name: str,
        sub_type: int = 0,
        segment_size: int = 65536,
        character_set: Optional[str] = None,
    ):
        super().__init__(dialect)
        # Each constructor argument is stored under its own name: the
        # artifact contract reads a parameter by the name it was declared
        # with, so a private spelling would make the node unwritable and
        # unreadable in the same breath.
        self.column_name = column_name
        self.sub_type = sub_type
        self.segment_size = segment_size
        self.character_set = character_set

    @property
    def format_method(self) -> str:
        return "format_blob_column_expression"


class FirebirdBlobLiteralExpression(BaseExpression):
    """Expression for ``X'…'`` hex-literal BLOB value."""

    def __init__(
        self,
        dialect: "SQLDialectBase",
        value: Any,
        sub_type: int = 0,
    ):
        super().__init__(dialect)
        # A value reaches SQL through one node, ``Parameter``: a raw bytes
        # argument becomes the node's inline form (the ``X'…'`` hex literal),
        # and an artifact hands the node back the way it wrote it. Storing the
        # node rather than the bytes is what lets this class round-trip --
        # the serializer names a value's type through ``Parameter`` and refuses
        # a bare Python value.
        if isinstance(value, BaseExpression):
            self.value = value
        else:
            if isinstance(value, (bytearray, memoryview)):
                value = bytes(value)
            if not isinstance(value, bytes):
                raise TypeError(
                    f"blob value must be bytes or a value node, got "
                    f"{type(value).__name__}"
                )
            from rhosocial.activerecord.backend.expression.value_types.parameter import Parameter

            self.value = Parameter(dialect, value, inline=True)
        self.sub_type = sub_type

    @property
    def format_method(self) -> str:
        return "format_blob_literal_expression"


__all__ = ["FirebirdBlobColumnExpression", "FirebirdBlobLiteralExpression"]
