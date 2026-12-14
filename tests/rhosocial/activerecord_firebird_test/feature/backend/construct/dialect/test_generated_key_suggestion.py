# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/dialect/test_generated_key_suggestion.py
"""Firebird's generated-key answer: identity, sequence recipe, or refusal.

No server is required. The identity clause is a node, and the sequence answer
is a recipe; the tests pin that the layer never renders ``default_type`` and
that a preference Firebird cannot honour is refused with real alternatives.
"""

import pytest
from rhosocial.activerecord.backend.expression.statements import IdentityClause
from rhosocial.activerecord.backend.expression.types import IntegerType
from rhosocial.activerecord.backend.suggestion import (
    GeneratedKeyAction,
    GeneratedKeyOption,
    GeneratedKeyOptions,
    GeneratedKeyPreference,
    GeneratedKeyProperty,
    GeneratedKeyRequest,
    GeneratedMechanism,
    SuggestionAnswerStatus,
    SuggestionValueState,
)

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect


class _RenderingSpy:
    """A data-type stand-in that explodes if the suggestion renders it."""

    def to_sql(self, *args, **kwargs):
        raise AssertionError("the suggestion must not render default_type")


def _request(**kwargs) -> GeneratedKeyRequest:
    return GeneratedKeyRequest(default_type=IntegerType(), **kwargs)


def test_any_asks_the_identity_column_on_3_0_and_later():
    answer = FirebirdDialect((5, 0, 0)).suggest_generated_key(_request())
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.VALUED
    assert answer.mechanism is GeneratedMechanism.IDENTITY
    assert isinstance(answer.clause, IdentityClause)
    assert answer.storage_type is not None


def test_a_sequence_preference_answers_a_recipe_not_a_clause():
    answer = FirebirdDialect((3, 0, 0)).suggest_generated_key(
        _request(
            preference=GeneratedKeyPreference.SEQUENCE,
            namespace="APP",
            owner="EVENTS.ID",
        )
    )
    assert answer.mechanism is GeneratedMechanism.SEQUENCE
    assert answer.action is GeneratedKeyAction.NO_ACTION
    assert answer.sequence is not None and answer.sequence.create is True
    assert answer.sequence.schema == "APP"
    assert answer.sequence.owned_by == "EVENTS.ID"


@pytest.mark.parametrize(
    "preference",
    [GeneratedKeyPreference.AUTO_INCREMENT, GeneratedKeyPreference.SERIAL],
)
def test_a_mechanism_firebird_never_had_is_refused_with_alternatives(preference):
    answer = FirebirdDialect((5, 0, 0)).suggest_generated_key(
        _request(preference=preference)
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.mechanism is GeneratedMechanism.NONE
    assert answer.action is GeneratedKeyAction.UNSUPPORTED
    assert answer.alternatives
    assert answer.reason


def test_a_named_preference_is_honoured_or_refused_never_replaced():
    dialect = FirebirdDialect((5, 0, 0))
    for preference in GeneratedKeyPreference:
        if preference is GeneratedKeyPreference.ANY:
            continue
        answer = dialect.suggest_generated_key(_request(preference=preference))
        if answer.status is SuggestionAnswerStatus.SATISFIED:
            assert answer.mechanism.value == preference.value
        else:
            assert answer.alternatives


def test_the_identity_option_probes_drive_the_option_reports():
    answer = FirebirdDialect((5, 0, 0)).suggest_generated_key(
        _request(options=GeneratedKeyOptions(start=1, cycle=True))
    )
    reports = {report.name: report for report in answer.options}
    assert set(reports) == {GeneratedKeyOption.START, GeneratedKeyOption.CYCLE}
    assert reports[GeneratedKeyOption.START].honoured is True
    # Firebird's identity clause has no CYCLE.
    assert reports[GeneratedKeyOption.CYCLE].honoured is False
    assert reports[GeneratedKeyOption.CYCLE].reason


def test_property_reports_cover_the_request():
    request = _request(
        requested=(
            GeneratedKeyProperty.PREFERENCE,
            GeneratedKeyProperty.OPTIONS,
            GeneratedKeyProperty.STORAGE_TYPE,
        )
    )
    answer = FirebirdDialect((5, 0, 0)).suggest_generated_key(request)
    assert {report.name for report in answer.property_reports} == {
        item.value for item in request.requested
    }


def test_the_suggestion_never_renders_the_default_type():
    answer = FirebirdDialect((5, 0, 0)).suggest_generated_key(
        GeneratedKeyRequest(default_type=_RenderingSpy())
    )
    assert answer.mechanism is GeneratedMechanism.IDENTITY


def test_below_the_declared_floor_no_mechanism_is_claimed():
    """2.5 is below this backend's declared floor: the answer says so, not a lie."""
    answer = FirebirdDialect((2, 5, 0)).suggest_generated_key(_request())
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.mechanism is GeneratedMechanism.NONE
    assert answer.action is GeneratedKeyAction.NO_ACTION
    assert answer.alternatives == ()
    assert answer.reason
