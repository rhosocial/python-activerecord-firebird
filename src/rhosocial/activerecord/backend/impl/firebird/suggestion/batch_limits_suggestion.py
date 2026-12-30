# src/rhosocial/activerecord/backend/impl/firebird/suggestion/batch_limits_suggestion.py
"""Firebird's static batch dimensions.

The binding limit for a bulk write is the size of an ``IN`` member list: a
``DELETE ... WHERE id IN (?, ?, ...)`` carries one parameter per value, and
Firebird 3 and 4 reject more than 1500 values in one member list with

    Dynamic SQL Error
    -SQL error code = -901
    -Implementation limit exceeded
    -Too many values (more than 1500) in member list to match against

Firebird 5 and 6 raised that ceiling to a general statement limit of 32767
parameters and reject one more with ``-Maximum number of parameters: 32767``.
Statements that do not use a member list accepted far more parameters on every
version measured, so the member list is what bounds the delete shape this
backend's bulk path emits.

Measured on 2026-12-05 against the live servers in the scenario file:

=================================  =========  ============================
engine                             accepted   first rejected value
=================================  =========  ============================
3.0.14                             1500       1501, ``-901`` above
4.0.7                              1500       1501, ``-901`` above
5.0.4                              32767      32768, ``-901`` above
6.0.0                              32767      32768, ``-901`` above
=================================  =========  ============================

The answer is version-split on the measured boundary: Firebird 3 and 4 get
the member-list ceiling (1500), Firebird 5 and 6 the general statement
ceiling (32767), so a caller on the newer engine gets the wider budget and one
on the older still gets a safe answer. The value names the parameter budget of
the statement shape, not the engine's theoretical maximum; no row or
preferred-size limit is invented, and no formatted-length ceiling is declared
because Firebird documents none.
"""

from rhosocial.activerecord.backend.suggestion.definitions.batch_limits import (
    BatchLimitsRequest,
    BatchLimitsSuggestion,
    BatchLimitStrategy,
    BatchOperationKind,
)
from rhosocial.activerecord.backend.suggestion.definitions.property import (
    suggestion_property_reports,
)
from rhosocial.activerecord.backend.suggestion.definitions.state import (
    SuggestionAnswerStatus,
    SuggestionValueState,
)

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_BATCH_LIMITS_REQUEST = BatchLimitsRequest()

#: The IN member-list ceiling, measured on Firebird 3.0.14 and 4.0.7.
FIREBIRD_MEMBER_LIST_CEILING = 1500

#: The general statement parameter ceiling, measured on Firebird 5.0.4 and 6.0.0.
FIREBIRD_STATEMENT_PARAMETER_CEILING = 32767


class FirebirdBatchLimitsSuggestionMixin:
    """Answer the parameter budget one Firebird statement may carry.

    The budget is version-split because the measured ceilings are: Firebird 3
    and 4 reject the 1501st value of a member list, Firebird 5 and 6 raised it
    to a general statement limit of 32767 parameters. A caller on the newer
    engine therefore gets the wider budget, and one on the older still gets a
    safe answer -- which the single unconditional value could not express.
    """

    def suggest_batch_limits(
        self, request: BatchLimitsRequest = _DEFAULT_BATCH_LIMITS_REQUEST
    ) -> BatchLimitsSuggestion:
        """Answer the static parameter budget, refusing an oversized statement.

        The parameter ceiling is the only static dimension: Firebird documents
        no row-count, default-size or formatted-length limit, so those stay
        ``None`` rather than being invented. A planned statement whose row
        count times parameters per row exceeds the ceiling is refused here,
        with the strategies this engine really has, instead of failing later at
        execution.
        """
        limit = (
            FIREBIRD_STATEMENT_PARAMETER_CEILING
            if self.version_at_least((5, 0, 0))
            else FIREBIRD_MEMBER_LIST_CEILING
        )
        honoured = ["max_parameters", "rows_per_statement"]
        reasons = {
            "max_rows": "Firebird documents no static row-count limit",
            "max_sql_length": "Firebird documents no rendered-length ceiling",
            "default_rows": "Firebird suggests no default batch size",
        }
        reports = suggestion_property_reports(
            [property_.value for property_ in request.requested],
            honoured,
            reasons,
        )
        capacity = limit // request.parameters_per_row if request.parameters_per_row > 0 else None
        if capacity is not None and request.row_count is not None and request.row_count > capacity:
            alternatives = [BatchLimitStrategy.SMALLER_BATCH]
            if request.operation in (
                BatchOperationKind.SELECT_IN,
                BatchOperationKind.DELETE,
            ):
                alternatives.append(BatchLimitStrategy.LITERAL_IN_LIST)
            return BatchLimitsSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=tuple(alternatives),
                reason=(
                    f"{request.row_count} rows x {request.parameters_per_row} "
                    f"parameters exceeds Firebird's {limit}-parameter budget"
                ),
                property_reports=reports,
            )
        rows_per_statement = capacity
        if request.row_count is not None:
            rows_per_statement = (
                request.row_count if capacity is None else min(capacity, request.row_count)
            )
        return BatchLimitsSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            max_parameters=limit,
            rows_per_statement=rows_per_statement,
            property_reports=reports,
        )


__all__ = [
    "FirebirdBatchLimitsSuggestionMixin",
    "FIREBIRD_MEMBER_LIST_CEILING",
    "FIREBIRD_STATEMENT_PARAMETER_CEILING",
]
