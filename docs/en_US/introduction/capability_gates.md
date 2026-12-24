# Capability gates & fail-fast

The `FirebirdDialect` answers capability questions through `supports_*` methods.
A `True` means "this SQL renders and the server accepts it"; a `False` means
"do not ask for this here" — the formatter refuses to render rather than emit
statement text the server would reject. It never means "the result was empty".

## Version-keyed answers

Most gates are derived from the adapted server version:

```python
from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect

dialect = FirebirdDialect(version=(5, 0, 4))
dialect.supports_window_functions()        # True  (Firebird 3+)
dialect.supports_decfloat()                # True  (Firebird 4+)
dialect.supports_skip_locked()             # True  (Firebird 4+)
```

The same mechanism gates DDL and DML entry points: `supports_create_table()`,
`supports_alter_table()`, `supports_trigger()`, `supports_function()`,
`supports_sequence_object()`, `supports_returning()`, `supports_merge_statement()`,
`supports_execute_block()`, and so on. A few are constant: DDL participates in
transactions (`supports_transactional_ddl()` is `True`), and savepoints are
supported by the transaction manager.

## Write read-back and bulk scope

Firebird returns affected rows with `RETURNING` (3.0+), not with `RETURNING ... INTO`.
The mechanism is immediate for `INSERT`, `UPDATE` and `DELETE` alike, so the
dialect's `suggest_dml_returning` answers `mechanism=IMMEDIATE`,
`result=ROW` from that floor:

- a single-row write gets `scope=SINGLE`;
- `bulk_create` gets `scope=PER_ROW`, because the backend writes one INSERT per
  row when returned columns are requested; each statement has its own
  `RETURNING` result set. A true multi-row statement is never assumed;
- before 3.0 there is no `RETURNING`, so the answer is `FOLLOW_UP` when the row
  can be read back, and `NONE` otherwise:
  - an INSERT reads after the write, by a caller-supplied key (`PRIMARY_KEY`)
    or, failing that, the model's natural key (`NATURAL_KEY`); without either
    key the answer is `NONE`;
  - an UPDATE reads after the write, a DELETE reads before it (the row is gone
    once the delete runs). Both use the primary key when the caller supplied
    one and the write predicate otherwise.

The follow-up is a recipe, not SQL: `follow_up` carries the `timing`
(`AFTER_WRITE` / `BEFORE_WRITE`), the `key_source` (`PRIMARY_KEY` /
`NATURAL_KEY` / `WRITE_PREDICATE`) and the `lock` (`NONE` for an after-write
read, `ROW` for a before-write read). The read always runs in the write's
transaction — that is what `FOLLOW_UP` means — and it is single-row.

A bulk insert that needs every key should supply caller keys or run per-row inserts.
See the core
[DML write-back](https://github.com/rhosocial/python-activerecord/blob/main/docs/en_US/backend/dml_returning.md)
chapter for the full decision flow.

## Function-level gates

`suggest_functions()` returns the SQL-function catalogue: a `FunctionSuggestion`
whose `functions` frozen set holds only the names this version renders, built
from version floors. For example, `datediff` is gated at Firebird 2.5; test
`"datediff" in suggest_functions().functions` before constructing a
`seconds_between` node. See
[Date/time differences](../querying/seconds_between.md#availability).

## EXPLAIN and query plans: refused, not rendered

Firebird's DSQL has **no** `EXPLAIN` statement. Its query plan is an **isql
client** feature, not an engine feature: `SET PLANONLY ON` prints the plan for
the next statement without running it, `SET PLAN` prints it around execution,
and `SET EXPLAIN` toggles plan output. A statement beginning with `EXPLAIN` is
rejected by the engine with SQLSTATE -104 ("token unknown - EXPLAIN").

`supports_explain_plan()` and every related `supports_explain_*()` probe answer
`False`, and `format_explain_statement()` raises `UnsupportedFeatureError`
whose suggestion names the isql switches. The old renderer emitted
`EXPLAIN PLAN FOR <select>`, text every Firebird server refuses; that path is
gone. Neither backend composes `SyncExplainBackendMixin` or
`AsyncExplainBackendMixin`, so there is no `explain()` call that could pretend
to return a plan. `ANALYZE` and the `FORMAT`/`COSTS`/`BUFFERS`/`TIMING`/
`SETTINGS`/`WAL` options do not exist in Firebird either, which is why every
corresponding probe is closed.

A Firebird plan names the access path it chose (`NATURAL` for a scan,
`INDEX (RDB$2)` for an index), a `SORT` step, and sometimes a `-> Bitmap` line.
It does not say whether row data was also read, so this backend never reports
an index as covering (there is no index-only verdict to read).

## Introspection gates

Introspection has its own probe set, described in detail in
[Database introspection](../introspection/README.md#what-firebird-answers):

- twenty-three probes answer `True` unconditionally;
- `supports_table_storage_introspection()` answers `False` unconditionally
  (per-table storage is `gstat` output, not a catalogue question);
- `supports_publication_introspection()` answers `True` from Firebird 4.0.0;
- inside the DDL layer, window frame clauses, `GENERATED ALWAYS AS IDENTITY`,
  `INCREMENT BY`, and the `RDB$SQL_SECURITY` / `RDB$SYSTEM_PRIVILEGES` catalogue
  columns are version-gated at 4.0 — Firebird 3 has the feature family but not
  that specific spelling, and the dialect declines it by name rather than
  emitting SQL the server rejects;
- the four operational families (`unused-indexes`, `table-stats`, `runtime`,
  `index-stats`), DDL extraction, object dependencies, partitions and extensions
  remain `False`.

The CLI consults the same map: a probe answering `False` exits 2 before any query
runs. A `False` result is deliberately different from an empty list — an empty
list says a question was asked and nothing was found.

## Version floors that change spelling

Some features exist on every supported version but are *spelled* differently:

- `seconds_between` always uses `DATEDIFF`; its `NUMERIC(18, 4)` cast exists so
  Firebird 3 client libraries can decode the result.
- The row bound for `value-samples` renders `FETCH NEXT ... ROWS ONLY` from
  Firebird 3 and `ROWS m TO n` before it; this is a renderer decision, not a gate.
- Identifier folding applies everywhere: an unquoted name is upper-cased and
  quoted. Catalogue reads therefore need the catalogue's spelling (see
  [Columns](../introspection/README.md#columns)).
