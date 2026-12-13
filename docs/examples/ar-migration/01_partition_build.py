# docs/examples/ar-migration/01_partition_build.py
"""Offline example: Firebird's explicit "partitioning unsupported" path.

Firebird has no native table partitioning and no partition-maintenance module;
every ``supports_*_partitioning`` / ``supports_add_partition`` /
``supports_drop_partition`` probe is False. The seven partition-lifecycle
suggestions therefore answer the explicit refusal -- ``status=refused``,
``state=absent`` and a non-empty ``alternatives`` tuple of
``PartitionOperation`` members -- so a caller can report partitioning as
unavailable instead of guessing at SQL Firebird would reject. The whole-table
drop is the exception: dropping the table is ordinary DDL, so it answers with a
valued ``DROP TABLE`` chain.

Each suggestion takes its own request class -- ``PartitionBuildRequest``,
``PartitionAddRequest``, ``PartitionDropRequest``, ``PartitionSplitRequest``,
``PartitionMergeRequest``, ``PartitionRemovePartitioningRequest``,
``PartitionRetentionRequest``, ``PartitionTableDropRequest`` -- carrying the
strategy (a ``PartitionStrategy`` member) plus the named fields that lifecycle
verb reads. The caller can narrow ``requested`` to ask for a subset of the
``PartitionProperty`` reports.

No connection and no ``ctx.apply()`` are used: the script only instantiates a
``FirebirdDialect`` and prints each suggestion's status, state and chain length.

Run with (from the repository root)::

    PYTHONPATH=src python docs/examples/ar-migration/01_partition_build.py
"""

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.suggestion import (
    PartitionAddRequest,
    PartitionBuildRequest,
    PartitionDropRequest,
    PartitionMergeRequest,
    PartitionRemovePartitioningRequest,
    PartitionRetentionRequest,
    PartitionSplitRequest,
    PartitionStrategy,
    PartitionTableDropRequest,
)

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect


def main():
    dialect = FirebirdDialect()
    strategy = PartitionStrategy.RANGE
    table = Table(dialect, "events")

    print("== Firebird: no table partitioning ==")
    points = (
        ("build", dialect.suggest_partition_build(PartitionBuildRequest(strategy))),
        ("add", dialect.suggest_partition_add(PartitionAddRequest(strategy))),
        ("drop", dialect.suggest_partition_drop(PartitionDropRequest(strategy))),
        ("split", dialect.suggest_partition_split(PartitionSplitRequest(strategy))),
        ("merge", dialect.suggest_partition_merge(PartitionMergeRequest(strategy))),
        (
            "remove_partitioning",
            dialect.suggest_partition_remove_partitioning(
                PartitionRemovePartitioningRequest(strategy)
            ),
        ),
        ("retention", dialect.suggest_partition_retention(PartitionRetentionRequest(strategy))),
        (
            "table_drop",
            dialect.suggest_partition_table_drop(PartitionTableDropRequest(strategy, table=table)),
        ),
    )
    for label, suggestion in points:
        print(
            f"  {label}: status={suggestion.status.value} "
            f"state={suggestion.state.value} "
            f"operations={len(suggestion.operations)}"
        )


if __name__ == "__main__":
    main()
