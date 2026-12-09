# src/rhosocial/activerecord/backend/impl/firebird/examples/partition_maintenance_regression.py
"""Regression walkthrough for Firebird's table-lifecycle suggestions.

The default run is offline: the dialect is constructed directly and every
answer printed comes from the suggestion layer itself.  Firebird is the
transactional member of this group, so the same plan that warns elsewhere is
promised ``ATOMIC`` here -- and the script prints that difference instead of
assuming it.

The table-lifecycle section prints, for one CREATE and one DROP:

* every step's role, target and rendered SQL, in execution order;
* the failure policy -- ``ATOMIC`` when DDL joins the transaction -- and the
  advisories (none for a transactional chain);
* the generated-key answer and its prelude step, when the key plan names a
  generator/sequence object;
* what happens to each generator on DROP: Firebird generators are standalone
  objects, so an owned one is reported ``kept`` and an externally owned one
  ``external_owner`` with an explicit DROP SEQUENCE step after the table;
* where a partition would appear in the plan -- and why it never does here;
* where foreign keys sit -- Firebird carries them on the table statement, so
  they are not deferred to a trailing step;
* the alternatives and reason a refused answer reports.

``--apply`` additionally connects to a live Firebird database, creates its own
scratch table, child table and generators, runs the DROP plan for real, and
verifies the dispositions before dropping everything again.  It only ever
touches the ``AR_PLAN_REGRESSION_*`` objects it created.

Run it as a module::

    python -m rhosocial.activerecord.backend.impl.firebird.examples.partition_maintenance_regression
    python -m rhosocial.activerecord.backend.impl.firebird.examples.partition_maintenance_regression --apply

``--apply`` needs ``FIREBIRD_*`` settings (see the connection configuration
docs); without them it prints the instructions and exits 2.
"""

from __future__ import annotations

import argparse
import sys
from typing import Optional, Sequence

from rhosocial.activerecord.backend.expression.column_types import Column
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import IndexDefinition
from rhosocial.activerecord.backend.expression.types import IntegerType
from rhosocial.activerecord.backend.suggestion import (
    CommentShape,
    ConstraintKind,
    ConstraintShape,
    CreateTableProperty,
    CreateTableRequest,
    DropTableProperty,
    DropTableRequest,
    GeneratedKeyAction,
    GeneratedKeyOrigin,
    GeneratedKeyRequest,
    GeneratedKeySequencePlan,
    GeneratedKeySuggestion,
    GeneratedMechanism,
    IndexShape,
    PartitionProperty,
    PartitionRequest,
    PartitionStrategy,
    PrimaryKeyShape,
)

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect

#: The table every offline plan is built for.
TABLE = "events"

#: The live scratch objects; --apply creates and always removes them.
SCRATCH_PARENT = "AR_PLAN_REGRESSION_PARENT"
SCRATCH_CHILD = "AR_PLAN_REGRESSION_CHILD"
SCRATCH_FK = "FK_AR_PLAN_REGRESSION_CHILD"
SCRATCH_OWNED = "AR_PLAN_REGRESSION_OWNED"
SCRATCH_EXTERNAL = "AR_PLAN_REGRESSION_EXTERNAL"

INSTRUCTIONS = """\
No Firebird database is configured. Set FIREBIRD_DATABASE (and FIREBIRD_HOST,
FIREBIRD_PORT, FIREBIRD_USER, FIREBIRD_PASSWORD) to run --apply, or omit
--apply for the offline walkthrough."""


class _NamedSequenceDialect(FirebirdDialect):
    """A Firebird variant whose generated-key answer names its generator.

    The stock dialect answers IDENTITY, which needs no prelude.  This variant
    exists only to show the other shape -- a key backed by a standalone
    generator -- because the plan orders that object *before* the table.
    """

    def suggest_generated_key(self, request) -> GeneratedKeySuggestion:
        return GeneratedKeySuggestion(
            mechanism=GeneratedMechanism.SEQUENCE,
            origin=GeneratedKeyOrigin.NATIVE,
            action=GeneratedKeyAction.NO_ACTION,
            storage_type=request.default_type,
            sequence=GeneratedKeySequencePlan(create=True, name="events_id_seq"),
        )


def _dialect() -> FirebirdDialect:
    # A constructed version for the offline answers; --apply adapts to the server.
    dialect = FirebirdDialect()
    dialect.version = (4, 0, 0)
    return dialect


def _table(dialect) -> Table:
    return Table(dialect, TABLE)


def _sql(statement) -> str:
    """Render one expression and show its parameters only when it has any."""
    text, params = statement.to_sql()
    return text if not params else f"{text}  -- params={tuple(params)}"


def _print_steps(answer) -> None:
    """Print the ordered plan: role, target and statement per step."""
    if not answer.steps:
        print("  steps: <none> (the flat statement list is the whole answer)")
        return
    for position, step in enumerate(answer.steps, 1):
        target = f" target={step.target}" if step.target else ""
        if step.statement is None:
            statement = "<no statement: the consumer materialises it>"
        else:
            statement = _sql(step.statement)
        print(f"  {position}. {step.role.value}{target}: {statement}")
    print("  step_roles: " + " -> ".join(role.value for role in answer.step_roles))


def _print_reports(answer) -> None:
    for report in answer.property_reports:
        mark = "honoured" if report.honoured else "refused"
        reason = f" -- {report.reason}" if report.reason else ""
        print(f"  property {report.name}: {mark}{reason}")


def _print_alternatives(answer) -> None:
    alternatives = getattr(answer, "alternatives", ()) or ()
    if alternatives:
        words = ", ".join(str(getattr(item, "value", item)) for item in alternatives)
        print(f"  alternatives: {words}")
    reason = getattr(answer, "reason", "")
    if reason:
        print(f"  reason: {reason}")


def _print_answer(label: str, answer) -> None:
    """Print the fields both table-lifecycle answers share."""
    print(f"\n[{label}]")
    print(f"  status={answer.status.value} state={answer.state.value}")
    print(f"  inline={answer.inline} transactional_ddl={answer.transactional_ddl}")
    print(f"  failure_policy={answer.failure_policy.value}")
    advisories = ", ".join(item.value for item in answer.advisories) or "<none>"
    print(f"  advisories: {advisories}")
    _print_alternatives(answer)
    _print_reports(answer)


def _print_generated_key(answer) -> None:
    key = answer.generated_key
    if key is None:
        print("  generated key: <not asked>")
        return
    print(
        f"  generated key: mechanism={key.mechanism.value} origin={key.origin.value} "
        f"action={key.action.value}"
    )
    prelude = [step for step in answer.steps if step.role.value == "generated_key_object"]
    if prelude:
        print(f"  generated-key prelude: {_sql(prelude[0].statement)}")
    else:
        print("  generated-key prelude: <none> -- the key needs no object before the table")


def _partition_child_count(answer) -> int:
    return sum(1 for step in answer.steps if step.role.value == "partition_child")


def _print_partition(answer) -> None:
    children = _partition_child_count(answer)
    print(f"  partition child steps: {children}")
    for report in answer.property_reports:
        if str(report.name) == "partition":
            mark = "honoured" if report.honoured else "refused"
            reason = f" -- {report.reason}" if report.reason else ""
            print(f"  partition property: {mark}{reason}")


def _create_walkthrough(dialect) -> None:
    """One CREATE TABLE request that asks for every plan-bearing fact."""
    table = _table(dialect)
    declaration = IndexDefinition(dialect, name="ix_events_created", columns=["created_at"])
    request = CreateTableRequest(
        table=table,
        primary_key=PrimaryKeyShape(columns=("id",), integer=True, database_generated=True),
        indexes=(
            IndexShape(
                name="ix_events_created",
                columns=("created_at",),
                declaration=declaration,
            ),
        ),
        constraints=(
            ConstraintShape(kind=ConstraintKind.PRIMARY_KEY, name="pk_events", columns=("id",)),
            ConstraintShape(
                kind=ConstraintKind.FOREIGN_KEY,
                name="fk_events_user",
                columns=("user_id",),
                references="users(id)",
            ),
        ),
        comments=CommentShape(
            table=True,
            columns=("created_at",),
            table_text="events",
            column_texts=("when the event happened",),
        ),
        partition=PartitionRequest.for_build(
            PartitionStrategy.RANGE, keys=(Column(dialect, "created_at"),)
        ),
        generated_key=GeneratedKeyRequest(default_type=IntegerType()),
        requested=(
            CreateTableProperty.TABLE,
            CreateTableProperty.PARTITION,
            CreateTableProperty.GENERATED_KEY,
        ),
    )
    answer = dialect.suggest_create_table(request)
    _print_answer("create events", answer)
    _print_steps(answer)
    _print_generated_key(answer)
    _print_partition(answer)
    print(
        "  foreign keys: defers_foreign_keys="
        f"{dialect.defers_foreign_keys}; Firebird carries them on the "
        "CREATE TABLE statement, so no trailing CONSTRAINT step is planned"
    )

    named = _NamedSequenceDialect()
    named.version = (4, 0, 0)
    named_answer = named.suggest_create_table(
        CreateTableRequest(
            table=Table(named, TABLE),
            generated_key=GeneratedKeyRequest(default_type=IntegerType()),
        )
    )
    _print_answer("create events (named generator variant)", named_answer)
    _print_steps(named_answer)
    _print_generated_key(named_answer)


def _drop_walkthrough(dialect) -> None:
    """DROP is the reverse of CREATE: dependents, table, then sequences."""
    answer = dialect.suggest_drop_table(
        DropTableRequest(
            table=_table(dialect),
            inbound_foreign_keys=("order_items.order_id",),
            owned_sequences=("events_id_seq",),
            external_sequences=("events_audit_seq",),
            requested=(
                DropTableProperty.TABLE,
                DropTableProperty.DEPENDENTS,
                DropTableProperty.SEQUENCE,
            ),
        )
    )
    _print_answer("drop events", answer)
    _print_steps(answer)
    print("  owned_sequences: " + (", ".join(answer.owned_sequences) or "<none>"))
    print("  external_sequences: " + (", ".join(answer.external_sequences) or "<none>"))
    for name, disposition in answer.sequence_dispositions:
        print(f"  sequence {name}: {disposition.value}")


def _refusal_walkthrough(dialect) -> None:
    """A request without a Table reference is refused, not guessed at."""
    created = dialect.suggest_create_table(
        CreateTableRequest(requested=(CreateTableProperty.TABLE,))
    )
    _print_answer("create without a table reference", created)
    dropped = dialect.suggest_drop_table(DropTableRequest(requested=(DropTableProperty.TABLE,)))
    _print_answer("drop without a table reference", dropped)


def _print_partition_answer(label: str, answer) -> None:
    print(f"\n[{label}] status={answer.status.value} state={answer.state.value}")
    operations = getattr(answer, "operations", ()) or ()
    if not operations:
        print("  operations: <none>")
    for operation in operations:
        print(f"  SQL: {_sql(operation)}")
    _print_alternatives(answer)
    for report in answer.property_reports:
        mark = "honoured" if report.honoured else "refused"
        reason = f" -- {report.reason}" if report.reason else ""
        print(f"  property {report.name}: {mark}{reason}")


def _partition_snapshot(dialect) -> None:
    """Ask three partition intents; the table drop is the only real DDL one."""
    _print_partition_answer(
        "partition build",
        dialect.suggest_partition_build(
            PartitionRequest.for_build(
                PartitionStrategy.RANGE,
                keys=(Column(dialect, "created_at"),),
                requested=(
                    PartitionProperty.STRATEGY,
                    PartitionProperty.KEYS,
                ),
            )
        ),
    )
    _print_partition_answer(
        "partition drop",
        dialect.suggest_partition_drop(
            PartitionRequest.for_drop(
                PartitionStrategy.RANGE,
                table=_table(dialect),
                names=("p2026_01",),
                requested=(PartitionProperty.TABLE, PartitionProperty.NAMES),
            )
        ),
    )
    _print_partition_answer(
        "partition table drop",
        dialect.suggest_partition_table_drop(
            PartitionRequest.for_table_drop(PartitionStrategy.RANGE, table=_table(dialect))
        ),
    )


def _cleanup(backend) -> None:
    """Drop this walkthrough's own objects; ignore the ones not created."""
    for name in (SCRATCH_CHILD, SCRATCH_PARENT):
        try:
            backend.execute(f"DROP TABLE {name}")
        except Exception:  # noqa: BLE001 -- absent is the normal case
            pass
    for name in (SCRATCH_OWNED, SCRATCH_EXTERNAL):
        try:
            backend.execute(f"DROP SEQUENCE {name}")
        except Exception:  # noqa: BLE001 -- absent is the normal case
            pass


def _apply() -> int:
    """Run the DROP plan against a live database and verify its dispositions."""
    from rhosocial.activerecord.backend.impl.firebird.backend import FirebirdBackend
    from rhosocial.activerecord.backend.impl.firebird.config import (
        FirebirdConnectionConfig,
    )

    config = FirebirdConnectionConfig.from_env()
    if not config.database:
        print(INSTRUCTIONS, file=sys.stderr)
        return 2
    backend = FirebirdBackend(connection_config=config)
    try:
        backend.connect()
    except Exception as error:  # noqa: BLE001 -- a live database is required
        print(f"cannot connect to Firebird: {error}", file=sys.stderr)
        print(INSTRUCTIONS, file=sys.stderr)
        return 2

    try:
        backend.introspect_and_adapt()
        dialect = backend.dialect
        print(
            f"\n[apply] connected to Firebird version={dialect.version}; "
            f"transactional_ddl={dialect.supports_transactional_ddl()}"
        )
        _cleanup(backend)
        with backend.transaction():
            backend.execute(
                f"CREATE TABLE {SCRATCH_PARENT} ("
                "ID INTEGER NOT NULL PRIMARY KEY, NAME VARCHAR(40))"
            )
            backend.execute(
                f"CREATE TABLE {SCRATCH_CHILD} ("
                "ID INTEGER NOT NULL PRIMARY KEY, PARENT_ID INTEGER, "
                f"CONSTRAINT {SCRATCH_FK} FOREIGN KEY (PARENT_ID) "
                f"REFERENCES {SCRATCH_PARENT} (ID))"
            )
            backend.execute(f"CREATE SEQUENCE {SCRATCH_OWNED}")
            backend.execute(f"CREATE SEQUENCE {SCRATCH_EXTERNAL}")
        print(
            "[apply] scratch objects created: "
            f"{SCRATCH_PARENT}, {SCRATCH_CHILD}, {SCRATCH_OWNED}, {SCRATCH_EXTERNAL}"
        )

        answer = dialect.suggest_drop_table(
            DropTableRequest(
                table=Table(dialect, SCRATCH_PARENT),
                inbound_foreign_keys=(f"{SCRATCH_CHILD}.{SCRATCH_FK}",),
                owned_sequences=(SCRATCH_OWNED,),
                external_sequences=(SCRATCH_EXTERNAL,),
                requested=(
                    DropTableProperty.TABLE,
                    DropTableProperty.DEPENDENTS,
                    DropTableProperty.SEQUENCE,
                ),
            )
        )
        _print_answer("drop (live dialect)", answer)
        _print_steps(answer)
        with backend.transaction():
            for statement in answer.statements:
                backend.execute(*statement.to_sql())

        backend.introspector.clear_cache()
        parent_exists = backend.introspector.table_exists(SCRATCH_PARENT)
        owned_exists = backend.introspector.get_generator_info(SCRATCH_OWNED) is not None
        external_exists = backend.introspector.get_generator_info(SCRATCH_EXTERNAL) is not None
        print(
            "  after apply: "
            f"table exists={parent_exists} "
            f"owned generator exists={owned_exists} "
            f"external generator exists={external_exists}"
        )
        expected = (False, True, False)
        observed = (parent_exists, owned_exists, external_exists)
        if observed != expected:
            print(
                f"  MISMATCH: expected {expected}, observed {observed}",
                file=sys.stderr,
            )
            return 1
        print("  dispositions match the plan: table and external generator gone, owned kept")
        return 0
    finally:
        _cleanup(backend)
        backend.disconnect()


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--apply",
        action="store_true",
        help="also connect to Firebird and run the DROP plan for real",
    )
    args = parser.parse_args(argv)
    dialect = _dialect()
    print(f"dialect: {dialect.name} version={dialect.version}")
    print(f"table partitioning: {dialect.supports_table_partitioning()}")
    print(f"sequence object: {dialect.supports_sequence()}")
    _partition_snapshot(dialect)
    _create_walkthrough(dialect)
    _drop_walkthrough(dialect)
    _refusal_walkthrough(dialect)
    if args.apply:
        return _apply()
    print("\noffline walkthrough only; pass --apply to run the DROP plan against Firebird")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
