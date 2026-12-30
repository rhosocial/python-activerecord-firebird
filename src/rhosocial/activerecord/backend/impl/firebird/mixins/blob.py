# src/rhosocial/activerecord/backend/impl/firebird/mixins/blob.py
"""Firebird BLOB handling mixin."""

from typing import Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from ..expression.column_types import FirebirdBlobColumnExpression
    from ..expression.value_types import FirebirdBlobLiteralExpression


class FirebirdBlobMixin:

    #: BLOB is one capability: the column/literal spellings are gated on
    #: ``supports_blob``, and the sub-type probes answer only for their kind.
    __capability_gate__ = True

    def validate_blob_gate(self, expr: object) -> bool:
        """One check: BLOB is available. Returns True or raises."""
        if not self.supports_blob():
            raise UnsupportedFeatureError(self.name, "BLOB")
        return True

    def format_blob_column_expression(self, expr: "FirebirdBlobColumnExpression") -> Tuple[str, tuple]:
        self.validate_blob_gate(expr)
        column_name = expr.column_name
        sub_type = expr.sub_type
        segment_size = expr.segment_size
        character_set = expr.character_set

        parts = [f"{self.format_identifier(column_name)} BLOB SUB_TYPE {sub_type}"]
        if sub_type == 1 and character_set:
            parts.append(f"CHARACTER SET {character_set}")
        parts.append(f"SEGMENT SIZE {segment_size}")
        return ' '.join(parts), ()

    def supports_blob(self) -> bool:
        return True

    # Firebird addresses a BLOB by sub-type number: 0 is binary and 1 is text.
    # Those are the two kinds the closed switch vocabulary names; this backend
    # has always accepted 0 through 5, so both named kinds answer True.
    def supports_blob_sub_type_binary(self) -> bool:
        """Whether ``BLOB SUB_TYPE 0`` (binary) is supported."""
        return True

    def supports_blob_sub_type_text(self) -> bool:
        """Whether ``BLOB SUB_TYPE 1`` (text) is supported."""
        return True

    def format_blob_literal_expression(self, expr: "FirebirdBlobLiteralExpression") -> Tuple[str, tuple]:
        self.validate_blob_gate(expr)
        # The value is a node; its own formatting is the one place that decides
        # how a value reaches SQL (here: the dialect's inline hex spelling).
        return expr.value.to_sql()
