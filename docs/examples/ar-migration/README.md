# ActiveRecord-layer migration examples — Firebird

Offline (no server) example of Firebird's partition-lifecycle backend
suggestions. The single script instantiates a `FirebirdDialect`, builds one
request per lifecycle verb with that operation's request class
(`PartitionBuildRequest`, `PartitionAddRequest`, `PartitionDropRequest`,
`PartitionSplitRequest`, `PartitionMergeRequest`,
`PartitionRemovePartitioningRequest`, `PartitionRetentionRequest`,
`PartitionTableDropRequest`), calls the matching `suggest_partition_*` method,
and prints each suggestion's `status`, `state` and chain length. There is no
`(strategy, plan)` pair: the strategy travels as a `PartitionStrategy` member
and every named input -- including the requested `PartitionProperty` reports --
travels as a field of the request. No connection and no `ctx.apply()` are used.

Run from the repository root with `PYTHONPATH=src`:

```bash
python docs/examples/ar-migration/01_partition_build.py
```

| Script | Scenarios |
|---|---|
| `01_partition_build.py` | Seven lifecycle points (`build`, `add`, `drop`, `split`, `merge`, `remove_partitioning`, `retention`) refuse with `absent` + alternatives; `table_drop` returns a valued `DROP TABLE` chain |

## Firebird-specific differences

- **No native table partitioning**: Firebird has no `PARTITION BY` storage
  clause and no partition-maintenance verbs. Every capability probe
  (`supports_*_partitioning`, `supports_add_partition`,
  `supports_drop_partition`) is False.
- **Explicit refusal**: rather than staying silent, the seven implemented
  partition-lifecycle suggestions answer `refused`/`absent` with a non-empty
  `alternatives` tuple, so callers can report partitioning as unavailable.
  There are no partition-maintenance expression nodes to render with
  `expr.to_sql()`.
- **Whole-table drop is ordinary DDL**: `suggest_partition_table_drop` reuses
  the backend's `DROP TABLE` answer and wraps it in the partition value.
- This backend is synchronous only (firebird-driver has no real async), so there
  is no async suggestion counterpart.

For the shared index and the core SQLite examples, see the core repository's
`docs/examples/ar-migration/README.md`.
