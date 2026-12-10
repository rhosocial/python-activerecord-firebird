# tests/rhosocial/activerecord_firebird_test/feature/backend/construct/cli/test_info_command.py
"""``info`` through the shared vocabulary.

``info`` is a thin adapter over ``rhosocial.activerecord.backend.cli.info``:
this module pins the adapter's data (the protocol families, the vendor
protocols, the version flag) and the contract a caller relies on -- the short
identity card, one named section at a time, ``--group``/``--family`` selection,
the JSON envelope, ``all``, and a usage error for an unknown section. No
database is opened: every run below is offline.
"""

import argparse
import json

import pytest

from rhosocial.activerecord.backend.cli import info as info_cli
from rhosocial.activerecord.backend.impl.firebird.cli import info as mod


def build_parser():
    """Build a real top-level parser carrying the info subparser."""
    top = argparse.ArgumentParser(prog="firebird")
    subparsers = top.add_subparsers(dest="command")
    mod.create_parser(subparsers)
    return top


def parse(*argv):
    return build_parser().parse_args(["info", *argv])


def run(capsys, *argv):
    args = parse(*argv)
    code = mod.handle(args)
    return code, capsys.readouterr().out


def run_json(capsys, *argv):
    code, output = run(capsys, *argv, "-o", "json")
    assert code == info_cli.EXIT_ACTION
    return json.loads(output)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """No ambient Firebird database: every run below stays offline."""
    for name in (
        "FIREBIRD_HOST",
        "FIREBIRD_PORT",
        "FIREBIRD_DATABASE",
        "FIREBIRD_USER",
        "FIREBIRD_PASSWORD",
        "FIREBIRD_ROLE",
        "FIREBIRD_CHARSET",
        "FIREBIRD_SSL",
    ):
        monkeypatch.delenv(name, raising=False)


class TestAdapter:
    def test_vendor_family_is_supplied_separately(self):
        families = mod.ADAPTER.protocol_families()
        assert "Firebird-specific" not in families
        assert mod.ADAPTER.vendor_protocols()

    def test_connection_flags_flow_through(self):
        args = parse("--host", "h", "--port", "3054", "--database", "/d.fdb", "--user", "u")
        assert (args.host, args.port, args.database, args.user) == (
            "h",
            3054,
            "/d.fdb",
            "u",
        )

    @pytest.mark.parametrize(
        "text,expected",
        [("4", (4, 0, 0)), ("3.1", (3, 1, 0)), ("2.5.9", (2, 5, 9)), ("x", (0, 0, 0))],
    )
    def test_version_tuple(self, text, expected):
        assert mod._version_tuple(text) == expected


class TestCard:
    def test_the_default_card_is_short_and_identifies_the_backend(self, capsys):
        code, output = run(capsys)
        assert code == info_cli.EXIT_ACTION
        lines = [line for line in output.splitlines() if line.strip()]
        assert len(lines) <= 10
        assert "backend: Firebird" in output
        for label in (
            "dialect:",
            "version:",
            "connection:",
            "protocol families:",
            "capability groups:",
            "partition:",
        ):
            assert label in output, f"the card omits {label}:\n{output}"

    def test_the_card_as_json_is_one_identity_object(self, capsys):
        card = run_json(capsys)
        assert set(card) == {
            "backend",
            "dialect",
            "version",
            "connection",
            "counts",
            "partition",
        }
        assert card["counts"]["protocol_families"] == (len(mod.ADAPTER.protocol_families()) + 1)

    def test_an_offline_card_version_is_simulated(self, capsys):
        card = run_json(capsys)
        assert card["version"] == {"version": "4.0.0", "tuple": [4, 0, 0], "source": "simulated"}


class TestSections:
    @pytest.mark.parametrize("section", info_cli.SECTIONS)
    def test_each_named_section_prints_something(self, capsys, section):
        code, output = run(capsys, section)
        assert code == info_cli.EXIT_ACTION
        assert output.strip(), f"{section} printed nothing"

    def test_the_version_section_reports_the_tuple_and_source(self, capsys):
        section = run_json(capsys, "version")["version"]
        assert section["source"] == "simulated"
        assert len(section["tuple"]) == 3
        assert section["version"] == ".".join(str(part) for part in section["tuple"])

    def test_version_override_is_simulated(self, capsys):
        section = run_json(capsys, "version", "--version", "3.0.7")["version"]
        assert section == {"version": "3.0.7", "tuple": [3, 0, 7], "source": "simulated"}

    def test_the_connection_section_reports_the_target_without_secrets(self, capsys):
        connection = run_json(capsys, "connection")["connection"]
        assert connection["target"] == "localhost:3050"
        assert "password" not in connection
        assert "secret" not in json.dumps(connection).lower()

    def test_the_json_envelope_holds_only_the_requested_sections(self, capsys):
        payload = run_json(capsys, "connection", "version")
        assert list(payload) == ["version", "connection"]

    @pytest.mark.parametrize("argv", (["all"], ["--all"]))
    def test_all_expands_to_every_section(self, capsys, argv):
        payload = run_json(capsys, *argv)
        assert list(payload) == list(info_cli.SECTIONS)

    @pytest.mark.parametrize("argv", (["bogus"], ["--bogus"]))
    def test_an_unknown_section_or_flag_is_a_usage_error(self, argv):
        with pytest.raises(SystemExit) as excinfo:
            parse(*argv)
        assert excinfo.value.code == 2


class TestCapabilitiesAndProtocols:
    def test_a_capability_group_can_be_selected(self, capsys):
        full = run_json(capsys, "capabilities")["capabilities"]
        group = next(iter(full["groups"]))
        selected = run_json(capsys, "capabilities", "--group", group)["capabilities"]
        assert list(selected["groups"]) == [group]
        assert selected["missing_groups"] == []
        assert selected["totals"]["groups"] == 1

    def test_an_unknown_capability_group_is_reported_not_dropped(self, capsys):
        code, output = run(capsys, "capabilities", "--group", "generic:not-a-group")
        assert code == info_cli.EXIT_ACTION
        assert "not supported by this backend: group generic:not-a-group" in output

    def test_a_protocol_family_can_be_selected(self, capsys):
        full = run_json(capsys, "protocols")["protocols"]
        family = next(iter(full["families"]))
        selected = run_json(capsys, "protocols", "--family", family)["protocols"]
        assert list(selected["families"]) == [family]
        assert selected["missing_families"] == []

    def test_an_unknown_protocol_family_is_reported_not_dropped(self, capsys):
        code, output = run(capsys, "protocols", "--family", "No Such Family")
        assert code == info_cli.EXIT_ACTION
        assert "not supported by this backend: family No Such Family" in output

    def test_vendor_protocols_get_their_own_family(self, capsys):
        families = run_json(capsys, "protocols")["protocols"]["families"]
        assert "Firebird-specific" in families
        assert set(families["Firebird-specific"]) == {
            protocol.__name__ for protocol in mod.VENDOR_PROTOCOLS
        }


class TestPartitionAndSuggestions:
    def test_the_partition_section_is_the_partition_status_payload(self, capsys):
        payload = run_json(capsys, "partition")["partition"]
        assert payload["dialect"] == "Firebird"
        assert payload["operations"]
        card = run_json(capsys)
        assert card["partition"]["operations"] == len(payload["operations"])
        assert card["partition"]["implemented"] == sum(
            1 for row in payload["operations"] if row["implemented"]
        )

    def test_suggestions_are_grouped_and_explained(self, capsys):
        payload = run_json(capsys, "suggestions")["suggestions"]
        assert payload
        families = payload["families"]
        for category, entries in families.items():
            assert category in info_cli.SUGGESTION_CATEGORY_ORDER
            assert entries
            for entry in entries:
                assert entry["explanation"]
                assert "\n" not in entry["explanation"]

        code, text = run(capsys, "suggestions")
        assert code == info_cli.EXIT_ACTION
        for category in families:
            assert category + " (" in text
