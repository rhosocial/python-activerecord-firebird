# src/rhosocial/activerecord/backend/impl/firebird/suggestion/generated_key_suggestion.py
"""Firebird's generated-key answer.

Firebird 3.0 and later spell a database-generated key with the SQL-standard
``GENERATED {ALWAYS|BY DEFAULT} AS IDENTITY`` clause. Before the identity
column existed the server supplied keys from a sequence object (``CREATE
SEQUENCE`` / ``NEXT VALUE FOR``), and Firebird never had a bare
``AUTO_INCREMENT`` marker or a ``SERIAL`` type.

The answer never substitutes one mechanism for another: a preference Firebird
cannot honour comes back as a refusal with the mechanisms it does offer named
in ``alternatives``. The identity branch uses the same
``supports_identity_column()`` probe the formatter gates on, and each option
report comes from the per-option probe the ``IdentityClause`` formatter
consults, so a suggested clause is one the server accepts or an option is
reported refused -- never dropped silently.

The suggestion layer renders no SQL and reads no database: the returned clause
is a node, and the sequence answer is a recipe the caller executes.
"""

from __future__ import annotations

from rhosocial.activerecord.backend.suggestion.definitions.generated_key import (
    GeneratedKeyAction,
    GeneratedKeyOption,
    GeneratedKeyOrigin,
    GeneratedKeyPreference,
    GeneratedKeyProperty,
    GeneratedKeyRequest,
    GeneratedKeySequencePlan,
    GeneratedKeySuggestion,
    GeneratedMechanism,
    accepted_option_values,
    option_reports,
)
from rhosocial.activerecord.backend.suggestion.definitions.property import (
    SuggestionPropertyReport,
    suggestion_property_reports,
)

from ....expression.statements import IdentityClause

__all__ = ["FirebirdGeneratedKeySuggestionMixin"]


class FirebirdGeneratedKeySuggestionMixin:
    """Firebird's answer for a requested generated-key declaration."""

    def suggest_generated_key(self, request: GeneratedKeyRequest) -> GeneratedKeySuggestion:
        """Answer with identity, a sequence recipe, or an explicit refusal.

        ``ANY`` asks for Firebird's documented default: the identity column on
        Firebird 3.0+, and before that the sequence plan. A named mechanism
        that this version cannot express is refused with the mechanisms it
        does express -- ``AUTO_INCREMENT`` and ``SERIAL`` do not exist on
        Firebird at any version, so they are always refused rather than
        translated into the identity clause.
        """
        preference = request.preference
        if preference in (
            GeneratedKeyPreference.AUTO_INCREMENT,
            GeneratedKeyPreference.SERIAL,
        ):
            return self._refuse(request, preference)
        if preference is GeneratedKeyPreference.IDENTITY:
            if self.supports_identity_column():
                return self._identity_answer(request)
            return self._refuse(request, preference)
        if preference is GeneratedKeyPreference.SEQUENCE:
            if self._sequence_available():
                return self._sequence_answer(request)
            return self._refuse(request, preference)
        # ANY: the dialect's documented default.
        if self.supports_identity_column():
            return self._identity_answer(request)
        if self._sequence_available():
            return self._sequence_answer(request)
        return self._no_mechanism(request)

    def _generated_key_reports(
        self,
        request: GeneratedKeyRequest,
        sequence: bool = False,
        storage_type: bool = False,
    ) -> tuple[SuggestionPropertyReport, ...]:
        """One report per requested property, never claiming an absent one."""
        honoured = []
        reasons = {}
        for property_ in request.requested:
            if property_ in (
                GeneratedKeyProperty.PREFERENCE,
                GeneratedKeyProperty.OPTIONS,
            ):
                honoured.append(property_.value)
            elif property_ is GeneratedKeyProperty.SEQUENCE:
                if sequence:
                    honoured.append(property_.value)
                else:
                    reasons[property_.value] = "this answer creates no sequence object"
            elif storage_type:
                honoured.append(property_.value)
            else:
                reasons[property_.value] = "this answer does not restate the storage type"
        return suggestion_property_reports(
            [property_.value for property_ in request.requested], honoured, reasons
        )

    def _identity_answer(self, request: GeneratedKeyRequest) -> GeneratedKeySuggestion:
        """Answer with an identity clause assembled from the measured probes."""
        accepted = self._identity_accepted_options()
        values = accepted_option_values(request.options, accepted)
        generation = str(values.pop("generation", "BY DEFAULT"))
        return GeneratedKeySuggestion.valued(
            GeneratedMechanism.IDENTITY,
            GeneratedKeyOrigin.NATIVE,
            action=GeneratedKeyAction.GENERATE,
            storage_type=request.default_type,
            clause=IdentityClause(self, generation, **values),
            options=option_reports(request.options, accepted, "IDENTITY"),
            property_reports=self._generated_key_reports(request, storage_type=True),
        )

    def _sequence_answer(self, request: GeneratedKeyRequest) -> GeneratedKeySuggestion:
        """Answer with the sequence recipe; the column itself carries no clause."""
        accepted = self._sequence_accepted_options()
        reports = option_reports(request.options, accepted, "SEQUENCE")
        return GeneratedKeySuggestion.valued(
            GeneratedMechanism.SEQUENCE,
            GeneratedKeyOrigin.NATIVE,
            action=GeneratedKeyAction.NO_ACTION,
            options=reports,
            sequence=GeneratedKeySequencePlan(
                create=True,
                name=None,
                schema=request.namespace,
                owned_by=request.owner,
                options=reports,
            ),
            reason=(
                "Firebird supplies the key from a sequence object; create it and "
                "wire NEXT VALUE FOR into the column default."
            ),
            property_reports=self._generated_key_reports(request, sequence=True),
        )

    def _no_mechanism(self, request: GeneratedKeyRequest) -> GeneratedKeySuggestion:
        """Answer a version that offers no database-generated key mechanism."""
        return GeneratedKeySuggestion.no_action(
            reason=(
                f"{self.name} offers no database-generated key mechanism at "
                "this version; declare a plain column and supply the key "
                "elsewhere."
            ),
            options=option_reports(request.options, {}, "NO_ACTION"),
            property_reports=self._generated_key_reports(request),
        )

    def _refuse(
        self,
        request: GeneratedKeyRequest,
        preference: GeneratedKeyPreference,
    ) -> GeneratedKeySuggestion:
        """Refuse the preference and name every mechanism this version offers."""
        available = self._available_mechanisms()
        if not available:
            return self._no_mechanism(request)
        names = ", ".join(mechanism.value for mechanism in available)
        reason = (
            f"{self.name} cannot honour the {preference.value!r} preference; "
            f"it offers {names} for a database-generated key."
        )
        return GeneratedKeySuggestion.refused(
            alternatives=available,
            reason=reason,
            options=option_reports(request.options, {}, preference.value),
            property_reports=self._generated_key_reports(request),
        )

    def _identity_accepted_options(self) -> dict[GeneratedKeyOption, bool]:
        """The identity options Firebird's measured probes accept."""
        return {
            GeneratedKeyOption.GENERATION: self.supports_identity_generation_always(),
            GeneratedKeyOption.START: self.supports_identity_start(),
            GeneratedKeyOption.INCREMENT: self.supports_identity_increment(),
            GeneratedKeyOption.MINVALUE: self.supports_identity_minvalue(),
            GeneratedKeyOption.MAXVALUE: self.supports_identity_maxvalue(),
            GeneratedKeyOption.CYCLE: self.supports_identity_cycle(),
        }

    def _sequence_accepted_options(self) -> dict[GeneratedKeyOption, bool]:
        """The sequence options Firebird's measured probes accept."""
        return {
            GeneratedKeyOption.START: self.supports_sequence_start(),
            GeneratedKeyOption.INCREMENT: self.supports_sequence_increment(),
            GeneratedKeyOption.MINVALUE: self.supports_sequence_minvalue(),
            GeneratedKeyOption.MAXVALUE: self.supports_sequence_maxvalue(),
            GeneratedKeyOption.CYCLE: self.supports_sequence_cycle(),
        }

    def _sequence_available(self) -> bool:
        """Whether this version can both hold and create a sequence object."""
        return self.supports_sequence() and self.supports_create_sequence()

    def _available_mechanisms(self) -> tuple[GeneratedMechanism, ...]:
        """The mechanisms this version can actually express, in preference order."""
        available = []
        if self.supports_identity_column():
            available.append(GeneratedMechanism.IDENTITY)
        if self._sequence_available():
            available.append(GeneratedMechanism.SEQUENCE)
        return tuple(available)
