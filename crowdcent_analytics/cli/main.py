"""
CLI entry-point built with Typer.

Commands
--------
  crowdcent slots   — per-slot leaderboard
  crowdcent users   — per-user leaderboard

Both commands share the same option set and output formats.
The UI layer only imports service + model types; it has no knowledge of
HTTP or HTML parsing internals.
"""

import csv
import json
import sys
from enum import Enum
from typing import Annotated, Optional

import typer
from rich.console import Console
from rich.table import Table

from ..http_client import RequestsHttpClient
from ..models import LeaderboardParams
from ..services.leaderboard import LeaderboardService

app = typer.Typer(
    name="crowdcent",
    help="Scrape and display CrowdCent leaderboard data.",
    no_args_is_help=True,
)
console = Console()
err_console = Console(stderr=True)

# ---------------------------------------------------------------------------
# Output format enum
# ---------------------------------------------------------------------------

class Format(str, Enum):
    table = "table"
    json = "json"
    csv = "csv"


# ---------------------------------------------------------------------------
# Shared option types (Annotated aliases keep command signatures concise)
# ---------------------------------------------------------------------------

ChallengeOpt = Annotated[
    str,
    typer.Option("--challenge", "-c", help="Challenge slug"),
]
DateFromOpt = Annotated[
    str,
    typer.Option("--date-from", help="Start date  YYYY-MM-DD  (default: all time)"),
]
DateToOpt = Annotated[
    str,
    typer.Option("--date-to", help="End date  YYYY-MM-DD  (default: today)"),
]
SortByOpt = Annotated[
    str,
    typer.Option("--sort-by", "-s", help="Field to sort by"),
]
AscOpt = Annotated[bool, typer.Option("--asc", help="Sort ascending")]
TopOpt = Annotated[Optional[int], typer.Option("--top", "-n", help="Show top N entries")]
UserFilterOpt = Annotated[
    Optional[str],
    typer.Option("--user", "-u", help="Filter to a single username"),
]
FullOpt = Annotated[
    bool,
    typer.Option(
        "--full",
        help="Fetch full table data (adds rank, submissions, last date). "
             "Makes multiple HTTP requests when the dataset spans several pages.",
    ),
]
FormatOpt = Annotated[Format, typer.Option("--format", "-f", help="Output format")]


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------

_METRIC_COLS = [
    ("spearman_10d",       "Spearman 10d"),
    ("spearman_30d",       "Spearman 30d"),
    ("ndcg_40_10d",        "NDCG@40 10d"),
    ("ndcg_40_30d",        "NDCG@40 30d"),
    ("composite_percentile", "Composite %ile"),
]


def _rich_table(entries: list, include_slot: bool, full: bool) -> None:
    t = Table(show_header=True, header_style="bold cyan", border_style="dim")

    if full:
        t.add_column("Rank", justify="right", style="bold")
    t.add_column("User", style="green")
    if include_slot:
        t.add_column("Slot", justify="center")
    for _, label in _METRIC_COLS:
        t.add_column(label, justify="right")
    if full:
        t.add_column("Submissions", justify="right")
        t.add_column("Last Date")

    for e in entries:
        row = []
        if full:
            row.append(str(e.rank) if e.rank is not None else "-")
        row.append(e.user)
        if include_slot:
            row.append(str(e.slot))
        for field, _ in _METRIC_COLS:
            val = getattr(e, field, None)
            row.append(f"{val:.4f}" if isinstance(val, float) else "-")
        if full:
            row.append(str(e.submissions) if e.submissions is not None else "-")
            row.append(e.last_date or "-")
        t.add_row(*row)

    console.print(t)


def _json_output(entries: list) -> None:
    print(json.dumps([e.to_dict() for e in entries], indent=2))


def _csv_output(entries: list) -> None:
    if not entries:
        return
    writer = csv.DictWriter(sys.stdout, fieldnames=entries[0].to_dict().keys())
    writer.writeheader()
    writer.writerows(e.to_dict() for e in entries)


def _sort(entries: list, sort_by: str, descending: bool) -> list:
    try:
        return sorted(entries, key=lambda e: getattr(e, sort_by) or 0, reverse=descending)
    except AttributeError:
        err_console.print(f"[yellow]Warning:[/yellow] unknown sort field '{sort_by}', ignoring.")
        return entries


def _make_service() -> LeaderboardService:
    return LeaderboardService(RequestsHttpClient())


def _render(entries: list, *, include_slot: bool, full: bool, fmt: Format) -> None:
    # Count goes to stderr so it never pollutes json/csv output
    err_console.print(f"[dim]{len(entries)} entries[/dim]")
    if fmt == Format.json:
        _json_output(entries)
    elif fmt == Format.csv:
        _csv_output(entries)
    else:
        _rich_table(entries, include_slot=include_slot, full=full)


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

@app.command()
def slots(
    challenge: ChallengeOpt = "hyperliquid-ranking",
    date_from: DateFromOpt = "",
    date_to: DateToOpt = "",
    sort_by: SortByOpt = "composite_percentile",
    asc: AscOpt = False,
    top: TopOpt = None,
    user: UserFilterOpt = None,
    full: FullOpt = False,
    fmt: FormatOpt = Format.table,
) -> None:
    """
    Per-slot leaderboard — one row per user/slot combination.

    By default uses the fast scatter-data source (all records, one request).
    Use --full to fetch the paginated HTML table which adds rank,
    submission count and last-submission date.
    """
    params = LeaderboardParams(
        challenge=challenge,
        date_from=date_from,
        date_to=date_to,
    )
    service = _make_service()

    with console.status("Fetching slots leaderboard…"):
        entries = (
            service.fetch_slots_table(params)
            if full
            else service.fetch_slots_scatter(params)
        )

    if user:
        entries = [e for e in entries if e.user.lower() == user.lower()]

    entries = _sort(entries, sort_by, descending=not asc)

    if top is not None:
        entries = entries[:top]

    _render(entries, include_slot=True, full=full, fmt=fmt)


@app.command()
def users(
    challenge: ChallengeOpt = "hyperliquid-ranking",
    date_from: DateFromOpt = "",
    date_to: DateToOpt = "",
    sort_by: SortByOpt = "composite_percentile",
    asc: AscOpt = False,
    top: TopOpt = None,
    user: UserFilterOpt = None,
    full: FullOpt = False,
    fmt: FormatOpt = Format.table,
) -> None:
    """
    Per-user leaderboard — one row per user, aggregated across all slots.

    Use --full to include rank, submission count and last-submission date.
    """
    params = LeaderboardParams(
        challenge=challenge,
        date_from=date_from,
        date_to=date_to,
    )
    service = _make_service()

    with console.status("Fetching users leaderboard…"):
        entries = (
            service.fetch_users_table(params)
            if full
            else service.fetch_users_scatter(params)
        )

    if user:
        entries = [e for e in entries if e.user.lower() == user.lower()]

    entries = _sort(entries, sort_by, descending=not asc)

    if top is not None:
        entries = entries[:top]

    _render(entries, include_slot=False, full=full, fmt=fmt)
