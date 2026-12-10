"""Gemini/Anthropic ka request banana aur jawab parhna, nakli HTTP transport ke saath (internet nahi lagta)."""
import pytest

from app.llm.errors import (
    BudgetExceeded,
    LLMAuthError,
    LLMRequestError,
    LLMResponseError,
    ProviderNotConfigured,
    RetryableLLMError,
)
from app.llm.factory import build_gateway, build_provider
from app.llm.models import LLMRequest, Message
from app.llm.providers.anthropic import AnthropicProvider
from app.llm.providers.gemini import GeminiProvider
from app.llm.providers.http import HttpResult


class Spy:
    def __init__(self, result):
        self.result, self.calls = result, []

    def __call__(self, url, headers, body, timeout):
        self.calls.append((url, dict(headers), body, timeout))
        return self.result


REQ = LLMRequest(
    messages=(Message("user", "Hi"), Message("assistant", "Hello"), Message("user", "Summarise")),
    system="You are concise.",
    max_tokens=300,
    temperature=0.1,
)


def test_gemini_request_shape_and_key_in_header_not_url():
    spy = Spy(HttpResult(200, {"candidates": [{"content": {"parts": [{"text": "A"}, {"text": "B"}]}}],
                               "usageMetadata": {"promptTokenCount": 11, "candidatesTokenCount": 5, "thoughtsTokenCount": 3}}, {}))
    r = GeminiProvider("SECRET", timeout=12, post=spy).complete(REQ, "gemini-x")
    url, headers, body, timeout = spy.calls[0]
    assert url.endswith("/models/gemini-x:generateContent") and "SECRET" not in url
    assert headers["x-goog-api-key"] == "SECRET" and timeout == 12
    assert body["systemInstruction"]["parts"][0]["text"] == "You are concise."
    assert [c["role"] for c in body["contents"]] == ["user", "model", "user"]  # assistant -> model
    assert body["generationConfig"] == {"maxOutputTokens": 300, "temperature": 0.1}
    assert (r.text, r.input_tokens, r.output_tokens) == ("AB", 11, 8)  # thinking tokens output mein gine gaye


def test_gemini_blocked_or_empty_response_is_an_error():
    for data in ({"promptFeedback": {"blockReason": "SAFETY"}}, {"candidates": []}, None):
        with pytest.raises(LLMResponseError):
            GeminiProvider("k", post=Spy(HttpResult(200, data, {}))).complete(REQ, "m")


def test_anthropic_request_shape_and_response():
    spy = Spy(HttpResult(200, {"content": [{"type": "text", "text": "Hello"}, {"type": "tool_use"}, {"type": "text", "text": "!"}],
                               "usage": {"input_tokens": 20, "output_tokens": 4}}, {}))
    r = AnthropicProvider("SECRET", post=spy).complete(REQ, "claude-x")
    url, headers, body, _ = spy.calls[0]
    assert url == "https://api.anthropic.com/v1/messages"
    assert headers["x-api-key"] == "SECRET" and headers["anthropic-version"] == "2023-06-01"
    assert body["model"] == "claude-x" and body["system"] == "You are concise." and body["max_tokens"] == 300
    assert [m["role"] for m in body["messages"]] == ["user", "assistant", "user"]
    assert (r.text, r.input_tokens, r.output_tokens) == ("Hello!", 20, 4)


def test_anthropic_malformed_response():
    with pytest.raises(LLMResponseError):
        AnthropicProvider("k", post=Spy(HttpResult(200, {"oops": 1}, {}))).complete(REQ, "m")


@pytest.mark.parametrize("status", [408, 429, 500, 502, 503, 504, 529])
def test_retryable_statuses(status):
    res = HttpResult(status, {"error": {"message": "slow down"}}, {"retry-after": "4"})
    for prov in (GeminiProvider("k", post=Spy(res)), AnthropicProvider("k", post=Spy(res))):
        with pytest.raises(RetryableLLMError) as e:
            prov.complete(REQ, "m")
        assert e.value.retry_after == 4.0 and "slow down" in str(e.value)


def test_retry_after_date_format_is_ignored():
    res = HttpResult(429, None, {"retry-after": "Wed, 21 Oct 2026 07:28:00 GMT"})
    with pytest.raises(RetryableLLMError) as e:
        GeminiProvider("k", post=Spy(res)).complete(REQ, "m")
    assert e.value.retry_after is None


@pytest.mark.parametrize("status,exc", [(401, LLMAuthError), (403, LLMAuthError), (400, LLMRequestError), (404, LLMRequestError)])
def test_permanent_statuses(status, exc):
    with pytest.raises(exc):
        AnthropicProvider("k", post=Spy(HttpResult(status, {"error": {"message": "nope"}}, {}))).complete(REQ, "m")


def test_error_messages_never_contain_the_api_key_or_prompt():
    res = HttpResult(400, {"error": {"message": "bad"}}, {})
    with pytest.raises(LLMRequestError) as e:
        AnthropicProvider("TOPSECRET", post=Spy(res)).complete(REQ, "m")
    assert "TOPSECRET" not in str(e.value) and "Summarise" not in str(e.value)


def test_user_messages_are_safe_text():
    for exc in (LLMAuthError("x"), LLMRequestError("x"), RetryableLLMError("x"), LLMResponseError("x"), ProviderNotConfigured("x")):
        assert "x" != exc.user_message and "http" not in exc.user_message.lower()


class _Store:
    def budget_and_spent(self, t):
        return 1, 0

    def record(self, u):
        pass


def test_factory_fake_needs_nothing():
    g = build_gateway(provider_name="fake", model="", api_key=None, prices={}, store=_Store())
    assert g.default_model == "fake-1" and g.provider.name == "fake"


def test_factory_real_provider_needs_key_model_and_price():
    base = dict(provider_name="gemini", model="gem-x", api_key="k", prices={"gem-x": [0.25, 1.5]}, store=_Store())
    assert build_gateway(**base).provider.name == "gemini"
    with pytest.raises(ProviderNotConfigured, match="AIW_GEMINI_API_KEY"):
        build_gateway(**{**base, "api_key": None})
    with pytest.raises(ProviderNotConfigured, match="AIW_LLM_MODEL"):
        build_gateway(**{**base, "model": ""})
    with pytest.raises(ProviderNotConfigured, match="no price for model"):
        build_gateway(**{**base, "prices": {}})  # unpriced model = budget guard bekaar, is liye start hi nahi
    with pytest.raises(ProviderNotConfigured, match="unknown provider"):
        build_provider("openai", api_key="k", timeout=1)


def test_end_to_end_gateway_with_real_provider_shape_retries_then_logs_cost():
    from app.llm.models import UsageRecord

    class Store(_Store):
        records: list[UsageRecord] = []

        def record(self, u):
            self.records.append(u)

    store = Store()
    results = iter([HttpResult(429, None, {"retry-after": "0"}),
                    HttpResult(200, {"content": [{"type": "text", "text": "done"}], "usage": {"input_tokens": 1000, "output_tokens": 1000}}, {})])
    g = build_gateway(provider_name="anthropic", model="c", api_key="k", prices={"c": [1, 2]}, store=store,
                      post=lambda *a: next(results))
    g._sleep = lambda s: None
    r = g.complete(LLMRequest.user("hello"), task_id="t")
    assert r.text == "done" and str(r.cost_usd) == "0.003000" and len(store.records) == 1
