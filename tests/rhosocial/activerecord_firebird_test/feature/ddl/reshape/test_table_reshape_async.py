# tests/rhosocial/activerecord_firebird_test/feature/ddl/reshape/test_table_reshape_async.py
"""Bridge to the shared live reshape contract (async).

Only the plain reshape is imported: Firebird cannot publish a split branch or
a merged target, so those tests are not collected here.
"""
from rhosocial.activerecord.testsuite.feature.ddl.reshape.test_table_reshape_async import (  # noqa: F401
    test_async_reshape_adds_a_column_and_keeps_every_row,
)
