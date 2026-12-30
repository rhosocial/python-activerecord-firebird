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
from typing import TYPE_CHECKING, Optional, Union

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
    refused here, by name, rather than at format time.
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


class FirebirdCommentMemberName:
    """The owner and member a member-kind ``COMMENT ON`` target names.

    ``COMMENT ON COLUMN`` attaches a comment to a column of a relation and
    ``COMMENT ON PARAMETER`` to a parameter of a routine: both name a *member*
    of a container and arrive as ``owner.member``. The pair is fixed once, here,
    so the formatter formats the two fields and never re-reads the spelling.

    The owner keeps whatever qualifier arrived with it. ``schema.table.column``
    names member ``column`` of owner ``schema.table``, and the owner formats as
    one catalogue name -- which is exactly what it formatted as before, when the
    split happened at format time.

    Raises:
        ValueError: The text is empty or one of its dot-separated parts is empty
            (``""``, ``".member"``, ``"owner."``, ``"owner..member"``). A target
            with no owner at all (``"member"``) is valid: a column comment may
            name the column alone.
        TypeError: The text is not a string.
    """

    __slots__ = ("owner", "member")

    def __init__(self, text: str) -> None:
        if not isinstance(text, str):
            raise TypeError(f"a comment member name must be a string, got {type(text).__name__}")
        parts = text.split(".")
        if not all(part.strip() for part in parts):
            raise ValueError(
                f"malformed comment member name: {text!r}; expected 'member' or 'owner.member'"
            )
        self.owner: Optional[str] = ".".join(parts[:-1]) or None
        self.member: str = parts[-1]

    def __repr__(self) -> str:
        return f"FirebirdCommentMemberName({self.owner!r}, {self.member!r})"


class FirebirdCommentOnStatement(BaseExpression):
    """COMMENT ON <object> IS 'text' (or IS NULL to remove the comment).

    ``object_name`` is one name for a target that names a catalogue object. A
    ``COLUMN`` or ``PARAMETER`` target names a member of a container instead,
    so its name is carried as a :class:`FirebirdCommentMemberName`: the dotted
    spelling is split and validated at construction, and formatting reads the
    two fields rather than the spelling.
    """

    #: The kinds whose target names a *member* of a container rather than an
    #: object. Their name is carried as an owner/member pair.
    _MEMBER_OBJECT_TYPES = frozenset(
        (FirebirdCommentObjectType.COLUMN, FirebirdCommentObjectType.PARAMETER)
    )

    def __init__(
        self,
        dialect: "SQLDialectBase",
        object_type: FirebirdCommentObjectType,
        object_name: Union[str, FirebirdCommentMemberName],
        comment: Optional[str] = None,
    ):
        super().__init__(dialect)
        self.object_type: FirebirdCommentObjectType = _normalize_comment_object_type(
            object_type
        )
        self.object_name: Union[str, FirebirdCommentMemberName] = self._target_name(
            self.object_type, object_name
        )
        self.comment: Optional[str] = comment

    @classmethod
    def _target_name(
        cls,
        object_type: FirebirdCommentObjectType,
        object_name: Union[str, FirebirdCommentMemberName],
    ) -> Union[str, FirebirdCommentMemberName]:
        """The target as its kind carries it: a pair for a member, a name otherwise."""
        if object_type not in cls._MEMBER_OBJECT_TYPES:
            if not isinstance(object_name, str):
                raise TypeError(
                    f"object_name must be a string for COMMENT ON "
                    f"{object_type.value}, got {type(object_name).__name__}"
                )
            return object_name
        if isinstance(object_name, FirebirdCommentMemberName):
            return object_name
        return FirebirdCommentMemberName(object_name)

    @property
    def format_method(self) -> str:
        return "format_comment_on_statement"


__all__ = [
    "FirebirdCommentMemberName",
    "FirebirdCommentObjectType",
    "FirebirdCommentOnStatement",
]
