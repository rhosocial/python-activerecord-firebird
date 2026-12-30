# src/rhosocial/activerecord/backend/impl/firebird/mixins/identity_column.py
"""Firebird identity-column capability probes.

Firebird's server-generated column is the SQL-standard identity clause,
``GENERATED {ALWAYS|BY DEFAULT} AS IDENTITY``, available from Firebird 3.0.
The formatter is core's -- Firebird executes the standard format unchanged, so
this mixin declares only what the server accepts, probe by probe, and never
overrides the formatting itself.

Measured on Firebird 5.0.4 and 6.0.0 through the driver this suite uses:
``START WITH`` and ``INCREMENT BY`` execute; ``MINVALUE``, ``MAXVALUE``,
``CYCLE`` / ``NO CYCLE``, ``ORDER`` / ``NO ORDER`` and ``CACHE`` / ``NO CACHE``
are refused with ``Token unknown``. The ``False`` probes keep the refused
options off the wire -- the core formatter raises ``UnsupportedFeatureError``
naming the option instead of dropping it.

``supports_auto_increment_column()`` answers for the *other* mechanism: the
parameterless ``AUTO_INCREMENT`` marker. Firebird has no such keyword; its
server-generated column is the identity clause, so the marker is refused rather
than formatted.
"""

from .version_boundaries import FIREBIRD_VERSION_BOUNDARIES
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError


class FirebirdIdentityColumnMixin:
    """Firebird's answers to the core identity / auto-increment probes."""

    #: The identity clause is one capability: the existing one-check validator
    #: (used by the shared formatter) is the gate, declared here beside Firebird's
    #: measured answers.
    __capability_gate__ = "validate_identity_clause"

    def validate_identity_clause(self, expr: object) -> bool:
        """One check: Firebird accepts a ``GENERATED ... AS IDENTITY`` column."""
        if not self.supports_identity_column():
            raise UnsupportedFeatureError(
                self.name,
                "IDENTITY column",
                f"{self.name} does not support IDENTITY columns.",
            )
        return True

    def supports_identity_column(self) -> bool:
        """Whether Firebird accepts ``GENERATED ... AS IDENTITY``.

        Gated at Firebird 3.0, the version that introduced the identity
        column; the 2.5 language reference has no such grammar.
        """
        return self.version_at_least(FIREBIRD_VERSION_BOUNDARIES["IDENTITY"])

    def supports_identity_generation_always(self) -> bool:
        """``GENERATED ALWAYS AS IDENTITY`` executes on Firebird 4.0+.

        Measured on 3.0, 4.0, 5.0.4 and 6.0.0. Firebird 3 accepts only the
        ``BY DEFAULT`` spelling; ``ALWAYS`` is a -104 token error there. The
        server enforces the mode -- a user-supplied value for an ``ALWAYS``
        column is rejected at INSERT -- so the request is expressible as asked
        on the versions that do accept it, with no downgrade.
        """
        return self.version_at_least((4, 0, 0))

    def supports_identity_start(self) -> bool:
        """``START WITH`` executes inside the identity clause.

        Measured on 5.0.4 and 6.0.0; the option is part of Firebird's identity
        grammar.
        """
        return True

    def supports_identity_increment(self) -> bool:
        """``INCREMENT BY`` executes inside the identity clause on 4.0+.

        Measured on 3.0, 4.0, 5.0.4 and 6.0.0: Firebird 3 accepts ``START
        WITH`` but rejects ``INCREMENT BY`` with a -104 token error.
        """
        return self.version_at_least((4, 0, 0))

    def supports_identity_minvalue(self) -> bool:
        """Firebird's identity clause has no ``MINVALUE``.

        Measured on 5.0.4 and 6.0.0: the server answers ``Token unknown -
        MINVALUE``. The core formatter refuses a requested bound by name
        rather than dropping it.
        """
        return False

    def supports_identity_maxvalue(self) -> bool:
        """Firebird's identity clause has no ``MAXVALUE``.

        Measured on 5.0.4 and 6.0.0: the server answers ``Token unknown -
        MAXVALUE``.
        """
        return False

    def supports_identity_cycle(self) -> bool:
        """Firebird's identity clause has no ``CYCLE`` / ``NO CYCLE``.

        Measured on 5.0.4 and 6.0.0: ``CYCLE`` is answered with ``Token
        unknown - CYCLE`` and ``NO CYCLE`` with ``Token unknown - NO``. Both
        spellings the expression can carry are refused.
        """
        return False

    def supports_identity_order(self) -> bool:
        """Firebird's identity clause has no ``ORDER`` / ``NO ORDER``.

        Measured on 5.0.4 and 6.0.0: ``ORDER`` is answered with ``Token
        unknown - ORDER`` and ``NO ORDER`` with ``Token unknown - NO``. Both
        spellings the expression can carry are refused.
        """
        return False

    def supports_identity_cache(self) -> bool:
        """Firebird's identity clause has no ``CACHE`` / ``NO CACHE``.

        Measured on 5.0.4 and 6.0.0: ``CACHE n`` is answered with ``Token
        unknown - CACHE`` and ``NO CACHE`` with ``Token unknown - NO``. Both
        spellings the expression can carry are refused.
        """
        return False

    def supports_auto_increment_column(self) -> bool:
        """Firebird has no bare ``AUTO_INCREMENT`` marker.

        Its server-generated column is the identity clause above, a different
        mechanism with its own parameter space; the marker is refused by name
        rather than formatted.
        """
        return False
