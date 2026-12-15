"""Search providers ke tests: fake aur Tavily (nakli HTTP transport, internet nahi)."""
import pytest

from app.search.errors import SearchError, SearchNotConfigured, SearchRetryable
from app.search.http import HttpResult
from app.search.providers import FakeSearch, TavilySearch, build_search, is_http_url


def tav(result, calls=None):
    def post(url, headers, body, timeout):
        if calls is not None:
            calls.append((url, dict(headers), body, timeout))
        if isinstance(result, Exception):
            raise result
        return result

    return TavilySearch("tvly-SECRET", post=post)


def ok(results):
    return HttpResult(200, {"results": results}, {})


def test_fake_search_is_offline_and_uses_reserved_domains():
    r = FakeSearch().search("solar panels", 5)
    assert 1 <= len(r) <= 3 and all(".invalid/" in x.url for x in r)
    assert FakeSearch().search("x", 0) == [] and len(FakeSearch().search("x", 2)) == 2


def test_tavily_request_shape_and_auth_header():
    calls = []
    tav(ok([]), calls).search("best solar panels 2026", 5)
    url, headers, body, _ = calls[0]
    assert url == "https://api.tavily.com/search" and headers["Authorization"] == "Bearer tvly-SECRET"
    assert body["query"] == "best solar panels 2026" and body["max_results"] == 5 and body["include_raw_content"] == "text"


def test_tavily_max_results_is_clamped_and_query_truncated():
    calls = []
    tav(ok([]), calls).search("q" * 1000, 99)
    assert calls[0][2]["max_results"] == 20 and len(calls[0][2]["query"]) == 400
    tav(ok([]), calls).search("q", 0)
    assert calls[1][2]["max_results"] == 1


def test_tavily_parses_results_prefers_raw_content_and_cleans_text():
    r = tav(ok([
        {"title": " A  title ", "url": "https://a.example/x", "content": "short", "raw_content": "Long   page\n\ntext here"},
        {"title": "B", "url": "https://b.example/y", "content": "only snippet"},
    ])).search("q", 5)
    assert [(x.title, x.url, x.content) for x in r] == [("A title", "https://a.example/x", "Long page text here"), ("B", "https://b.example/y", "only snippet")]


def test_tavily_drops_unsafe_and_empty_results():
    r = tav(ok([
        {"title": "js", "url": "javascript:alert(1)", "content": "x"},
        {"title": "file", "url": "file:///etc/passwd", "content": "x"},
        {"title": "data", "url": "data:text/html,hi", "content": "x"},
        {"title": "creds", "url": "https://user:pw@a.example/", "content": "x"},
        {"title": "empty", "url": "https://c.example/", "content": "  "},
        {"title": "notstr", "url": 5, "content": "x"},
        "junk",
        {"title": "good", "url": "http://d.example/", "content": "fine"},
    ])).search("q", 5)
    assert [x.url for x in r] == ["http://d.example/"]


def test_tavily_content_is_capped():
    r = tav(ok([{"title": "t", "url": "https://a.example/", "raw_content": "word " * 5000}])).search("q", 1)
    assert len(r[0].content) == 4000


@pytest.mark.parametrize("status,exc,text", [
    (401, SearchError, "API key"), (432, SearchError, "usage limit"), (433, SearchError, "usage limit"),
    (400, SearchError, "rejected"), (429, SearchRetryable, "busy"), (500, SearchRetryable, "busy"), (503, SearchRetryable, "busy"),
])
def test_tavily_http_errors_map_to_safe_messages(status, exc, text):
    with pytest.raises(exc) as e:
        tav(HttpResult(status, {"detail": "tvly-SECRET leaked?"}, {})).search("q", 3)
    assert text in e.value.user_message and "SECRET" not in e.value.user_message
    assert isinstance(e.value, SearchRetryable) == (exc is SearchRetryable)


def test_tavily_429_carries_retry_after():
    with pytest.raises(SearchRetryable) as e:
        tav(HttpResult(429, None, {"retry-after": "7"})).search("q", 3)
    assert e.value.retry_after == 7.0
    with pytest.raises(SearchRetryable) as e2:
        tav(HttpResult(429, None, {"retry-after": "Wed, 21 Oct"})).search("q", 3)
    assert e2.value.retry_after is None


def test_tavily_unexpected_reply_shapes():
    for bad in (None, [], {"results": "no"}, {"nothing": 1}):
        with pytest.raises(SearchError, match="unexpected"):
            tav(HttpResult(200, bad, {})).search("q", 3)


def test_transport_errors_propagate_as_retryable():
    with pytest.raises(SearchRetryable):
        tav(SearchRetryable("The search service timed out.")).search("q", 3)


def test_build_search_validates_configuration():
    assert build_search("fake", api_key=None, timeout=1).name == "fake"
    assert build_search("tavily", api_key="k", timeout=1).name == "tavily"
    with pytest.raises(SearchNotConfigured, match="AIW_TAVILY_API_KEY"):
        build_search("tavily", api_key=None, timeout=1)
    with pytest.raises(SearchNotConfigured, match="AIW_SEARCH_PROVIDER"):
        build_search("bing", api_key="k", timeout=1)


@pytest.mark.parametrize("url,expected", [
    ("https://a.example/p?q=1", True), ("http://a.example", True), ("ftp://a.example", False), ("javascript:alert(1)", False),
    ("//a.example", False), ("https://", False), ("https://u:p@a.example", False), ("", False), ("https://[bad", False),
])
def test_is_http_url(url, expected):
    assert is_http_url(url) is expected
