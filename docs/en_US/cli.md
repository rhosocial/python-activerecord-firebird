# Command Line: Inspecting Dialect Support

The Firebird backend ships a CLI for answering, without writing code, what this
dialect answers and where it differs from the shared vocabulary — and, once
connected, what the server's own catalogue actually holds.

```bash
python -m rhosocial.activerecord.backend.impl.firebird --help
```

Subcommands: `info`, `query`, `introspect`, `status`, `named-expression`,
`named-procedure`, `named-procedure-graph`, `named-migration`, `named-connection`.

## `info`: no database needed

Without `--database`, `info` builds the dialect class and connects to nothing:

```bash
python -m rhosocial.activerecord.backend.impl.firebird info
python -m rhosocial.activerecord.backend.impl.firebird info -v
python -m rhosocial.activerecord.backend.impl.firebird info -vv
python -m rhosocial.activerecord.backend.impl.firebird info -o json
python -m rhosocial.activerecord.backend.impl.firebird info --version 3.0.0
```

This is the entry point for "what does the framework believe this engine can do".
It answers the **capability surface**, not "what the server currently has".

`--version` matters here: with no connection and no flag, `info` assumes Firebird
**4.0.0**, which is what the `supports_*` gates are then evaluated against.

### Reading the output

Below the protocol families the command prints a section like this (the same
lines are what `info` renders):

```text
Capability Groups (support degree):
  92 groups (49 generic, 43 specific); 950 members:
  514 reuse, 245 override, 191 proprietary; 436 answers differ from the shared vocabulary

  Shared vocabulary (generic layer)
    cte                                   3 members  (3 reuse)  yes=1 no=0
    array                                 2 members  (2 reuse)  yes=0 no=2
    graph                                17 members  (17 reuse)  yes=0 no=3
    ordered_set_aggregation               1 members  (1 reuse)  yes=0 no=1
    qualify_clause                        1 members  (1 reuse)  yes=0 no=1
    ...
  This backend's own vocabulary (specific layer)
    array                                 2 members  (2 override)  yes=1 no=0
    dialect                              89 members  (47 override, 42 proprietary)  yes=73 no=15
    graph                                 1 members  (1 override)  yes=0 no=0
    ordered_set_aggregation               1 members  (1 override)  yes=0 no=0
    qualify_clause                        1 members  (1 override)  yes=0 no=0
    types                                56 members  (56 proprietary)  yes=28 no=0
```

The four counts are **provenance**, not switch values:

| Word | Means |
|------|-------|
| `reuse` | generic's implementation is in force |
| `override` | this backend replaced generic's |
| `proprietary` | vocabulary generic never declared — this engine's own |
| `absent` | nothing declares it |

Switches get their own tally, `yes=… no=…`. An `unresolved=…` entry means that
probe raised — a server-version answer or a compile-time extension the class
cannot supply — and **not** a refusal. The current Firebird surface has none:
this backend's `version_at_least()` treats an unadapted dialect as "not
confirmed", so a version-gated switch reads `False` offline instead of raising.
That is why `--version` is worth passing, and why the answer can change after a
connection.

`firebird:unsupported` is gone, and the groups above are the check. Refusals
used to be collected in a group of their own; now each one is declared beside
the domain it declines, so `group_for_provider` derives the domain's name and
the answer shows up where a reader would look for it:

- `array` — generic `ArrayMixin` refuses both switches (`yes=0 no=2`), while
  `FirebirdArrayMixin` answers `supports_array_type=True` (`yes=1 no=0`);
- `graph` — generic `GraphMixin` refuses three switches (`yes=0 no=3`), and
  `FirebirdUnsupportedGraphMixin.format_match_clause` raises for the clause;
- `ordered_set_aggregation` — generic refuses the switch (`yes=0 no=1`), and
  `FirebirdUnsupportedOrderedSetAggregationMixin` raises for `WITHIN GROUP`;
- `qualify_clause` — generic refuses the switch (`yes=0 no=1`), and
  `FirebirdUnsupportedQualifyClauseMixin` raises for `QUALIFY`.

The specific-layer rows read `yes=0 no=0` for the last three because a group
that only holds a formatter has no switch to tally; the refusal is the
formatter. A CLI test pins the shape: `firebird:unsupported` must not appear in
`groups`.

`-v` appends the difference list. Here, every entry is a `firebird:` group — no
`generic:` group appears, because every generic-layer row reads `reuse`: this
backend adds vocabulary rather than rewriting generic's names in place.

```text
Differences from the shared vocabulary:
  firebird:array (2)
      format_array_expression
      supports_array_type
  firebird:blob (5)
      format_blob_column_expression
      format_blob_literal_expression
      ...
  firebird:graph (1)
      format_match_clause
  firebird:qualify_clause (1)
      format_qualify_clause
```

### `-vv`: the diagnostic view

`-vv` adds a line per member with the **answer, the provenance, and the class
whose declaration is in force**:

```text
    array                                 2 members  (2 reuse)  yes=0 no=2
        supports_array_access                    False        reuse      <- ArrayMixin
        supports_array_constructor               False        reuse      <- ArrayMixin
    ...
    array                                 2 members  (2 override)  yes=1 no=0
        format_array_expression                  -            override   <- FirebirdArrayMixin
        supports_array_type                      True         override   <- FirebirdArrayMixin
    ...
    dialect                              89 members  (47 override, 42 proprietary)  yes=73 no=15
        supports_decfloat                        True         proprietary <- FirebirdDialect
        supports_create_package                  True         proprietary <- FirebirdDialect
```

The column after `<-` is the one worth reading:

- provider is a **domain mixin** (`ArrayMixin`, `FirebirdArrayMixin`, …) →
  normal; the answer belongs to the domain it is about.
- provider is the **dialect class itself** (`FirebirdDialect`) → the answer was
  written in the composition skeleton, not in a capability domain. On this
  backend that shows up as the `dialect` group — the largest group in the report,
  89 members — and it is where version gates such as `supports_decfloat` and
  `supports_create_package` live. Treat those as class-level defaults, not as a
  domain's considered answer.
- a switch shows `unresolved(…)` → it depends on state the class does not have,
  and must not be read as a refusal.

### `-o json`

The same structure appears under the `capability_surface` key, next to
`database`, `server`, `features`, `capabilities`, `suggestions` and `protocols`
(a compatibility alias of `capabilities`). It carries `target`,
`dialect_class`, `groups`, `generic_groups`, `specific_groups`, `differences`
and `totals`; each group entry has `layer`, `members`, `reuse`, `override`,
`proprietary`, `absent` and `switches`.

Per-member detail is **not** carried by default — it repeats a fully-qualified
class name per member and dominates the payload — and is present only at `-vv`.

```json
    "totals": {
      "groups": 92,
      "generic_groups": 49,
      "specific_groups": 43,
      "members": 950,
      "reuse": 514,
      "override": 245,
      "proprietary": 191,
      "differences": 436
    }
```

## `rich` is optional

With it installed the same command renders a table; without it, JSON. Both are
correct outcomes rather than a degradation. This project's development venv has
no `rich`, so `info` prints JSON locally; the table form is exercised in CI by
the `Rich rendering smoke` step, which installs `rich` before running the CLI
tests.

```bash
pip install rich          # if you want the table
```

When calling the CLI from a script, do not depend on the format — ask with
`-o json`.

## After connecting: `status` and `introspect`

`info` reports what the **dialect class** answers. To learn what **this server**
does, connect first.

### `status`: the server's live configuration and state

```bash
python -m rhosocial.activerecord.backend.impl.firebird status all \
  --database /path/to/test_db --user SYSDBA --password secret
```

Status types are `all` (default), `config`, `performance`, `connections`,
`storage`, `databases`, `users`; `--database` is required, and connection fields
come from flags or `FIREBIRD_*` environment variables.

### `introspect`: the catalogue

```bash
python -m rhosocial.activerecord.backend.impl.firebird introspect tables \
  --database /path/to/test_db -o json
python -m rhosocial.activerecord.backend.impl.firebird introspect columns orders \
  --database /path/to/test_db -o json
```

`introspect` offers 29 types — `tables`, `views`, `columns`, `indexes`,
`foreign-keys`, `triggers`, `database`, `generators`, `domains`, `exceptions`,
`procedures`, `functions`, `constraints`, `roles`, `privileges`, `charsets`,
`collations`, `rdb-dependencies`, `view-relations`, `publications`, the four
operational families Firebird declines (`unused-indexes`, `table-stats`,
`runtime`, `index-stats`) and the three row-data families (`column-profiles`,
`value-samples`, `join-coverage`). `--database` is required. `--async` is
**refused** (exit 1) because `firebird-driver` has no async support; the CLI will
not silently run synchronously and call it async.

This reads the catalogue: which tables, columns, indexes, constraints, views and
routines really exist. It is a different question from the capability surface —
the surface says "which statements can I render", introspection says "what the
database actually holds".

> The Firebird client library (`libfbclient`) is absent on this machine, so
> `status`, `introspect` and the connected form of `info --database …` could not
> be run here. The first two stop with
> `The location of Firebird Client Library could not be determined.` and exit 1.
> CI installs the client library and runs against Firebird 3, 4, 5 and
> 6-snapshot.

### The version changes the answers

Firebird's capability answers are version-gated at 3.0 and 4.0: CTEs, window
functions, `BOOLEAN`, identity columns, sequences, packages and
`OFFSET/FETCH` start at 3.0; `DECFLOAT`, `SKIP LOCKED`, window frame clauses and
the newer identity spellings start at 4.0. A 3.x server therefore declines a
feature a 4.x server accepts, and 5/6 keep the 4.0 answers. That is why the
connected version matters rather than the class's default.

After connecting, the backend runs `introspect_and_adapt()`, writing the server's
real version into the dialect. Only then do `supports_*()` answers reflect
**that server** rather than the class's defaults. `info --database …` does the
same thing: it connects, adapts, and reports `database.connected: true`. So the
same backend:

- offline `info` answers "what the class can do" (the 4.0.0 default unless
  `--version` says otherwise);
- may answer differently for the same question once connected and adapted.

The `dialect` group above demonstrates it: at the default `4.0.0` it tallies
`yes=73 no=15`; with `--version 3.0.0` it tallies `yes=68 no=20`, and the same
member flips:

```text
        supports_decfloat                        True         proprietary <- FirebirdDialect   # 4.0.0
        supports_decfloat                        False        proprietary <- FirebirdDialect   # 3.0.0
```

To decide whether a version-gated feature is usable, the order matters: connect,
adapt, then ask.

```bash
python -m rhosocial.activerecord.backend.impl.firebird info --database /path/to/test_db
python -m rhosocial.activerecord.backend.impl.firebird info -vv
```

## The same implementation, from code

The CLI and your code use one kernel:

```python
from rhosocial.activerecord.backend.dialect import describe_dialect
from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect

surface = describe_dialect(FirebirdDialect(version=(4, 0, 0)))                # summary
detailed = describe_dialect(
    FirebirdDialect(version=(4, 0, 0)), include_member_detail=True           # diagnostic
)
```

`describe_dialect` needs only the dialect class, never a connection — the same
reason `info` works offline. Pass the version you want the gates evaluated
against; an unadapted `FirebirdDialect()` still reports groups and provenance,
but its version-gated switches answer `False`, exactly as an offline CLI run
without `--version` would at its default.

## See also

- **[Firebird field types & dialect](modeling/field_types.md)** — this backend's
  own spelling and type rules
- **[Database introspection](introspection/README.md)** — what the catalogue
  answers, and which families Firebird declines
- **[CLI usage](cli/README.md)** — connection flags and the other subcommands
- **[Capability gates & fail-fast](introduction/capability_gates.md)** — how a
  declined feature is refused rather than emitted
- **[The Generic and Specific Layers](https://github.com/Rhosocial/python-activerecord/blob/main/docs/en_US/backend/capability-surface.md)** — groups,
  provenance states and composition strategies
