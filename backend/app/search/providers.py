"""Search providers: `fake` (offline, koi network nahi) aur `tavily` (asli web search)."""
import re
from typing import Protocol
from urllib.parse import urlsplit

from app.search.errors import SearchError, SearchNotConfigured, SearchRetryable
from app.search.http import HttpPost, HttpResult, default_post
from app.search.models import SearchResult

PROVIDERS = ("fake", "tavily")
MAX_CONTENT_CHARS = 4000  # ek source ka itna text rakhte hain (kam tokens, aur ek bade page se prompt nahi bhartha)


class SearchProvider(Protocol):
    name: str

    def search(self, query: str, max_results: int) -> list[SearchResult]: ...


def is_http_url(url: str) -> bool:
    """Sirf http/https. `javascript:`, `data:`, `file:` jaise schemes sources mein kabhi nahi aate."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname) and not parts.username and not parts.password


def _clean(text: object, limit: int) -> str:
    return re.sub(r"\s+", " ", text).strip()[:limit] if isinstance(text, str) else ""


class FakeSearch:
    """Offline namoona data. `.invalid` domain (RFC 2606) kabhi asli website nahi hota. Output "simulated" likha jata hai."""

    name = "fake"

    def search(self, query: str, max_results: int) -> list[SearchResult]:
        topic = _clean(query, 80) or "the topic"
        pool = [
            SearchResult(f"Overview of {topic}", "https://overview.example.invalid/a", f"This is offline sample text about {topic}. It is not real search data."),
            SearchResult(f"{topic}: key facts", "https://facts.example.invalid/b", f"Sample key facts about {topic}. Replace the fake search provider to get real sources."),
            SearchResult(f"{topic}: latest news", "https://news.example.invalid/c", f"Sample news summary about {topic}. This text is generated offline."),
        ]
        return pool[: max(0, max_results)]


class TavilySearch:
    """https://docs.tavily.com/documentation/api-reference/endpoint/search : POST /search, Bearer key.
    Page ka text Tavily ke server par nikalta hai (`include_raw_content`), hamara server arbitrary URLs par request nahi bhejta."""

    name = "tavily"
    URL = "https://api.tavily.com/search"

    def __init__(self, api_key: str, *, timeout: float = 20.0, post: HttpPost = default_post) -> None:
        self._key = api_key
        self._timeout = timeout
        self._post = post

    def search(self, query: str, max_results: int) -> list[SearchResult]:
        body = {"query": query[:400], "max_results": max(1, min(max_results, 20)), "search_depth": "basic", "include_raw_content": "text"}
        result = self._post(self.URL, {"Authorization": f"Bearer {self._key}", "Content-Type": "application/json"}, body, self._timeout)
        self._raise_for_status(result)
        data = result.json
        if not isinstance(data, dict) or not isinstance(data.get("results"), list):
            raise SearchError("The search service sent an unexpected reply.")
        out: list[SearchResult] = []
        for item in data["results"]:
            if not isinstance(item, dict):
                continue
            url = item.get("url")
            if not isinstance(url, str) or not is_http_url(url):
                continue
            content = _clean(item.get("raw_content"), MAX_CONTENT_CHARS) or _clean(item.get("content"), MAX_CONTENT_CHARS)
            if not content:
                continue
            out.append(SearchResult(_clean(item.get("title"), 200) or url, url, content))
        return out

    @staticmethod
    def _raise_for_status(r: HttpResult) -> None:
        s = r.status
        if 200 <= s < 300:
            return
        if s == 401:
            raise SearchError("The search service rejected the API key. Check AIW_TAVILY_API_KEY.")
        if s in (432, 433):
            raise SearchError("The search service usage limit was reached.")
        if s in (408, 429) or s >= 500:
            retry = None
            try:
                retry = float(r.headers.get("retry-after", "")) if s == 429 else None
            except ValueError:
                retry = None
            raise SearchRetryable("The search service is busy.", retry_after=retry if retry is not None and retry >= 0 else None)
        raise SearchError("The search request was rejected.")


def build_search(name: str, *, api_key: str | None, timeout: float, post: HttpPost = default_post) -> SearchProvider:
    if name == "fake":
        return FakeSearch()
    if name == "tavily":
        if not api_key:
            raise SearchNotConfigured("tavily needs an API key: set AIW_TAVILY_API_KEY in backend/.env")
        return TavilySearch(api_key, timeout=timeout, post=post)
    raise SearchNotConfigured(f"unknown search provider {name!r}; use one of {', '.join(PROVIDERS)} (AIW_SEARCH_PROVIDER)")
