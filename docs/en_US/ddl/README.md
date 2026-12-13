# DDL

Portable table DDL (`create_table`, `drop_table`, column and constraint statements)
is supplied by the core library and rendered through `FirebirdDialect`. This
chapter covers the DDL objects that exist only in Firebird:

- [Domains, generators and routines](domains_generators_routines.md) — reusable
  domains, generators/sequences, `GEN_ID`/`NEXT VALUE FOR`, stored procedures,
  PSQL functions and named exceptions.

Two facts shape Firebird DDL:

- **DDL participates in transactions** — `supports_transactional_ddl()` is `True`,
  so a `CREATE`/`ALTER`/`DROP` can be rolled back. See
  [Transactions](../transactions/README.md).
- **There is no explicit `NULL` constraint.** A nullable column is written by
  omitting `NOT NULL`; the token `NULL` is rejected by the server.

A runnable script that creates a domain, a generator and a stored procedure
alongside a declarative model is in [`examples/ddl.py`](../../examples/ddl.py).

## Table lifecycle suggestion plans

`suggest_create_table` and `suggest_drop_table` answer an ordered plan, not only a flat
statement list. Every step names the role it plays (`TableStepRole`), and the answer
carries the failure policy and any advisory beside it:

- `steps` / `step_roles` — execution order. A step's `statement` is the rendered
  expression when the plan knows it, or `None` when the consumer materialises it (the
  CREATE TABLE statement itself is always the consumer's).
- `failure_policy` — `ATOMIC` here, because Firebird DDL joins the surrounding
  transaction; `SINGLE_STATEMENT` and `STOP_AND_REPORT` are the non-transactional
  members' answers.
- `advisories` — non-blocking warnings. A transactional chain carries none; a
  non-transactional one would carry `non_transactional_chain`,
  `external_interference` and `no_success_guarantee` while still returning the chain.
- `alternatives` / `reason` — what else to try when an answer is refused.

Firebird specifics:

- **Index and comment steps are separate and materialised.** Firebird renders neither
  inline, so the plan lists `INDEX` and `COMMENT` steps after the table, each with its
  own statement (`CREATE INDEX ...`, `COMMENT ON ...`).
- **No partition child step.** Firebird has no table partitioning; a requested
  `partition` property is reported refused with that reason and the plan is unchanged.
- **Generators are standalone objects.** On DROP an owned sequence is reported `kept`
  and an externally owned one `external_owner`, with an explicit `DROP SEQUENCE` step
  after the table. Firebird never drops a generator together with its table.
- **Generated key.** The stock answer is `IDENTITY`, which needs no object before the
  table. A sequence-backed answer that names its generator adds one
  `generated_key_object` step *before* the table.
- **Foreign keys travel with the table.** `defers_foreign_keys` is `False`, so no
  trailing `CONSTRAINT` step is planned. On DROP an inbound foreign key is the first
  step, materialised as `ALTER TABLE ... DROP CONSTRAINT`.

The runnable walkthrough is
`src/rhosocial/activerecord/backend/impl/firebird/examples/partition_maintenance_regression.py`.
Its default run is offline; `--apply` connects, creates its own scratch table, child
table and generators, executes the DROP plan, verifies the dispositions and removes
everything again:

```powershell
$env:FIREBIRD_DATABASE='/var/lib/firebird/data/test_db'
$env:FIREBIRD_HOST='127.0.0.1'; $env:FIREBIRD_PORT='3052'
$env:FIREBIRD_USERNAME='SYSDBA'; $env:FIREBIRD_PASSWORD='password'
.venv3.14\Scripts\python.exe -m rhosocial.activerecord.backend.impl.firebird.examples.partition_maintenance_regression --apply
```

The CLI companion `partition_cli_regression.ps1` prints the equivalent `partition
plan/apply` commands. This backend's CLI does not register the shared `partition` group,
so the script annotates that and the documented exit codes rather than pretending to run
it.

