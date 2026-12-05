# tests/test_partition_suggestion_contract.py
"""Contract for Firebird's eight partition-lifecycle backend suggestions.

Firebird has no table partitioning and no partition-maintenance module. Every
``supports_*_partitioning`` probe is False, so each ``suggest_partition_<x>``
answers the explicit "unsupported" state (``operations is False``) rather than
staying silent. This module needs no live server -- it only instantiates the
dialect, so it runs with ``--noconftest`` if the root conftest lacks config.
"""

import pytest
from rhosocial.activerecord.backend.suggestion import (
    PartitionProperty,
    PartitionRequest,
    PartitionStrategy,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    PartitionAddSuggestionSupport,
    PartitionBuildSuggestionSupport,
    PartitionDropSuggestionSupport,
    PartitionMergeSuggestionSupport,
    PartitionRetentionSuggestionSupport,
    PartitionSplitSuggestionSupport,
    PartitionTableAlterSuggestionSupport,
    PartitionTableDropSuggestionSupport,
)

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect
from rhosocial.activerecord.backend.impl.firebird.suggestion import (
    FirebirdPartitionAddSuggestionMixin,
    FirebirdPartitionBuildSuggestionMixin,
    FirebirdPartitionDropSuggestionMixin,
    FirebirdPartitionMergeSuggestionMixin,
    FirebirdPartitionRetentionSuggestionMixin,
    FirebirdPartitionSplitSuggestionMixin,
    FirebirdPartitionTableAlterSuggestionMixin,
    FirebirdPartitionTableDropSuggestionMixin,
)

CASES = [
    ("build", PartitionBuildSuggestionSupport, "suggest_partition_build"),
    ("table_drop", PartitionTableDropSuggestionSupport, "suggest_partition_table_drop"),
    ("table_alter", PartitionTableAlterSuggestionSupport, "suggest_partition_table_alter"),
    ("add", PartitionAddSuggestionSupport, "suggest_partition_add"),
    ("drop", PartitionDropSuggestionSupport, "suggest_partition_drop"),
    ("split", PartitionSplitSuggestionSupport, "suggest_partition_split"),
    ("merge", PartitionMergeSuggestionSupport, "suggest_partition_merge"),
    ("retention", PartitionRetentionSuggestionSupport, "suggest_partition_retention"),
]

# Properties the caller must supply for each lifecycle operation; every one is
# refused, so a report must exist for exactly this set with no honoured entry.
# The vocabulary has no singular ``"partition"`` word: that fact travels as
# ``PartitionProperty.NAMES`` (the closest member) and each verb keeps its prose
# in the report's ``reason``.
REQUESTED = {
    "build": (
        PartitionProperty.STRATEGY,
        PartitionProperty.TABLE,
        PartitionProperty.KEYS,
        PartitionProperty.DEFINITIONS,
    ),
    "table_drop": (PartitionProperty.STRATEGY, PartitionProperty.TABLE),
    "table_alter": (
        PartitionProperty.STRATEGY,
        PartitionProperty.TABLE,
        PartitionProperty.DEFINITIONS,
    ),
    "add": (PartitionProperty.STRATEGY, PartitionProperty.TABLE, PartitionProperty.DEFINITIONS),
    "drop": (PartitionProperty.STRATEGY, PartitionProperty.TABLE, PartitionProperty.NAMES),
    "split": (
        PartitionProperty.STRATEGY,
        PartitionProperty.TABLE,
        PartitionProperty.NAMES,
        PartitionProperty.DEFINITIONS,
    ),
    "merge": (PartitionProperty.STRATEGY, PartitionProperty.TABLE, PartitionProperty.PARTITIONS),
    "retention": (
        PartitionProperty.STRATEGY,
        PartitionProperty.TABLE,
        PartitionProperty.CUTOFF,
    ),
}

REQUESTS = {
    "build": PartitionRequest.for_build,
    "table_drop": PartitionRequest.for_table_drop,
    "table_alter": PartitionRequest.for_table_alter,
    "add": PartitionRequest.for_add,
    "drop": PartitionRequest.for_drop,
    "split": PartitionRequest.for_split,
    "merge": PartitionRequest.for_merge,
    "retention": PartitionRequest.for_retention,
}

MIXINS = [
    FirebirdPartitionBuildSuggestionMixin,
    FirebirdPartitionTableDropSuggestionMixin,
    FirebirdPartitionTableAlterSuggestionMixin,
    FirebirdPartitionAddSuggestionMixin,
    FirebirdPartitionDropSuggestionMixin,
    FirebirdPartitionSplitSuggestionMixin,
    FirebirdPartitionMergeSuggestionMixin,
    FirebirdPartitionRetentionSuggestionMixin,
]


def test_dialect_carries_the_mixins():
    for mixin in MIXINS:
        assert issubclass(FirebirdDialect, mixin), mixin.__name__


def test_dialect_satisfies_all_eight_protocols():
    dialect = FirebirdDialect()
    for _name, protocol, _method in CASES:
        assert isinstance(dialect, protocol), protocol.__name__


@pytest.mark.parametrize("name,protocol,method", CASES, ids=[c[0] for c in CASES])
def test_suggestion_is_explicitly_unsupported(name, protocol, method):
    dialect = FirebirdDialect()
    strategy = PartitionStrategy.RANGE
    request = REQUESTS[name](strategy, requested=REQUESTED[name])
    suggestion = getattr(dialect, method)(request)
    assert suggestion.operations is False
    assert suggestion.reason
    assert suggestion.alternatives == ()
    reports = suggestion.property_reports
    assert [report.name for report in reports] == list(REQUESTED[name])
    assert all(report.honoured is False for report in reports)
    assert all(report.reason for report in reports)


def test_reports_follow_the_request_not_a_fixed_property_set():
    dialect = FirebirdDialect()
    strategy = PartitionStrategy.RANGE
    request = PartitionRequest.for_build(strategy, requested=(PartitionProperty.TABLE,))
    suggestion = dialect.suggest_partition_build(request)
    assert [report.name for report in suggestion.property_reports] == [PartitionProperty.TABLE]
    assert suggestion.property_reports[0].honoured is False
    assert suggestion.property_reports[0].reason
