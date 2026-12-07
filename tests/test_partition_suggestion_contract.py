# tests/test_partition_suggestion_contract.py
"""Contract for Firebird's partition-lifecycle backend suggestions.

Firebird has no table partitioning and no partition-maintenance module. Every
partition probe is False, so each ``suggest_partition_<x>`` refuses explicitly
(``refused`` + ``absent`` + a non-empty tuple of ``PartitionOperation``
alternatives) rather than staying silent. The whole-table drop is the exception:
dropping the table is ordinary DDL and adapts the backend's DROP TABLE answer.

This module needs no live server -- it only instantiates the dialect, so it runs
with ``--noconftest`` if the root conftest lacks configuration.
"""

import pytest
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.suggestion import (
    CreateTableRequest,
    DropTableRequest,
    PartitionOperation,
    PartitionProperty,
    PartitionRequest,
    PartitionStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    CreateTableSuggestionSupport,
    DropTableSuggestionSupport,
    PartitionAddSuggestionSupport,
    PartitionBuildSuggestionSupport,
    PartitionDropSuggestionSupport,
    PartitionMergeSuggestionSupport,
    PartitionRemovePartitioningSuggestionSupport,
    PartitionRetentionSuggestionSupport,
    PartitionSplitSuggestionSupport,
    PartitionTableDropSuggestionSupport,
)

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect


CASES = [
    ("build", PartitionBuildSuggestionSupport, "suggest_partition_build"),
    ("table_drop", PartitionTableDropSuggestionSupport, "suggest_partition_table_drop"),
    (
        "remove_partitioning",
        PartitionRemovePartitioningSuggestionSupport,
        "suggest_partition_remove_partitioning",
    ),
    ("add", PartitionAddSuggestionSupport, "suggest_partition_add"),
    ("drop", PartitionDropSuggestionSupport, "suggest_partition_drop"),
    ("split", PartitionSplitSuggestionSupport, "suggest_partition_split"),
    ("merge", PartitionMergeSuggestionSupport, "suggest_partition_merge"),
    ("retention", PartitionRetentionSuggestionSupport, "suggest_partition_retention"),
]

#: Properties each operation is asked about; a refusal reports exactly these
#: with no honoured entry.
REQUESTED = {
    "build": (
        PartitionProperty.STRATEGY,
        PartitionProperty.TABLE,
        PartitionProperty.KEYS,
        PartitionProperty.DEFINITIONS,
    ),
    "table_drop": (PartitionProperty.STRATEGY, PartitionProperty.TABLE),
    "remove_partitioning": (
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
    "merge": (
        PartitionProperty.STRATEGY,
        PartitionProperty.TABLE,
        PartitionProperty.SOURCE,
        PartitionProperty.TARGET,
    ),
    "retention": (
        PartitionProperty.STRATEGY,
        PartitionProperty.TABLE,
        PartitionProperty.CUTOFF,
    ),
}


def _dialect():
    return FirebirdDialect()


def _request(name):
    dialect = _dialect()
    strategy = PartitionStrategy.RANGE
    requested = REQUESTED[name]
    if name == "build":
        return PartitionRequest.for_build(strategy, requested=requested)
    if name == "table_drop":
        return PartitionRequest.for_table_drop(
            strategy, table=Table(dialect, "events"), requested=requested
        )
    if name == "remove_partitioning":
        return PartitionRequest.for_remove_partitioning(strategy, requested=requested)
    if name == "add":
        return PartitionRequest.for_add(strategy, requested=requested)
    if name == "drop":
        return PartitionRequest.for_drop(strategy, requested=requested)
    if name == "split":
        return PartitionRequest.for_split(strategy, requested=requested)
    if name == "merge":
        return PartitionRequest.for_merge(strategy, requested=requested)
    return PartitionRequest.for_retention(strategy, requested=requested)


@pytest.mark.parametrize("name,protocol,method", CASES, ids=[c[0] for c in CASES])
def test_dialect_satisfies_every_protocol(name, protocol, method):
    assert isinstance(_dialect(), protocol), protocol.__name__


def test_table_lifecycle_is_a_pair():
    dialect = _dialect()
    assert isinstance(dialect, CreateTableSuggestionSupport)
    assert isinstance(dialect, DropTableSuggestionSupport)
    created = dialect.suggest_create_table(
        CreateTableRequest(table=Table(dialect, "events"), requested=(PartitionProperty.TABLE,))
    )
    assert created.status is SuggestionAnswerStatus.SATISFIED
    assert created.state is SuggestionValueState.ABSORBED
    dropped = dialect.suggest_drop_table(
        DropTableRequest(table=Table(dialect, "events"), requested=(PartitionProperty.TABLE,))
    )
    assert dropped.state is SuggestionValueState.VALUED


@pytest.mark.parametrize(
    "name,protocol,method",
    [case for case in CASES if case[0] != "table_drop"],
    ids=[case[0] for case in CASES if case[0] != "table_drop"],
)
def test_every_partition_only_intent_refuses_structurally(name, protocol, method):
    suggestion = getattr(_dialect(), method)(_request(name))
    assert suggestion.status is SuggestionAnswerStatus.REFUSED
    assert suggestion.state is SuggestionValueState.ABSENT
    assert suggestion.operations == ()
    assert suggestion.alternatives
    assert all(isinstance(item, PartitionOperation) for item in suggestion.alternatives)
    assert not hasattr(suggestion, "reason")
    reports = suggestion.property_reports
    assert [report.name for report in reports] == list(REQUESTED[name])
    assert all(report.honoured is False for report in reports)
    assert all(report.reason for report in reports)


def test_table_drop_uses_the_ordinary_drop_table_answer():
    suggestion = _dialect().suggest_partition_table_drop(_request("table_drop"))
    assert suggestion.state is SuggestionValueState.VALUED
    assert len(suggestion.operations) == 1
    assert suggestion.operations[0].to_sql()[0] == 'DROP TABLE "EVENTS"'


def test_reports_follow_the_request_not_a_fixed_property_set():
    dialect = _dialect()
    request = PartitionRequest.for_build(
        PartitionStrategy.RANGE, requested=(PartitionProperty.TABLE,)
    )
    suggestion = dialect.suggest_partition_build(request)
    assert [report.name for report in suggestion.property_reports] == [PartitionProperty.TABLE]
    assert suggestion.property_reports[0].honoured is False
    assert suggestion.property_reports[0].reason
