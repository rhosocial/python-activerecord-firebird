# src/rhosocial/activerecord/backend/impl/firebird/expression/statements/comment.py
"""Firebird COMMENT ON expression.

``COMMENT ON`` annotates metadata objects and is available since Firebird 2.5
(gated here at ``(2, 5, 0)``).  Firebird has no inline column comments, so
documentation must be attached via ``COMMENT ON ... IS 'text'``.  The
expression delegates SQL generation to the dialect's
``format_comment_on_statement`` method, following the Expression-Dialect
separation pattern.
"""

from enum import Enum
from typing import TYPE_CHECKING, Optional

from rhosocial.activerecord.backend.expression.bases.bases import BaseExpression

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.dialect import SQLDialectBase


class FirebirdCommentObjectType(str, Enum):
    #: A member *is* the word it carries: ``__str__ = str.__str__`` keeps the
    #: artifact's spelling the bare word, because the Enum ``__str__`` that
    #: would otherwise win writes ``ClassName.MEMBER`` (§11.3).
    __str__ = str.__str__

    """Object types accepted by COMMENT ON."""

    DATABASE = "DATABASE"
    TABLE = "TABLE"
    COLUMN = "COLUMN"
    VIEW = "VIEW"
    PROCEDURE = "PROCEDURE"
    FUNCTION = "FUNCTION"
    EXTERNAL_FUNCTION = "EXTERNAL FUNCTION"
    DOMAIN = "DOMAIN"
    EXCEPTION = "EXCEPTION"
    TRIGGER = "TRIGGER"
    GENERATOR = "GENERATOR"
    SEQUENCE = "SEQUENCE"
    PACKAGE = "PACKAGE"
    ROLE = "ROLE"
    INDEX = "INDEX"
    FILTER = "FILTER"
    CHARACTER_SET = "CHARACTER SET"
    COLLATION = "COLLATION"
    PARAMETER = "PARAMETER"
    USER = "USER"
    GLOBAL_MAPPING = "GLOBAL MAPPING"


def _normalize_comment_object_type(
    object_type: FirebirdCommentObjectType,
) -> FirebirdCommentObjectType:
    """The object type as the enum member, whatever spelling arrived.

    The artifact carries the plain word (a string enum *is* a JSON string), so
    the constructor accepts the word back and normalizes it.  Anything else is
    refused here, by name, rather than at render time.
    """
    if isinstance(object_type, FirebirdCommentObjectType):
        return object_type
    if isinstance(object_type, str):
        try:
            return FirebirdCommentObjectType(object_type)
        except ValueError as exc:
            raise ValueError(
                f"unsupported COMMENT ON object type: {object_type!r}"
            ) from exc
    raise TypeError(
        f"object_type must be a FirebirdCommentObjectType (or its word), "
        f"got {type(object_type).__name__}"
    )


class FirebirdCommentOnStatement(BaseExpression):
    """COMMENT ON <object> IS 'text' (or IS NULL to remove the comment)."""

    def __init__(
        self,
        dialect: "SQLDialectBase",
        object_type: FirebirdCommentObjectType,
        object_name: str,
        comment: Optional[str] = None,
    ):
        super().__init__(dialect)
        self.object_type: FirebirdCommentObjectType = _normalize_comment_object_type(
            object_type
        )
        self.object_name: str = object_name
        self.comment: Optional[str] = comment

    @property
    def format_method(self) -> str:
        return "format_comment_on_statement"


__all__ = ["FirebirdCommentObjectType", "FirebirdCommentOnStatement"]
