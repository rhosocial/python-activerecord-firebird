# src/rhosocial/activerecord/backend/impl/firebird/cli/info.py
"""info subcommand - Display Firebird environment information.

info can optionally connect to a database for version introspection,
falling back to --version flag when no connection is available.
"""

import argparse
import inspect
import json
from typing import Any, Dict, List, Optional, Tuple

from rhosocial.activerecord.backend.dialect import capabilities as _cap
from rhosocial.activerecord.backend.dialect.capability_surface import (
    describe_dialect,
    render_support_lines,
)
from rhosocial.activerecord.backend.dialect.protocols import (
    WindowFunctionSupport,
    CTESupport,
    FilterClauseSupport,
    ReturningSupport,
    UpsertSupport,
    LateralJoinSupport,
    JoinSupport,
    JSONSupport,
    ExplainSupport,
    GraphSupport,
    SetOperationSupport,
    ViewObjectSupport,
    TableObjectSupport,
    TruncateSupport,
    GeneratedColumnSupport,
    TriggerObjectSupport,
    RoutineObjectSupport,
    AdvancedGroupingSupport,
    ArraySupport,
    ILIKESupport,
    IndexObjectSupport,
    LockingSupport,
    MergeSupport,
    OrderedSetAggregationSupport,
    QualifyClauseSupport,
    CreateSchemaSupport,
    DropSchemaSupport,
    SequenceObjectSupport,
    TemporalTableSupport,
)
from rhosocial.activerecord.backend.impl.firebird.protocols import (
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
)

from rhosocial.activerecord.logging.defaults import get_logger

from .connection import add_connection_args, add_version_arg, resolve_connection_config_from_args
from .output import INFO_OUTPUT_CHOICES, create_provider

logger = get_logger("rhosocial.activerecord.backend.firebird.cli.info")

# Groups that are specific to Firebird dialect
DIALECT_SPECIFIC_GROUPS = {"Firebird-specific"}

# Protocol family groups for display
PROTOCOL_FAMILY_GROUPS: Dict[str, list] = {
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
    "DDL - Schema & Index": [
        CreateSchemaSupport,
        DropSchemaSupport,
        IndexObjectSupport,
    ],
    "DDL - Sequence & Trigger": [
        SequenceObjectSupport,
        TriggerObjectSupport,
        RoutineObjectSupport,
    ],
    "String Matching": [ILIKESupport],
    "Firebird-specific": [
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
        # Namespaces: reported because the answer is a refusal, and "0 of 3
        # supported" is exactly the useful thing to see. FirebirdRowSourceSupport
        # is a rendering contract with no support switch, so it stays out of
        # this report rather than adding an empty row.
        FirebirdNamespaceSupport,
    ],
}

# All support switches take no arguments and return a bool, so there is no
# per-argument table to run.


def create_parser(subparsers):
    """Create the info subcommand parser."""
    parser = subparsers.add_parser(
        "info",
        help="Display Firebird environment information",
        epilog="""Examples:
  # Show info using default version (4.0.0)
  %(prog)s

  # Show info for a specific version
  %(prog)s --version 3.0.0

  # Show info from actual database connection
  %(prog)s --host localhost --database /path/to/test_db --user root --password secret

  # Output as JSON
  %(prog)s -o json

  # Detailed protocol support
  %(prog)s -vv
""",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # Output format (only table and json; info has nested output)
    parser.add_argument(
        "-o",
        "--output",
        choices=INFO_OUTPUT_CHOICES,
        default="table",
        help="Output format (default: table)",
    )

    # Connection arguments (optional; info can work without a database)
    add_connection_args(parser)

    # Version override
    add_version_arg(parser)

    # Verbosity
    parser.add_argument(
        "-v",
        "--verbose",
        action="count",
        default=0,
        help="Increase verbosity. -v for families, -vv for details.",
    )

    # Rich display options
    parser.add_argument(
        "--rich-ascii",
        action="store_true",
        help="Use ASCII characters for rich table borders.",
    )

    return parser


def handle(args):
    """Handle the info subcommand."""
    create_provider(args.output, ascii_borders=args.rich_ascii)

    # Track whether we're using actual database or defaults
    is_connected = False
    dialect = None
    version_display = None
    server_variables: Dict[str, Any] = {}
    server_source = "no live connection; server variables not queried"

    if getattr(args, "database", None):
        try:
            from rhosocial.activerecord.backend.impl.firebird.backend import FirebirdBackend

            config = resolve_connection_config_from_args(args)
            backend = FirebirdBackend(connection_config=config)
            backend.connect()
            backend.introspect_and_adapt()

            # Use the adapted dialect from backend
            dialect = backend.dialect
            version_tuple = backend.get_server_version()
            if version_tuple:
                version_display = f"{version_tuple[0]}.{version_tuple[1]}.{version_tuple[2]}"

            # Read server variables through the existing RDB$/MON$ status
            # introspector. No new queries are added here; the introspector
            # owns every question it asks of the monitoring tables.
            try:
                overview = backend.introspector.status.get_overview()
                for item in list(overview.configuration) + list(overview.performance):
                    server_variables[item.name] = item.value
                server_source = "RDB$/MON$ monitoring tables (live connection)"
            except Exception as exc:  # pragma: no cover - depends on a live server
                logger.warning("Could not read server variables: %s", exc)
                server_source = "RDB$/MON$ monitoring tables unavailable"

            is_connected = True

            backend.disconnect()
        except Exception as e:
            logger.warning("Could not connect to database for introspection: %s", e)
            logger.warning("Using default values for dialect information.")

    # Create default dialect if not connected
    if dialect is None:
        # Parse version from command line or use default
        actual_version = getattr(args, "version", None)
        if actual_version:
            version = parse_version(actual_version)
        else:
            version = (4, 0, 0)  # Default version
        from rhosocial.activerecord.backend.impl.firebird.dialect import FirebirdDialect

        dialect = FirebirdDialect(version=version)
        version_display = f"{version[0]}.{version[1]}.{version[2]}"

    if version_display is None:
        version_parts = dialect.version
        version_display = f"{version_parts[0]}.{version_parts[1]}.{version_parts[2]}"

    # Build the capability and suggestion reports through the shared core helper.
    capabilities = _cap.build_capability_report(
        dialect,
        family_groups=PROTOCOL_FAMILY_GROUPS,
        dialect_specific_groups=DIALECT_SPECIFIC_GROUPS,
        verbose=args.verbose,
    )

    # Unified structure for JSON output
    info = {
        "database": {
            "type": "firebird",
            "version": version_display,
            "version_tuple": list(dialect.version),
            "connected": is_connected,
        },
        "server": {
            "version": version_display,
            "variables": server_variables,
            "source": server_source,
            "connected": is_connected,
        },
        "features": {},
        "capabilities": capabilities,
        "suggestions": _cap.build_suggestion_report(dialect, args.verbose),
        # compatibility alias for one release cycle
        "protocols": capabilities,
        # Group-level answer from the shared renderer: which capability groups
        # this dialect answers and how far each sits from the shared vocabulary.
        #
        # Member detail is requested only at -vv: it repeats a class name per
        # member and dominates the payload, so a casual `-o json` should not
        # carry it, while -vv keeps the diagnostic view.
        "capability_surface": describe_dialect(
            dialect, include_member_detail=getattr(args, "verbose", 0) >= 2
        ),
    }

    if args.output == "json":
        print(json.dumps(info, indent=2))
    else:
        try:
            import rich  # noqa: F401
        except ImportError:
            print(json.dumps(info, indent=2))
            return
        # Use legacy structure for rich display
        info_legacy = {
            "firebird": info["database"],
            "protocols": info["protocols"],
            "capability_surface": info["capability_surface"],
            "suggestions": info["suggestions"],
        }
        _display_info_rich(info_legacy, args.verbose, version_display, is_connected)


# ---------------------------------------------------------------------------
# Internal helper functions
# ---------------------------------------------------------------------------


def get_protocol_support_methods(protocol_class: type) -> List[str]:
    """Get all support check methods from a protocol class.

    Supports both 'supports_*' and 'is_*_available' naming patterns.
    """
    methods = []
    for name, member in inspect.getmembers(protocol_class):
        is_supports = name.startswith("supports_")
        is_available = name.startswith("is_") and name.endswith("_available")
        if callable(member) and (is_supports or is_available):
            methods.append(name)
    return sorted(methods)


def check_protocol_support(dialect, protocol_class: type) -> Dict[str, Any]:
    """Check all support methods for a protocol against the dialect.

    A support switch takes no arguments and returns a bool; a method that
    requires an argument is not a support switch and is reported ``False``
    rather than guessed at.

    Returns:
        Dict with method names as keys and bool values.
    """
    results = {}
    methods = get_protocol_support_methods(protocol_class)
    for method_name in methods:
        if hasattr(dialect, method_name):
            try:
                method = getattr(dialect, method_name)
                # A support switch answers from the dialect alone. A required
                # parameter is a contract violation, not an argument to invent.
                sig = inspect.signature(method)
                params = [p for p in sig.parameters.values() if p.default == inspect.Parameter.empty]
                required_params = [p for p in params if p.name != "self"]

                if len(required_params) == 0:
                    results[method_name] = bool(method())
                else:
                    results[method_name] = False
            except Exception:
                results[method_name] = False
        else:
            results[method_name] = False
    return results


def parse_version(version_str: str) -> Tuple[int, int, int]:
    """Parse version string like '4.0.0' to tuple."""
    parts = version_str.split(".")
    major = int(parts[0]) if len(parts) > 0 else 0
    minor = int(parts[1]) if len(parts) > 1 else 0
    patch = int(parts[2]) if len(parts) > 2 else 0
    return (major, minor, patch)


def _calculate_protocol_stats(support_methods: Dict[str, Any]) -> Tuple[int, int]:
    """Calculate supported and total counts from support methods.

    Args:
        support_methods: Dict with method names as keys.
            For no-arg methods: bool value.
            For methods with parameters: dict with 'supported', 'total', 'args' keys.

    Returns:
        Tuple of (supported_count, total_count)
    """
    supported_count = 0
    total_count = 0
    for value in support_methods.values():
        if isinstance(value, dict):
            supported_count += value["supported"]
            total_count += value["total"]
        else:
            total_count += 1
            if value:
                supported_count += 1
    return supported_count, total_count


def _build_protocol_info(dialect, group_name: str, protocols: List[type], verbose: int) -> Dict[str, Dict[str, Any]]:
    """Build protocol support information for a single group.

    Args:
        dialect: FirebirdDialect instance to check against
        group_name: Name of the protocol group
        protocols: List of protocol classes in this group
        verbose: Verbosity level for output detail

    Returns:
        Dict mapping protocol names to their support statistics
    """
    group_info = {}
    for protocol in protocols:
        protocol_name = protocol.__name__
        support_methods = check_protocol_support(dialect, protocol)
        supported_count, total_count = _calculate_protocol_stats(support_methods)

        percentage = round(supported_count / total_count * 100, 1) if total_count > 0 else 0

        if verbose >= 2:
            group_info[protocol_name] = {
                "supported": supported_count,
                "total": total_count,
                "percentage": percentage,
                "methods": support_methods,
            }
        else:
            group_info[protocol_name] = {
                "supported": supported_count,
                "total": total_count,
                "percentage": percentage,
            }
    return group_info


def _get_status_style(pct: float) -> Tuple[str, str]:
    """Get color and symbol based on percentage."""
    if pct == 100:
        return "green", "[OK]"
    elif pct >= 50:
        return "yellow", "[~]"
    elif pct > 0:
        return "red", "[~]"
    else:
        return "red", "[X]"


def _format_method_display(method: str) -> str:
    """Format method name for display."""
    return method.replace("supports_", "").replace("_", " ").replace("is_", "").replace("_available", "")


def _display_method_details(console: Any, method: str, value: Any) -> None:
    """Display detailed method support information."""
    method_display = _format_method_display(method)

    if isinstance(value, dict):
        console.print(f"        [dim]{method_display}:[/dim]")
        for arg, supported in value.get("args", {}).items():
            m_status = "[green][OK][/green]" if supported else "[red][X][/red]"
            console.print(f"            {m_status} {arg}")
    else:
        m_status = "[green][OK][/green]" if value else "[red][X][/red]"
        console.print(f"        {m_status} {method_display}")


def _display_protocol_item(console: Any, protocol_name: str, stats: Dict[str, Any], verbose: int) -> None:
    """Display a single protocol's support information."""
    pct = stats["percentage"]
    color, symbol = _get_status_style(pct)

    bar_len = 20
    filled = int(pct / 100 * bar_len)
    progress_bar = "#" * filled + "-" * (bar_len - filled)

    sup = stats["supported"]
    tot = stats["total"]
    origin = stats.get("origin", "")
    origin_tag = f" [dim][{origin}][/dim]" if origin else ""
    console.print(
        f"    [{color}]{symbol}[/{color}] {protocol_name}{origin_tag}: "
        f"[{color}]{progress_bar}[/{color}] {pct:.0f}% ({sup}/{tot})"
    )

    if verbose >= 2 and "methods" in stats:
        for method, value in stats["methods"].items():
            _display_method_details(console, method, value)


def _display_protocol_group(console: Any, group_name: str, protocols: Dict[str, Any], verbose: int) -> None:
    """Display a protocol group's support information."""
    if group_name in DIALECT_SPECIFIC_GROUPS:
        console.print(f"\n  [bold underline]{group_name}:[/bold underline] [dim](dialect-specific)[/dim]")
    else:
        console.print(f"\n  [bold underline]{group_name}:[/bold underline]")

    for protocol_name, stats in protocols.items():
        _display_protocol_item(console, protocol_name, stats, verbose)


def _display_capability_surface(console: Any, surface: Optional[Dict[str, Any]], verbose: int) -> None:
    """Print the group-level capability report from the shared renderer.

    The layout is owned by ``render_support_lines``; this only feeds its plain
    lines through the console. Body lines are printed without markup so their
    column alignment survives.
    """
    lines = render_support_lines(surface or {}, verbose)
    if not lines:
        return

    console.print()
    for index, line in enumerate(lines):
        # Section headings carry no indent; the indented rows are aligned data.
        if index == 0 or not line.startswith(" "):
            console.print(line, style="bold", markup=False, highlight=False, soft_wrap=True)
        else:
            console.print(line, markup=False, highlight=False, soft_wrap=True)


def _display_info_rich(info: Dict, verbose: int, version_display: str, is_connected: bool = True):
    """Display info using rich console."""
    from rich.console import Console

    console = Console(force_terminal=True)

    console.print("\n[bold cyan]Firebird Environment Information[/bold cyan]\n")

    if is_connected:
        console.print(f"[bold]Firebird Version:[/bold] {version_display} [dim](from actual connection)[/dim]\n")
    else:
        console.print(
            f"[bold]Firebird Version:[/bold] {version_display} "
            "[yellow](default value - no database connection)[/yellow]\n"
        )

    label = "Detailed" if verbose >= 2 else "Family Overview"
    console.print(f"[bold green]Protocol Support ({label}):[/bold green]")

    for group_name, protocols in info["protocols"].items():
        _display_protocol_group(console, group_name, protocols, verbose)

    # Group-level capability view, after the protocol-family report.
    _display_capability_surface(console, info.get("capability_surface"), verbose)

    # Suggestion support (independent of capability support)
    suggestions = info.get("suggestions", {})
    if suggestions:
        console.print("\n[bold green]Suggestion Support:[/bold green]")
        for proto_name, entry in suggestions.items():
            supported = entry.get("supported", False)
            symbol = "[OK]" if supported else "[X]"
            color = "green" if supported else "red"
            console.print(f"    [{color}]{symbol}[/{color}] {proto_name}")

    console.print()
