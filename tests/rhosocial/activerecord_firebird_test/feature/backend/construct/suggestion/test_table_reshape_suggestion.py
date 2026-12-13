# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/suggestion/test_table_reshape_suggestion.py
"""Offline conformance for Firebird's table-reshape suggestions.

Firebird cannot rename a table, so the shadow and split/merge routes cannot
finish and the native route has no complete structural rewrite to offer.  The
tests pin those explicit refusals, the row-copy answer Firebird does support,
and the invariants shared by every answer.  No database is touched.
"""

import pytest
from rhosocial.activerecord.backend.expression import (
    ColumnDefinition,
    CreateTableStatement,
)
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.types import IntegerType, VarCharType
from rhosocial.activerecord.backend.suggestion import (
    ChangePointFallback,
    DataCopyRequest,
    DataCopyRoute,
    DataCopySuggestionSupport,
    IdentityPolicy,
    ReshapeMode,
    ReshapeProperty,
    ReshapeRoute,
    ReshapeStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
    SwapStrategy,
    TableReshapeRequest,
    TableReshapeSuggestionSupport,
    TableSwapRequest,
    TableSwapSuggestionSupport,
)

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect


def _dialect():
    return FirebirdDialect((5, 0, 4))


def _table(dialect, name):
    return Table(dialect, name)


def _declaration(dialect, name):
    return CreateTableStatement(
        dialect,
        _table(dialect, name),
        [
            ColumnDefinition(dialect, "id", IntegerType(dialect)),
            ColumnDefinition(dialect, "code", VarCharType(dialect, 32)),
        ],
    )


def _reshape_request(dialect, *, strategy=ReshapeStrategy.AUTO, requested=(), online=False):
    return TableReshapeRequest(
        ReshapeMode.RESHAPE,
        (_table(dialect, "orders"),),
        (_table(dialect, "orders"),),
        target_declarations=(_declaration(dialect, "orders"),),
        strategy=strategy,
        online=online,
        staging_names=("orders__staging",),
        backup_names=("orders__bak",),
        requested=requested,
    )


def _split_request(dialect):
    return TableReshapeRequest(
        ReshapeMode.SPLIT,
        (_table(dialect, "orders"),),
        (_table(dialect, "orders_2024"), _table(dialect, "orders_2025")),
        target_declarations=(
            _declaration(dialect, "orders_2024"),
            _declaration(dialect, "orders_2025"),
        ),
        staging_names=("orders_2024__staging", "orders_2025__staging"),
        backup_names=("orders__bak",),
        split_rules=(object(), object()),
    )


def _merge_request(dialect):
    return TableReshapeRequest(
        ReshapeMode.MERGE,
        (_table(dialect, "orders_2024"), _table(dialect, "orders_2025")),
        (_table(dialect, "orders"),),
        target_declarations=(_declaration(dialect, "orders"),),
        staging_names=("orders__staging",),
        backup_names=("orders_2024__bak", "orders_2025__bak"),
        merge_rules=(object(), object()),
    )


def _assert_refused(answer):
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.state is not SuggestionValueState.ABSORBED
    assert answer.reason
    assert answer.alternatives


def _assert_no_reshape_payload(answer):
    assert answer.native is None
    assert answer.swaps == ()
    assert answer.copies == ()
    assert answer.steps == ()
    assert answer.statements == ()
    assert answer.rollback_statements == ()


class TestSwapRefusal:
    @pytest.mark.parametrize(
        "swap_request",
        [
            pytest.param(
                lambda dialect: TableSwapRequest(
                    staging_name="orders__staging",
                    final_name="orders",
                    table=_table(dialect, "orders"),
                    backup_name="orders__bak",
                ),
                id="replace",
            ),
            pytest.param(
                lambda dialect: TableSwapRequest(
                    staging_name="orders_2024__staging",
                    final_name="orders_2024",
                ),
                id="new-name",
            ),
        ],
    )
    def test_every_swap_form_is_refused(self, swap_request):
        dialect = _dialect()
        answer = dialect.suggest_table_swap(swap_request(dialect))

        _assert_refused(answer)
        assert answer.strategy is SwapStrategy.UNSUPPORTED
        assert answer.statements == ()
        assert answer.steps == ()
        assert answer.rollback_statements == ()
        assert "RENAME" in answer.reason
        assert answer.alternatives == (
            ChangePointFallback.MIGRATION,
            ChangePointFallback.REBUILD,
        )


class TestReshapeRefusal:
    def test_default_shadow_route_is_refused_without_a_fake_swap(self):
        dialect = _dialect()
        answer = dialect.suggest_table_reshape(_reshape_request(dialect))

        _assert_refused(answer)
        _assert_no_reshape_payload(answer)
        assert answer.mode is ReshapeMode.RESHAPE
        assert answer.route is ReshapeRoute.SHADOW
        assert "RENAME" in answer.reason
        assert answer.alternatives == (
            ChangePointFallback.MIGRATION,
            ChangePointFallback.REBUILD,
        )

    def test_explicit_shadow_strategy_is_refused_the_same_way(self):
        dialect = _dialect()
        answer = dialect.suggest_table_reshape(
            _reshape_request(dialect, strategy=ReshapeStrategy.SHADOW)
        )

        _assert_refused(answer)
        _assert_no_reshape_payload(answer)
        assert answer.route is ReshapeRoute.SHADOW

    def test_native_strategy_is_refused_not_faked(self):
        dialect = _dialect()
        answer = dialect.suggest_table_reshape(
            _reshape_request(dialect, strategy=ReshapeStrategy.NATIVE)
        )

        _assert_refused(answer)
        _assert_no_reshape_payload(answer)
        assert answer.route is ReshapeRoute.NATIVE
        assert "in-place action" in answer.reason
        assert answer.alternatives == (
            ChangePointFallback.REBUILD,
            ChangePointFallback.MIGRATION,
        )

    def test_a_mapped_reshape_plans_an_in_place_chain(self):
        dialect = _dialect()
        declaration = CreateTableStatement(
            dialect,
            _table(dialect, "orders"),
            [
                ColumnDefinition(dialect, "id", IntegerType(dialect)),
                ColumnDefinition(dialect, "code", VarCharType(dialect, 32)),
                ColumnDefinition(dialect, "note", VarCharType(dialect, 64)),
            ],
        )
        answer = dialect.suggest_table_reshape(
            TableReshapeRequest(
                ReshapeMode.RESHAPE,
                (_table(dialect, "orders"),),
                (_table(dialect, "orders"),),
                target_declarations=(declaration,),
                column_mappings=((("id", "id"), ("code", "code")),),
                staging_names=("orders__staging",),
                backup_names=("orders__bak",),
            )
        )

        assert answer.status is SuggestionAnswerStatus.SATISFIED
        assert answer.state is SuggestionValueState.VALUED
        assert answer.route is ReshapeRoute.NATIVE
        assert answer.native is not None and answer.native.is_actionable
        assert len(answer.native.statements) == 1
        assert answer.swaps == () and answer.copies == ()

    def test_split_is_refused(self):
        dialect = _dialect()
        answer = dialect.suggest_table_reshape(_split_request(dialect))

        _assert_refused(answer)
        _assert_no_reshape_payload(answer)
        assert answer.mode is ReshapeMode.SPLIT
        assert answer.route is ReshapeRoute.SPLIT_MERGE
        assert "split branch" in answer.reason
        assert answer.alternatives == (
            ChangePointFallback.MIGRATION,
            ChangePointFallback.REBUILD,
        )

    def test_merge_is_refused(self):
        dialect = _dialect()
        answer = dialect.suggest_table_reshape(_merge_request(dialect))

        _assert_refused(answer)
        _assert_no_reshape_payload(answer)
        assert answer.mode is ReshapeMode.MERGE
        assert answer.route is ReshapeRoute.SPLIT_MERGE
        assert "merged target" in answer.reason
        assert answer.alternatives == (
            ChangePointFallback.MIGRATION,
            ChangePointFallback.REBUILD,
        )

    def test_non_table_sources_are_refused_by_declaration(self):
        dialect = _dialect()
        request = TableReshapeRequest(
            ReshapeMode.RESHAPE,
            (object(),),
            (_table(dialect, "orders"),),
        )
        answer = dialect.suggest_table_reshape(request)

        _assert_refused(answer)
        _assert_no_reshape_payload(answer)
        assert answer.alternatives == (ChangePointFallback.SUPPLY_DECLARATION,)


class TestDataCopy:
    def test_insert_select_supplies_chunk_key_and_batch(self):
        dialect = _dialect()
        answer = dialect.suggest_data_copy(
            DataCopyRequest(
                source=_table(dialect, "orders"),
                target=_table(dialect, "orders__staging"),
                chunk_key=("id",),
                batch_size=500,
                preserve_identity=True,
            )
        )

        assert answer.status is SuggestionAnswerStatus.SATISFIED
        assert answer.state is SuggestionValueState.VALUED
        assert answer.route is DataCopyRoute.INSERT_SELECT
        assert answer.chunk_key == ("id",)
        assert answer.batch_limit == 500
        assert answer.order_key == ("id",)
        assert answer.identity_policy is IdentityPolicy.PRESERVE
        assert answer.requires_quiesce is True
        assert answer.requires_data is True
        assert answer.is_actionable

    def test_order_key_falls_back_to_the_chunk_key(self):
        dialect = _dialect()
        answer = dialect.suggest_data_copy(
            DataCopyRequest(
                source=_table(dialect, "orders"),
                target=_table(dialect, "orders__staging"),
                chunk_key=("id", "code"),
                order_key=("code",),
            )
        )

        assert answer.status is SuggestionAnswerStatus.SATISFIED
        assert answer.order_key == ("code",)
        assert answer.identity_policy is IdentityPolicy.RESET
        assert answer.batch_limit is None

        no_order = dialect.suggest_data_copy(
            DataCopyRequest(
                source=_table(dialect, "orders"),
                target=_table(dialect, "orders__staging"),
                chunk_key=("id",),
            )
        )
        assert no_order.order_key == ("id",)

    def test_copy_can_be_answered_while_the_reshape_is_refused(self):
        dialect = _dialect()
        reshape = dialect.suggest_table_reshape(_reshape_request(dialect))
        copy = dialect.suggest_data_copy(
            DataCopyRequest(
                source=_table(dialect, "orders"),
                target=_table(dialect, "orders__staging"),
                chunk_key=("id",),
            )
        )

        _assert_refused(reshape)
        assert copy.status is SuggestionAnswerStatus.SATISFIED
        assert copy.state is SuggestionValueState.VALUED
        assert copy.is_actionable

    def test_copy_without_a_chunk_key_is_refused(self):
        dialect = _dialect()
        answer = dialect.suggest_data_copy(
            DataCopyRequest(
                source=_table(dialect, "orders"),
                target=_table(dialect, "orders__staging"),
            )
        )

        _assert_refused(answer)
        assert answer.route is DataCopyRoute.UNSUPPORTED
        assert answer.copy_statements == ()
        assert answer.alternatives == (ChangePointFallback.SUPPLY_FIELD,)

    def test_partition_and_online_copies_are_refused(self):
        dialect = _dialect()
        partition = dialect.suggest_data_copy(
            DataCopyRequest(
                source=_table(dialect, "orders"),
                target=_table(dialect, "orders__staging"),
                chunk_key=("id",),
                target_partition=object(),
            )
        )
        online = dialect.suggest_data_copy(
            DataCopyRequest(
                source=_table(dialect, "orders"),
                target=_table(dialect, "orders__staging"),
                chunk_key=("id",),
                online=True,
            )
        )

        _assert_refused(partition)
        _assert_refused(online)
        assert partition.alternatives == (ChangePointFallback.MIGRATION,)
        assert ChangePointFallback.AUTHORISED_PLAN in online.alternatives


class TestInvariants:
    def test_property_reports_cover_every_requested_name(self):
        dialect = _dialect()
        requested = (
            ReshapeProperty.ROUTE,
            ReshapeProperty.NATIVE,
            ReshapeProperty.SWAP,
            ReshapeProperty.COPY,
            ReshapeProperty.DEPENDENTS,
        )
        answer = dialect.suggest_table_reshape(_reshape_request(dialect, requested=requested))

        assert answer.reports_cover(requested)
        assert all(not report.honoured for report in answer.property_reports)

    def test_every_refusal_names_an_alternative_and_carries_no_payload(self):
        dialect = _dialect()
        answers = (
            dialect.suggest_table_reshape(_reshape_request(dialect)),
            dialect.suggest_table_reshape(
                _reshape_request(dialect, strategy=ReshapeStrategy.NATIVE)
            ),
            dialect.suggest_table_reshape(_split_request(dialect)),
            dialect.suggest_table_reshape(_merge_request(dialect)),
            dialect.suggest_table_swap(
                TableSwapRequest(
                    staging_name="orders__staging",
                    final_name="orders",
                    table=_table(dialect, "orders"),
                    backup_name="orders__bak",
                )
            ),
            dialect.suggest_table_swap(
                TableSwapRequest(
                    staging_name="orders_2024__staging",
                    final_name="orders_2024",
                )
            ),
            dialect.suggest_data_copy(
                DataCopyRequest(
                    source=_table(dialect, "orders"),
                    target=_table(dialect, "orders__staging"),
                )
            ),
        )

        for answer in answers:
            _assert_refused(answer)

    def test_dialect_implements_all_three_protocols(self):
        dialect = _dialect()

        assert isinstance(dialect, TableReshapeSuggestionSupport)
        assert isinstance(dialect, TableSwapSuggestionSupport)
        assert isinstance(dialect, DataCopySuggestionSupport)
