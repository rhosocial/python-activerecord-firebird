# src/rhosocial/activerecord/backend/impl/firebird/suggestion/data_adapter_suggestion.py
"""Firebird's suggestion of the adapters a field's value is written through.

The portable baseline supplies the framework's common pairs; Firebird's own
pairs are merged on top. The native scalar types (``str``/``int``/``float``/
``bytes``) are deliberately absent: the driver binds them untouched, and their
absence is the sparse table's "pass through" signal. A key that is present but
has no adapter is an explicit refusal, never the same absence.
"""

from rhosocial.activerecord.backend.suggestion.definitions.data_adapters import (
    DataAdapterEntry,
    DataAdapterRequest,
    DataAdapterSuggestion,
    data_adapter_answer,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    TypeFallback,
    type_property_reports,
)

#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_DATA_ADAPTER_REQUEST = DataAdapterRequest()


class FirebirdDataAdapterSuggestionMixin:
    """Firebird's answer to "which adapter writes this value"."""

    def suggest_data_adapters(
        self, request: DataAdapterRequest = _DEFAULT_DATA_ADAPTER_REQUEST
    ) -> DataAdapterSuggestion:
        """Provide type adapter suggestions for Firebird.

        The portable baseline supplies the framework's common pairs; Firebird's
        own pairs are merged on top (its driver accepts the temporal and decimal
        values natively, so those targets stay identity-shaped), including the
        neutral families it carries as VARCHAR / BLOB text. Native scalar types
        (str/int/float/bytes) are deliberately absent: the driver binds them
        untouched, and their absence is the sparse table's "pass through" signal.
        """
        if self._default_suggestions_cache is not None:
            merged = dict(self._default_suggestions_cache)
        else:
            import datetime as dt
            from decimal import Decimal

            from rhosocial.activerecord.backend.adapters import (
                BitString,
                Geometry,
                IPAddress,
                MacAddress,
                Multirange,
                Range,
                Vector,
            )
            from rhosocial.activerecord.backend.adapters.portable import PORTABLE_TYPE_MAPPINGS
            from rhosocial.activerecord.backend.base.type_adaption import (
                merge_adapter_suggestions,
            )

            # Native scalar types (str/int/float/bytes) are intentionally NOT
            # listed: the driver binds them natively, so an adapter entry would
            # violate the sparse-table contract (absence means "pass through").
            type_mappings = [
                (bool, bool),
                (dt.datetime, dt.datetime),
                (dt.date, dt.date),
                (dt.time, dt.time),
                (Decimal, Decimal),
                (dict, str),
                (list, str),
                # Neutral families: Firebird carries them as VARCHAR / BLOB text.
                (Geometry, str),
                (Vector, str),
                (BitString, str),
                (Range, str),
                (Multirange, str),
                (MacAddress, str),
                (IPAddress, str),
            ]

            merged = merge_adapter_suggestions(
                {}, list(PORTABLE_TYPE_MAPPINGS) + type_mappings, self.adapter_registry
            )
            self._default_suggestions_cache = merged

        entries = {}
        for python_type, pair in merged.items():
            if pair is None or pair[0] is None:
                entries[python_type] = DataAdapterEntry.refused(
                    (TypeFallback.SUPPLY_DECLARATION, TypeFallback.NATIVE_PASSTHROUGH),
                    "no adapter is registered for this type; declare one with "
                    "UseAdapter or let the driver bind it natively",
                )
            else:
                entries[python_type] = DataAdapterEntry.valued(*pair)
        reports = type_property_reports(request.requested, request.requested)
        return data_adapter_answer(entries, request, DataAdapterSuggestion, reports)


__all__ = ["FirebirdDataAdapterSuggestionMixin"]
