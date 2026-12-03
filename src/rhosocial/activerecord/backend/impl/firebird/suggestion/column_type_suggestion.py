# src/rhosocial/activerecord/backend/impl/firebird/suggestion/column_type_suggestion.py
"""Firebird's answer to "what does this Python type mean *as a column* here".

The table this mixin answers lives in
:mod:`~...impl.firebird.mixins.column_type` next to the measurements that
justify its five ``None`` answers; this module only carries the mixin, so the
constants stay where they were documented and the protocol methods live with
the other ``suggest_*`` implementations.
"""

from typing import Any, Set

from rhosocial.activerecord.backend.suggestion.definitions import (
    ColumnTypeSuggestion,
)

from .specific_column_type_suggestion import (
    FirebirdSpecificColumnTypeSuggestionMixin,
)


class FirebirdColumnTypeSuggestionMixin:
    """Firebird's full table, and the entries it refuses.

    Composed into :class:`~...impl.firebird.dialect.FirebirdDialect` next to
    :class:`FirebirdTypeSupportMixin`, so the two halves of the protocol sit
    side by side: that mixin answers *what the column is declared as*, this one
    answers *what the field's value can do*.

    **Every framework-committed entry is answered**, and an entry this backend
    cannot express answers ``None`` rather than going missing: the
    difference between "Firebird has nothing for a ``dict``" and "nobody filled
    that cell in" is the difference between a decision a caller can act on and a
    hole, and only the first survives a rewrite of this file.

    **No cell changes with the dialect version**, and that is a finding rather
    than an omission. The two Firebird version gates this backend really has --
    ``BOOLEAN`` from 3.0 and ``TIMESTAMP WITH TIME ZONE`` from 4.0 -- are both
    statements about *storage*, and storage is the other mixin's question: below
    3.0 ``supports_data_type_boolean()`` is ``False`` and the ``BOOLEAN``
    formatter raises, and the zoned timestamp is
    :class:`~...impl.firebird.expression.FirebirdTimeStampTzType` rather than a
    different column class. A column class names an operation set, and Firebird's
    operations on a truth value, a whole number, a document or a timestamp do
    not change shape when the storage behind them widens. So
    :meth:`suggest_column_types` therefore has no version branch: inventing one
    would state a difference that does not exist.

    The baseline cells carry the Firebird-specific notes inline below; the ones
    worth reading rather than scanning are ``str`` (charset decides
    chars-vs-bytes), ``bytes`` (the server will *not* refuse a string function
    on a binary BLOB), ``timedelta`` (there is no ``INTERVAL``) and
    ``datetime`` (``TIMESTAMP`` is Firebird's synonym for the *unzoned* type).
    """

    #: The extra table lives in its own module. Binding the function keeps this
    #: class's ``__bases__`` as ``(object,)`` -- the answer stands on its own
    #: rather than inheriting a stub -- while the method's ``__module__`` stays
    #: the extra module that owns it.
    suggest_specific_column_types = (
        FirebirdSpecificColumnTypeSuggestionMixin.suggest_specific_column_types
    )

    def suggest_column_types(self) -> ColumnTypeSuggestion:
        """Firebird's table, as a fresh dict a caller may walk and mutate."""
        from rhosocial.activerecord.backend.impl.firebird.mixins.column_type import (
            FIREBIRD_COLUMN_TYPES,
        )

        return ColumnTypeSuggestion(table=dict(FIREBIRD_COLUMN_TYPES))

    @property
    def unsupported_column_entries(self) -> Set[Any]:
        """The entries this table answers ``None`` for.

        A reader for callers that want to report the whole picture rather than
        one field's failure: it reads the table, so it cannot drift from it.
        """
        return {
            entry
            for entry, column_class in self.suggest_column_types().table.items()
            if column_class is None
        }


__all__ = ["FirebirdColumnTypeSuggestionMixin"]
