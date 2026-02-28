"""
LeaderboardService — the only place that knows about URLs, pagination and
which extractor to call.  It depends only on abstractions (HttpClient,
BaseExtractor) so every piece is independently testable and replaceable.
"""

from typing import List

from ..extractors.leaderboard import (
    SlotsScatterExtractor,
    UsersScatterExtractor,
    SlotsTableExtractor,
    UsersTableExtractor,
    has_next_page,
)
from ..http_client import HttpClient, BASE_URL
from ..models import LeaderboardParams, SlotEntry, UserEntry

# HTMX headers instruct the server to return a partial HTML fragment
# (just the table + pagination) instead of the full page.
_HTMX_HEADERS = {
    "HX-Request": "true",
    "HX-Target": "leaderboard-table-and-pagination",
}


class LeaderboardService:
    """
    Orchestrates fetching and extraction for CrowdCent leaderboard pages.

    Two fetch strategies per view:
      * ``fetch_*_scatter``  — single request; all records; no rank/subs/date.
      * ``fetch_*_table``    — paginates automatically; full record including
                               rank, submission count and last-submission date.
    """

    def __init__(self, http_client: HttpClient) -> None:
        self._client = http_client

    # ------------------------------------------------------------------
    # Slots view
    # ------------------------------------------------------------------

    def fetch_slots_scatter(self, params: LeaderboardParams) -> List[SlotEntry]:
        """All slot entries via the embedded scatter-chart data (one request)."""
        params = _with_view(params, "slots")
        html = self._client.get(BASE_URL, params=params.to_query_params())
        return SlotsScatterExtractor.extract(html)

    def fetch_slots_table(self, params: LeaderboardParams) -> List[SlotEntry]:
        """All slot entries via the HTML table, auto-paginating for full data."""
        params = _with_view(params, "slots")
        return self._paginate(params, SlotsTableExtractor())

    # ------------------------------------------------------------------
    # Users view
    # ------------------------------------------------------------------

    def fetch_users_scatter(self, params: LeaderboardParams) -> List[UserEntry]:
        """All user entries via the embedded scatter-chart data (one request)."""
        params = _with_view(params, "users")
        html = self._client.get(BASE_URL, params=params.to_query_params())
        return UsersScatterExtractor.extract(html)

    def fetch_users_table(self, params: LeaderboardParams) -> List[UserEntry]:
        """All user entries via the HTML table, auto-paginating for full data."""
        params = _with_view(params, "users")
        return self._paginate(params, UsersTableExtractor())

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _paginate(self, params: LeaderboardParams, extractor) -> list:
        """
        Fetch page 1 as a full document, then subsequent pages as HTMX
        partial responses, stopping when no next-page link is found.
        """
        entries = []
        page = 1
        while True:
            query = {**params.to_query_params(), "page": page}
            headers = _HTMX_HEADERS if page > 1 else {}
            html = self._client.get(BASE_URL, params=query, headers=headers)
            page_entries = extractor.extract(html)
            if not page_entries:
                break
            entries.extend(page_entries)
            if not has_next_page(html, page):
                break
            page += 1
        return entries


def _with_view(params: LeaderboardParams, view: str) -> LeaderboardParams:
    """Return a copy of *params* with the view field forced to *view*."""
    from dataclasses import replace
    return replace(params, view=view)
