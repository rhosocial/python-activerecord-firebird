# tests/rhosocial/activerecord_firebird_test/feature/backend/execute/batch_limits/test_bulk_batch_limits.py
"""A stubbed budget reaches the bulk paths: chunk sizes, keys and snapshots.

The declared budget is covered by the construct-layer cases. These live cases
stub it small and drive the real bulk operations through a real connection, so
the arithmetic is observed where it is used: rows per ``bulk_insert`` call,
and delete chunks that keep one snapshot per confirmed record.
"""

from decimal import Decimal
from typing import ClassVar

import pytest
from rhosocial.activerecord.backend.suggestion import (
    BatchLimitsRequest,
    BatchLimitsSuggestion,
)
from rhosocial.activerecord.base.field_proxy import FieldProxy
from rhosocial.activerecord.field import IntegerPKMixin
from rhosocial.activerecord.model import ActiveRecord

from rhosocial.activerecord.backend.impl.firebird.backend import FirebirdBackend

#: The table ``setup_test_table`` creates in this directory's database.
TABLE = "TEST_CRUD"


class BatchLimitRecord(IntegerPKMixin, ActiveRecord):
    """Two sent columns per row (``name`` and ``amount``), one key column."""

    @classmethod
    def table_name(cls) -> str:
        return TABLE

    c: ClassVar[FieldProxy] = FieldProxy()

    name: str
    amount: Decimal = Decimal("0")


@pytest.fixture
def batch_record_class(fb_backend, setup_test_table):
    """Configure the model on a backend that shares the directory's database."""
    BatchLimitRecord.configure(fb_backend.config, FirebirdBackend)
    yield BatchLimitRecord
    backend = BatchLimitRecord.__backend__
    if backend is not None:
        backend.disconnect()


def _stub_limits(monkeypatch, model, limits):
    """Stub the dialect's budget, mirroring the request-taking protocol."""

    def stub(self, request=None):
        if request is not None:
            assert isinstance(request, BatchLimitsRequest)
        return limits

    monkeypatch.setattr(type(model.backend().dialect), "suggest_batch_limits", stub)


class TestBulkCreateChunking:
    def test_rows_are_chunked_at_the_parameter_budget(self, batch_record_class, monkeypatch):
        # Five parameters, two sent columns per row: two rows per statement.
        _stub_limits(monkeypatch, batch_record_class, BatchLimitsSuggestion(max_parameters=5))

        calls = []
        backend = batch_record_class.backend()
        original = backend.bulk_insert

        def counting(options):
            calls.append(len(options.rows))
            return original(options)

        monkeypatch.setattr(backend, "bulk_insert", counting)

        records = [batch_record_class(name=f"row-{i}", amount=Decimal(i)) for i in range(5)]
        batch_record_class.bulk_create(records)

        assert calls == [2, 2, 1]
        assert all(record.id is not None for record in records)


class TestBulkDeleteChunking:
    def test_chunks_keep_one_snapshot_per_record(self, batch_record_class, monkeypatch):
        # One key column per row: two rows per DELETE statement.
        _stub_limits(monkeypatch, batch_record_class, BatchLimitsSuggestion(max_parameters=2))

        backend = batch_record_class.backend()
        calls = []
        original = backend.delete

        def counting(options):
            calls.append(1)
            return original(options)

        monkeypatch.setattr(backend, "delete", counting)

        records = [batch_record_class(name=f"row-{i}", amount=Decimal(i)) for i in range(5)]
        for record in records:
            record.save()

        affected = batch_record_class.bulk_delete(records, keep_snapshot=True)

        assert affected == 5
        assert len(calls) == 3  # two rows per statement, then one
        assert all(record.deleted_snapshot is not None for record in records)
        assert [record.deleted_snapshot.fields["name"] for record in records] == [
            f"row-{i}" for i in range(5)
        ]
