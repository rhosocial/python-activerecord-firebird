# tests/rhosocial/activerecord-firebird_test/feature/backend/construct/dialect/test_string_concatenation_suggestion.py
"""Firebird concatenates with ``||`` and has no ``CONCAT`` function.

A function preference is therefore refused under ``strict`` and downgraded --
with a trace -- otherwise. The answer is a value: it names a closed mechanism.
"""

from rhosocial.activerecord.backend.suggestion import (
    ConcatenationMechanism,
    ConcatenationProperty,
    StringConcatenationRequest,
    SuggestionAnswerStatus,
    SuggestionValueState,
)

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect


def test_the_operator_is_the_default_mechanism():
    answer = FirebirdDialect((5, 0, 0)).suggest_string_concatenation()
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.VALUED
    assert answer.mechanism is ConcatenationMechanism.OPERATOR
    assert answer.function is None


def test_a_strict_function_preference_is_refused_with_the_operator():
    answer = FirebirdDialect((5, 0, 0)).suggest_string_concatenation(
        StringConcatenationRequest(
            preferred=ConcatenationMechanism.FUNCTION, strict=True
        )
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.mechanism is None
    assert answer.alternatives == (ConcatenationMechanism.OPERATOR,)
    assert answer.reason


def test_a_lenient_function_preference_leaves_a_trace():
    answer = FirebirdDialect((5, 0, 0)).suggest_string_concatenation(
        StringConcatenationRequest(
            preferred=ConcatenationMechanism.FUNCTION,
            requested=(ConcatenationProperty.MECHANISM,),
        )
    )
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.ABSENT
    report = {item.name: item for item in answer.property_reports}[
        ConcatenationProperty.MECHANISM.value
    ]
    assert report.honoured is False
    assert report.reason


def test_the_operator_preference_is_honoured():
    answer = FirebirdDialect((5, 0, 0)).suggest_string_concatenation(
        StringConcatenationRequest(preferred=ConcatenationMechanism.OPERATOR)
    )
    assert answer.mechanism is ConcatenationMechanism.OPERATOR
