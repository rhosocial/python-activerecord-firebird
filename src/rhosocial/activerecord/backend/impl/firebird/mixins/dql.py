# src/rhosocial/activerecord/backend/impl/firebird/mixins/dql.py
"""Firebird DQL formatting mixin."""

from typing import Optional, Tuple, TYPE_CHECKING

from .version_boundaries import _norm_version

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.query_parts import LimitOffsetClause
    from rhosocial.activerecord.backend.expression.statements import QueryStatement


class FirebirdDQLMixin:

    #: No group-level master gate: fetch-with-ties and null ordering are separate questions.
    __capability_gate__ = False

    def supports_fetch_with_ties(self) -> bool:
        """Firebird does not support FETCH ... WITH TIES."""
        return False

    def supports_nulls_first_last(self) -> bool:
        """Firebird supports explicit NULLS FIRST / NULLS LAST ordering."""
        return True

    def format_query_statement(self, expr: "QueryStatement") -> Tuple[str, tuple]:
        """Format a SELECT statement, qualifying a bare wildcard when mixed with columns.

        Firebird rejects ``SELECT *, extra_col ...`` (Token unknown, error -104) and
        requires an explicit column list or a table-qualified wildcard such as
        ``SELECT "T".*, extra_col ...`` when additional expressions are selected.

        The bare ``*`` is an :class:`AllColumnsWildcard` with no relation, and
        qualifying it means setting that node's ``relation`` to the FROM source
        -- the same object the qualified ``rel.*`` spelling quotes through, so
        the qualifier cannot drift from the reference the query itself uses.
        """
        from rhosocial.activerecord.backend.expression import AllColumnsWildcard

        if len(expr.select) > 1:
            relation = None
            for e in expr.select:
                if isinstance(e, AllColumnsWildcard) and e.relation is None:
                    if expr.from_ is not None:
                        src = expr.from_
                        if isinstance(src, list) and len(src) == 1:
                            src = src[0]
                        # What the wildcard can be qualified by is the row
                        # source's own type, not the presence of an attribute:
                        # ``row_source_name`` answers for a named relation and
                        # declines for everything else.
                        if self.row_source_name(src) is not None:
                            relation = src
                    if relation is not None:
                        e.relation = relation
        return super().format_query_statement(expr)

    def build_limit_offset(self, limit: Optional[int] = None,
                           offset: Optional[int] = None) -> Tuple[str, tuple]:
        """Format LIMIT/OFFSET for Firebird.

        Firebird 2.5+: ROWS m TO n
        Firebird 3.0+: OFFSET m ROWS FETCH NEXT n ROWS ONLY
        """
        if limit is None and offset is None:
            return "", ()

        if _norm_version(self.version) >= (3, 0, 0):
            parts = []
            if offset is not None and offset > 0:
                parts.append(f"OFFSET {offset} ROWS")
            if limit is not None:
                parts.append(f"FETCH NEXT {limit} ROWS ONLY")
            return " ".join(parts), ()
        else:
            if limit is not None:
                if offset is not None and offset > 0:
                    return f"ROWS {offset + 1} TO {offset + limit}", ()
                return f"ROWS 1 TO {limit}", ()
            if offset is not None and offset > 0:
                return f"ROWS {offset + 1} TO {999999999}", ()
            return "", ()

    def format_limit_offset_clause(self, expr: "LimitOffsetClause") -> Tuple[str, tuple]:
        """Format LIMIT/OFFSET clause for Firebird using ROWS/FETCH syntax."""
        all_params = []
        if expr.limit is None and expr.offset is None:
            return "", ()

        if expr.with_ties:
            from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

            raise UnsupportedFeatureError(
                self.name,
                "FETCH ... WITH TIES",
                "Firebird does not support FETCH ... WITH TIES.",
            )

        if _norm_version(self.version) >= (3, 0, 0):
            parts = []
            if expr.offset is not None:
                parts.append(f"OFFSET {expr.offset} ROWS")
            if expr.limit is not None:
                parts.append(f"FETCH NEXT {expr.limit} ROWS ONLY")
            return " ".join(parts), tuple(all_params)
        else:
            limit = expr.limit or 999999999
            if expr.offset is not None and expr.offset > 0:
                return f"ROWS {expr.offset + 1} TO {expr.offset + limit}", tuple(all_params)
            return f"ROWS 1 TO {limit}", tuple(all_params)
