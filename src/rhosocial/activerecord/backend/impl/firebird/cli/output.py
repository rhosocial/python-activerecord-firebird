# src/rhosocial/activerecord/backend/impl/firebird/cli/output.py
"""CLI output formatting utilities."""

from typing import Any, Dict, List, Optional, Protocol, runtime_checkable


@runtime_checkable
class ModelDump(Protocol):
    """An object that serialises itself to a mapping (Pydantic's shape).

    The CLI serialisers accept any such object -- a Pydantic model, a
    dataclass with a ``model_dump`` method, a test double -- so the structural
    type is the declared contract rather than a concrete base class.
    """

    def model_dump(self, **kwargs: Any) -> Any: ...


def format_table(rows: List[Dict[str, Any]], columns: Optional[List[str]] = None) -> str:
    """Format query results as a text table.

    Args:
        rows: List of row dicts
        columns: Column names (auto-detected if None)

    Returns:
        Formatted table string
    """
    if not rows:
        return "(no rows)"

    if columns is None:
        columns = list(rows[0].keys())

    col_widths = {col: len(str(col)) for col in columns}
    for row in rows:
        for col in columns:
            val = str(row.get(col, ""))
            col_widths[col] = max(col_widths[col], len(val))

    sep = "+" + "+".join("-" * (col_widths[c] + 2) for c in columns) + "+"
    header = "|" + "|".join(f" {c:<{col_widths[c]}} " for c in columns) + "|"

    lines = [sep, header, sep]
    for row in rows:
        line = "|" + "|".join(f" {str(row.get(c, '')):<{col_widths[c]}} " for c in columns) + "|"
        lines.append(line)
    lines.append(sep)

    return "\n".join(lines)


def format_json(expr: List[Dict[str, Any]]) -> str:
    """Format query results as JSON."""
    import json
    return json.dumps(expr, indent=2, default=str)


def format_csv(expr: List[Dict[str, Any]]) -> str:
    """Format query results as CSV."""
    if not expr:
        return ""

    columns = list(expr[0].keys())
    lines = [",".join(f'"{c}"' for c in columns)]

    for row in expr:
        values = [str(row.get(c, "")).replace('"', '""') for c in columns]
        lines.append(",".join(f'"{v}"' for v in values))

    return "\n".join(lines)


#: The output formats the introspect, query and status subcommands offer.
#:
#: The provider factory below is what makes them available: a format listed
#: here must map to a provider, and a provider nobody is offered is unreachable.
#: Defining the list once, beside the factory that has to be able to produce
#: every member, is what keeps "offered" and "producible" from drifting apart.
OUTPUT_CHOICES = ["table", "json", "csv", "tsv"]


#: Whether the optional ``rich`` dependency can provide the table formatter.
#:
#: Probing once, at import time, gives the tests and the factory the same
#: answer: "table" means the rich table when this is true and JSON when it is
#: false, so a test that asserts printed content has to know which run it is
#: in rather than discover it from the output.
try:
    from rhosocial.activerecord.backend.output_rich import RichOutputProvider

    RICH_AVAILABLE = True
except ImportError:  # rich is optional; the CLI falls back to JSON without it.
    RichOutputProvider = None
    RICH_AVAILABLE = False


def create_provider(output_format: str, ascii_borders: bool = False):
    """Factory function to get the correct output provider."""
    from rhosocial.activerecord.backend.output import (
        JsonOutputProvider, CsvOutputProvider, TsvOutputProvider
    )

    if output_format == "table" and not RICH_AVAILABLE:
        output_format = "json"

    if output_format == "table" and RICH_AVAILABLE:
        from rich.console import Console
        return RichOutputProvider(console=Console(), ascii_borders=ascii_borders)
    if output_format == "json":
        return JsonOutputProvider()
    if output_format == "csv":
        return CsvOutputProvider()
    if output_format == "tsv":
        return TsvOutputProvider()

    return JsonOutputProvider()