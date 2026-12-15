"""Search providers ka HTTP hissa. Transport inject ho sakta hai, is liye tests mein internet nahi lagta."""
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from app.search.errors import SearchRetryable


@dataclass(frozen=True)
class HttpResult:
    status: int
    json: Any
    headers: Mapping[str, str]  # keys lowercase


HttpPost = Callable[[str, Mapping[str, str], Any, float], HttpResult]


def default_post(url: str, headers: Mapping[str, str], body: Any, timeout: float) -> HttpResult:
    import httpx  # lazy: fake provider ya tests ko httpx ki zaroorat nahi

    try:
        r = httpx.post(url, headers=dict(headers), json=body, timeout=timeout, follow_redirects=False)
    except httpx.TimeoutException as exc:
        raise SearchRetryable("The search service timed out.") from exc
    except httpx.TransportError as exc:
        raise SearchRetryable("The search service could not be reached.") from exc
    try:
        data = r.json()
    except ValueError:
        data = None
    return HttpResult(r.status_code, data, {k.lower(): v for k, v in r.headers.items()})
