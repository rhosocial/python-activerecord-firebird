# src/rhosocial/activerecord/backend/impl/firebird/suggestion/column_reorder_suggestion.py
"""Firebird's column-reorder answer.

Unlike most engines, Firebird has a native in-place clause: ``ALTER TABLE ...
ALTER COLUMN ... POSITION n`` (Firebird 5.0 Language Reference, 5.4.2.8 "Changing
the Position of a Column"). The same clause is already in the Firebird 3.0
Language Reference, and this dialect's ``format_set_position_action`` pins the
floor at 3.0. A reorder is therefore a real chain of existing
``FirebirdSetPositionAction`` nodes -- one ``AlterTableStatement`` per action -- rather
than an explicit "unsupported" answer.

The request carries names only. A position-only chain is possible only when the
column set is unchanged: POSITION moves an existing column; it cannot add or
drop one. A request whose old and new orders hold different columns is
declined with the alternatives Firebird really has.
"""

from __future__ import annotations

from typing import List

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import AlterTableStatement
from rhosocial.activerecord.backend.suggestion.definitions.change_plan import (
    ChangePointFallback,
    ColumnReorderRequest,
    ColumnReorderSuggestion,
)

from ..expression import FirebirdSetPositionAction
from ._change_points import refused, satisfied

__all__ = ["FirebirdColumnReorderSuggestionMixin"]

#: POSITION appears in the Firebird 3.0 Language Reference; 2.5 has no clause.
POSITION_VERSION_FLOOR = (3, 0, 0)

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_COLUMN_REORDER_REQUEST = ColumnReorderRequest()


class FirebirdColumnReorderSuggestionMixin:
    """Answer a column-reorder request with native Firebird POSITION actions."""

    def suggest_column_reorder(
        self, request: ColumnReorderRequest = _DEFAULT_COLUMN_REORDER_REQUEST
    ) -> ColumnReorderSuggestion:
        """Return a one-action-per-statement POSITION chain, or an absent answer.

        Positions are chosen by simulating the moves left to right: for each
        final slot, the column that belongs there is moved to that slot only if
        it is not there already. Working from slot 1 upward keeps the already
        placed prefix fixed, so the chain reaches the declared order even when
        several columns move (it does not depend on the order the planner
        listed them in).

        An empty reorder is ``satisfied/absent``; a changed column set is
        refused with ``REBUILD`` and an unknown or pre-3.0 server with
        ``MIGRATION``.
        """
        old_order = tuple(request.old_order or ())
        new_order = tuple(request.new_order or ())
        if (
            not request.reordered_columns
            or not old_order
            or not new_order
            or old_order == new_order
        ):
            return satisfied(ColumnReorderSuggestion, request)
        if len(old_order) != len(new_order) or set(old_order) != set(new_order):
            # POSITION moves an existing column; ADD/DROP COLUMN are separate
            # statements and are not part of this request's contract.
            return refused(
                ColumnReorderSuggestion,
                request,
                "POSITION moves an existing column; a changed column set "
                "cannot be fixed by repositioning alone: rebuild the table "
                "with the declared column order.",
                (ChangePointFallback.REBUILD,),
            )
        if not self.version_at_least(POSITION_VERSION_FLOOR):
            return refused(
                ColumnReorderSuggestion,
                request,
                "ALTER COLUMN ... POSITION requires Firebird 3.0 or later: "
                "upgrade to Firebird 3.0 or later.",
                (ChangePointFallback.MIGRATION,),
            )

        current: List[str] = list(old_order)
        chain: List[AlterTableStatement] = []
        table = Table(self, request.table_name)
        for final_position, wanted in enumerate(new_order, start=1):
            if current[final_position - 1] == wanted:
                continue
            chain.append(
                AlterTableStatement(
                    self,
                    table,
                    FirebirdSetPositionAction(self, wanted, final_position),
                )
            )
            at = current.index(wanted)
            current.insert(final_position - 1, current.pop(at))
        return satisfied(ColumnReorderSuggestion, request, chain)
