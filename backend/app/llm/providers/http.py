"""Real providers ka HTTP hissa. Transport inject ho sakta hai, is liye tests mein internet nahi lagta."""
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from app.llm.errors import LLMAuthError, LLMRequestError, LLMResponseError, RetryableLLMError


@dataclass(frozen=True)
class HttpResult:
    status: int
    json: Any  # parsed body ya None agar JSON nahi tha
    headers: Mapping[str, str]  # keys lowercase


HttpPost = Callable[[str, Mapping[str, str], Any, float], HttpResult]


def default_post(url: str, headers: Mapping[str, str], body: Any, timeout: float) -> HttpResult:
    import httpx  # lazy: fake provider ya tests ko httpx ki zaroorat nahi

    try:
        r = httpx.post(url, headers=dict(headers), json=body, timeout=timeout)
    except httpx.TimeoutException as exc:
        raise RetryableLLMError("request timed out") from exc
    except httpx.TransportError as exc:
        raise RetryableLLMError(f"connection problem: {type(exc).__name__}") from exc
    try:
        data = r.json()
    except ValueError:
        data = None
    return HttpResult(r.status_code, data, {k.lower(): v for k, v in r.headers.items()})


def _retry_after(headers: Mapping[str, str]) -> float | None:
    raw = headers.get("retry-after")
    try:
        value = float(raw) if raw is not None else None
    except ValueError:
        return None  # HTTP-date format ko ignore: backoff use hoga
    return value if value is not None and value >= 0 else None


def provider_message(result: HttpResult) -> str:
    """Provider ke error body se chhota safe text (logs ke liye). Request body ya key kabhi shamil nahi."""
    data = result.json
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict) and isinstance(err.get("message"), str):
            return err["message"][:200]
    return f"HTTP {result.status}"


def raise_for_status(result: HttpResult, provider: str) -> None:
    s = result.status
    if 200 <= s < 300:
        return
    msg = f"{provider}: {provider_message(result)}"
    if s in (408, 429, 500, 502, 503, 504, 529):
        raise RetryableLLMError(msg, retry_after=_retry_after(result.headers))
    if s in (401, 403):
        raise LLMAuthError(msg)
    if 400 <= s < 500:
        raise LLMRequestError(msg)
    raise RetryableLLMError(msg)  # baqi 5xx
