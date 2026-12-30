# src/rhosocial/activerecord/backend/impl/firebird/suggestion/table_constraint_change_suggestion.py
"""Firebird's table-constraint change answer.

The Firebird 5.0 Language Reference lists ``ALTER TABLE ... ADD <tconstraint>``
and ``ALTER TABLE ... DROP CONSTRAINT <name>``; this dialect has formatted both
for some time through the core ``AddTableConstraintAction`` /
``DropTableConstraintAction`` nodes (``supports_add_constraint`` /
``supports_drop_constraint`` are True, and ``RDB$RELATION_CONSTRAINTS`` is the
catalog the driver pre-checks instead of ``DROP CONSTRAINT IF EXISTS``, which
Firebird <= 5.0.4 rejects).

A frozen projection states a constraint's name but not its branch class:
``PRIMARY KEY (a)`` and ``UNIQUE (a)`` freeze to the same ``("params", ...)``
value. Guessing which one to re-add would invent a constraint, so an addition
whose projection lost its live node is explicitly refused. A drop only needs
the name and is always expressible.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from rhosocial.activerecord.backend.suggestion.definitions.change_plan import (
    ChangePointFallback,
    TableConstraintChangeRequest,
    TableConstraintChangeSuggestion,
)

from ._change_points import declaration_params, projection, refused, satisfied

__all__ = ["FirebirdTableConstraintChangeSuggestionMixin"]

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_TABLE_CONSTRAINT_CHANGE_REQUEST = TableConstraintChangeRequest()


def _named(values: Tuple[Any, ...]) -> Optional[Dict[str, Any]]:
    """Index declared constraints by name, or None if a name is missing.

    Firebird's ``DROP CONSTRAINT`` names a constraint; it has no "drop the
    constraint on these columns" form, so an unnamed declaration cannot be
    expressed without inventing a server-generated ``INTEG_n`` name.
    """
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


class FirebirdTableConstraintChangeSuggestionMixin:
    """Answer a constraint change with real ALTER TABLE constraint actions."""

    def suggest_table_constraint_change(
        self, request: TableConstraintChangeRequest = _DEFAULT_TABLE_CONSTRAINT_CHANGE_REQUEST
    ) -> TableConstraintChangeSuggestion:
        """Drop removed constraints, then add live replacement constraint nodes.

        Each action gets its own ``AlterTableStatement``: one action per
        statement, as the core planner does. ``IF EXISTS`` is only requested
        when this dialect actually supports it (Firebird does not). Additions
        reuse the live ``TableConstraint`` node in the request when present; a
        frozen projection cannot say whether its branch was PRIMARY KEY or
        UNIQUE, so that case is refused rather than guessed.
        """
        from rhosocial.activerecord.backend.expression.objects import Table
        from rhosocial.activerecord.backend.expression.statements import (
            AddTableConstraintAction,
            AlterTableStatement,
            DropTableConstraintAction,
            TableConstraint,
        )

        if not (self.supports_add_constraint() and self.supports_drop_constraint()):
            return refused(
                TableConstraintChangeSuggestion,
                request,
                "this dialect cannot add and drop constraints with ALTER TABLE "
                "(supports_add_constraint / supports_drop_constraint is False).",
                (ChangePointFallback.MIGRATION,),
            )

        old = _named(_declared(request.old_constraints, request.old_constraint_declarations))
        new = _named(_declared(request.new_constraints, request.new_constraint_declarations))
        if old is None or new is None:
            return refused(
                TableConstraintChangeSuggestion,
                request,
                "Firebird's DROP CONSTRAINT names a constraint; an unnamed "
                "declaration cannot be addressed without inventing INTEG_n: "
                "supply a named constraint declaration.",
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
            return satisfied(TableConstraintChangeSuggestion, request)
        if any(not isinstance(new[name], TableConstraint) for name in added):
            # Frozen projections do not carry the constraint branch class.
            return refused(
                TableConstraintChangeSuggestion,
                request,
                "a frozen constraint projection cannot distinguish PRIMARY "
                "KEY from UNIQUE, so a re-added constraint would be guessed: "
                "supply the live TableConstraint declaration.",
                (ChangePointFallback.SUPPLY_DECLARATION,),
            )

        table = Table(self, request.table_name)
        chain = []
        if_exists = self.supports_drop_constraint_if_exists()
        for name in removed:
            action = DropTableConstraintAction(self, name, if_exists=if_exists)
            chain.append(AlterTableStatement(self, table, action))
        for name in added:
            action = AddTableConstraintAction(self, new[name])
            chain.append(AlterTableStatement(self, table, action))
        return satisfied(TableConstraintChangeSuggestion, request, chain)
