"""LLM settings ki jaanch:  python -m app.llm   (backend/ folder se). Database ki zaroorat nahi.
Asli provider par ek chhoti call jati hai (cent ka bhi bohat chhota hissa kharch)."""
import sys

from app.core.config import get_settings
from app.llm.check import MemoryStore, run_check
from app.llm.errors import LLMError, ProviderNotConfigured
from app.llm.factory import build_gateway


def main() -> int:
    s = get_settings()
    key = {"gemini": s.gemini_api_key, "anthropic": s.anthropic_api_key}.get(s.llm_provider)
    try:
        gateway = build_gateway(
            provider_name=s.llm_provider,
            model=s.llm_model,
            api_key=key.get_secret_value() if key else None,
            prices=s.llm_prices,
            store=MemoryStore(),
            timeout=s.llm_timeout_seconds,
            max_attempts=s.llm_max_attempts,
            backoff_base=s.llm_backoff_base_seconds,
        )
        print("OK  " + run_check(gateway))
        return 0
    except ProviderNotConfigured as exc:
        print(f"NOT CONFIGURED: {exc}")
    except LLMError as exc:
        print(f"FAILED: {type(exc).__name__}: {exc.user_message} ({exc})")
    return 1


if __name__ == "__main__":
    sys.exit(main())
