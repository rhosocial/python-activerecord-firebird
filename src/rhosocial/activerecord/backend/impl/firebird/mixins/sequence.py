# src/rhosocial/activerecord/backend/impl/firebird/mixins/sequence.py
"""Firebird GENERATOR/SEQUENCE mixin.

Firebird 3.0 renamed ``GENERATOR`` to ``SEQUENCE`` and kept the old word as a
synonym, so both spellings are accepted and both name the same object kind.
``GEN_ID(...)`` and ``NEXT VALUE FOR`` name that same kind, and are formatted
through the schema-object layer with the DDL forms -- a generator name is an
object identity, not a string to be quoted.
"""

from typing import Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression.objects import Sequence

from .version_boundaries import FIREBIRD_VERSION_BOUNDARIES

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.statements import CreateSequenceStatement
    from ..expression.functions import FirebirdGenIdExpression
    from ..expression.statements.ddl.sequence import FirebirdSetGeneratorStatement
    from ..expression.value_types import FirebirdNextValueForExpression


class FirebirdSequenceMixin:

    #: No group-level master gate: CREATE/DROP/ALTER and each option have their
    #: own probes, and GEN_ID predates the SEQUENCE spelling the master probe gates.
    __capability_gate__ = False

    def supports_generator_introspection(self) -> bool:
        """Firebird answers for its generators from ``RDB$GENERATORS``.

        The capability for the ``introspect generators`` family. Declared here
        because a caller asking "can I read a generator's value" should not
        have to try the question to find out -- the switch is the answer, and
        it belongs beside the statements that format the family.
        """
        return True

    def format_create_sequence_statement(
        self,
        expr: "CreateSequenceStatement",
    ) -> Tuple[str, tuple]:
        """Format ``CREATE SEQUENCE`` / ``CREATE GENERATOR`` for Firebird.

        This is the dispatched formatter: ``CreateSequenceStatement.format_method``
        returns ``"format_create_sequence_statement"``, and ``FirebirdSequenceMixin``
        precedes ``SequenceMixin`` in the dialect bases, so a ``CREATE SEQUENCE``
        reaches this method rather than the core one. An earlier spelling of this
        method -- ``format_create_sequence`` -- was reachable by nothing, so the
        SQL written here never reached the server; the name is now the one the
        dispatch uses.

        Firebird's grammar is narrow (language reference, ``CREATE SEQUENCE``):

            CREATE {SEQUENCE | GENERATOR} name
              [START WITH start_value] [INCREMENT [BY] increment]

        ``START WITH`` and ``INCREMENT BY`` are the only options, so
        ``supports_sequence_start()`` and ``supports_sequence_increment()`` are
        the only option probes that answer ``True``. Every other option the
        expression can carry -- ``IF NOT EXISTS``, ``MINVALUE``, ``MAXVALUE``,
        ``CYCLE`` / ``NO CYCLE``, ``CACHE`` / ``NO CACHE``, ``ORDER`` /
        ``NO ORDER``, ``OWNED BY`` -- is refused with ``UnsupportedFeatureError``
        naming it rather than dropped, because dropping the clause would
        silently change the statement's meaning. Each two-spelling option has
        one parameter per spelling, and both spellings of a pair are refused
        here: Firebird's grammar has neither, and the corresponding probes
        answer ``False`` (measured on Firebird 5.0.4 and 6.0.0; each probe
        below records the server's answer).

        ``supports_sequence()`` is consulted first and unconditionally, and is
        version-gated at Firebird 3.0, the oldest version this backend declares
        support for. The ``SEQUENCE`` spelling itself is older -- the 2.5
        language reference already lists ``CREATE SEQUENCE`` as a synonym for
        ``CREATE GENERATOR`` -- so the gate tracks the declared floor rather than
        the grammar's introduction.

        ``CREATE GENERATOR`` is Firebird's documented legacy synonym for
        ``CREATE SEQUENCE``; both name the same object and accept the same
        ``START WITH`` / ``INCREMENT BY`` clauses. The spelling is a field of
        this backend's own :class:`FirebirdCreateSequenceStatement`
        (``use_generator``), and the core formatter has no way to produce
        that spelling, which is why it stays here.

        Version notes (language reference, 3.0 vs 4.0+): in 3.0 ``START WITH``
        set the *current* value rather than the first value ``NEXT VALUE FOR``
        returns (CORE-6084), and a sequence created without ``START WITH``
        started at 0; from 4.0 the SQL-standard meaning is followed and the
        default start is 1. Negative increments likewise started at
        ``0 + increment`` in 3.0 and at 1 from 4.0. The two spellings this
        method emits are identical across those versions; only the server's
        interpretation of the values differs.

        Raises:
            TypeError: ``CreateSequenceStatement.sequence`` is not a Sequence. A
                table would format as a well-formed CREATE SEQUENCE over that
                table's name, because the object carries its own format function and
                the dialect would reach ``format_table_object`` and get valid SQL
                naming the wrong kind of thing.
            UnsupportedFeatureError: The dialect predates Firebird 3.0, or the
                expression asks for an option Firebird's grammar does not have.
        """
        if not isinstance(expr.sequence, Sequence):
            raise TypeError(
                f"CreateSequenceStatement.sequence must be a Sequence, "
                f"got {type(expr.sequence).__name__}"
            )
        expr.validate()
        if not self.supports_sequence():
            raise UnsupportedFeatureError(
                self.name, "CREATE SEQUENCE",
                f"{self.name} has no sequence object to create before version 3.0."
            )
        if expr.if_not_exists:
            if not self.supports_sequence_if_not_exists():
                raise UnsupportedFeatureError(
                    self.name, "CREATE SEQUENCE IF NOT EXISTS",
                    f"{self.name} does not support CREATE SEQUENCE IF NOT EXISTS."
                )
        if expr.minvalue is not None:
            if not self.supports_sequence_minvalue():
                raise UnsupportedFeatureError(
                    self.name, "SEQUENCE MINVALUE",
                    f"{self.name} does not support the MINVALUE sequence option."
                )
        if expr.maxvalue is not None:
            if not self.supports_sequence_maxvalue():
                raise UnsupportedFeatureError(
                    self.name, "SEQUENCE MAXVALUE",
                    f"{self.name} does not support the MAXVALUE sequence option."
                )
        # Each pair's parameter selects a spelling; the probe answers whether
        # Firebird can express the option at all. Both spellings of a pair are
        # refused by name -- neither is ever dropped.
        if expr.cycle or expr.no_cycle:
            if not self.supports_sequence_cycle():
                raise UnsupportedFeatureError(
                    self.name, "SEQUENCE CYCLE",
                    f"{self.name} does not support the CYCLE sequence option."
                )
        if expr.cache is not None:
            if not self.supports_sequence_cache():
                raise UnsupportedFeatureError(
                    self.name, "SEQUENCE CACHE",
                    f"{self.name} does not support the CACHE sequence option."
                )
        if expr.no_cache:
            if not self.supports_sequence_cache():
                raise UnsupportedFeatureError(
                    self.name, "SEQUENCE CACHE",
                    f"{self.name} does not support the CACHE sequence option."
                )
        if expr.order or expr.no_order:
            if not self.supports_sequence_order():
                raise UnsupportedFeatureError(
                    self.name, "SEQUENCE ORDER",
                    f"{self.name} does not support the ORDER sequence option."
                )
        if expr.owned_by is not None:
            if not self.supports_sequence_owned_by():
                raise UnsupportedFeatureError(
                    self.name, "SEQUENCE OWNED BY",
                    f"{self.name} does not support the OWNED BY sequence option."
                )

        # ``use_generator`` belongs to this backend's own derived statement;
        # the generic node declares no such field, so the kind decides
        # whether the question exists, then the field is read.
        from ..expression.statements.ddl.sequence import FirebirdCreateSequenceStatement

        use_generator = (
            isinstance(expr, FirebirdCreateSequenceStatement) and expr.use_generator
        )
        # The Sequence object formats itself, so the DDL form and the reference
        # forms below agree on how the name is quoted.
        sequence_sql = expr.sequence.to_sql()[0]
        keyword = "CREATE GENERATOR" if use_generator else "CREATE SEQUENCE"
        parts = [f"{keyword} {sequence_sql}"]
        # Firebird's defaults are START WITH 1 and INCREMENT BY 1, so a request
        # for either default is the same as omitting the clause. ``is not None``
        # rather than ``or`` keeps an explicit 0 a request for 0 rather than a
        # silent fall back to the default.
        if expr.start is not None:
            if not self.supports_sequence_start():
                raise UnsupportedFeatureError(
                    self.name, "SEQUENCE START",
                    f"{self.name} does not support the START WITH sequence option."
                )
            if expr.start != 1:
                parts.append(f"START WITH {expr.start}")
        if expr.increment is not None:
            if not self.supports_sequence_increment():
                raise UnsupportedFeatureError(
                    self.name, "SEQUENCE INCREMENT",
                    f"{self.name} does not support the INCREMENT BY sequence option."
                )
            if expr.increment != 1:
                parts.append(f"INCREMENT BY {expr.increment}")
        return ' '.join(parts), ()

    def format_gen_id_expression(self, expr: "FirebirdGenIdExpression") -> Tuple[str, tuple]:
        generator_sql = Sequence(self, expr.generator_name).to_sql()[0]
        return f"GEN_ID({generator_sql}, {expr.step})", ()

    def format_next_value_for_expression(self, expr: "FirebirdNextValueForExpression") -> Tuple[str, tuple]:
        sequence_sql = Sequence(self, expr.sequence_name).to_sql()[0]
        return f"NEXT VALUE FOR {sequence_sql}", ()

    def format_set_generator_statement(
        self,
        expr: "FirebirdSetGeneratorStatement",
    ) -> Tuple[str, tuple]:
        """Format the legacy `SET GENERATOR name TO value` statement.

        Args:
            expr: The statement carrying the generator/sequence name and value.

        Returns:
            Tuple of (SQL string, parameters tuple).

        Raises:
            UnsupportedFeatureError: If generators are not supported by this dialect.
            TypeError: If the sequence name is not a string or Sequence object.
        """
        if not self.supports_create_generator():
            raise UnsupportedFeatureError(
                self.name,
                "SET GENERATOR",
                f"{self.name} does not support GENERATOR objects.",
            )
        sequence = expr.sequence
        if isinstance(sequence, str):
            sequence_sql = Sequence(self, sequence).to_sql()[0]
        elif isinstance(sequence, Sequence):
            sequence_sql = sequence.to_sql()[0]
        else:
            raise TypeError(
                f"FirebirdSetGeneratorStatement.sequence must be a str or Sequence, "
                f"got {type(sequence).__name__}"
            )
        return f"SET GENERATOR {sequence_sql} TO {int(expr.value)}", ()

    def supports_sequence(self) -> bool:
        """Whether Firebird has the sequence object.

        Gated at Firebird 3.0, the oldest version this backend declares support
        for. The ``SEQUENCE`` spelling predates that -- the 2.5 language
        reference already lists ``CREATE SEQUENCE`` as a synonym for
        ``CREATE GENERATOR`` -- so the gate tracks the declared floor rather than
        the grammar.
        """
        return self.version_at_least(FIREBIRD_VERSION_BOUNDARIES["SEQUENCE"])

    def supports_create_sequence(self) -> bool:
        return self.version_at_least(FIREBIRD_VERSION_BOUNDARIES["SEQUENCE"])

    def supports_drop_sequence(self) -> bool:
        return self.version_at_least(FIREBIRD_VERSION_BOUNDARIES["SEQUENCE"])

    def supports_alter_sequence(self) -> bool:
        return self.version_at_least(FIREBIRD_VERSION_BOUNDARIES["SEQUENCE"])

    def supports_sequence_if_not_exists(self) -> bool:
        """Firebird's ``CREATE SEQUENCE`` grammar has no ``IF NOT EXISTS``."""
        return False

    def supports_sequence_if_exists(self) -> bool:
        """Firebird's ``DROP SEQUENCE`` grammar has no ``IF EXISTS``."""
        return False

    def supports_sequence_start(self) -> bool:
        """``START WITH`` is one of the two clauses Firebird's grammar has.

        This describes the ``CREATE SEQUENCE ... START WITH`` clause. It does
        *not* describe ``ALTER SEQUENCE``: the ALTER grammar has no ``START``
        at all (the server answers ``Token unknown - START``), so
        :meth:`supports_alter_sequence_start` is the probe the ALTER formatter
        must consult instead of this one.
        """
        return True

    def supports_alter_sequence_start(self) -> bool:
        """Firebird's ``ALTER SEQUENCE`` grammar has no ``START`` clause.

        ``ALTER SEQUENCE`` can only ``RESTART [WITH]`` and change the
        ``INCREMENT [BY]``; ``START WITH`` belongs to ``CREATE SEQUENCE``
        alone. The two are different clauses, so the CREATE probe's ``True``
        must not be reused here -- ``ALTER SEQUENCE ... START WITH 5`` is a
        syntax error on the server.
        """
        return False

    def supports_sequence_increment(self) -> bool:
        """``INCREMENT [BY]`` is the other clause Firebird's grammar has."""
        return True

    def supports_sequence_minvalue(self) -> bool:
        return False

    def supports_sequence_maxvalue(self) -> bool:
        return False

    def supports_sequence_cycle(self) -> bool:
        """Firebird has no ``CYCLE`` / ``NO CYCLE`` words at all.

        Measured on Firebird 5.0.4 and 6.0.0: both spellings are answered with
        ``Token unknown - CYCLE`` / ``Token unknown - NO``.
        """
        return False

    def supports_sequence_cache(self) -> bool:
        """Firebird has no ``CACHE n`` / ``NO CACHE`` words at all.

        Measured on Firebird 5.0.4 and 6.0.0: both spellings are answered with
        ``Token unknown - CACHE`` / ``Token unknown - NO``.
        """
        return False

    def supports_sequence_order(self) -> bool:
        """Firebird has no ``ORDER`` / ``NO ORDER`` words at all.

        Measured on Firebird 5.0.4 and 6.0.0: both spellings are answered with
        ``Token unknown - ORDER`` / ``Token unknown - NO``.
        """
        return False

    def supports_sequence_owned_by(self) -> bool:
        return False

    def supports_create_generator(self) -> bool:
        """Firebird's legacy spelling of ``CREATE SEQUENCE``.

        ``GENERATOR`` predates the SQL-standard word and names the same object,
        so it is not version-gated with the sequence spellings.
        """
        return True
