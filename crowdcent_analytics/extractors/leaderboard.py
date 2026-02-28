"""
Leaderboard extractors.

Two strategies per view:
  - ScatterExtractor  — pulls all records from the embedded canvas `data-points`
                        attribute (no pagination; fastest route to the full dataset).
  - TableExtractor    — pulls records from the HTML table (includes rank,
                        submissions count and last-submission date).

Both honour BaseExtractor[T] so the service layer can swap them without
touching any other code.
"""

import json
import re
from html import unescape
from typing import Callable, Generic, List, Optional, TypeVar

from bs4 import BeautifulSoup, Tag

from ..models import SlotEntry, UserEntry
from .base import BaseExtractor

T = TypeVar("T")

_SCATTER_PATTERN = re.compile(r"data-points='(\[.*?\])'", re.DOTALL)


# ---------------------------------------------------------------------------
# Shared scatter extractor (generic — works for both Slot and User entries)
# ---------------------------------------------------------------------------

class ScatterExtractor(BaseExtractor[T], Generic[T]):
    """
    Extracts all records embedded in the scatter-chart `data-points` attribute.
    Supply a *converter* that maps a raw dict to your target type.
    The entire dataset lives in this attribute, so no pagination is needed.
    """

    def __init__(self, converter: Callable[[dict], T]) -> None:
        self._converter = converter

    def extract(self, html: str) -> List[T]:
        match = _SCATTER_PATTERN.search(html)
        if not match:
            return []
        records: list[dict] = json.loads(unescape(match.group(1)))
        return [self._converter(r) for r in records]


def _slot_from_scatter(raw: dict) -> SlotEntry:
    return SlotEntry(
        user=raw["user"],
        slot=raw["slot"],
        spearman_10d=raw["spearman_10d"],
        spearman_30d=raw["spearman_30d"],
        ndcg_40_10d=raw["ndcg@40_10d"],
        ndcg_40_30d=raw["ndcg@40_30d"],
        composite_percentile=raw["composite_percentile"],
    )


def _user_from_scatter(raw: dict) -> UserEntry:
    return UserEntry(
        user=raw["user"],
        spearman_10d=raw["spearman_10d"],
        spearman_30d=raw["spearman_30d"],
        ndcg_40_10d=raw["ndcg@40_10d"],
        ndcg_40_30d=raw["ndcg@40_30d"],
        composite_percentile=raw["composite_percentile"],
    )


# Ready-to-use factory instances
SlotsScatterExtractor: ScatterExtractor[SlotEntry] = ScatterExtractor(_slot_from_scatter)
UsersScatterExtractor: ScatterExtractor[UserEntry] = ScatterExtractor(_user_from_scatter)


# ---------------------------------------------------------------------------
# Shared table cell helpers
# ---------------------------------------------------------------------------

def _cell_rank(cell: Tag) -> Optional[int]:
    # Ranks 1-3 use <strong class="text-accent">N</strong>
    el = cell.find("strong")
    if el:
        try:
            return int(el.get_text(strip=True))
        except ValueError:
            return None
    # Tied-rank rows use <span class="meta-rank-indicator">—</span>
    if cell.find("span", class_="meta-rank-indicator"):
        return None
    # Ranks 4+ are plain text inside <td>
    try:
        return int(cell.get_text(strip=True))
    except ValueError:
        return None


def _cell_user(cell: Tag) -> Optional[str]:
    el = cell.find("a")
    text = (el or cell).get_text(strip=True).lstrip("@")
    return text or None


def _cell_slot(cell: Tag) -> Optional[int]:
    el = cell.find("span", class_="badge")
    try:
        return int((el or cell).get_text(strip=True))
    except ValueError:
        return None


def _cell_metric(cell: Tag) -> Optional[float]:
    pv = cell.find("span", class_="percentile-value")
    try:
        return float((pv or cell).get_text(strip=True))
    except ValueError:
        return None


def _cell_int(cell: Tag) -> Optional[int]:
    try:
        return int(cell.get_text(strip=True))
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Table extractor — slots view (columns: rank, user, slot, 4×metric, subs, date)
# ---------------------------------------------------------------------------

class SlotsTableExtractor(BaseExtractor[SlotEntry]):
    """
    Parses the HTML table in the slots leaderboard view.
    Captures rank, submissions count and last-submission date in addition
    to the core metrics.  Use with the paginating service method to get
    all pages.
    """

    def extract(self, html: str) -> List[SlotEntry]:
        soup = BeautifulSoup(html, "html.parser")
        rows = soup.select("table tbody tr")
        return [e for e in (_parse_slot_row(r) for r in rows) if e is not None]


def _parse_slot_row(row: Tag) -> Optional[SlotEntry]:
    cells = row.find_all("td")
    if len(cells) < 8:
        return None
    try:
        user = _cell_user(cells[1])
        slot = _cell_slot(cells[2])
        if user is None or slot is None:
            return None
        return SlotEntry(
            rank=_cell_rank(cells[0]),
            user=user,
            slot=slot,
            spearman_10d=_cell_metric(cells[3]) or 0.0,
            spearman_30d=_cell_metric(cells[4]) or 0.0,
            ndcg_40_10d=_cell_metric(cells[5]) or 0.0,
            ndcg_40_30d=_cell_metric(cells[6]) or 0.0,
            composite_percentile=_cell_metric(cells[7]) or 0.0,
            submissions=_cell_int(cells[8]) if len(cells) > 8 else None,
            last_date=cells[9].get_text(strip=True) if len(cells) > 9 else None,
        )
    except (ValueError, AttributeError, TypeError):
        return None


# ---------------------------------------------------------------------------
# Table extractor — users view (columns: rank, user, 4×metric, subs, date)
# ---------------------------------------------------------------------------

class UsersTableExtractor(BaseExtractor[UserEntry]):
    """
    Parses the HTML table in the users leaderboard view.
    No slot column; otherwise identical cell structure to the slots table.
    """

    def extract(self, html: str) -> List[UserEntry]:
        soup = BeautifulSoup(html, "html.parser")
        rows = soup.select("table tbody tr")
        return [e for e in (_parse_user_row(r) for r in rows) if e is not None]


def _parse_user_row(row: Tag) -> Optional[UserEntry]:
    cells = row.find_all("td")
    if len(cells) < 7:
        return None
    try:
        user = _cell_user(cells[1])
        if user is None:
            return None
        return UserEntry(
            rank=_cell_rank(cells[0]),
            user=user,
            spearman_10d=_cell_metric(cells[2]) or 0.0,
            spearman_30d=_cell_metric(cells[3]) or 0.0,
            ndcg_40_10d=_cell_metric(cells[4]) or 0.0,
            ndcg_40_30d=_cell_metric(cells[5]) or 0.0,
            composite_percentile=_cell_metric(cells[6]) or 0.0,
            submissions=_cell_int(cells[7]) if len(cells) > 7 else None,
            last_date=cells[8].get_text(strip=True) if len(cells) > 8 else None,
        )
    except (ValueError, AttributeError, TypeError):
        return None


# ---------------------------------------------------------------------------
# Pagination helper (shared by service layer)
# ---------------------------------------------------------------------------

def has_next_page(html: str, current_page: int) -> bool:
    """Return True if *html* contains a pagination link for page > current_page."""
    soup = BeautifulSoup(html, "html.parser")
    next_page = current_page + 1
    return bool(
        soup.find(attrs={"hx-get": re.compile(rf"page={next_page}")})
    )
