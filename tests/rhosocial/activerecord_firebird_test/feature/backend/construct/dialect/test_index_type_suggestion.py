# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/dialect/test_index_type_suggestion.py
"""Firebird's index catalogue: the ASC/DESC ordering words, no USING clause."""

from rhosocial.activerecord.backend.suggestion import (
    IndexTypeProperty,
    IndexTypeRequest,
    IndexTypeVerdict,
    SuggestionAnswerStatus,
    SuggestionValueState,
)

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect
from rhosocial.activerecord.backend.impl.firebird.suggestion.index_suggestion import (
    FIREBIRD_INDEX_TYPES,
)


def _answer(**kwargs):
    return FirebirdDialect((5, 0, 0)).suggest_index_types(IndexTypeRequest(**kwargs))


def test_the_catalogue_is_normalised_and_typed():
    answer = _answer()
    assert answer.types == FIREBIRD_INDEX_TYPES
    assert all(name == name.upper() for name in answer.types)
    assert len(set(answer.types)) == len(answer.types)


def test_verdict_is_the_typed_vocabulary():
    answer = _answer()
    for name in answer.types:
        assert answer.verdict(name) is IndexTypeVerdict.LISTED
    assert answer.verdict("not-a-type") is IndexTypeVerdict.UNLISTED


def test_an_available_preference_is_honoured():
    answer = _answer(preferred="ASC", strict=True)
    assert answer.state is SuggestionValueState.VALUED
    assert answer.type == "ASC"


def test_a_strict_unavailable_preference_is_refused():
    answer = _answer(preferred="HASH", strict=True)
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.alternatives == FIREBIRD_INDEX_TYPES
    assert answer.reason


def test_a_lenient_downgrade_reports_the_unhonoured_property():
    answer = _answer(
        preferred="HASH",
        requested=(IndexTypeProperty.TYPES, IndexTypeProperty.USING_CLAUSE),
    )
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.type is None
    reports = {item.name: item for item in answer.property_reports}
    assert set(reports) == {"types", "using_clause"}
    assert all(not item.honoured for item in reports.values())
    assert all(item.reason for item in reports.values())
