# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/cli/test_cli_rich_smoke.py
"""Style-only probes for the rich rendering path.

One per notable command: ``info``, ``query``, ``status`` and ``introspect``.
Each drives the command's own handler with a stub backend and the provider the
command builds for ``"table"``, then asserts only that a rich render reached
the console -- a table panel's frame, or the ANSI styling of ``info``. None of
them asserts what the output says: the content is asserted by the no-rich run,
where the same commands print JSON.

This module is the whole with-rich test volume on purpose. ``rich`` is optional
and is not in ``requirements-dev.txt``; when it is missing every case here skips
and the content run carries the suite. CI installs it in one step so the
rendering path is executed at least once.
"""

import argparse

from support.rich_env import requires_rich

from rhosocial.activerecord.backend.impl.firebird.cli import info as info_mod
from rhosocial.activerecord.backend.impl.firebird.cli import introspect as introspect_mod
from rhosocial.activerecord.backend.impl.firebird.cli import query as query_mod
from rhosocial.activerecord.backend.impl.firebird.cli import status as status_mod
from rhosocial.activerecord.backend.result import QueryResult

pytestmark = requires_rich

#: The characters a rich table or panel draws its frame with. Several of them
#: in the captured bytes prove a frame reached the console; which frame, and
#: what it holds, is not this module's question.
_BOX_CHARS = set("─━│┃┌┏┐┓└┗┘┛├┣┤┫┬┳┴┻┼╋╭╮╰╯┡┩╇╈╹╻")


def _assert_frame(text):
    boxed = {character for character in text if character in _BOX_CHARS}
    assert boxed, f"no rich frame reached the console: {text!r}"


def _assert_styled(text):
    """``info`` styles lines rather than drawing a box; an SGR escape is the signal."""
    assert "\x1b[" in text, f"no rich styling reached the console: {text!r}"


def _parse_args(module, argv):
    parser = argparse.ArgumentParser(prog="firebird")
    subparsers = parser.add_subparsers(dest="command")
    module.create_parser(subparsers)
    return parser.parse_args(argv)


class _StubBackend:
    """The lifecycle the handlers use, with a truthy connection object."""

    def __init__(self, connection_config=None):
        self.connection_config = connection_config
        self._connection = object()

    def connect(self):
        pass

    def introspect_and_adapt(self):
        pass

    def disconnect(self):
        self._connection = None


class _StubIntrospector:
    def list_columns(self, name, schema=None):
        return [{"name": "ID", "type": "INTEGER"}, {"name": "NAME", "type": "VARCHAR"}]


class _StubStatusIntrospector:
    def list_configuration(self, category):
        return [{"name": "MaxBuffers", "value": 1024}]


def test_info_renders_with_styling(capsys):
    """``info`` lays its report out through rich's console."""
    info_mod.handle(_parse_args(info_mod, ["info", "-o", "table"]))
    _assert_styled(capsys.readouterr().out)


def test_query_renders_the_result_as_a_table(monkeypatch, capsys):
    """``query`` hands the result rows to the rich provider."""

    class Backend(_StubBackend):
        def __init__(self, connection_config=None):
            super().__init__(connection_config)
            self.executed = []

        def execute(self, sql):
            self.executed.append(sql)
            return QueryResult(data=[{"N": 1}], affected_rows=1)

    monkeypatch.setattr(query_mod, "FirebirdBackend", Backend)
    args = _parse_args(query_mod, ["query", "SELECT N FROM T", "--database", "/tmp/smoke.fdb"])
    query_mod.handle(args)
    _assert_frame(capsys.readouterr().out)


def test_status_renders_its_listing_as_a_table(monkeypatch, capsys):
    """``status`` renders the listing through the table provider."""

    class Backend(_StubBackend):
        def __init__(self, connection_config=None):
            super().__init__(connection_config)
            self.introspector = type("I", (), {"status": _StubStatusIntrospector()})()

    monkeypatch.setattr(status_mod, "FirebirdBackend", Backend)
    args = _parse_args(status_mod, ["status", "config", "--database", "/tmp/smoke.fdb"])
    status_mod.handle(args)
    _assert_frame(capsys.readouterr().out)


def test_introspect_renders_its_listing_as_a_table(monkeypatch, capsys):
    """``introspect`` renders the columns listing through the table provider."""

    class Backend(_StubBackend):
        def __init__(self, connection_config=None):
            super().__init__(connection_config)
            self.introspector = _StubIntrospector()

    monkeypatch.setattr(introspect_mod, "FirebirdBackend", Backend)
    args = _parse_args(
        introspect_mod,
        ["introspect", "columns", "USERS", "--database", "/tmp/smoke.fdb"],
    )
    introspect_mod.handle(args)
    _assert_frame(capsys.readouterr().out)
