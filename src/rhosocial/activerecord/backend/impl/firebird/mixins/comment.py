# src/rhosocial/activerecord/backend/impl/firebird/mixins/comment.py
"""Firebird COMMENT ON statement formatting mixin.

``COMMENT ON`` annotates metadata objects (tables, columns, views, routines,
domains, exceptions, triggers, generators, ...) and is available since
Firebird 2.5, gated here at ``(2, 5, 0)``.

Firebird names a wider set of things than the framework's object taxonomy
covers -- a role, a user, an exception, a package, a collation -- so the target
arrives as a plain string and the *kind* is what decides how it is spelled.
Every target that does correspond to a catalogue object is formatted by that
object itself: the target is constructed and then formats itself, so a name
carrying a namespace slot is reported rather than dropped, and quoting has the
same owner as everywhere else.

The two targets that name a *member* of a container -- ``COLUMN`` and
``PARAMETER`` -- carry an owner/member pair instead, split and validated when
the statement is created. This module formats the pair's two fields; it never
splits a name.
"""

from enum import Enum
from typing import Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression.objects import (
    Domain,
    Function,
    Procedure,
    Sequence,
    Table,
    Trigger,
)

from ..expression.statements import FirebirdCommentMemberName, FirebirdCommentObjectType

if TYPE_CHECKING:  # pragma: no cover
    from ..expression.statements import FirebirdCommentOnStatement


class FirebirdCommentMixin:

    #: The group is addressed by the capability the probe names, not by the module.
    __capability_group__ = "comment_on"
    #: COMMENT ON is one capability; the existing one-check validator is the gate.
    __capability_gate__ = "validate_comment_on"

    #: COMMENT ON target kinds that name a catalogue object, and the kind of
    #: object each one is. A view is the same kind of name as a table, and a
    #: generator is a sequence -- Firebird 3.0 renamed one to the other and kept
    #: both spellings. ``PARAMETER`` has no entry of its own: it is handled
    #: below, because it names a member of a routine rather than a routine.
    #: Targets not listed here (DATABASE, ROLE, USER, EXCEPTION, PACKAGE, INDEX,
    #: FILTER, CHARACTER SET, COLLATION, GLOBAL MAPPING, EXTERNAL FUNCTION) are
    #: not schema-object kinds in this framework's taxonomy and fall back to a
    #: plain identifier.
    _COMMENT_OBJECT_KINDS = {
        FirebirdCommentObjectType.TABLE.value: Table,
        FirebirdCommentObjectType.VIEW.value: Table,
        FirebirdCommentObjectType.GENERATOR.value: Sequence,
        FirebirdCommentObjectType.SEQUENCE.value: Sequence,
        FirebirdCommentObjectType.DOMAIN.value: Domain,
        FirebirdCommentObjectType.PROCEDURE.value: Procedure,
        FirebirdCommentObjectType.FUNCTION.value: Function,
        FirebirdCommentObjectType.TRIGGER.value: Trigger,
    }

    def supports_comment_on(self) -> bool:
        return self.version_at_least((2, 5, 0))

    def validate_comment_on(self, expr: "FirebirdCommentOnStatement") -> bool:
        """One check: standalone COMMENT ON is supported. Returns True or raises."""
        if not self.supports_comment_on():
            raise UnsupportedFeatureError(self.name, "COMMENT ON")
        return True

    def format_comment_on_statement(
        self, expr: "FirebirdCommentOnStatement"
    ) -> Tuple[str, tuple]:
        """Format COMMENT ON <object> IS 'text' (or IS NULL to remove).

        Accepts any comment expression carrying ``object_type``,
        ``object_name`` and ``comment``. A ``COLUMN`` or ``PARAMETER`` target
        must carry the owner/member pair this backend's statement constructs; a
        bare dotted string is refused rather than split a second time.
        """
        self.validate_comment_on(expr)

        # ``object_type`` accepts the enum or its raw spelling.
        object_type = (
            expr.object_type.value if isinstance(expr.object_type, Enum) else expr.object_type
        )
        name = self._format_comment_object_name(expr)
        if expr.comment is None:
            return f"COMMENT ON {object_type} {name} IS NULL", ()
        return (
            f"COMMENT ON {object_type} {name} IS {self._quote_literal(expr.comment)}",
            (),
        )

    def _format_comment_object_name(self, expr) -> str:
        """Format the object a comment is attached to.

        Two targets are *qualified* rather than named: ``COLUMN`` names a
        column of a relation and ``PARAMETER`` names a parameter of a routine.
        Both carry an owner/member pair fixed at construction; each half is
        formatted as what it is -- the owner as the catalogue object it is, the
        member as a plain identifier, since a column and a parameter are not
        catalogue objects.
        """
        object_type = (
            expr.object_type.value if isinstance(expr.object_type, Enum) else expr.object_type
        )

        if object_type == FirebirdCommentObjectType.COLUMN.value:
            return self._format_comment_member_name(expr.object_name, Table)
        if object_type == FirebirdCommentObjectType.PARAMETER.value:
            # Firebird's COMMENT ON PARAMETER does not say which routine
            # kind it is, and formatting does not depend on it.
            return self._format_comment_member_name(expr.object_name, Procedure)

        kind = self._COMMENT_OBJECT_KINDS.get(object_type)
        if kind is None:
            return self.format_identifier(expr.object_name)
        return kind(self, expr.object_name).to_sql()[0]

    def _format_comment_member_name(
        self, name: FirebirdCommentMemberName, container_kind: type
    ) -> str:
        """Format ``owner.member`` from the pair fixed at construction.

        ``owner`` is ``None`` when the target named the member alone. The pair
        is the only accepted shape: a dotted string reaching this point would
        have to be split again, and where the split belongs is the constructor.
        """
        if not isinstance(name, FirebirdCommentMemberName):
            raise TypeError(
                "a COMMENT ON COLUMN/PARAMETER target must be a "
                "FirebirdCommentMemberName, not a dotted string"
            )
        if name.owner is None:
            return self.format_identifier(name.member)
        return (
            f"{container_kind(self, name.owner).to_sql()[0]}"
            f".{self.format_identifier(name.member)}"
        )

    def _quote_literal(self, value: str) -> str:
        """Inline a string literal with Firebird single-quote escaping."""
        return f"'{value.replace(chr(39), chr(39) * 2)}'"
