# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/dialect/test_batch_limits_suggestion.py
"""The declared batch budget and the arithmetic a caller does with it.

The value itself is measured, not guessed: see
``.../impl/firebird/suggestion/batch_limits_suggestion.py`` for the live probe
facts per engine. These cases pin the declared number and the batch sizes it
yields, so a drift in either is a test failure rather than a surprise at write
time.
"""

import pytest
from rhosocial.activerecord.backend.suggestion import (
    BatchLimitsSuggestion,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    BatchLimitsSuggestionSupport,
)

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect
from rhosocial.activerecord.backend.impl.firebird.suggestion.batch_limits_suggestion import (
    FIREBIRD_MEMBER_LIST_CEILING,
    FIREBIRD_STATEMENT_PARAMETER_CEILING,
)

#: The engines the ceiling was measured against: (3.0.14), (4.0.7), (5.0.4),
#: (6.0.0). Every one of them must be safe under the declared value.
MEASURED_VERSIONS = [(3, 0, 14), (4, 0, 7), (5, 0, 4), (6, 0, 0)]


class TestFirebirdBatchLimits:
    @pytest.mark.parametrize(
        ("version", "expected"),
        [
            ((3, 0, 14), FIREBIRD_MEMBER_LIST_CEILING),
            ((4, 0, 7), FIREBIRD_MEMBER_LIST_CEILING),
            ((5, 0, 4), FIREBIRD_STATEMENT_PARAMETER_CEILING),
            ((6, 0, 0), FIREBIRD_STATEMENT_PARAMETER_CEILING),
        ],
    )
    def test_the_declared_parameter_budget_is_version_split(self, version, expected):
        """The measured ceilings differ by version, so the answer does too."""
        dialect = FirebirdDialect(version)
        limits = dialect.suggest_batch_limits()
        assert limits == BatchLimitsSuggestion(max_parameters=expected)
        assert limits.max_parameters == expected

    def test_the_dialect_answers_the_batch_limits_protocol(self):
        dialect = FirebirdDialect((4, 0, 7))
        assert isinstance(dialect, BatchLimitsSuggestionSupport)

    def test_no_row_or_preferred_size_limit_is_invented(self):
        limits = FirebirdDialect((4, 0, 7)).suggest_batch_limits()
        assert limits.max_rows is None
        assert limits.default_rows is None
        # Without a preferred size the framework keeps its own default batch.
        assert limits.default_batch_size(100) == 100


class TestRowsPerBatchArithmetic:
    @pytest.mark.parametrize(
        "parameters_per_row, expected",
        [
            (1, 1500),  # one bound value per row
            (2, 750),
            (3, 500),
            (7, 214),  # 1500 // 7, floor
            (1500, 1),
            (1501, 0),  # a single row does not fit; the caller must refuse
        ],
    )
    def test_the_parameter_budget_divides_the_row_width(self, parameters_per_row, expected):
        limits = FirebirdDialect((3, 0, 14)).suggest_batch_limits()
        assert limits.rows_per_batch(parameters_per_row) == expected

    def test_a_statement_without_binds_has_no_row_ceiling(self):
        limits = FirebirdDialect((3, 0, 14)).suggest_batch_limits()
        assert limits.rows_per_batch(0) is None

    def test_the_smallest_parameter_row_still_fits(self):
        limits = FirebirdDialect((3, 0, 14)).suggest_batch_limits()
        assert limits.rows_per_batch(limits.max_parameters) == 1
