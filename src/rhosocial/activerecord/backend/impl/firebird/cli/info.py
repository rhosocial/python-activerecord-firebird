# src/rhosocial/activerecord/backend/impl/firebird/cli/info.py
"""info subcommand -- Firebird's adapter over the shared info command.

The shared command (``rhosocial.activerecord.backend.cli.info``) owns the
section vocabulary, the rendering, the JSON envelope and the exit codes. This
module supplies only what is Firebird's own: the connection flags, the backend
factory, the capability protocol families, the vendor protocols and the
``--version`` flag.
"""

from rhosocial.activerecord.backend.cli import info as info_cli
from rhosocial.activerecord.backend.dialect.protocols import (
    AdvancedGroupingSupport,
    ArraySupport,
    CreateSchemaSupport,
    CTESupport,
    DropSchemaSupport,
    ExplainSupport,
    FilterClauseSupport,
    GeneratedColumnSupport,
    GraphSupport,
    ILIKESupport,
    IndexObjectSupport,
    JoinSupport,
    JSONSupport,
    LateralJoinSupport,
    LockingSupport,
    MergeSupport,
    OrderedSetAggregationSupport,
    QualifyClauseSupport,
    ReturningSupport,
    RoutineObjectSupport,
    SequenceObjectSupport,
    SetOperationSupport,
    TableObjectSupport,
    TemporalTableSupport,
    TriggerObjectSupport,
    TruncateSupport,
    UpsertSupport,
    ViewObjectSupport,
    WindowFunctionSupport,
)
from rhosocial.activerecord.backend.impl.firebird.protocols import (
    FirebirdBlobSupport,
    FirebirdBooleanSupport,
    FirebirdCollationSupport,
    FirebirdContextVariableSupport,
    FirebirdCTESupport,
    FirebirdCursorSupport,
    FirebirdDMLOperationSupport,
    FirebirdDecFloatSupport,
    FirebirdExceptionSupport,
    FirebirdExecuteBlockSupport,
    FirebirdExplainSupport,
    FirebirdFullTextSearchSupport,
    FirebirdFunctionSupport,
    FirebirdGeneratorSupport,
    FirebirdGlobalMappingSupport,
    FirebirdLockingSupport,
    FirebirdMonitoringSupport,
    FirebirdNamespaceSupport,
    FirebirdPackageSupport,
    FirebirdPaginationSupport,
    FirebirdReturningSupport,
    FirebirdRoleSupport,
    FirebirdTableSupport,
    FirebirdTransactionSupport,
    FirebirdTriggerSupport,
    FirebirdUDFSupport,
    FirebirdWindowFunctionSupport,
)
from rhosocial.activerecord.logging.defaults import get_logger

from .connection import (
    add_connection_args,
    add_version_arg,
    resolve_connection_config_from_args,
)

logger = get_logger("rhosocial.activerecord.backend.firebird.cli.info")

#: Core capability families Firebird reports, in display order. The
#: Firebird-only protocols are not here: they are the vendor family, which the
#: shared command appends as ``Firebird-specific``.
PROTOCOL_FAMILY_GROUPS = {
    "Query Features": [
        WindowFunctionSupport,
        CTESupport,
        FilterClauseSupport,
        SetOperationSupport,
        AdvancedGroupingSupport,
    ],
    "JOIN Support": [JoinSupport, LateralJoinSupport],
    "Data Types": [JSONSupport, ArraySupport],
    "DML Features": [
        ReturningSupport,
        UpsertSupport,
        MergeSupport,
        OrderedSetAggregationSupport,
    ],
    "Transaction & Locking": [LockingSupport, TemporalTableSupport],
    "Query Analysis": [ExplainSupport, GraphSupport, QualifyClauseSupport],
    # The *ObjectSupport rows are naming contracts, not support switches:
    # they exist so the report says how a name is spelled, and their support
    # percentage is the namespace answer (0 of 3 on Firebird, which has no
    # namespace above the database file) rather than a DDL capability.
    "DDL - Table": [TableObjectSupport, TruncateSupport, GeneratedColumnSupport],
    "DDL - View": [ViewObjectSupport],
    "DDL - Schema & Index": [CreateSchemaSupport, DropSchemaSupport, IndexObjectSupport],
    "DDL - Sequence & Trigger": [
        SequenceObjectSupport,
        TriggerObjectSupport,
        RoutineObjectSupport,
    ],
    "String Matching": [ILIKESupport],
}

#: Firebird's own capability protocols, reported as the vendor family.
#: Namespaces are reported because the answer is a refusal, and "0 of 3
#: supported" is exactly the useful thing to see. FirebirdRowSourceSupport is a
#: rendering contract with no support switch, so it stays out rather than
#: adding an empty row.
VENDOR_PROTOCOLS = [
    FirebirdGeneratorSupport,
    FirebirdBlobSupport,
    FirebirdTransactionSupport,
    FirebirdTableSupport,
    FirebirdTriggerSupport,
    FirebirdReturningSupport,
    FirebirdExecuteBlockSupport,
    FirebirdExplainSupport,
    FirebirdFunctionSupport,
    FirebirdBooleanSupport,
    FirebirdDecFloatSupport,
    FirebirdPaginationSupport,
    FirebirdWindowFunctionSupport,
    FirebirdCTESupport,
    FirebirdFullTextSearchSupport,
    FirebirdUDFSupport,
    FirebirdPackageSupport,
    FirebirdGlobalMappingSupport,
    FirebirdMonitoringSupport,
    FirebirdRoleSupport,
    FirebirdCursorSupport,
    FirebirdCollationSupport,
    FirebirdExceptionSupport,
    FirebirdContextVariableSupport,
    FirebirdLockingSupport,
    FirebirdDMLOperationSupport,
    FirebirdNamespaceSupport,
]

#: The version an offline report describes when neither a server nor
#: ``--version`` names one -- the same default the command had before it was
#: shared.
DEFAULT_VERSION = (4, 0, 0)


def _version_tuple(text):
    """Parse ``--version`` into a three-part tuple for the constructed dialect.

    The shared command parses the same text for the version section; this one
    seeds the dialect so the capability sections answer for the requested
    version instead of the default.
    """
    parts = []
    for part in str(text).split(".")[:3]:
        try:
            parts.append(int(part))
        except ValueError:
            parts.append(0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


class FirebirdInfoCliAdapter:
    """Firebird's answers to the shared info command's adapter questions."""

    def add_connection_args(self, parser):
        add_connection_args(parser)

    def open_backend(self, args):
        from rhosocial.activerecord.backend.impl.firebird.backend import (
            FirebirdBackend,
        )

        backend = FirebirdBackend(connection_config=resolve_connection_config_from_args(args))
        dialect = backend.dialect
        if dialect.version_or_none is None:
            # No server has answered yet. The shared command reports the
            # version section from the dialect when no live probe succeeds,
            # and the capability sections gate on it, so an offline run needs
            # a version to name: the requested simulation or the old default.
            requested = getattr(args, "version", None)
            dialect.version = _version_tuple(requested) if requested else DEFAULT_VERSION
        return backend

    def protocol_families(self):
        return PROTOCOL_FAMILY_GROUPS

    def vendor_protocols(self):
        return VENDOR_PROTOCOLS

    def version_arg(self, parser):
        add_version_arg(parser)


ADAPTER = FirebirdInfoCliAdapter()


def create_parser(subparsers):
    """Register the ``info`` subcommand."""
    return info_cli.register(subparsers, ADAPTER)


def handle(args):
    """Handle the ``info`` subcommand."""
    return info_cli.run(args, ADAPTER)


__all__ = [
    "ADAPTER",
    "DEFAULT_VERSION",
    "PROTOCOL_FAMILY_GROUPS",
    "VENDOR_PROTOCOLS",
    "create_parser",
    "handle",
]
