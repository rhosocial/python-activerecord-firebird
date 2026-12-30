# src/rhosocial/activerecord/backend/impl/firebird/suggestion/table_index_change_suggestion.py
"""Firebird's table-index change answer.

Firebird spells index creation and removal as standalone ``CREATE INDEX`` and
``DROP INDEX`` statements. Its ``ALTER TABLE`` grammar (Firebird 5.0 Language
Reference, 5.4.2) lists ADD COLUMN, ADD <tconstraint>, DROP COLUMN,
DROP CONSTRAINT, ALTER COLUMN and the security/publication clauses -- there is
no ADD INDEX or DROP INDEX action. The dialect's
``supports_alter_table_index_actions()`` probe is False, so the core
``AddIndexAction`` / ``DropIndexAction`` nodes are never used here; only the
real ``CreateIndexStatement`` / ``DropIndexStatement`` nodes are returned.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from rhosocial.activerecord.backend.suggestion.definitions.change_plan import (
    ChangePointFallback,
    TableIndexChangeRequest,
    TableIndexChangeSuggestion,
)

from ._change_points import declaration_params, projection, refused, satisfied

__all__ = ["FirebirdTableIndexChangeSuggestionMixin"]

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_TABLE_INDEX_CHANGE_REQUEST = TableIndexChangeRequest()


def _named(values: Tuple[Any, ...]) -> Optional[Dict[str, Any]]:
    """Index declared indexes by name, or None if a name is missing."""
    named: Dict[str, Any] = {}
    for value in values or ():
        params = declaration_params(value)
        name = params.get("name") if params else None
        if not isinstance(name, str) or not name:
            return None
        named[name] = value
    return named


def _declared(live: Tuple[Any, ...], declarations: Tuple[Any, ...]) -> Tuple[Any, ...]:
    """The frozen declarations when the caller supplied them, else the live ones."""
    return tuple(declarations) or tuple(live)


class FirebirdTableIndexChangeSuggestionMixin:
    """Answer an index change with standalone CREATE/DROP INDEX statements."""

    def suggest_table_index_change(
        self, request: TableIndexChangeRequest = _DEFAULT_TABLE_INDEX_CHANGE_REQUEST
    ) -> TableIndexChangeSuggestion:
        """Return real Firebird index statements, never ALTER TABLE index actions.

        Drops come first, then creates, one statement per operation. A frozen
        declaration projection keeps plain column names and flags; it loses
        expression columns and a partial-index predicate. Firebird has neither
        functional nor partial indexes (``supports_functional_index()`` and
        ``supports_partial_index()`` are False), so a declaration needing
        those cannot be rebuilt honestly and the answer is a refusal.
        """
        from rhosocial.activerecord.backend.expression.objects import Index, Table
        from rhosocial.activerecord.backend.expression.statements import (
            CreateIndexStatement,
            DropIndexStatement,
        )

        if not (self.supports_create_index() and self.supports_drop_index()):
            return refused(
                TableIndexChangeSuggestion,
                request,
                "this dialect cannot create and drop indexes "
                "(supports_create_index / supports_drop_index is False).",
                (ChangePointFallback.MIGRATION,),
            )

        old = _named(_declared(request.old_indexes, request.old_index_declarations))
        new = _named(_declared(request.new_indexes, request.new_index_declarations))
        if old is None or new is None:
            return refused(
                TableIndexChangeSuggestion,
                request,
                "Firebird's DROP INDEX names an index; an unnamed declaration "
                "cannot be addressed: supply a named index declaration.",
                (ChangePointFallback.SUPPLY_FIELD,),
            )

        removed = [
            name
            for name, value in old.items()
            if name not in new or projection(value) != projection(new[name])
        ]
        added = [
            name
            for name, value in new.items()
            if name not in old or projection(value) != projection(old[name])
        ]
        if not removed and not added:
            return satisfied(TableIndexChangeSuggestion, request)

        table = Table(self, request.table_name)
        chain = []
        for name in removed:
            params = declaration_params(old[name]) or {}
            if_exists = bool(params.get("if_exists", False))
            concurrent = bool(params.get("concurrent", False))
            if if_exists and not self.supports_index_if_exists():
                return refused(
                    TableIndexChangeSuggestion,
                    request,
                    "Firebird has no DROP INDEX IF EXISTS; the requested "
                    "conditional drop cannot be expressed: check RDB$INDICES "
                    "for the index before dropping it.",
                    (ChangePointFallback.MIGRATION,),
                )
            if concurrent and not self.supports_concurrent_index():
                return refused(
                    TableIndexChangeSuggestion,
                    request,
                    "Firebird has no concurrent index drop.",
                    (ChangePointFallback.MIGRATION,),
                )
            chain.append(DropIndexStatement(self, Index(self, name)))

        for name in added:
            params = declaration_params(new[name])
            if params is None:
                return refused(
                    TableIndexChangeSuggestion,
                    request,
                    "the index declaration cannot be read, so no CREATE INDEX "
                    "can be built from it.",
                    (ChangePointFallback.SUPPLY_DECLARATION,),
                )
            columns = params.get("columns") or ()
            # Firebird has no COMPUTED BY / functional index node, so a column
            # expression could not be formatted (supports_functional_index False).
            if not columns or not all(isinstance(column, str) for column in columns):
                return refused(
                    TableIndexChangeSuggestion,
                    request,
                    "Firebird has no functional index; an index over an "
                    "expression or over no plain column cannot be rendered.",
                    (ChangePointFallback.SUPPLY_DECLARATION,),
                )
            if params.get("partial_condition") is not None and not self.supports_partial_index():
                return refused(
                    TableIndexChangeSuggestion,
                    request,
                    "Firebird has no partial-index predicate.",
                    (ChangePointFallback.OTHER_CLAUSE,),
                )
            include = params.get("include_columns")
            if include is not None and not self.supports_index_include():
                return refused(
                    TableIndexChangeSuggestion,
                    request,
                    "Firebird has no INCLUDE column list on an index.",
                    (ChangePointFallback.OTHER_CLAUSE,),
                )
            tablespace = params.get("tablespace")
            if tablespace and not self.supports_index_tablespace():
                return refused(
                    TableIndexChangeSuggestion,
                    request,
                    "Firebird has no index tablespace clause.",
                    (ChangePointFallback.OTHER_CLAUSE,),
                )
            if_not_exists = bool(params.get("if_not_exists", False))
            if if_not_exists and not self.supports_index_if_not_exists():
                return refused(
                    TableIndexChangeSuggestion,
                    request,
                    "Firebird has no CREATE INDEX IF NOT EXISTS; the requested "
                    "conditional create cannot be expressed: check RDB$INDICES "
                    "for the index before creating it.",
                    (ChangePointFallback.MIGRATION,),
                )
            concurrent = bool(params.get("concurrent", False))
            if concurrent and not self.supports_concurrent_index():
                return refused(
                    TableIndexChangeSuggestion,
                    request,
                    "Firebird has no concurrent index creation.",
                    (ChangePointFallback.MIGRATION,),
                )
            index_type = params.get("type")
            if index_type and not self.supports_index_type():
                return refused(
                    TableIndexChangeSuggestion,
                    request,
                    "Firebird has no index-type clause.",
                    (ChangePointFallback.OTHER_CLAUSE,),
                )
            chain.append(
                CreateIndexStatement(
                    self,
                    Index(self, name),
                    table,
                    list(columns),
                    unique=bool(params.get("unique", False)),
                )
            )
        return satisfied(TableIndexChangeSuggestion, request, chain)
