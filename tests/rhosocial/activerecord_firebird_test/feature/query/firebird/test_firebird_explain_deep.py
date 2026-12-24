# tests/rhosocial/activerecord_firebird_test/feature/query/firebird/test_firebird_explain_deep.py
"""Firebird-local EXPLAIN tests: the refusal is the whole answer.

Firebird has **no** DSQL statement equivalent to EXPLAIN that returns a plan.
``EXPLAIN PLAN FOR ...`` is an *isql client* command, not something the engine
accepts over the wire: DSQL rejects it with SQLSTATE -104
("Token unknown - EXPLAIN"). There is consequently no plan to interpret -- no
``Seq Scan`` / ``Index Scan`` rows, no cost tree, no partition-pruning evidence,
no ``PLAN_TABLE`` -- so this file deliberately contains **no plan parsing** and
does not copy the core/SQLite deep-EXPLAIN tests.

Two facts are testable locally:

1. ``supports_explain_plan()`` is ``False`` (and the related analyze/format
   probes are closed too). This is the gate the shared testsuite ``test_explain``
   contracts in ``cte/``, ``setop/`` and ``query_integration/`` check: they
   call ``pytest.skip(...)`` before ever running a query, so they SKIP cleanly
   on Firebird instead of failing against the engine's -104 error.

2. The capability gate matches what the backend can actually do: neither the
   sync nor the async backend composes an EXPLAIN backend mixin, there is no
   ``explain()`` method to call, and ``format_explain_statement()`` refuses by
   name through ``UnsupportedFeatureError`` with the isql switches as its
   suggestion. It never emits ``EXPLAIN PLAN FOR`` text the server rejects, and
   the unreachable ``FirebirdExplainResult`` type is gone.

All construction-level, no DB.
"""

import importlib.util

import pytest
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.dialect.protocols import ExplainSupport
from rhosocial.activerecord.backend.expression import (
    ExplainFormat,
    ExplainOptions,
    Parameter,
)
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.sources import NamedRelationRef
from rhosocial.activerecord.backend.expression.statements import (
    ExplainStatement,
    QueryStatement,
)

from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect

pytestmark = pytest.mark.firebird


@pytest.fixture
def dialect():
    """A local fixture: these tests are pure unit tests and run without conftest."""
    d = FirebirdDialect()
    d.version = (3, 0, 0)
    return d


def _explain_of(dialect, options=None):
    """Build an EXPLAIN over ``SELECT * FROM "USERS"`` without touching a DB."""
    select = QueryStatement(
        dialect=dialect,
        select=[Parameter(dialect, "*")],
        from_=NamedRelationRef(dialect, Table(dialect, "USERS")),
    )
    return ExplainStatement(dialect, statement=select, options=options)


def _sqlite_style_options(**kwargs):
    """Keep the option spellings these tests exercise in one place."""
    return ExplainOptions(**kwargs)


class TestFirebirdExplainCapabilityGate:
    """The capability gate that makes shared ``test_explain`` contracts skip."""

    def test_dialect_advertises_no_explain_plan(self, dialect):
        """Firebird reports no plan-returning EXPLAIN, so shared contracts skip."""
        assert dialect.supports_explain_plan() is False, (
            "Firebird has no DSQL EXPLAIN; if this gate opens, the shared "
            "test_explain contracts will run 'EXPLAIN PLAN FOR' and fail with -104"
        )
        assert isinstance(dialect, ExplainSupport)

    @pytest.mark.parametrize("version", [(2, 5, 0), (3, 0, 0), (4, 0, 0)])
    def test_explain_plan_gate_closed_for_every_version(self, version):
        """The gate is version-independent -- never flip it for newer Firebird."""
        d = FirebirdDialect()
        d.version = version
        assert d.supports_explain_plan() is False

    def test_related_explain_option_gates_are_closed(self, dialect):
        """No ANALYZE / FORMAT / option gates either -- Firebird honors none."""
        assert dialect.supports_explain_analyze() is False
        for probe in (
            "supports_explain_verbose",
            "supports_explain_costs",
            "supports_explain_buffers",
            "supports_explain_timing",
            "supports_explain_settings",
            "supports_explain_wal",
            "supports_explain_format_text",
            "supports_explain_format_json",
            "supports_explain_format_xml",
            "supports_explain_format_yaml",
            "supports_explain_format_tree",
            "supports_explain_format_traditional",
        ):
            assert getattr(dialect, probe)() is False, probe


class TestFirebirdExplainCapabilityMatchesTheBackend:
    """``False`` is not decoration: the backend has no way to produce a plan."""

    def test_neither_backend_composes_an_explain_mixin(self):
        """No ``explain()`` is used, which is why the probe answers ``False``."""
        from rhosocial.activerecord.backend.explain.backend_mixin import (
            AsyncExplainBackendMixin,
            SyncExplainBackendMixin,
        )
        from rhosocial.activerecord.backend.impl.firebird.backend import (
            AsyncFirebirdBackend,
            FirebirdBackend,
        )

        assert not issubclass(FirebirdBackend, SyncExplainBackendMixin)
        assert not issubclass(AsyncFirebirdBackend, AsyncExplainBackendMixin)
        assert not hasattr(FirebirdBackend, "explain")
        assert not hasattr(AsyncFirebirdBackend, "explain")

    def test_unreachable_plan_result_type_is_gone(self):
        """The never-constructed result type and its parse hook were removed."""
        assert (
            importlib.util.find_spec(
                "rhosocial.activerecord.backend.impl.firebird.explain"
            )
            is None
        )
        assert not hasattr(
            __import__(
                "rhosocial.activerecord.backend.impl.firebird.backend.backend",
                fromlist=["FirebirdBackend"],
            ).FirebirdBackend,
            "_parse_explain_result",
        )


class TestFirebirdExplainRefusal:
    """Rendering is refused by name, never a statement the server rejects."""

    def test_default_render_is_refused_with_the_isql_suggestion(self, dialect):
        """A plain EXPLAIN is refused too -- there is no DSQL form at all."""
        with pytest.raises(UnsupportedFeatureError) as caught:
            dialect.format_explain_statement(_explain_of(dialect))

        error = caught.value
        assert error.feature_name == "EXPLAIN"
        assert "isql" in error.suggestion
        assert "SET PLANONLY" in error.suggestion
        # The old broken statement text is never produced.
        assert "EXPLAIN PLAN FOR" not in str(error)

    def test_to_sql_takes_the_same_refusal_path(self, dialect):
        """``ExplainStatement.to_sql()`` delegates to the refusing renderer."""
        with pytest.raises(UnsupportedFeatureError):
            _explain_of(dialect).to_sql()

    @pytest.mark.parametrize(
        "options",
        [
            _sqlite_style_options(analyze=True),
            _sqlite_style_options(format=ExplainFormat.JSON),
            _sqlite_style_options(costs=False),
            _sqlite_style_options(buffers=True),
            _sqlite_style_options(verbose=True),
            _sqlite_style_options(settings=True),
            _sqlite_style_options(wal=True),
            _sqlite_style_options(),
        ],
    )
    def test_every_option_set_including_default_is_refused(self, dialect, options):
        """No option makes EXPLAIN renderable; the refusal does not depend on it."""
        with pytest.raises(UnsupportedFeatureError) as caught:
            dialect.format_explain_statement(_explain_of(dialect, options))
        assert caught.value.feature_name == "EXPLAIN"
