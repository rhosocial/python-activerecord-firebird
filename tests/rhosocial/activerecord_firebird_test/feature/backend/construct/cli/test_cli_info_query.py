# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/cli/test_cli_info_query.py
"""Offline black-box tests for the ``firebird query`` CLI subcommand.

``query`` runs against a fake backend returning a fixed QueryResult. Output
formats, exit codes and connection-argument resolution are asserted through
capsys. The ``info`` half moved to ``test_info_command.py`` when ``info``
became an adapter over the shared backend info command.

Content assertions belong to the no-rich run: without ``rich`` the default
``table`` format is JSON, and that is the deliverable these tests describe.
With ``rich`` the same commands render a table, so those tests skip there; the
style-only probes are in ``test_cli_rich_smoke.py``.
"""
import argparse
import asyncio
import io
import json
import sys

import pytest

from support.rich_env import no_rich

from rhosocial.activerecord.backend.errors import ConnectionError, QueryError
from rhosocial.activerecord.backend.impl.firebird.cli import query as query_mod
from rhosocial.activerecord.backend.result import QueryResult


def parse_args(module, argv):
    parser = argparse.ArgumentParser(prog="firebird")
    subparsers = parser.add_subparsers(dest="command")
    module.create_parser(subparsers)
    return parser.parse_args(argv)


@pytest.fixture(autouse=True)
def clean_fb_env(monkeypatch):
    for name in ("FIREBIRD_HOST", "FIREBIRD_PORT", "FIREBIRD_DATABASE",
                 "FIREBIRD_USER", "FIREBIRD_PASSWORD", "FIREBIRD_ROLE"):
        monkeypatch.delenv(name, raising=False)


def install_query_fake(monkeypatch, result="DEFAULT", connect_exc=None, execute_exc=None):
    created = []

    class FakeQueryBackend:
        last_instance = None

        def __init__(self, connection_config=None):
            self.connection_config = connection_config
            self._connection = None
            self.executed = []
            self.disconnect_calls = 0
            self._connect_exc = connect_exc
            self._execute_exc = execute_exc
            self._result = QueryResult(data=None) if result == "DEFAULT" else result
            type(self).last_instance = self
            created.append(self)

        def connect(self):
            if self._connect_exc is not None:
                raise self._connect_exc
            self._connection = object()

        def execute(self, sql):
            self.executed.append(sql)
            if self._execute_exc is not None:
                raise self._execute_exc
            return self._result

        def disconnect(self):
            self.disconnect_calls += 1
            self._connection = None

    monkeypatch.setattr(query_mod, "FirebirdBackend", FakeQueryBackend)
    return created


@no_rich
class TestOutputFallback:
    """Pin what the default format resolves to when rich is not installed.

    ``table`` is the rich table when rich is present and JSON when it is not.
    This class is the no-rich half of that contract, so it skips when rich is
    installed (``no_rich``) instead of simulating an absence it can see through:
    the default format is exercised as it really is in that run.
    """

    def test_query_without_rich_falls_back_to_json(self, monkeypatch, capsys):
        install_query_fake(monkeypatch, QueryResult(data=[{"A": 1}], affected_rows=1))
        args = parse_args(query_mod, ["query", "SELECT A FROM T", "--database", "/tmp/q.fdb"])
        query_mod.handle(args)
        assert json.loads(capsys.readouterr().out) == [{"A": 1}]


class TestQueryBuilderContract:
    def test_sql_positional_argument(self):
        args = parse_args(query_mod, ["query", "SELECT 1 FROM RDB$DATABASE"])
        assert args.sql == "SELECT 1 FROM RDB$DATABASE"
        assert args.file is None
        assert args.log_level == "INFO"

    def test_file_option(self):
        args = parse_args(query_mod, ["query", "-f", "script.sql"])
        assert args.file == "script.sql"
        assert args.sql is None

    def test_log_level_option(self):
        assert parse_args(query_mod, ["query", "--log-level", "DEBUG", "SELECT 1"]).log_level == "DEBUG"

    def test_connection_arguments(self):
        args = parse_args(query_mod, [
            "query", "--host", "qhost", "--port", "3055", "--database", "/q.fdb",
            "--user", "qu", "--password", "qp", "--role", "qr",
        ])
        assert (args.host, args.port, args.database) == ("qhost", 3055, "/q.fdb")
        assert (args.user, args.password, args.role) == ("qu", "qp", "qr")

    def test_invalid_log_level_raises_value_error(self):
        args = parse_args(query_mod, ["query", "--log-level", "LOUD", "SELECT 1"])
        with pytest.raises(ValueError) as excinfo:
            query_mod.handle(args)
        assert "Invalid log level" in str(excinfo.value)


class TestQueryHandle:
    # test_empty_result_writes_empty_json_array stays unconditional: it asks
    # for ``-o json``, so it is a format shape check that holds in both runs.
    @no_rich
    def test_successful_select_prints_rows(self, monkeypatch, capsys):
        install_query_fake(monkeypatch, QueryResult(data=[{"A": 1}, {"A": 2}], affected_rows=2))
        args = parse_args(query_mod, ["query", "SELECT A FROM T", "--database", "/tmp/q.fdb"])
        query_mod.handle(args)
        out = capsys.readouterr().out
        payload = json.loads(out)
        assert payload == [{"A": 1}, {"A": 2}]
        backend = query_mod.FirebirdBackend.last_instance
        assert backend.executed == ["SELECT A FROM T"]

    def test_connection_parameters_forwarded(self, monkeypatch):
        install_query_fake(monkeypatch, QueryResult(data=[]))
        args = parse_args(query_mod, [
            "query", "SELECT 1", "--host", "qh", "--port", "3056",
            "--database", "/q2.fdb", "--user", "qn", "--password", "qw",
            "--role", "qro",
        ])
        query_mod.handle(args)
        cfg = query_mod.FirebirdBackend.last_instance.connection_config
        assert cfg.host == "qh"
        assert cfg.port == 3056
        assert cfg.database == "/q2.fdb"
        assert cfg.username == "qn"
        assert cfg.password == "qw"
        assert cfg.role == "qro"

    def test_empty_result_writes_empty_json_array(self, monkeypatch, capsys):
        install_query_fake(monkeypatch, QueryResult(data=[], affected_rows=0))
        args = parse_args(query_mod, ["query", "SELECT 1", "-o", "json", "--database", "/tmp/q.fdb"])
        query_mod.handle(args)
        assert capsys.readouterr().out == "[]\n"

    def test_none_result_is_reported_without_crash(self, monkeypatch, capsys):
        install_query_fake(monkeypatch, result=None)
        args = parse_args(query_mod, ["query", "UPDATE T SET A = 1", "--database", "/tmp/q.fdb"])
        query_mod.handle(args)
        assert query_mod.FirebirdBackend.last_instance.executed == ["UPDATE T SET A = 1"]

    def test_disconnect_called_when_connected(self, monkeypatch):
        install_query_fake(monkeypatch, QueryResult(data=[{"A": 1}]))
        args = parse_args(query_mod, ["query", "SELECT 1", "--database", "/tmp/q.fdb"])
        query_mod.handle(args)
        assert query_mod.FirebirdBackend.last_instance.disconnect_calls == 1

    @no_rich
    def test_sql_from_file(self, monkeypatch, capsys, tmp_path):
        script = tmp_path / "s.sql"
        script.write_text("SELECT 99 FROM RDB$DATABASE", encoding="utf-8")
        install_query_fake(monkeypatch, QueryResult(data=[{"CONSTANT": 99}]))
        args = parse_args(query_mod, ["query", "-f", str(script), "--database", "/tmp/q.fdb"])
        query_mod.handle(args)
        assert json.loads(capsys.readouterr().out) == [{"CONSTANT": 99}]
        assert query_mod.FirebirdBackend.last_instance.executed == ["SELECT 99 FROM RDB$DATABASE"]

    @no_rich
    def test_sql_from_stdin(self, monkeypatch, capsys):
        install_query_fake(monkeypatch, QueryResult(data=[{"SEVEN": 7}]))
        fake_stdin = io.StringIO("SELECT 7 FROM RDB$DATABASE")
        fake_stdin.isatty = lambda: False
        monkeypatch.setattr(sys, "stdin", fake_stdin)
        args = parse_args(query_mod, ["query", "--database", "/tmp/q.fdb"])
        query_mod.handle(args)
        assert json.loads(capsys.readouterr().out) == [{"SEVEN": 7}]
        assert query_mod.FirebirdBackend.last_instance.executed == ["SELECT 7 FROM RDB$DATABASE"]

    def test_no_sql_source_exits_nonzero(self, monkeypatch, capsys):
        install_query_fake(monkeypatch)
        fake_stdin = io.StringIO("")
        fake_stdin.isatty = lambda: False
        monkeypatch.setattr(sys, "stdin", fake_stdin)
        args = parse_args(query_mod, ["query", "--database", "/tmp/q.fdb"])
        with pytest.raises(SystemExit) as excinfo:
            query_mod.handle(args)
        assert excinfo.value.code == 1
        assert "No SQL query provided" in capsys.readouterr().err

    def test_multiple_statements_rejected(self, monkeypatch, capsys):
        install_query_fake(monkeypatch)
        args = parse_args(query_mod, [
            "query", "SELECT 1; SELECT 2", "--database", "/tmp/q.fdb",
        ])
        with pytest.raises(SystemExit) as excinfo:
            query_mod.handle(args)
        assert excinfo.value.code == 1

    def test_missing_file_exits_nonzero(self, monkeypatch):
        install_query_fake(monkeypatch)
        args = parse_args(query_mod, ["query", "-f", "/nonexistent/x.sql", "--database", "/tmp/q.fdb"])
        with pytest.raises(SystemExit) as excinfo:
            query_mod.handle(args)
        assert excinfo.value.code == 1


class TestQueryAsyncPath:
    def _run_async(self, backend, sql="SELECT 1"):
        asyncio.run(
            query_mod._execute_query_async(sql, backend, query_mod.create_provider("json"))
        )

    @no_rich
    def test_async_success(self, capsys):
        class AsyncBackend:
            def __init__(self):
                self._connection = object()
                self.disconnect_calls = 0
                self.executed = []

            async def connect(self):
                pass

            async def execute(self, sql):
                self.executed.append(sql)
                return QueryResult(data=[{"A": 1}])

            async def disconnect(self):
                self.disconnect_calls += 1

        backend = AsyncBackend()
        self._run_async(backend)
        assert json.loads(capsys.readouterr().out) == [{"A": 1}]
        assert backend.disconnect_calls == 1

    def test_async_connection_error_exits_nonzero(self):
        class AsyncBackend:
            def __init__(self):
                self._connection = None

            async def connect(self):
                raise ConnectionError("refused")

            async def disconnect(self):
                pass

        with pytest.raises(SystemExit) as excinfo:
            self._run_async(AsyncBackend())
        assert excinfo.value.code == 1

    def test_async_query_error_exits_nonzero(self):
        class AsyncBackend:
            def __init__(self):
                self._connection = None

            async def connect(self):
                self._connection = object()

            async def execute(self, sql):
                raise QueryError("syntax")

            async def disconnect(self):
                pass

        with pytest.raises(SystemExit) as excinfo:
            self._run_async(AsyncBackend())
        assert excinfo.value.code == 1


class TestQueryErrorPaths:
    def test_connection_error_exits_nonzero(self, monkeypatch):
        install_query_fake(monkeypatch, connect_exc=ConnectionError("down"))
        args = parse_args(query_mod, ["query", "SELECT 1", "--database", "/tmp/q.fdb"])
        with pytest.raises(SystemExit) as excinfo:
            query_mod.handle(args)
        assert excinfo.value.code == 1

    def test_query_error_exits_nonzero(self, monkeypatch):
        install_query_fake(monkeypatch, execute_exc=QueryError("bad syntax"))
        args = parse_args(query_mod, ["query", "SELECT 1", "--database", "/tmp/q.fdb"])
        with pytest.raises(SystemExit) as excinfo:
            query_mod.handle(args)
        assert excinfo.value.code == 1

    def test_unexpected_error_exits_nonzero(self, monkeypatch):
        install_query_fake(monkeypatch, execute_exc=RuntimeError("boom"))
        args = parse_args(query_mod, ["query", "SELECT 1", "--database", "/tmp/q.fdb"])
        with pytest.raises(SystemExit) as excinfo:
            query_mod.handle(args)
        assert excinfo.value.code == 1

