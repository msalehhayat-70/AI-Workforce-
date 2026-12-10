"""Anthropic Messages API (REST)."""
from app.llm.errors import LLMResponseError
from app.llm.providers.http import HttpPost, default_post, raise_for_status
from app.llm.models import LLMRequest, ProviderReply

URL = "https://api.anthropic.com/v1/messages"
VERSION = "2023-06-01"


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str, *, timeout: float = 60.0, post: HttpPost = default_post) -> None:
        self._key, self._timeout, self._post = api_key, timeout, post

    def complete(self, request: LLMRequest, model: str) -> ProviderReply:
        body: dict = {
            "model": model,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
        }
        if request.system:
            body["system"] = request.system
        result = self._post(
            URL,
            {"x-api-key": self._key, "anthropic-version": VERSION, "content-type": "application/json"},
            body,
            self._timeout,
        )
        raise_for_status(result, self.name)
        data = result.json
        try:
            text = "".join(b["text"] for b in data["content"] if b.get("type") == "text")
            usage = data["usage"]
            return ProviderReply(text, int(usage["input_tokens"]), int(usage["output_tokens"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise LLMResponseError("anthropic: unexpected response shape") from exc
