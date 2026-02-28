from abc import ABC, abstractmethod
from typing import Optional

import requests

BASE_URL = "https://crowdcent.com/leaderboard/"

_DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


class HttpClient(ABC):
    """Abstract HTTP client — depend on this, not on a concrete implementation."""

    @abstractmethod
    def get(
        self,
        url: str,
        params: Optional[dict] = None,
        headers: Optional[dict] = None,
    ) -> str:
        """Fetch *url* and return the response body as text."""
        ...


class RequestsHttpClient(HttpClient):
    """Concrete HTTP client backed by the *requests* library."""

    def __init__(self, timeout: int = 30) -> None:
        self._session = requests.Session()
        self._session.headers.update(_DEFAULT_HEADERS)
        self._timeout = timeout

    def get(
        self,
        url: str,
        params: Optional[dict] = None,
        headers: Optional[dict] = None,
    ) -> str:
        response = self._session.get(
            url,
            params=params,
            headers=headers or {},
            timeout=self._timeout,
        )
        response.raise_for_status()
        return response.text
