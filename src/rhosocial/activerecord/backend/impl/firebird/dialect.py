# src/rhosocial/activerecord/backend/impl/firebird/dialect.py
"""Firebird SQL dialect implementation.

Firebird SQL dialect features and version support:
  - Window functions (FB 3.0+)
  - CTE (FB 3.0+)
  - RETURNING clause (FB 3.0+)
  - BOOLEAN type (FB 3.0+)
  - IDENTITY columns (FB 3.0+)
  - SEQUENCE (FB 3.0+)
    - SKIP LOCKED (FB 4.0+)
  - OFFSET/FETCH (FB 3.0+)
  - DECFLOAT (FB 4.0+)
  - UNION / UNION ALL (every Firebird release -- the operators predate
    Firebird); INTERSECT / EXCEPT do not exist (tracker CORE808 open)
"""

from typing import Optional, Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.base import SQLDialectBase
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from rhosocial.activerecord.backend.dialect.mixins import (
    CollationMixin,
    NamespaceMixin,
    CTEMixin,
    WindowFunctionMixin,
    JSONMixin,
    SetOperationMixin,
    TableMixin,
    ConstraintMixin,
    UpsertMixin,
    ExplainMixin,
    JoinMixin,
    ILIKEMixin,

    ArrayMixin,
    LateralJoinMixin,
    MergeMixin,
    TemporalTableMixin,

    GraphMixin,
    PartitionMixin,
    TruncateMixin,
    SchemaMixin,
    IndexMixin,
    SequenceMixin,
    TriggerMixin,
    GeneratedColumnMixin,
    IdentityColumnMixin,
    AutoIncrementColumnMixin,
    ViewMixin,
    FunctionMixin,
    IntrospectionMixin,
    # Object naming: one mixin per object kind the dialect can spell, plus the
    # NamespaceMixin they all reach through. See the note on the class bases.
    TableObjectMixin,
    ViewObjectMixin,
    IndexObjectMixin,
    SequenceObjectMixin,
    TriggerObjectMixin,
    RoutineObjectMixin,
    TypeObjectMixin,
    DatabaseNameMixin,
    SchemaNameMixin,
    # Core infrastructure mixins (shared by all modern backends)
    PredicateMixin,
    ExpressionMixin,
    DateTimeMixin,
    DQLMixin,
    DMLMixin,
    ColumnAttributeMixin,
    DDLColumnMixin,
    UserDefinedTypeMixin,
    TransactionControlMixin,
    # TRIM/LPAD/RPAD are nodes with default formatters, and Firebird spells all
    # three natively -- ``TRIM([where] [what] FROM str)`` where ``what`` is a
    # whole string repeated rather than a character set, and
    # ``LPAD``/``RPAD(str, endlen, padstr)`` (fblangref functions-string) --
    # so the shared defaults are the answer and no override is needed. REPEAT
    # is deliberately absent: Firebird has no such function (live-verified
    # 2026-10-09), so ``format_repeat_expression`` stays refused on this
    # backend rather than emitting SQL the server rejects.
    # The three formatters themselves are declared on FirebirdExpressionMixin,
    # so the expression domain owns its whole vocabulary.
)

from .mixins.version_boundaries import _norm_version
from .reserved_words import FIREBIRD_RESERVED_WORDS
from .mixins import (
    FirebirdAlterTableModifierMixin,
    FirebirdConstraintMixin,
    FirebirdDMLOperationMixin,
    FirebirdLockingMixin,
    FirebirdTableMixin,
    FirebirdTriggerMixin,
    FirebirdSequenceMixin,
    FirebirdBlobMixin,
    FirebirdIntrospectionMixin,
    FirebirdPartitionMixin,
    FirebirdTypeSupportMixin,
    FirebirdColumnTypeMixin,
    FirebirdDomainMixin,
    FirebirdExceptionMixin,
    FirebirdRoutineMixin,
    FirebirdPackageMixin,
    FirebirdExternalFunctionMixin,
    FirebirdRoleMixin,
    FirebirdUserMixin,
    FirebirdCommentMixin,
    FirebirdDatabaseMixin,
    FirebirdTransactionMixin,
    FirebirdExpressionMixin,
    FirebirdDateTimeMixin,
    FirebirdDQLMixin,
    FirebirdCollationMixin,
    FirebirdJSONMixin,
    FirebirdIdentifierMixin,
    FirebirdNamespaceMixin,
    FirebirdCTEMixin,
    FirebirdReturningMixin,
    FirebirdFilterClauseMixin,
    FirebirdUpsertMixin,
    FirebirdGroupingMixin,
    FirebirdArrayMixin,
    FirebirdExplainMixin,
    FirebirdGeneratedColumnMixin,
    FirebirdIdentityColumnMixin,
    FirebirdFunctionMixin,
    FirebirdTruncateMixin,
    FirebirdLiteralValueMixin,
    FirebirdUnsupportedGraphMixin,
    FirebirdUnsupportedOrderedSetAggregationMixin,
    FirebirdUnsupportedQualifyClauseMixin,
)
from .suggestion import (
    FirebirdBatchLimitsSuggestionMixin,
    FirebirdColumnReorderSuggestionMixin,
    FirebirdCreateTableLayoutSuggestionMixin,
    FirebirdDataTypeSuggestionsMixin,
    FirebirdStringConcatenationSuggestionMixin,
    FirebirdIndexSuggestionMixin,
    FirebirdGeneratedKeySuggestionMixin,
    FirebirdDMLReturningSuggestionMixin,
    FirebirdUpsertSuggestionMixin,
    FirebirdPartitionAddSuggestionMixin,
    FirebirdPartitionBuildSuggestionMixin,
    FirebirdPartitionDropSuggestionMixin,
    FirebirdPartitionMergeSuggestionMixin,
    FirebirdPartitionRemovePartitioningSuggestionMixin,
    FirebirdPartitionRetentionSuggestionMixin,
    FirebirdPartitionSchemeChangeSuggestionMixin,
    FirebirdPartitionSplitSuggestionMixin,
    FirebirdPartitionTableDropSuggestionMixin,
    FirebirdCreateTableSuggestionMixin,
    FirebirdDropTableSuggestionMixin,
    FirebirdAlterColumnSuggestionMixin,
    FirebirdAlterIndexSuggestionMixin,
    FirebirdAlterConstraintSuggestionMixin,
    FirebirdAlterCommentSuggestionMixin,
    FirebirdAlterSequenceSuggestionMixin,
    FirebirdAlterPartitionSuggestionMixin,
    FirebirdAlterTableOptionsSuggestionMixin,
    FirebirdAlterRenameTableSuggestionMixin,
    FirebirdTableReshapeSuggestionMixin,
    FirebirdTableConstraintChangeSuggestionMixin,
    FirebirdTableIndexChangeSuggestionMixin,
)

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.statements.ddl_table import ColumnNullableConstraint


class FirebirdDialect(
    # Backend suggestions first: no core mixin may shadow their answers. Both
    # answer "how" questions the core leaves unanswered; the eight partition
    # ones are unconditional because Firebird has no partitioning at all (every
    # support probe is False, see FirebirdPartitionMixin below), and the scheme
    # change point follows the same evidence. Each lifecycle point is its own
    # mixin, so the dialect lists all eight explicitly; the common base they
    # share (FirebirdPartitionSuggestionBase) enters the MRO once, through them,
    # and is deliberately not named here. The column-reorder answer is the
    # exception: Firebird 3.0+ has a native POSITION clause, so it returns a
    # real chain. Constraint and index changes reuse the core DDL nodes.
    FirebirdColumnReorderSuggestionMixin,
    FirebirdTableConstraintChangeSuggestionMixin,
    FirebirdTableIndexChangeSuggestionMixin,
    FirebirdPartitionSchemeChangeSuggestionMixin,
    FirebirdPartitionBuildSuggestionMixin,
    FirebirdPartitionTableDropSuggestionMixin,
    FirebirdPartitionRemovePartitioningSuggestionMixin,
    FirebirdPartitionAddSuggestionMixin,
    FirebirdPartitionDropSuggestionMixin,
    FirebirdPartitionSplitSuggestionMixin,
    FirebirdPartitionMergeSuggestionMixin,
    FirebirdPartitionRetentionSuggestionMixin,
    FirebirdCreateTableSuggestionMixin,
    FirebirdDropTableSuggestionMixin,
    FirebirdAlterColumnSuggestionMixin,
    FirebirdAlterIndexSuggestionMixin,
    FirebirdAlterConstraintSuggestionMixin,
    FirebirdAlterCommentSuggestionMixin,
    FirebirdAlterSequenceSuggestionMixin,
    FirebirdAlterPartitionSuggestionMixin,
    FirebirdAlterTableOptionsSuggestionMixin,
    FirebirdAlterRenameTableSuggestionMixin,
    FirebirdTableReshapeSuggestionMixin,
    FirebirdGeneratedKeySuggestionMixin,
    FirebirdDMLReturningSuggestionMixin,
    # The conflict question: Firebird spells it as a separate statement
    # (UPDATE OR INSERT), so the answer is a refusal that names that route
    # rather than a clause this dialect does not have.
    FirebirdUpsertSuggestionMixin,
    # The batch budget: the measured ``IN`` member-list ceiling, so a bulk
    # delete never formats a statement Firebird 3 or 4 rejects. It names no
    # core method, so its position only has to stay among the backend
    # suggestions above the base.
    FirebirdBatchLimitsSuggestionMixin,
    # The bases below come in bundles: a backend mixin, then the core bundle
    # it stands in for. The backend's answer has to come first -- a mixin
    # placed after the class it overrides never wins -- so a new mixin goes
    # immediately before the core mixin it overrides, and the pairing is read
    # off the list. Two positions sit outside that pairing and are called out
    # where they occur: a mixin that overrides a method ``SQLDialectBase``
    # defines has to precede the base, and a mixin that subclasses a core
    # mixin has to precede it too (C3: a subclass precedes its base).
    # Firebird-specific mixins MUST precede their generic counterparts so that
    # the C3 linearization resolves the overrides to the Firebird versions.
    #
    # SQLDialectBase sits after every implementation mixin rather than first.
    # It defines ``format_identifier`` -- the one primitive Firebird overrides,
    # by upper-casing the identifier and doubling any inner quote -- and listed
    # first it would shadow FirebirdIdentifierMixin, forcing a second copy of
    # that method onto this class. No concrete class here inherits a protocol,
    # so ``SQLDialectBase.__init__`` is the only initialiser in this MRO.
    FirebirdTransactionMixin,    # Before TransactionControlMixin
    FirebirdExpressionMixin,     # Before ExpressionMixin
    FirebirdDateTimeMixin,       # Before DateTimeMixin
    FirebirdDQLMixin,            # Before DQLMixin
    FirebirdCollationMixin,      # Before CollationMixin
    FirebirdJSONMixin,           # Before JSONMixin
    FirebirdIdentifierMixin,     # Before IdentifierMixin
    FirebirdNamespaceMixin,      # Before RelationSourceMixin; spells one level, refuses the rest
    FirebirdCTEMixin,            # Before CTEMixin
    FirebirdReturningMixin,
    FirebirdFilterClauseMixin,   # Before FilterClauseMixin
    FirebirdUpsertMixin,         # Before UpsertMixin
    FirebirdGroupingMixin,       # Before AdvancedGroupingMixin
    FirebirdArrayMixin,          # Before ArrayMixin
    FirebirdExplainMixin,        # Before ExplainMixin
    FirebirdGeneratedColumnMixin, # Before GeneratedColumnMixin
    FirebirdIdentityColumnMixin, # Before IdentityColumnMixin and AutoIncrementColumnMixin
    FirebirdFunctionMixin,       # Before FunctionMixin
    FirebirdTruncateMixin,       # Before TruncateMixin
    # Three refusal-only domains, each in the module that spells the domain it
    # answers: the array domain's refusal sits on FirebirdArrayMixin above,
    # beside its ``supports_array_type`` answer.
    FirebirdUnsupportedGraphMixin,             # Before GraphMixin
    FirebirdUnsupportedOrderedSetAggregationMixin,  # Before OrderedSetAggregationMixin
    FirebirdUnsupportedQualifyClauseMixin,     # Before QualifyClauseMixin
    # Concatenation is spelled with ``||`` on Firebird; the core formatter asks
    # this suggestion before choosing between the operator and a function name.
    # It has to be listed *before* ExpressionMixin, which carries the core
    # default: a base listed later never wins over one listed earlier.
    FirebirdStringConcatenationSuggestionMixin,  # Before ExpressionMixin
    # Core infrastructure mixins (shared by all modern backends)
    PredicateMixin,
    ExpressionMixin,
    DateTimeMixin,
    FirebirdLockingMixin,       # Before DQLMixin to override format_for_update_clause
    DQLMixin,
    FirebirdAlterTableModifierMixin,  # Before DDLColumnMixin to override format_*_action
    FirebirdConstraintMixin,  # Before DDLColumnMixin and ConstraintMixin for the pins
    # Firebird-specific overrides (before generic mixins to take precedence).
    # The three that answer a DDL *entry point* sit above DDLColumnMixin, which
    # defines format_column_definition of its own: listed below it, that core
    # method is reached first and Firebird's column formatting is never asked.
    # Position is the fix (expression-dialect 11.1) -- a bridge on this class
    # that forwards to the mixin would make the same answer reachable twice.
    FirebirdDMLOperationMixin,  # Must be before DMLMixin
    FirebirdTableMixin,         # Before DDLColumnMixin and before TableMixin
    FirebirdCommentMixin,       # Must be before TableMixin (supports_comment_on/format_comment_on_statement)
    ColumnAttributeMixin,       # Supplies format_column_attribute, which DDLColumnMixin calls
    DDLColumnMixin,
    UserDefinedTypeMixin,
    TransactionControlMixin,
    TableMixin,
    ConstraintMixin,
    FirebirdTriggerMixin,       # Must be before TriggerMixin
    TriggerMixin,
    FirebirdSequenceMixin,      # Must be before SequenceMixin
    SequenceMixin,
    FirebirdBlobMixin,
    # TRIM/LPAD/RPAD are nodes with default formatters, and Firebird spells all
    # three natively -- ``TRIM([where] [what] FROM str)`` where ``what`` is a
    # whole string repeated rather than a character set, and
    # ``LPAD``/``RPAD(str, endlen, padstr)`` (fblangref functions-string) -- so
    # the shared defaults are the answer here. Their formatters are declared on
    # FirebirdExpressionMixin, which precedes the shared expression mixin.
    # REPEAT is deliberately absent: Firebird has no such function
    # (live-verified 2026-10-09), so ``format_repeat_expression`` stays refused
    # on this backend rather than emitting SQL the server rejects.
    FirebirdIntrospectionMixin, # Must be before IntrospectionMixin
    FirebirdDomainMixin,
    FirebirdExceptionMixin,
    FirebirdRoutineMixin,       # Must be before FunctionMixin (format_create_function_statement)
    FirebirdPackageMixin,
    FirebirdExternalFunctionMixin,
    FirebirdRoleMixin,
    FirebirdUserMixin,
    FirebirdDatabaseMixin,
    # Value literals: ``format_literal`` is the one entry point (core
    # 239678e5 collapsed the twelve value nodes into Parameter),
    # and Firebird's tier-2 spellings -- the binary hex literal and the
    # bare quoted UUID text -- sit ahead of the base by this position.
    # INTERVAL stays refused: the base's explicit failure is the answer.
    FirebirdLiteralValueMixin,
    # Core feature mixins (no duplicates)
    DMLMixin,
    CollationMixin,
    CTEMixin,
    WindowFunctionMixin,
    JSONMixin,
    SetOperationMixin,
    UpsertMixin,
    ExplainMixin,
    JoinMixin,
    ILIKEMixin,

    ArrayMixin,
    LateralJoinMixin,
    MergeMixin,
    TemporalTableMixin,

    GraphMixin,
    # Before PartitionMixin: the backend block below comes later, so
    # format_partition_clause was never called and raised TypeError, and the
    # nine partition probes answered for the core.
    FirebirdPartitionMixin,
    PartitionMixin,
    TruncateMixin,
    SchemaMixin,
    IndexMixin,
    GeneratedColumnMixin,
    # The identity clause and the parameterless AUTO_INCREMENT marker are
    # separate mechanisms with separate protocols; Firebird declares the
    # identity formatter by inheriting IdentityColumnMixin and answers the
    # auto-increment marker through AutoIncrementColumnMixin's False gate. Neither
    # formats SQL the server rejects: the identity probes are measured and the
    # marker is refused by name.
    IdentityColumnMixin,
    AutoIncrementColumnMixin,
    ViewMixin,
    FunctionMixin,
    IntrospectionMixin,
    # Object naming, one mixin per object kind the dialect can spell, plus the
    # NamespaceMixin they all reach through.
    #
    # These still have to precede the core naming mixins for the same reason
    # FirebirdTableMixin re-binds format_drop_table_statement: C3 resolves to
    # whichever base comes first, so a backend mixin listed after the core
    # naming mixin loses and every object formats with core's answer.
    # NamespaceMixin precedes the core's RelationSourceMixin for the same
    # reason -- without it the three naming switches return None rather than
    # False, and the core's validate_namespace reads None as "no
    # qualification", which happens to be Firebird's answer but by accident
    # rather than by decision. A test asserts the resolution rather than trusting
    # it.
    #
    # Firebird declares no materialized view, foreign table, synonym or property
    # graph, so those formatters are absent and a statement holding one is
    # refused rather than silently formatted.
    TableObjectMixin,
    ViewObjectMixin,
    IndexObjectMixin,
    SequenceObjectMixin,
    TriggerObjectMixin,
    RoutineObjectMixin,
    TypeObjectMixin,
    DatabaseNameMixin,
    SchemaNameMixin,
    NamespaceMixin,
    # Last of the implementation mixins: the two suggestion mixins below
    # follow it. See the class comment for why SQLDialectBase cannot lead the
    # list.
    SQLDialectBase,
    # The create-table layout answer is assembled from this dialect's own
    # inline-index / table-comment probes, so it must see their real
    # implementations. It inherits no protocol: conformance is structural,
    # checked against the methods it defines.
    FirebirdCreateTableLayoutSuggestionMixin,
    # Firebird indexes are B-trees addressed without a USING clause; the answer
    # publishes the ASC/DESC ordering words its CREATE INDEX accepts.
    FirebirdIndexSuggestionMixin,
    # The column side of the type protocol, listed immediately after the DDL
    # side it is deliberately independent of: FirebirdTypeSupportMixin answers
    # which DataType a column is declared as, FirebirdColumnTypeMixin
    # answers which ColumnClass a field's value carries. They are composed
    # adjacently because that is the only relationship between them -- neither
    # reads the other -- and because the Firebird entries that answer None
    # (dict, the container family) are the reason the split matters here.
    FirebirdColumnTypeMixin,
    # The suggested storage declarations -- the DDL half of the same answer. It
    # has to precede FirebirdTypeSupportMixin: `suggest_data_types` is also
    # defined by the core DataTypeMixin that mixin inherits, and a base listed
    # later never wins over one listed earlier.
    FirebirdDataTypeSuggestionsMixin,
    FirebirdTypeSupportMixin,
):
    """Firebird dialect implementation that adapts to Firebird version.

    Firebird version-specific features:
    - Window functions (FB 3.0+)
    - CTE (FB 3.0+)
    - RETURNING (FB 3.0+)
    - IDENTITY columns (FB 3.0+)
    - BOOLEAN type (FB 3.0+)
    - Packages (FB 3.0+)
  - SKIP LOCKED (FB 4.0+)
    - OFFSET/FETCH (FB 3.0+)
    - DECFLOAT (FB 4.0+)
    - EXECUTE BLOCK (FB 2.5+)
    - ROWS syntax (FB 2.5+)

    Namespaces: **none**. Firebird has no ``CREATE SCHEMA``, relation names
    cannot be qualified, and the ``RDB$`` system tables are ordinary relations
    with a naming convention rather than a namespace. The naming switches
    ``supports_catalog_qualification()`` and
    ``supports_schema_qualification()`` therefore answer ``False``, which is
    what the core ``validate_namespace`` reads before spelling a name: a name
    carrying a namespace slot raises ``UnsupportedFeatureError`` rather than
    being formatted as a qualification Firebird's parser rejects. The same answer
    is available directly from ``validate_schema_name()`` and
    ``validate_catalog_name()`` under the names callers reach for, so a caller
    can ask before formatting rather than having to format to find out.
    See :mod:`..protocols.namespace` for the full argument.
    """

    #: This class aggregates the dialect's legacy switches; it answers no
    #: single capability question, so it is a container rather than a group.
    __capability_kind__ = "container"

    def __init__(self, version: Optional[Tuple[int, int, int]] = None):
        super().__init__()
        self._reserved_words = FIREBIRD_RESERVED_WORDS
        if version is not None:
            self.version = version

    # region Version-based feature detection

    def version_at_least(self, floor: Tuple[int, int, int]) -> bool:
        """Whether the server version reaches *floor*, without raising.

        Firebird's capability questions are answered from versions that can
        name only two components (``FirebirdDialect((4, 0))``), and a shorter
        tuple compares less than the longer one it is a prefix of. The floor
        and the version are therefore padded to three components first; an
        unknown version answers ``False``, because a capability nobody
        confirmed is not claimed.
        """
        version = _norm_version(self.version_or_none)
        return version is not None and version >= _norm_version(floor)

    def supports_transactional_ddl(self) -> bool:
        """Firebird DDL participates in transactions."""
        return True

    def validate_transactional_ddl_gate(self, expr: object) -> bool:
        """One check: Firebird's DDL participates in a transaction.

        The protocol pairs the switch with this one-check validator; the
        dialect answers both because it declares the switch itself rather
        than composing the shared transactional-DDL mixin.
        """
        if not self.supports_transactional_ddl():
            raise UnsupportedFeatureError(self.name, "transactional DDL")
        return True

    def supports_window_functions(self) -> bool:
        return self.version_at_least((3, 0, 0))

    def supports_window_frame_clause(self) -> bool:
        """Firebird 3 has window functions but no ROWS/RANGE frame clause."""
        return self.version_at_least((4, 0, 0))

    def supports_merge_statement(self) -> bool:
        """Firebird gained the MERGE statement in version 5.0.

        Earlier versions express the upsert with ``UPDATE OR INSERT ... MATCHING``,
        which is a separate statement (see ``supports_update_or_insert``).
        """
        return self.version_at_least((5, 0, 0))

    def supports_merge_do_nothing(self) -> bool:
        """False: Firebird's WHEN branches act; there is no DO NOTHING."""
        return False

    def supports_merge_when_not_matched_by_source(self) -> bool:
        """BY SOURCE arrived with the statement itself (Firebird 5.0)."""
        return self.supports_merge_statement()

    def supports_for_update_skip_locked(self) -> bool:
        return self.supports_skip_locked()

    def supports_skip_locked(self) -> bool:
        """SKIP LOCKED was introduced in Firebird 4.0; single source of
        truth for both this gate and FirebirdLockingMixin's formatting."""
        return self.version_at_least((4, 0, 0))

    def supports_lateral_join(self) -> bool:
        """Firebird 4.0 introduced joins with LATERAL derived tables."""
        return self.version_at_least((4, 0, 0))



    # endregion

    # region Firebird protocol implementations

    def supports_update_or_insert(self) -> bool:
        return True

    def supports_returning(self) -> bool:
        return True

    def supports_merge(self) -> bool:
        """Legacy total answer; the statement gate is the version-aware one."""
        return self.supports_merge_statement()

    def supports_execute_block(self) -> bool:
        return True

    def supports_for_update(self) -> bool:
        """C3 re-bind: DQLMixin precedes FirebirdLockingMixin in the base
        list, so its empty ``supports_for_update()`` stub would shadow the
        concrete FB3+ gate; delegate to the locking mixin explicitly."""
        return FirebirdLockingMixin.supports_for_update(self)

    def supports_snapshot_isolation(self) -> bool:
        return True

    def supports_table_stability(self) -> bool:
        return True

    def supports_wait_option(self) -> bool:
        return True

    def supports_lock_timeout(self) -> bool:
        return True

    # ``format_identifier`` needs no bridge: SQLDialectBase is listed last in
    # the bases, so FirebirdIdentifierMixin -- the one and only definition of
    # that primitive in this backend -- wins outright.

    def supports_explain_plan(self) -> bool:
        return FirebirdExplainMixin.supports_explain_plan(self)

    # DDLColumnMixin precedes FirebirdTableMixin in the MRO, so the column and
    # constraint formatters need a bridge; the Firebird versions carry
    # IDENTITY auto-increment and the Firebird-only constraint refusals.
    def supports_trigger_position(self) -> bool:
        return True

    def supports_returning_into(self) -> bool:
        """Firebird RETURNING yields a result set, not a bind-variable target.

        ``INSERT ... RETURNING ...`` returns the affected row(s) to the client
        as a result set. It has no ``RETURNING ... INTO`` form, so the
        ``INTO`` capability is honestly False; callers read the result rows
        instead of asking for bound outputs.
        """
        return False

    def supports_microsecond_timestamp(self) -> bool:
        # Firebird TIMESTAMP stores only 4 fractional digits (1/10000 s);
        # microseconds beyond that are lost on write.
        return False

    def validate_microsecond_timestamp_gate(self, expr: object) -> bool:
        """One check: Firebird keeps microsecond timestamp precision.

        It does not: ``TIMESTAMP`` keeps four fractional digits, so the
        protocol's one-check validator refuses the request by name.
        """
        if not self.supports_microsecond_timestamp():
            raise UnsupportedFeatureError(self.name, "microsecond timestamp")
        return True

    def supports_mon_tables(self) -> bool:
        return True

    def supports_list_function(self) -> bool:
        return True

    def supports_replace_function(self) -> bool:
        return True

    def supports_position_function(self) -> bool:
        return True

    def supports_char_length_function(self) -> bool:
        return True

    def supports_bit_functions(self) -> bool:
        return True

    def supports_date_time_functions(self) -> bool:
        return True

    def supports_string_functions(self) -> bool:
        return True

    def supports_gen_uid(self) -> bool:
        return True

    def supports_boolean_type(self) -> bool:
        return self.version_at_least((3, 0, 0))

    def supports_decfloat(self) -> bool:
        return self.version_at_least((4, 0, 0))

    def supports_rows_syntax(self) -> bool:
        return True

    def supports_offset_fetch(self) -> bool:
        return self.version_at_least((3, 0, 0))

    def supports_database_triggers(self) -> bool:
        return self.version_at_least((3, 0, 0))

    def supports_cte(self) -> bool:
        return self.version_at_least((3, 0, 0))

    # Set operations (SetOperationSupport). Firebird spells UNION / UNION ALL
    # with the SQL-standard keywords, and both operators predate Firebird --
    # they were supported in the InterBase lineage Firebird forked from, so
    # they exist in every Firebird release this backend can target and carry
    # no version gate. The inherited ``format_set_operation`` formats those
    # spellings as-is, so no formatter override is needed either.
    # INTERSECT / EXCEPT do not exist in Firebird: the request is still open
    # as tracker CORE808 (checked 2026-10-20), so both stay refused by name
    # (the core formats them only after the probe says yes). The testsuite
    # gates its intersect/except cases behind these probes, so answering
    # False also skips those cases instead of failing them.
    def supports_union(self) -> bool:
        """``UNION`` is available since the InterBase lineage Firebird forked
        from, hence in every Firebird version: no gate applies."""
        return True

    def supports_union_all(self) -> bool:
        """``UNION ALL`` arrived with ``UNION`` in the same lineage; Firebird
        keeps duplicate rows, which is what the keyword means."""
        return True

    def supports_intersect(self) -> bool:
        """Firebird has no ``INTERSECT`` operator -- tracker CORE808 was still
        open on 2026-10-20 -- so formatting one would only produce SQL the
        server rejects; the core refuses it by name instead."""
        return False

    def supports_except(self) -> bool:
        """Firebird has no ``EXCEPT`` operator -- tracker CORE808 was still
        open on 2026-10-20, same reasoning as ``supports_intersect``."""
        return False

    def supports_udf(self) -> bool:
        return True

    def supports_declare_external_function(self) -> bool:
        return True

    def supports_packages(self) -> bool:
        return self.version_at_least((3, 0, 0))

    def supports_create_package(self) -> bool:
        return self.version_at_least((3, 0, 0))

    def supports_create_package_body(self) -> bool:
        return self.version_at_least((3, 0, 0))

    def supports_global_temporary_table(self) -> bool:
        return True

    def supports_on_commit_delete_rows(self) -> bool:
        return True

    def supports_on_commit_preserve_rows(self) -> bool:
        return True

    def supports_monitoring(self) -> bool:
        return True



    def supports_autonomous_transaction(self) -> bool:
        return self.version_at_least((3, 0, 0))

    def supports_for_cursor(self) -> bool:
        return True

    def supports_as_cursor(self) -> bool:
        return self.version_at_least((3, 0, 0))

    def supports_collation(self) -> bool:
        return True

    def supports_character_set(self) -> bool:
        return True



    def supports_context_variables(self) -> bool:
        return True

    # endregion

    # region Unsupported feature formatting

    # region DDL Support

    def supports_create_table(self) -> bool:
        return True

    def supports_drop_table(self) -> bool:
        return True

    def supports_alter_table(self) -> bool:
        return True

    def supports_temporary_table(self) -> bool:
        return True

    def supports_if_not_exists_table(self) -> bool:
        return False

    def supports_if_exists_table(self) -> bool:
        return False



    def supports_rename_table(self) -> bool:
        """Firebird 5 has no table-rename clause.

        The ``ALTER TABLE`` syntax in the Firebird 5.0 Language Reference
        lists ADD / DROP / ALTER COLUMN / constraints / SQL SECURITY /
        publication only; the ``TO newname`` form renames a *column*, not a
        table.  ``RECREATE TABLE`` is the closest primitive, and it drops the
        old table, so a swap needs an explicit copy step.
        """
        return False

    def supports_rename_column(self) -> bool:
        return True

    def supports_drop_column(self) -> bool:
        return True

    def supports_alter_column_default(self) -> bool:
        """Firebird spells defaults ``ALTER COLUMN c SET/DROP DEFAULT``."""
        return True

    def supports_alter_column_nullability(self) -> bool:
        """Firebird spells nullability ``ALTER COLUMN c SET/DROP NOT NULL``."""
        return True


    def supports_table_tablespace(self) -> bool:
        return False

    def supports_create_index(self) -> bool:
        return True

    def supports_drop_index(self) -> bool:
        return True

    def supports_drop_index_on_table(self) -> bool:
        return False

    def supports_unique_index(self) -> bool:
        return True




    def supports_functional_index(self) -> bool:
        # Expression (computed) indexes need Firebird's ``COMPUTED BY`` syntax,
        # which is not implemented yet; declaring support would let the generic
        # formatter emit invalid SQL.
        return False








    # supports_generated_columns is provided by FirebirdGeneratedColumnMixin









    def supports_or_replace_view(self) -> bool:
        # Firebird has no ``CREATE OR REPLACE VIEW``. Firebird 4.0 added
        # ``CREATE OR ALTER VIEW``, which is a different statement: OR ALTER
        # also alters the columns and the definition of an existing view,
        # where OR REPLACE only replaces the definition. Substituting one for
        # the other behind a support switch would make the switch lie about
        # what runs, so it is declared False and
        # ``supports_create_or_replace_view()`` (which the generic formatter
        # actually gates on) refuses ``replace=True``.
        return False

    def supports_view_check_option(self) -> bool:
        # Firebird views are updatable unconditionally and the grammar has no
        # ``WITH [LOCAL|CASCADED] CHECK OPTION`` clause, so there is nothing
        # to format. Declaring support produced a clause the parser rejects.
        return False

    def supports_cascade_view(self) -> bool:
        # Firebird's DROP VIEW has no CASCADE clause.
        return False

    def supports_trigger(self) -> bool:
        return True

    def supports_create_trigger(self) -> bool:
        return True

    def supports_drop_trigger(self) -> bool:
        return True

    def supports_instead_of_trigger(self) -> bool:
        return True

    def supports_statement_trigger(self) -> bool:
        return False

    def supports_trigger_referencing(self) -> bool:
        return True

    def supports_trigger_when(self) -> bool:
        return True

    def supports_trigger_if_not_exists(self) -> bool:
        return False




    def supports_function(self) -> bool:
        return True

    def supports_create_function(self) -> bool:
        return True

    def supports_drop_function(self) -> bool:
        return True

    def supports_function_or_replace(self) -> bool:
        return True

    def supports_function_parameters(self) -> bool:
        return True

    # endregion

    # region ConstraintSupport
    #
    # Every constraint switch lives on FirebirdConstraintMixin
    # (rhosocial.activerecord.backend.impl.firebird.mixins.constraint), not
    # here.  It used to be declared inline in this region with bare ``return
    # True`` bodies; the values were right but carried no evidence, so a
    # measured correction had nowhere to live.  Each switch there states the
    # Firebird 5.0.4 SQLCODE or message it came from, which is what keeps a
    # moved core default from silently becoming Firebird's contract.
    #
    # endregion

    def supports_database_assigned_integer_column(self) -> bool:
        """Firebird assigns the value through its identity column.

        Delegates to :meth:`supports_identity_column`: the standard
        ``GENERATED ... AS IDENTITY`` clause exists from Firebird 3.0, while
        older versions have ``GEN_ID`` but not the clause this dialect formats.
        """
        return self.supports_identity_column()

    def validate_database_assigned_integer_column_gate(self, expr: object) -> bool:
        """One check: Firebird assigns the integer primary key.

        The protocol pairs the switch with this one-check validator; the
        dialect answers both because it declares the switch itself rather
        than composing the shared database-assigned-column mixin.
        """
        if not self.supports_database_assigned_integer_column():
            raise UnsupportedFeatureError(self.name, "database-assigned integer column")
        return True

    def format_column_nullable_constraint(self, expr: "ColumnNullableConstraint") -> Tuple[str, Tuple]:
        """Firebird has no explicit ``NULL`` column constraint (SQLCODE -104).

        A column is nullable by default, so the portable `` NULL`` the core
        DDL mixin emits for an explicitly nullable field is not just redundant
        here -- the Firebird parser rejects the bare ``NULL`` keyword in a
        column definition.  Drop the clause; the column stays nullable.
        """
        return "", ()
