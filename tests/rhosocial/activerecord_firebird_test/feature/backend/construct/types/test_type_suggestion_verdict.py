# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/types/test_type_suggestion_verdict.py
"""The ``published`` / ``verdict`` contract on the type suggestion values.

An unpublished table is not an empty one: ``unpublished`` says the backend has
not committed to a table yet, while ``unlisted`` says the entry was asked about
and is absent from a table the backend did publish. Reporting the first as the
second would turn a deferred answer into a decision.

The three collection families (column types, data types, data adapters) share
the same pair of value classes, so the contract is exercised on each class here
and the dialect's own answers are checked to be published.
"""

import dataclasses

import pytest
from rhosocial.activerecord.backend.suggestion.definitions import (
    ColumnTypeSuggestion,
    DataAdapterSuggestion,
    DataTypeSuggestion,
    SpecificColumnTypeSuggestion,
    SpecificDataAdapterSuggestion,
    SpecificDataTypeSuggestion,
)

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect

#: Name, value class, a representative entry, an entry the table omits.
VALUES = [
    ("column_types", ColumnTypeSuggestion, str, complex),
    ("specific_column_types", SpecificColumnTypeSuggestion, str, complex),
    ("data_types", DataTypeSuggestion, str, complex),
    ("specific_data_types", SpecificDataTypeSuggestion, str, complex),
    ("data_adapters", DataAdapterSuggestion, str, complex),
    ("specific_data_adapters", SpecificDataAdapterSuggestion, str, complex),
]
IDS = [case[0] for case in VALUES]

#: The dialect methods that publish a type suggestion (the adapter pair lives
#: on the backend, whose publication is covered by the value-level contract).
METHODS = (
    "suggest_column_types",
    "suggest_specific_column_types",
    "suggest_data_types",
    "suggest_specific_data_types",
)

#: A present entry for value classes that read ``None`` as "no answer".
LISTED = object()


def _published_value(value_class, member):
    return value_class(table={member: LISTED})


@pytest.mark.parametrize("name,value_class,member,absent", VALUES, ids=IDS)
def test_a_published_table_is_listed_or_unlisted(name, value_class, member, absent):
    """The ordinary case: presence means listed, absence means unlisted."""
    suggestion = _published_value(value_class, member)
    assert suggestion.published is True
    assert suggestion.verdict(member) == "listed"
    assert suggestion.verdict(absent) == "unlisted"


@pytest.mark.parametrize("name,value_class,member,absent", VALUES, ids=IDS)
def test_an_unpublished_table_is_unpublished_for_every_entry(name, value_class, member, absent):
    """Denying publication wins over membership; the member is not listed."""
    suggestion = dataclasses.replace(_published_value(value_class, member), published=False)
    assert suggestion.verdict(member) == "unpublished"
    assert suggestion.verdict(absent) == "unpublished"


@pytest.mark.parametrize("method", METHODS)
def test_the_dialect_publishes_every_answer(method):
    """Firebird commits to every table it answers, so no answer is deferred."""
    suggestion = getattr(FirebirdDialect((5, 0, 0)), method)()
    assert suggestion.published is True


@pytest.mark.parametrize("version", [(2, 5, 0), (5, 0, 0)])
def test_the_dialect_table_is_listed_for_a_real_entry(version):
    """The published branch on the dialect's own table, not a synthetic one."""
    dialect = FirebirdDialect(version)
    assert dialect.suggest_column_types().verdict(str) == "listed"
    assert dialect.suggest_column_types().verdict(complex) == "unlisted"
    assert dialect.suggest_data_types().verdict(str) == "listed"
    assert dialect.suggest_data_types().verdict(complex) == "unlisted"
    # Firebird publishes no extra types of its own; an empty table is not a
    # missing answer, so every entry is unlisted rather than unpublished.
    assert dialect.suggest_specific_column_types().verdict(str) == "unlisted"
    assert dialect.suggest_specific_data_types().verdict(str) == "unlisted"
