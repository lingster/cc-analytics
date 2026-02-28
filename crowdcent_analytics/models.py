from dataclasses import dataclass, asdict
from typing import Optional


@dataclass
class SlotEntry:
    """Performance metrics for a single user/slot combination."""
    user: str
    slot: int
    spearman_10d: float
    spearman_30d: float
    ndcg_40_10d: float
    ndcg_40_30d: float
    composite_percentile: float
    rank: Optional[int] = None
    submissions: Optional[int] = None
    last_date: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class UserEntry:
    """Aggregated performance metrics per user (across all slots)."""
    user: str
    spearman_10d: float
    spearman_30d: float
    ndcg_40_10d: float
    ndcg_40_30d: float
    composite_percentile: float
    rank: Optional[int] = None
    submissions: Optional[int] = None
    last_date: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class LeaderboardParams:
    """Parameters for a leaderboard page request."""
    challenge: str = "hyperliquid-ranking"
    view: str = "slots"
    date_from: str = ""
    date_to: str = ""
    sort_by: str = ""
    sort_order: str = "desc"

    def to_query_params(self) -> dict:
        params: dict = {"challenge": self.challenge, "view": self.view}
        if self.date_from:
            params["date_from"] = self.date_from
        if self.date_to:
            params["date_to"] = self.date_to
        if self.sort_by:
            params["sort_by"] = self.sort_by
            params["sort_order"] = self.sort_order
        return params
