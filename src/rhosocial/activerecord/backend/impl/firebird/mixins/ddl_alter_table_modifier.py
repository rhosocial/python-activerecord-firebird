# src/rhosocial/activerecord/backend/impl/firebird/mixins/ddl_alter_table_modifier.py
"""Firebird-specific ALTER TABLE handling.

Guards the vendor ``IF [NOT] EXISTS`` modifiers: Firebird <= 5.0.4 does
not support ``ADD COLUMN IF NOT EXISTS``, ``DROP COLUMN IF EXISTS`` or
``DROP CONSTRAINT IF EXISTS`` (native support only lands in the
unreleased Firebird 6.0 master). Requesting any of these modifiers
raises ``UnsupportedFeatureError``; applications should pre-check
``RDB$RELATION_FIELDS`` / ``RDB$RELATION_CONSTRAINTS`` instead.

The same catalog is why a constraint can only be dropped by **name** here:
Firebird spells no kind-addressed drop (``DROP PRIMARY KEY`` and ``DROP
CHECK`` both answer ``-104 Token unknown``), so a
``DropTableConstraintAction`` addressed only by its declaration is refused by
name as ``DROP CONSTRAINT by kind``.  A declaration supplied *alongside* a
name only confirms it when it carries that same name; an unequal or unnamed
declaration is an ambiguous address and is refused as ``DROP CONSTRAINT
address`` (the shared resolution rule,
``ConstraintMixin._resolve_drop_constraint_address``).

Also formats the Firebird-only ``ALTER COLUMN`` identity / ordering
clauses that the core ``DDLColumnMixin`` does not know about:
``SET GENERATED``, ``RESTART [WITH]``, ``SET INCREMENT``, ``DROP
IDENTITY`` (Firebird 3.0+) and ``POSITION`` (Firebird 3.0+), plus the
vendor column-rename spelling ``ALTER COLUMN oldname TO newname`` (Firebird
has no ``RENAME COLUMN`` clause).
"""

from typing import Tuple, TYPE_CHECKING

from .version_boundaries import _norm_version
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.expression.statements.ddl_alter import (
        AddColumnAction,
        AlterColumnAction,
        DropColumnAction,
        DropTableConstraintAction,
        RenameColumnAction,
    )
    from ..expression.operators import (
        FirebirdDropIdentityAction,
        FirebirdRestartIdentityAction,
        FirebirdSetComputedByAction,
        FirebirdSetGeneratedAction,
        FirebirdSetIncrementAction,
        FirebirdSetPositionAction,
    )


class FirebirdAlterTableModifierMixin:
    """Guards ALTER TABLE modifiers and formats identity ALTER COLUMN clauses."""

    #: This module aggregates ALTER TABLE action kinds; it answers no single question.
    __capability_kind__ = "container"

    def supports_add_column_if_not_exists(self) -> bool:
        return False

    def supports_drop_column_if_exists(self) -> bool:
        return False

    def supports_drop_constraint_if_exists(self) -> bool:
        """False: Firebird has no ``DROP CONSTRAINT IF EXISTS``.

        Measured on Firebird 5.0.4, against a real constraint on
        ``ALTER TABLE ... DROP CONSTRAINT IF EXISTS <name>``::

            -104: Token unknown - line 1, column 39 -EXISTS

        Refused at the ``EXISTS`` token, so there is nothing to catch and no
        idempotent spelling of the drop at all -- a caller that wants one has
        to pre-check ``RDB$RELATION_CONSTRAINTS`` or use ``EXECUTE STATEMENT``.

        Worth keeping in view next to the 2026-10-11 cross-backend table:
        MariaDB, PostgreSQL, SQL Server and ClickHouse all have this form and
        all turn a missing constraint into a silent success; MySQL has neither
        the form nor a catchable code.  Firebird is in the MySQL position -- the
        statement never parses -- which is why ``format_drop_table_constraint_
        action`` below raises by name instead of letting the statement fail at
        the server.

        The same value is repeated on
        :class:`~.FirebirdConstraintMixin.supports_drop_constraint_if_exists`, so
        the whole constraint contract can be read in one place; the two are
        asserted to agree in ``test_firebird_constraint_switches.py``.
        """
        return False

    def format_rename_column_action(self, expr: "RenameColumnAction") -> Tuple[str, tuple]:
        """Format a column rename for Firebird.

        Firebird has no ``RENAME COLUMN`` clause. Inside ``ALTER TABLE`` the
        spelling is ``ALTER [COLUMN] oldname TO newname`` (the same form the
        Firebird Language Reference uses for column renames), so the standard
        clause the core formatter emits would be rejected by the server and
        is replaced here.
        """
        if not self.supports_rename_column():
            raise UnsupportedFeatureError(
                self.name,
                "ALTER TABLE RENAME COLUMN",
                f"{self.name} does not support renaming a column.",
            )
        return (
            f"ALTER COLUMN {self.format_identifier(expr.old_name)} "
            f"TO {self.format_identifier(expr.new_name)}",
            (),
        )

    def format_add_column_action(self, expr: "AddColumnAction") -> Tuple[str, tuple]:
        """Format ALTER TABLE ADD COLUMN for Firebird.

        Firebird <= 5.0.4 does not support ``ADD COLUMN IF NOT EXISTS``.
        Guard the modifier and format the plain form without the ``COLUMN``
        keyword, which Firebird's grammar does not accept.
        """
        # ``if_not_exists`` is AddColumnAction's declared field; the guard
        # reads it under its own name rather than probing for it.
        if expr.if_not_exists is True:
            raise UnsupportedFeatureError(
                self.name,
                "ADD COLUMN IF NOT EXISTS",
                "Firebird <= 5.0.4 does not support IF NOT EXISTS on "
                "ADD COLUMN. Pre-check RDB$RELATION_FIELDS or use "
                "EXECUTE STATEMENT with WHEN ANY DO BEGIN END. Firebird "
                "6.0 (unreleased) will support it natively.",
            )
        column_sql, column_params = self.format_column_definition(expr.column)
        return f"ADD {column_sql}", column_params

    def format_drop_column_action(self, expr: "DropColumnAction") -> Tuple[str, tuple]:
        """Format ALTER TABLE DROP COLUMN for Firebird.

        Firebird <= 5.0.4 does not support ``DROP COLUMN IF EXISTS``.
        Guard the modifier and format the plain form without the ``COLUMN``
        keyword.
        """
        # ``if_exists`` is DropColumnAction's declared field; the guard
        # reads it under its own name rather than probing for it.
        if expr.if_exists is True:
            raise UnsupportedFeatureError(
                self.name,
                "DROP COLUMN IF EXISTS",
                "Firebird <= 5.0.4 does not support IF EXISTS on "
                "DROP COLUMN. Pre-check RDB$RELATION_FIELDS.",
            )
        self.validate_drop_column(expr)
        return f"DROP {self.format_identifier(expr.column_name)}", ()

    def format_drop_table_constraint_action(self, expr: "DropTableConstraintAction") -> Tuple[str, tuple]:
        """Format ALTER TABLE DROP CONSTRAINT for Firebird.

        The address is decided first, by the one rule every backend shares:
        :meth:`~.ConstraintMixin._resolve_drop_constraint_address`.  Firebird
        spells no kind-addressed drop at all -- no ``DROP PRIMARY KEY`` /
        ``DROP UNIQUE (<cols>)`` / ``DROP FOREIGN KEY (<cols>)`` -- so a
        **declaration-only** action is refused by the resolver as
        ``DROP CONSTRAINT by kind`` (this dialect does not advertise
        :meth:`supports_drop_constraint_by_kind`).  When a declaration
        accompanies a name, it only **confirms** that name if it carries the
        same name; otherwise the resolver refuses the **ambiguous address**
        as ``DROP CONSTRAINT address``.  Only the resolved ``"name"`` form
        reaches the spelling below.

        ``DROP CONSTRAINT IF EXISTS`` is still guarded here -- Firebird <=
        5.0.4 does not support that modifier -- and the guard runs **after**
        the addressing decision, so a malformed address is reported before a
        refused modifier.

        The name-only form is delegated to the base implementation unchanged.
        """
        # Resolve the address before the IF EXISTS guard: which constraint the
        # action names is the earlier question, and a declaration that does not
        # agree with the name cannot be laundered by a modifier either.
        address = self._resolve_drop_constraint_address(expr)
        if address != "name":
            # Unreachable with this backend's own
            # ``supports_drop_constraint_by_kind() -> False``: the resolver
            # already refused the kind address above. It is here so a subclass
            # that advertises kinds without supplying a kind spelling cannot
            # silently format nothing.
            raise NotImplementedError(
                f"{self.name} has no kind spelling for DROP CONSTRAINT; a "
                f"declaration-only drop has no name to render."
            )
        # ``if_exists`` is DropTableConstraintAction's declared field; the
        # guard reads it under its own name rather than probing for it.
        if expr.if_exists is True:
            raise UnsupportedFeatureError(
                self.name,
                "DROP CONSTRAINT IF EXISTS",
                "Firebird <= 5.0.4 does not support IF EXISTS on "
                "DROP CONSTRAINT. Pre-check RDB$RELATION_CONSTRAINTS.",
            )
        return super().format_drop_table_constraint_action(expr)

    def format_alter_column_action(self, expr: "AlterColumnAction") -> Tuple[str, tuple]:
        """Format ``ALTER COLUMN`` for Firebird.

        Firebird spells a type change ``ALTER COLUMN col TYPE datatype``, never
        the SQL-standard ``SET DATA TYPE``. The other column-property
        operations are not offered by this backend; delegating them to the core
        formatter keeps their existing ``UnsupportedFeatureError`` gate.

        Args:
            expr: The ALTER COLUMN action carrying the column name and the
                requested operation.

        Returns:
            A ``(sql, params)`` tuple.

        Raises:
            UnsupportedFeatureError: If the dialect refuses a data-type change.
        """
        from rhosocial.activerecord.backend.expression.statements import (
            operation_spelling,
        )

        if operation_spelling(expr.operation) == "SET DATA TYPE":
            if not self.supports_alter_column_type():
                raise UnsupportedFeatureError(
                    self.name,
                    "ALTER COLUMN SET DATA TYPE",
                    f"{self.name} does not support changing a column data type.",
                )
            type_sql, _ = expr.new_value.to_sql()
            col = self.format_identifier(expr.column_name)
            return f"ALTER COLUMN {col} TYPE {type_sql}", ()
        return super().format_alter_column_action(expr)

    def format_set_generated_action(
        self, expr: "FirebirdSetGeneratedAction"
    ) -> Tuple[str, tuple]:
        """Format ALTER COLUMN ... SET GENERATED {ALWAYS | BY DEFAULT}.

        Identity column clause, available since Firebird 3.0.
        """
        self._check_identity_version("SET GENERATED")
        return (
            f"ALTER COLUMN {self.format_identifier(expr.column_name)} "
            f"SET GENERATED {expr.generated}",
            (),
        )

    def format_restart_identity_action(
        self, expr: "FirebirdRestartIdentityAction"
    ) -> Tuple[str, tuple]:
        """Format ALTER COLUMN ... RESTART [WITH value].

        Resets the current value of an identity column; Firebird 3.0+.
        """
        self._check_identity_version("RESTART")
        col = self.format_identifier(expr.column_name)
        # ``restart_with`` is FirebirdRestartIdentityAction's declared field; the
        # formatter reads it under its own name rather than probing for it.
        if expr.restart_with is not None:
            return f"ALTER COLUMN {col} RESTART WITH {expr.restart_with}", ()
        return f"ALTER COLUMN {col} RESTART", ()

    def format_set_increment_action(
        self, expr: "FirebirdSetIncrementAction"
    ) -> Tuple[str, tuple]:
        """Format ALTER COLUMN ... SET INCREMENT [BY] n.

        Changes the identity increment; Firebird 3.0+.
        """
        self._check_identity_version("SET INCREMENT")
        return (
            f"ALTER COLUMN {self.format_identifier(expr.column_name)} "
            f"SET INCREMENT {expr.increment}",
            (),
        )

    def format_drop_identity_action(
        self, expr: "FirebirdDropIdentityAction"
    ) -> Tuple[str, tuple]:
        """Format ALTER COLUMN ... DROP IDENTITY.

        Converts an identity column to a plain column; Firebird 3.0+.
        """
        self._check_identity_version("DROP IDENTITY")
        return f"ALTER COLUMN {self.format_identifier(expr.column_name)} DROP IDENTITY", ()

    def format_set_position_action(
        self, expr: "FirebirdSetPositionAction"
    ) -> Tuple[str, tuple]:
        """Format ALTER COLUMN ... POSITION n.

        Reorders a column within the table; Firebird 3.0+ (the 3.0 Language
        Reference already lists ``POSITION newpos``).

        The version is read strictly: this is a formatter, and a formatter that
        gates SQL on a version must know which version it is gating against.
        An unadapted dialect raises ``DialectNotAdaptedException`` rather than
        silently assuming a floor, while a server known to predate 3.0 is
        refused as unsupported.
        """
        version = self.version
        if _norm_version(version) < (3, 0, 0):
            raise UnsupportedFeatureError(
                self.name,
                "ALTER COLUMN ... POSITION",
                "Firebird 3.0 or later is required for column POSITION reordering.",
            )
        return (
            f"ALTER COLUMN {self.format_identifier(expr.column_name)} POSITION {expr.position}",
            (),
        )

    def format_set_computed_by_action(
        self, expr: "FirebirdSetComputedByAction"
    ) -> Tuple[str, tuple]:
        """Format ALTER COLUMN ... COMPUTED BY (<expression>).

        Replaces a computed column's expression. Firebird expresses this as
        ``ALTER COLUMN col COMPUTED BY (<expr>)``; there is no standalone
        Firebird ALTER COLUMN clause to drop computedness, so only the
        set/replace form is exposed.
        """
        return (
            f"ALTER COLUMN {self.format_identifier(expr.column_name)} "
            f"COMPUTED BY ({expr.computed_by})",
            (),
        )

    def _check_identity_version(self, feature: str) -> None:
        """Raise unless the dialect targets Firebird 3.0 or later.

        Identity columns were introduced in Firebird 3.0, so all identity
        ALTER COLUMN clauses are gated on the same version boundary.
        """
        version = self.version_or_none or (3, 0, 0)
        if _norm_version(version) < (3, 0, 0):
            raise UnsupportedFeatureError(
                self.name,
                f"ALTER COLUMN ... {feature}",
                "Firebird identity columns require Firebird 3.0 or later.",
            )
