# src/rhosocial/activerecord/backend/impl/firebird/mixins/explain.py
"""Firebird EXPLAIN: an explicit refusal, and why that is the honest answer.

Firebird's DSQL has **no** ``EXPLAIN`` statement. A query plan is a feature of
the ``isql`` *client*, not the engine: ``SET PLANONLY ON`` prints the plan for
the next statement without running it, ``SET PLAN`` prints it around execution,
and ``SET EXPLAIN`` toggles plan output. The engine rejects SQL beginning with
``EXPLAIN`` with SQLSTATE -104 ("token unknown - EXPLAIN"), so formatting
``EXPLAIN PLAN FOR <statement>`` produced text every server refuses. The
backend API cannot obtain the plan either: there is no result set to read, and
this backend does not wire the driver's statement information into an explain
result, so no typed plan object is ever constructed.

Two paths were possible, and this module takes the refusal:

* A typed result carrying real plan text would have to be wired through a
  driver-facing call and documented, but the text is an isql feature rather
  than a DSQL one, and this backend does not wire the driver's statement
  information into an explain result.
* Refusing by name through ``UnsupportedFeatureError`` is explicit and testable.

It refuses, with a suggestion naming the isql switches, because a caller who
asked for a plan deserves to be told where the plan actually lives. Every
capability probe answers ``False`` to match the refusal: no ``FORMAT``,
``ANALYZE`` or other option grammar exists, so none of the corresponding probes
can open.

A Firebird plan names the access path it chose (``NATURAL`` for a scan,
``INDEX (RDB$2)`` for an index), a ``SORT`` step, and sometimes a ``-> Bitmap``
line. It never says whether row data was read in addition to the index, so
there is no covering / index-only token to report. This backend consequently
never claims a covering verdict.
"""

from typing import Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.statements import ExplainStatement


class FirebirdExplainMixin:
    """Firebird refuses EXPLAIN formatting and answers every probe with False.

    ``EXPLAIN PLAN FOR`` is an isql client command, not a DSQL statement: the
    engine rejects it with SQLSTATE -104 ("Token unknown - EXPLAIN"). There is
    therefore no DSQL EXPLAIN to plan, and no ``FORMAT``/``ANALYZE``/option
    grammar either, so every per-format and per-option switch is closed. The
    formatter refuses by name with the isql switches as its suggestion rather
    than emitting statement text no server accepts.
    """

    #: No group-level master gate: each EXPLAIN option probe answers its own question.
    __capability_gate__ = False

    def supports_explain_plan(self) -> bool:
        # ``EXPLAIN PLAN FOR`` is an isql client command, not a valid DSQL
        # statement. Firebird's engine rejects it with SQLSTATE -104 "Token
        # unknown - EXPLAIN", so plan extraction is not available in DSQL.
        return False

    def supports_explain_analyze(self) -> bool:
        return False

    def supports_explain_verbose(self) -> bool:
        return False

    def supports_explain_costs(self) -> bool:
        return False

    def supports_explain_buffers(self) -> bool:
        return False

    def supports_explain_timing(self) -> bool:
        return False

    def supports_explain_settings(self) -> bool:
        return False

    def supports_explain_wal(self) -> bool:
        return False

    def supports_explain_format_text(self) -> bool:
        return False

    def supports_explain_format_json(self) -> bool:
        return False

    def supports_explain_format_xml(self) -> bool:
        return False

    def supports_explain_format_yaml(self) -> bool:
        return False

    def supports_explain_format_tree(self) -> bool:
        return False

    def supports_explain_format_traditional(self) -> bool:
        return False

    def format_explain_statement(self, expr: "ExplainStatement") -> Tuple[str, tuple]:
        """Refuse to format EXPLAIN: Firebird DSQL has no such statement.

        The plan belongs to the isql client (``SET PLANONLY`` / ``SET PLAN``),
        not to the wire protocol, and a statement beginning with ``EXPLAIN``
        is rejected by the engine with SQLSTATE -104. Returning text here would
        hand the caller a statement no server could execute, so the refusal is
        explicit and carries the client-side recipe as its suggestion.

        Raises:
            UnsupportedFeatureError: Always; there is nothing to format.
        """
        raise UnsupportedFeatureError(
            self.name,
            "EXPLAIN",
            suggestion=(
                "Firebird DSQL has no EXPLAIN statement; obtain the plan with the "
                "isql client (SET PLANONLY ON shows it without executing, SET PLAN "
                "shows it after execution), not through the backend API"
            ),
        )


__all__ = ["FirebirdExplainMixin"]
