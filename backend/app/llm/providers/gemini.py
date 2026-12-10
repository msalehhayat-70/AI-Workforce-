"""Google Gemini (REST, generateContent). API key header mein jati hai, URL mein nahi (logs mein na aaye)."""
from app.llm.errors import LLMResponseError
from app.llm.providers.http import HttpPost, default_post, raise_for_status
from app.llm.models import LLMRequest, ProviderReply

BASE = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, *, timeout: float = 60.0, post: HttpPost = default_post) -> None:
        self._key, self._timeout, self._post = api_key, timeout, post

    def complete(self, request: LLMRequest, model: str) -> ProviderReply:
        body: dict = {
            "contents": [
                {"role": "user" if m.role == "user" else "model", "parts": [{"text": m.content}]} for m in request.messages
            ],
            "generationConfig": {"maxOutputTokens": request.max_tokens, "temperature": request.temperature},
        }
        if request.system:
            body["systemInstruction"] = {"parts": [{"text": request.system}]}
        result = self._post(
            f"{BASE}/models/{model}:generateContent",
            {"x-goog-api-key": self._key, "content-type": "application/json"},
            body,
            self._timeout,
        )
        raise_for_status(result, self.name)
        data = result.json
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts)
            usage = data["usageMetadata"]
            # Thinking models ke "thoughts" tokens output ki tarah bill hote hain
            out = int(usage.get("candidatesTokenCount", 0)) + int(usage.get("thoughtsTokenCount", 0))
            return ProviderReply(text, int(usage["promptTokenCount"]), out)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMResponseError("gemini: no usable content in response (blocked or empty?)") from exc
