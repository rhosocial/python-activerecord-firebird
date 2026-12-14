# tests/rhosocial/activerecord-firebird_test/feature/backend/construct/dialect/test_create_table_layout_suggestion.py
"""Firebird's CREATE TABLE layout: split statements, assembled from probes."""

from rhosocial.activerecord.backend.suggestion import (
    CreateTableLayoutProperty,
    CreateTableLayoutRequest,
    CreateTableLayoutStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
)

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect


def test_the_layout_is_split_and_agrees_with_the_capability_probes():
    dialect = FirebirdDialect((5, 0, 0))
    layout = dialect.suggest_create_table_layout()
    assert layout.status is SuggestionAnswerStatus.SATISFIED
    assert layout.state is SuggestionValueState.VALUED
    assert layout.strategy is CreateTableLayoutStrategy.SPLIT
    assert layout.inline_index is dialect.supports_inline_index()
    assert layout.inline_comment is dialect.supports_table_comment()


def test_the_reports_cover_the_request_and_explain_each_flag():
    request = CreateTableLayoutRequest(
        has_indexes=True,
        has_comments=True,
        requested=(
            CreateTableLayoutProperty.INLINE_INDEX,
            CreateTableLayoutProperty.INLINE_COMMENT,
        ),
    )
    layout = FirebirdDialect((5, 0, 0)).suggest_create_table_layout(request)
    reports = {item.name: item for item in layout.property_reports}
    assert set(reports) == {item.value for item in request.requested}
    for report in reports.values():
        if not report.honoured:
            assert report.reason
