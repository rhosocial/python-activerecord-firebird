# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/types/test_type_suggestion_verdict.py
"""The entry-level verdict on Firebird's type suggestion values.

Every framework-modelled key is answered by an entry. An entry is either valued
with a column class or refused with a typed fallback and a reason; a bare
``None`` is no longer a legal answer. ``verdict`` keeps the historical one-key
lookup and now returns the entry's ``(status, state)`` pair.
"""

import pytest
from rhosocial.activerecord.base.framework_types import FRAMEWORK_PYTHON_TYPES
from rhosocial.activerecord.backend.suggestion.definitions import (
    ColumnTypeEntry,
    DataAdapterRequest,
    DataTypeRequest,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TypeFallback,
)

from rhosocial.activerecord.backend.impl.firebird.backend import FirebirdBackend
from rhosocial.activerecord.backend.impl.firebird.config import FirebirdConnectionConfig
from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect

VERSIONS = [(2, 5, 0), (3, 0, 0), (4, 0, 0), (5, 0, 0), (6, 0, 0)]


def _backend() -> FirebirdBackend:
    """A backend whose adapter table can be exercised without a connection."""
    return FirebirdBackend(connection_config=FirebirdConnectionConfig(database="unit-test.fdb"))


@pytest.mark.parametrize("version", VERSIONS)
def test_every_framework_key_is_answered(version):
    """A hole is a lie told to the model layer, so the list is walked."""
    suggestion = FirebirdDialect(version).suggest_column_types()
    missing = [item for item in FRAMEWORK_PYTHON_TYPES if item not in suggestion.table]
    assert missing == []


@pytest.mark.parametrize("version", VERSIONS)
def test_an_entry_is_valued_or_explicitly_refused(version):
    suggestion = FirebirdDialect(version).suggest_column_types()
    for key, entry in suggestion.table.items():
        assert isinstance(entry, ColumnTypeEntry), key
        if entry.value is None:
            assert entry.status is SuggestionAnswerStatus.REFUSED, key
            assert entry.state is SuggestionValueState.ABSENT, key
            assert entry.alternatives, key
            assert entry.reason, key
            assert all(isinstance(item, TypeFallback) for item in entry.alternatives)
        else:
            assert entry.status is SuggestionAnswerStatus.SATISFIED, key
            assert entry.state is SuggestionValueState.VALUED, key


def test_the_refused_entries_are_the_ones_the_reader_reports():
    """``unsupported_column_entries`` reads the table, so it cannot drift."""
    dialect = FirebirdDialect((5, 0, 0))
    suggestion = dialect.suggest_column_types()
    refused = {key for key, entry in suggestion.table.items() if entry.value is None}
    assert dialect.unsupported_column_entries == refused
    # The five measured refusals, not an accidental sixth.
    assert refused == {dict, list, tuple, set, frozenset}


def test_verdict_mirrors_the_entry():
    suggestion = FirebirdDialect((5, 0, 0)).suggest_column_types()
    assert suggestion.verdict(str) == (
        SuggestionAnswerStatus.SATISFIED,
        SuggestionValueState.VALUED,
    )
    assert suggestion.verdict(dict) == (
        SuggestionAnswerStatus.REFUSED,
        SuggestionValueState.ABSENT,
    )
    # An unlisted key is an absent answer, never a refusal.
    assert suggestion.verdict(complex) == (
        SuggestionAnswerStatus.SATISFIED,
        SuggestionValueState.ABSENT,
    )


def test_each_call_returns_a_new_table():
    dialect = FirebirdDialect((5, 0, 0))
    first = dialect.suggest_column_types()
    second = dialect.suggest_column_types()
    assert first.table == second.table
    assert first.table is not second.table


def test_the_specific_tables_are_empty_and_absent():
    dialect = FirebirdDialect((5, 0, 0))
    assert dialect.suggest_specific_column_types().state is SuggestionValueState.ABSENT
    assert dialect.suggest_specific_data_types().state is SuggestionValueState.ABSENT
    assert _backend().suggest_specific_data_adapters().state is SuggestionValueState.ABSENT


@pytest.mark.parametrize("version", [(3, 0, 0), (4, 0, 0)])
def test_the_zoned_timestamp_has_a_renderable_fallback_below_firebird_4(version):
    """A bare field must still get a declaration the renderer can keep."""
    suggestion = FirebirdDialect(version).suggest_data_types(DataTypeRequest())
    from rhosocial.activerecord.backend.adapters import AwareDatetime

    assert suggestion.table[AwareDatetime].value is not None


def test_the_adapter_table_is_typed_and_sparse():
    table = _backend().suggest_data_adapters(DataAdapterRequest()).table
    assert str not in table  # native pass-through is an absent key
    for entry in table.values():
        if entry.value is not None:
            adapter, driver_type = entry.value
            assert adapter is not None
            assert isinstance(driver_type, type)
