# tests/rhosocial/activerecord_firebird_test/feature/suggestions/test_table_lifecycle_plan.py
"""Firebird's CREATE TABLE / DROP TABLE plans: roles, order, disposition.

Offline only: the dialect is built directly and no connection is opened.
"""

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import (
    IndexDefinition,
    TableConstraint,
    TableForeignKeyConstraint,
)
from rhosocial.activerecord.backend.expression.types import IntegerType
from rhosocial.activerecord.backend.suggestion import (
    CommentShape,
    ConstraintKind,
    ConstraintShape,
    CreateTableProperty,
    CreateTableRequest,
    DropTableProperty,
    DropTableRequest,
    FailurePolicy,
    GeneratedKeyAction,
    GeneratedKeyOrigin,
    GeneratedKeyRequest,
    GeneratedKeySequencePlan,
    GeneratedKeySuggestion,
    GeneratedMechanism,
    IndexShape,
    PartitionBuildRequest,
    PartitionStrategy,
    SequenceDisposition,
    TableStepRole,
)

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect


class _NamedSequenceDialect(FirebirdDialect):
    """A Firebird variant whose generated key names its sequence object."""

    def suggest_generated_key(
        self, request: GeneratedKeyRequest
    ) -> GeneratedKeySuggestion:
        return GeneratedKeySuggestion.valued(
            GeneratedMechanism.SEQUENCE,
            GeneratedKeyOrigin.NATIVE,
            action=GeneratedKeyAction.NO_ACTION,
            sequence=GeneratedKeySequencePlan(create=True, name="events_id_seq"),
        )


def _dialect():
    dialect = FirebirdDialect()
    dialect.version = (5, 0, 4)
    return dialect


def _table(dialect):
    return Table(dialect, "events")


class TestCreatePlan:
    def test_plain_request_keeps_the_historical_answer(self):
        dialect = _dialect()
        answer = dialect.suggest_create_table(CreateTableRequest(table=_table(dialect)))
        assert answer.state.value == "absorbed"
        assert answer.inline is True
        assert answer.steps == ()
        assert answer.transactional_ddl is True

    def test_split_layout_orders_index_then_comments(self):
        dialect = _dialect()
        declaration = IndexDefinition(dialect, name="ix_events_id", columns=["id"])
        answer = dialect.suggest_create_table(
            CreateTableRequest(
                table=_table(dialect),
                indexes=(
                    IndexShape(name="ix_events_id", columns=("id",), declaration=declaration),
                ),
                comments=CommentShape(
                    table=True,
                    columns=("id",),
                    table_text="events",
                    column_texts=("id column",),
                ),
            )
        )
        assert answer.step_roles == (
            TableStepRole.TABLE,
            TableStepRole.INDEX,
            TableStepRole.COMMENT,
            TableStepRole.COMMENT,
        )
        assert answer.inline is False
        # Transactional DDL: the chain is promised atomic.
        assert answer.failure_policy is FailurePolicy.ATOMIC
        assert answer.advisories == ()

    def test_index_and_comment_steps_carry_their_statements(self):
        dialect = _dialect()
        declaration = IndexDefinition(dialect, name="ix_events_id", columns=["id"])
        answer = dialect.suggest_create_table(
            CreateTableRequest(
                table=_table(dialect),
                indexes=(
                    IndexShape(name="ix_events_id", columns=("id",), declaration=declaration),
                ),
                comments=CommentShape(
                    table=True, columns=("id",), table_text="events", column_texts=("id",)
                ),
            )
        )
        sql = [statement.to_sql()[0] for statement in answer.step_statements]
        assert sql == [
            'CREATE INDEX "IX_EVENTS_ID" ON "EVENTS" ("ID")',
            "COMMENT ON TABLE \"EVENTS\" IS 'events'",
            'COMMENT ON COLUMN "EVENTS"."ID" IS \'id\'',
        ]

    def test_foreign_key_travels_with_the_table(self):
        dialect = _dialect()
        answer = dialect.suggest_create_table(
            CreateTableRequest(
                table=_table(dialect),
                constraints=(
                    ConstraintShape(
                        kind=ConstraintKind.FOREIGN_KEY,
                        name="fk_events_user",
                        columns=("user_id",),
                        declaration=TableConstraint(
                            dialect,
                            branch=TableForeignKeyConstraint(
                                dialect,
                                columns=["user_id"],
                                references=(Table(dialect, "users"), ["id"]),
                            ),
                            name="fk_events_user",
                        ),
                    ),
                ),
            )
        )
        assert TableStepRole.CONSTRAINT not in answer.step_roles

    def test_no_partition_child_is_ever_planned(self):
        dialect = _dialect()
        answer = dialect.suggest_create_table(
            CreateTableRequest(
                table=_table(dialect),
                partition=PartitionBuildRequest(PartitionStrategy.RANGE),
                requested=(CreateTableProperty.PARTITION,),
            )
        )
        assert TableStepRole.PARTITION_CHILD not in answer.step_roles
        report = answer.property_reports[0]
        assert report.honoured is False
        assert "does not support table partitioning" in report.reason

    def test_identity_key_needs_no_prelude(self):
        dialect = _dialect()
        answer = dialect.suggest_create_table(
            CreateTableRequest(
                table=_table(dialect),
                generated_key=GeneratedKeyRequest(default_type=IntegerType()),
            )
        )
        assert answer.generated_key.mechanism is GeneratedMechanism.IDENTITY
        assert answer.step_roles == (TableStepRole.TABLE,)

    def test_named_sequence_step_comes_first(self):
        dialect = _NamedSequenceDialect()
        dialect.version = (5, 0, 4)
        answer = dialect.suggest_create_table(
            CreateTableRequest(
                table=_table(dialect),
                generated_key=GeneratedKeyRequest(default_type=IntegerType()),
            )
        )
        assert answer.step_roles[0] is TableStepRole.GENERATED_KEY_OBJECT
        assert answer.step_roles[1] is TableStepRole.TABLE
        assert answer.steps[0].statement is not None


class TestDropPlan:
    def test_plain_request_keeps_the_historical_answer(self):
        dialect = _dialect()
        answer = dialect.suggest_drop_table(DropTableRequest(table=_table(dialect)))
        assert answer.state.value == "valued"
        assert answer.inline is True
        assert answer.steps == ()
        assert len(answer.statements) == 1

    def test_drop_is_the_reverse_of_create(self):
        dialect = _dialect()
        answer = dialect.suggest_drop_table(
            DropTableRequest(
                table=_table(dialect),
                inbound_foreign_keys=("order_items.order_id",),
                external_sequences=("events_audit_seq",),
            )
        )
        assert answer.step_roles == (
            TableStepRole.DEPENDENT_CONSTRAINT,
            TableStepRole.TABLE,
            TableStepRole.SEQUENCE,
        )
        assert answer.failure_policy is FailurePolicy.ATOMIC
        assert answer.advisories == ()

    def test_generators_are_standalone_objects(self):
        dialect = _dialect()
        answer = dialect.suggest_drop_table(
            DropTableRequest(
                table=_table(dialect),
                owned_sequences=("events_id_seq",),
                external_sequences=("events_audit_seq",),
            )
        )
        assert answer.sequence_dispositions == (
            ("events_id_seq", SequenceDisposition.KEPT),
            ("events_audit_seq", SequenceDisposition.EXTERNAL_OWNER),
        )
        # The external generator is dropped explicitly after the table.
        assert answer.steps[-1].target == "events_audit_seq"
        assert answer.steps[-1].statement.to_sql() == (
            'DROP SEQUENCE "EVENTS_AUDIT_SEQ"',
            (),
        )

    def test_owned_sequence_alone_does_not_change_the_plan(self):
        dialect = _dialect()
        answer = dialect.suggest_drop_table(
            DropTableRequest(table=_table(dialect), owned_sequences=("events_id_seq",))
        )
        assert answer.steps == ()
        assert answer.inline is True
        assert answer.sequence_dispositions == (("events_id_seq", SequenceDisposition.KEPT),)

    def test_partition_flag_is_reported_as_not_honoured(self):
        dialect = _dialect()
        answer = dialect.suggest_drop_table(
            DropTableRequest(
                table=_table(dialect),
                partitioned=True,
                requested=(DropTableProperty.PARTITION,),
            )
        )
        assert answer.property_reports[0].honoured is False
