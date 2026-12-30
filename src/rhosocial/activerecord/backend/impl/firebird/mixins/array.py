# src/rhosocial/activerecord/backend/impl/firebird/mixins/array.py
"""Firebird array mixin: the column answer and the constructor refusal.

Firebird array columns and array *expressions* are two different features,
and this backend supports the first without supporting the second, so the
three ``ArraySupport`` probes do not all agree.

Both halves of that disagreement live here, in the array domain, so the group
``firebird:array`` holds the column answer beside the constructor refusal
instead of the refusal living in a module named after what it refuses.
"""

from typing import TYPE_CHECKING, Tuple

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.expression import bases

#: Why the constructor is refused rather than formatted: Firebird's grammar has
#: no such expression, and the column spelling it does have takes its bounds as
#: part of the *type*, which this node cannot supply.
_SUGGESTION_ARRAY = (
    "Firebird has array column types, but not the ARRAY[...] constructor this "
    "renderer writes: declare the column as T [n] and reach it with a subscript."
)


class FirebirdArrayMixin:

    #: No group-level master gate: the column-type answer and the expression
    #: refusal are separate questions this domain answers individually.
    __capability_gate__ = False

    def supports_array_access(self) -> bool:
        """Firebird's grammar has no subscript-access node this formatter writes."""
        return False

    def supports_array_constructor(self) -> bool:
        """Firebird's grammar has no ``ARRAY[...]`` constructor."""
        return False

    def supports_array_type(self) -> bool:
        """Firebird has array column types, so this is ``True``.

        The language reference devotes a section to them — "3.8. Array Types",
        present in the 2.5, 4.0 and 5.0 references alike — and shows

            CREATE TABLE SAMPLE_ARR (
              ID INTEGER NOT NULL PRIMARY KEY,
              ARR_INT INTEGER [4]
            );

        with ``INTEGER [0:3, 0:3]`` for two dimensions, ``[lo:hi]`` for
        explicit bounds and subscripts 1-based by default. They predate the
        time-zone types: this is a Firebird 2 feature, present in every version
        this backend targets, so the answer carries no version gate. The
        element type must be a simple type — a BLOB or an ARRAY may not be the
        element — and the value is stored as a BLOB sub-type, which is a
        storage detail and does not make the column a BLOB.

        Being unable to *format* such a column from :class:`ArrayType` is a
        separate, honest gap: Firebird's grammar requires the bounds as part of
        the type and ``ArrayType`` carries only a dimension count. See
        ``FirebirdTypeSupportMixin.suggest_substitute_types``.

        Note what this does **not** say: ``supports_array_constructor()`` and
        ``supports_array_access()`` stay ``False`` because this backend's
        ``ArrayOperation`` formatter emits the cross-vendor ``ARRAY[...]``
        spelling that Firebird's grammar does not have, and
        :meth:`format_array_expression` below refuses it rather than emitting
        SQL the server rejects.
        """
        return True

    def format_array_expression(self, expr: "bases.BaseExpression") -> Tuple[str, tuple]:
        """Refuse the ``ARRAY[...]`` constructor Firebird's grammar lacks.

        The core formatter writes the cross-vendor constructor, which the
        server would answer with a parse error; refusing it by name tells the
        caller what to declare instead.
        """
        raise UnsupportedFeatureError(self.name, "Array operations", _SUGGESTION_ARRAY)
