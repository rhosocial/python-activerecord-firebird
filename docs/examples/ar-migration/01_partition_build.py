# docs/examples/ar-migration/01_partition_build.py
"""Offline example: Firebird's explicit "partitioning unsupported" path.

Firebird has no native table partitioning and no partition-maintenance module;
every ``supports_*_partitioning`` / ``supports_add_partition`` /
``supports_drop_partition`` probe is False. All eight ``suggest_partition_*``
methods therefore answer the explicit unsupported state -- ``operations is
False`` -- so a caller can report partitioning as unavailable instead of
guessing at SQL Firebird would reject.

Each suggestion takes one ``PartitionRequest``: the strategy plus the named
fields the lifecycle verb needs. Nothing is opened here, so a request built by
the matching ``PartitionRequest.for_*`` constructor is sufficient; the caller
can narrow ``requested`` to ask for a subset of the property reports.

No connection and no ``ctx.apply()`` are used: the script only instantiates a
``FirebirdDialect`` and inspects each suggestion's tri-state ``operations``.

Run with (from the repository root)::

    PYTHONPATH=src python docs/examples/ar-migration/01_partition_build.py
"""

from rhosocial.activerecord.backend.expression.column_types.column import Column
from rhosocial.activerecord.backend.expression.statements import PartitionByRangeClause
from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect
from rhosocial.activerecord.backend.suggestion import PartitionRequest

# (label, suggestion method, request factory) triples for all eight
# partition-lifecycle points. The factory carries the strategy and the verb's
# default requested properties; no plan object is involved.
LIFECYCLE_POINTS = (
    ("build", "suggest_partition_build", PartitionRequest.for_build),
    ("table_drop", "suggest_partition_table_drop", PartitionRequest.for_table_drop),
    ("table_alter", "suggest_partition_table_alter", PartitionRequest.for_table_alter),
    ("add", "suggest_partition_add", PartitionRequest.for_add),
    ("drop", "suggest_partition_drop", PartitionRequest.for_drop),
    ("split", "suggest_partition_split", PartitionRequest.for_split),
    ("merge", "suggest_partition_merge", PartitionRequest.for_merge),
    ("retention", "suggest_partition_retention", PartitionRequest.for_retention),
)


def main():
    dialect = FirebirdDialect()
    strategy = PartitionByRangeClause(dialect, [Column(dialect, "id")])

    print("== Firebird: no table partitioning ==")
    for label, method, request_factory in LIFECYCLE_POINTS:
        request = request_factory(strategy)
        operations = getattr(dialect, method)(request).operations
        print(f"  {label}: operations is False -> {operations is False} (value: {operations})")


if __name__ == "__main__":
    main()
