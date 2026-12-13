# tests/rhosocial/activerecord_firebird_test/feature/ddl/reshape/test_table_reshape.py
"""Bridge to the shared live reshape contract (sync).

Firebird answers a same-name reshape natively (ADD / rename in place) but
cannot publish a split branch or a merged target, so only the plain reshape
test is imported; the split/merge tests are not collected here.
"""
from rhosocial.activerecord.testsuite.feature.ddl.reshape.test_table_reshape import (  # noqa: F401
    test_reshape_adds_a_column_and_keeps_every_row,
)
