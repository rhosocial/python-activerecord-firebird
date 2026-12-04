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

The smallest ceiling is declared unconditionally, so one answer is safe on
every version: a caller on Firebird 5 or 6 sends smaller delete batches than
the server allows, but never a statement that Firebird 3 or 4 rejects. The
value names the parameter budget of the statement shape, not the engine's
theoretical maximum; no row or preferred-size limit is invented.
"""

from ....suggestion import BatchLimitsSuggestion

#: The smallest member-list ceiling, measured on Firebird 3.0.14 and 4.0.7.
FIREBIRD_MAX_STATEMENT_PARAMETERS = 1500


class FirebirdBatchLimitsSuggestionMixin:
    """Answer the parameter budget one Firebird statement may carry."""

    def suggest_batch_limits(self) -> BatchLimitsSuggestion:
        return BatchLimitsSuggestion(max_parameters=FIREBIRD_MAX_STATEMENT_PARAMETERS)


__all__ = [
    "FirebirdBatchLimitsSuggestionMixin",
    "FIREBIRD_MAX_STATEMENT_PARAMETERS",
]
