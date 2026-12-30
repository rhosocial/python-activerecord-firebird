# src/rhosocial/activerecord/backend/impl/firebird/suggestion/substitute_type_suggestion.py
"""Firebird's cross-backend type-consistency suggestions (D9).

Every concept the framework models must be either formatted by
:class:`~...impl.firebird.mixins.types.FirebirdTypeSupportMixin` or named here.
Firebird formats the scalar types and its own ``firebird_*`` family; what it
cannot spell it says so, rather than letting a caller discover the gap from a
bare "unsupported".

The mixin is composed as a base of ``FirebirdTypeSupportMixin`` so the answer
is still reachable through that class and the dialect.
"""

from rhosocial.activerecord.backend.expression.types import (
    BigIntType,
    CustomType,
    SmallIntType,
    TextType,
    TimestampType,
    TimeType,
    VarCharType,
)
from rhosocial.activerecord.backend.suggestion.definitions.data_types import (
    SubstituteTypeEntry,
    SubstituteTypeRequest,
    SubstituteTypeSuggestion,
    substitute_type_answer,
)

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_SUBSTITUTE_TYPE_REQUEST = SubstituteTypeRequest()


class FirebirdSubstituteTypeSuggestionMixin:
    """Firebird's answer to "what can I use instead of this concept"."""

    def suggest_substitute_types(
        self, request: SubstituteTypeRequest = _DEFAULT_SUBSTITUTE_TYPE_REQUEST
    ) -> SubstituteTypeSuggestion:
        """Cross-backend type-consistency suggestions for Firebird.

        Values are the suggested replacement ``DataType`` **classes**, each one a
        type this dialect really formats — suggesting a class it cannot write
        would trade a clear "not supported" for a worse one whose advice does not
        work.

        ``boolean``
            **Before 3.0 Firebird has no ``BOOLEAN`` type at all**, so the
            concept is neither formatted nor, currently, substituted -- D9's
            "silence is not an answer" on every 2.5 server. A flag is stored
            as ``SMALLINT`` 0/1 there, which is the honest replacement; from
            3.0 the formatter owns the concept and no substitute is given.

        ``json`` / ``jsonb``
            Firebird has no JSON type. ``BLOB SUB_TYPE TEXT`` holding JSON text is
            the documented way to store it — hence :class:`TextType`, which is
            exactly what ``format_data_type_text`` writes. The content has to be
            validated by the application; Firebird will not check it.

        ``enum``
            Firebird has no enum type. A set of labels enforced by hand is a
            ``VARCHAR(n)`` plus a CHECK constraint, and the length part is what a
            schema can actually record, so the substitute is
            :class:`VarCharType` rather than ``CustomType``.

        ``xml``
            Firebird has no XML type either: no document model, no XPath over it,
            no schema validation. The document is stored as text, so the
            substitute is :class:`TextType` — the same answer as for JSON, and for
            the same reason. This dialect also formats ``CustomType``, so a caller
            who wants a hand-written declaration can reach for that instead.

        ``array``
            Firebird **has** array columns — the language reference has a
            section on them ("3.8. Array Types", in the 2.5, 4.0 and 5.0
            references alike) and one is declared as ``ARR_INT INTEGER [4]``,
            with ``INTEGER [0:3, 0:3]`` for two dimensions and subscripts
            defaulting to 1-based. The storage is a BLOB sub-type, but the
            *type* is an array, so naming :class:`BlobType` here would be the
            one claim in this method that is simply untrue.

            What cannot be done instead is to format it, and the reason is
            worth writing down: Firebird's grammar makes the bounds part of
            the type — ``array_type: non_charset_simple_type '[' array_spec
            ']'``, where every dimension needs at least one integer — while
            :class:`ArrayType` carries only ``dimensions``. There is no bound
            in the type to write and none the dialect may invent; declaring
            ``INTEGER [1]`` would silently create a one-element column. The
            escape hatch is the same one Oracle uses for ``array``: the
            declaration written by name through :class:`CustomType`, because a
            declaration is a name here and ``format_data_type_custom`` formats
            one unchanged. Note the gap that leaves — ``validate_type_name``
            admits only *empty* ``[]`` array markers, so ``INTEGER [4]`` does
            not validate and the door is narrower than it should be. That is a
            core fix, not a Firebird one.

        ``interval``
            Firebird has no ``INTERVAL`` type. Its own idiom for a duration is a
            64-bit integer counting units of 1/10000 second, which is what the
            server's date arithmetic uses internally, so the substitute is
            :class:`BigIntType`.

        ``timetz`` / ``timestamptz``
            **Firebird does have zoned time and zoned timestamps.** They arrived in
            4.0, they are 6 and 10 bytes, and §3.1 Table 3.1 lists them as ``TIME
            WITH TIME ZONE`` and ``TIMESTAMP WITH TIME ZONE``. What is missing is
            any way to spell them *from these concepts*: the two short words are
            Firebird's **unzoned** types — §3.4, in a note under the chapter
            heading: *"TIME and TIMESTAMP are synonymous to their respective
            WITHOUT TIME ZONE data types."* So a formatter here could only have
            answered with a column that discards the zone offset, which is the one
            property that made these concepts distinct, and it would have done so
            while reporting success.

            The substitute is therefore the unzoned concept of the same family —
            :class:`TimeType` for ``timetz``, :class:`TimestampType` for
            ``timestamptz`` — which is what this backend will format if the zone
            does not matter. **It is lossy and the loss is the zone**: Firebird
            stores the zoned forms at UTC plus two bytes of offset-or-named-zone
            (§3.4, *Storage of Time Zone Types*), and the unzoned form stores
            neither, converting through the session zone on the way in and out.

            A caller who needs the zone does not get a substitute at all — it gets
            a Firebird-named concept, which this dialect owns and formats:
            :class:`~...expression.types.FirebirdTimeTzType` and
            :class:`~...expression.types.FirebirdTimeStampTzType`, i.e.
            ``FirebirdTimeTzType()`` and ``FirebirdTimeStampTzType()``. That is
            also what the backend's introspection parser answers with for the
            words the catalog reports (``RDB$FIELD_TYPE`` 28 and 29), which is
            why these two keys
            are substitutes rather than formatters: a ``timestamptz`` formatter
            would emit words that parse straight back into a different class.

            Neither concept's ``precision`` survives the substitution, and it could
            not be honoured on this backend in the first place: no Firebird
            ``TIME``/``TIMESTAMP`` declaration takes one (§3.4, §3.12). The
            unzoned concepts refuse a declared precision by name, so a
            ``TimestampTzType(precision=6)`` is answered twice and loudly — first
            "this dialect does not format ``timestamptz``, it suggests
            ``TimestampType``", then "a ``TIMESTAMP`` takes no precision argument".
            Nothing is dropped.
        """
        from rhosocial.activerecord.backend.impl.firebird.mixins.version_boundaries import (
            _norm_version,
        )

        substitutes = {
            "json": TextType,
            "jsonb": TextType,
            "xml": TextType,
            "enum": VarCharType,
            "array": CustomType,
            "interval": BigIntType,
            "timetz": TimeType,
            "timestamptz": TimestampType,
        }
        # 2.5 has no BOOLEAN; the flag is a SMALLINT there. From 3.0 the
        # formatter owns the concept, so listing it here too would be a second
        # contradictory answer.
        if _norm_version(self.version_or_none or (3, 0, 0)) < (3, 0, 0):
            substitutes["boolean"] = SmallIntType
        mapping = {
            concept: SubstituteTypeEntry.for_concept(concept, substitute)
            for concept, substitute in substitutes.items()
        }
        return substitute_type_answer(mapping, request)


__all__ = ["FirebirdSubstituteTypeSuggestionMixin"]
