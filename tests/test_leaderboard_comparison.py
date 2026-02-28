"""
End-to-end comparison test: verify that our scraper produces values
identical to what the browser renders on the live CrowdCent leaderboard.

Strategy
--------
Two session-scoped fixtures each collect data once:

  scraped_entries   — calls LeaderboardService (our HTTP + HTML parser)
  browser_entries   — drives a real Chromium browser via Playwright

Parametrised tests then compare every field for each lingster slot.
"""

import math
import pytest
from playwright.sync_api import Browser, Page

from crowdcent_analytics.http_client import RequestsHttpClient
from crowdcent_analytics.models import LeaderboardParams
from crowdcent_analytics.services.leaderboard import LeaderboardService

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

LEADERBOARD_URL = (
    "https://crowdcent.com/leaderboard/"
    "?challenge=hyperliquid-ranking"
    "&view=slots"
    "&date_from=2025-06-05"
    "&date_to=2026-01-26"
)
TARGET_USER = "lingster"
PARAMS = LeaderboardParams(
    challenge="hyperliquid-ranking",
    date_from="2025-06-05",
    date_to="2026-01-26",
)
TOLERANCE = 1e-4   # acceptable float rounding difference


# ---------------------------------------------------------------------------
# JavaScript helper injected into the browser
# ---------------------------------------------------------------------------

_EXTRACT_JS = """
(username) => {
    function getRank(cell) {
        const strong = cell.querySelector('strong');
        if (strong) {
            const n = parseInt(strong.textContent.trim());
            return isNaN(n) ? null : n;
        }
        if (cell.querySelector('.meta-rank-indicator')) return null;
        const n = parseInt(cell.textContent.trim());
        return isNaN(n) ? null : n;
    }
    function getMetric(cell) {
        const el = cell.querySelector('.percentile-value');
        return el ? parseFloat(el.textContent.trim()) : null;
    }

    return [...document.querySelectorAll('table tbody tr')]
        .filter(row => {
            const a = row.querySelector('td a');
            return a && a.textContent.trim().replace('@', '') === username;
        })
        .map(row => {
            const cells = row.querySelectorAll('td');
            return {
                rank:                 getRank(cells[0]),
                slot:                 parseInt(cells[2].querySelector('.badge').textContent.trim()),
                spearman_10d:         getMetric(cells[3]),
                spearman_30d:         getMetric(cells[4]),
                ndcg_40_10d:          getMetric(cells[5]),
                ndcg_40_30d:          getMetric(cells[6]),
                composite_percentile: getMetric(cells[7]),
                submissions:          parseInt(cells[8]?.textContent.trim()) || null,
                last_date:            cells[9]?.textContent.trim() || null,
            };
        });
}
"""


# ---------------------------------------------------------------------------
# Session-scoped fixtures (data fetched once per test run)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def scraped_entries() -> dict[int, object]:
    """Fetch all lingster slot entries via our LeaderboardService."""
    service = LeaderboardService(RequestsHttpClient())
    all_entries = service.fetch_slots_table(PARAMS)
    return {e.slot: e for e in all_entries if e.user == TARGET_USER}


@pytest.fixture(scope="session")
def browser_entries(browser: Browser) -> dict[int, dict]:
    """
    Navigate the live page with a real browser and extract lingster rows.
    Handles pagination automatically (lingster slot 1 is on page 2).
    """
    page = browser.new_page()
    try:
        page.goto(LEADERBOARD_URL)
        page.wait_for_selector("table tbody tr")

        rows: list[dict] = page.evaluate(_EXTRACT_JS, TARGET_USER)

        # Navigate to page 2 if the pagination link is present.
        # HTMX swaps the table asynchronously; wait for networkidle so the
        # DOM update is complete before we re-evaluate.
        next_btn = page.locator("[hx-get*='page=2']").first
        if next_btn.count() > 0:
            next_btn.scroll_into_view_if_needed()
            next_btn.click()
            page.wait_for_load_state("networkidle")
            rows += page.evaluate(_EXTRACT_JS, TARGET_USER)

        return {r["slot"]: r for r in rows}
    finally:
        page.close()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def approx_equal(a: float | None, b: float | None) -> bool:
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    return math.isclose(a, b, abs_tol=TOLERANCE)


ALL_SLOTS = [1, 2, 3, 4, 5]


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestLingsterStatsMatchWebpage:
    """Each field for each lingster slot is asserted independently."""

    @pytest.mark.parametrize("slot", ALL_SLOTS)
    def test_slot_present_in_both_sources(self, slot, scraped_entries, browser_entries):
        assert slot in browser_entries, f"Slot {slot} not found on webpage"
        assert slot in scraped_entries, f"Slot {slot} not found in scraper output"

    @pytest.mark.parametrize("slot", ALL_SLOTS)
    def test_rank(self, slot, scraped_entries, browser_entries):
        b, s = browser_entries[slot], scraped_entries[slot]
        assert b["rank"] == s.rank, (
            f"Slot {slot} rank mismatch: browser={b['rank']} scraper={s.rank}"
        )

    @pytest.mark.parametrize("slot", ALL_SLOTS)
    def test_spearman_10d(self, slot, scraped_entries, browser_entries):
        b, s = browser_entries[slot], scraped_entries[slot]
        assert approx_equal(b["spearman_10d"], s.spearman_10d), (
            f"Slot {slot} spearman_10d: browser={b['spearman_10d']} scraper={s.spearman_10d}"
        )

    @pytest.mark.parametrize("slot", ALL_SLOTS)
    def test_spearman_30d(self, slot, scraped_entries, browser_entries):
        b, s = browser_entries[slot], scraped_entries[slot]
        assert approx_equal(b["spearman_30d"], s.spearman_30d), (
            f"Slot {slot} spearman_30d: browser={b['spearman_30d']} scraper={s.spearman_30d}"
        )

    @pytest.mark.parametrize("slot", ALL_SLOTS)
    def test_ndcg_40_10d(self, slot, scraped_entries, browser_entries):
        b, s = browser_entries[slot], scraped_entries[slot]
        assert approx_equal(b["ndcg_40_10d"], s.ndcg_40_10d), (
            f"Slot {slot} ndcg_40_10d: browser={b['ndcg_40_10d']} scraper={s.ndcg_40_10d}"
        )

    @pytest.mark.parametrize("slot", ALL_SLOTS)
    def test_ndcg_40_30d(self, slot, scraped_entries, browser_entries):
        b, s = browser_entries[slot], scraped_entries[slot]
        assert approx_equal(b["ndcg_40_30d"], s.ndcg_40_30d), (
            f"Slot {slot} ndcg_40_30d: browser={b['ndcg_40_30d']} scraper={s.ndcg_40_30d}"
        )

    @pytest.mark.parametrize("slot", ALL_SLOTS)
    def test_composite_percentile(self, slot, scraped_entries, browser_entries):
        b, s = browser_entries[slot], scraped_entries[slot]
        assert approx_equal(b["composite_percentile"], s.composite_percentile), (
            f"Slot {slot} composite_percentile: "
            f"browser={b['composite_percentile']} scraper={s.composite_percentile}"
        )

    @pytest.mark.parametrize("slot", ALL_SLOTS)
    def test_submissions(self, slot, scraped_entries, browser_entries):
        b, s = browser_entries[slot], scraped_entries[slot]
        assert b["submissions"] == s.submissions, (
            f"Slot {slot} submissions: browser={b['submissions']} scraper={s.submissions}"
        )

    @pytest.mark.parametrize("slot", ALL_SLOTS)
    def test_last_date(self, slot, scraped_entries, browser_entries):
        b, s = browser_entries[slot], scraped_entries[slot]
        assert b["last_date"] == s.last_date, (
            f"Slot {slot} last_date: browser={b['last_date']} scraper={s.last_date}"
        )
