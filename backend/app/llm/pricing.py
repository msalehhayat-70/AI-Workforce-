"""Cost ka hisaab. Prices USD per 1 million tokens, `(input, output)`.

Koi real price yahan hard-code nahi: prices badalte rehte hain, is liye .env (`AIW_LLM_PRICES`) se aate hain.
Sirf nakli "fake-1" model muft hai. Unpriced model ka cost chupke se 0 nahi hota: gateway shuru hi nahi hota (factory check)."""
from collections.abc import Mapping
from decimal import ROUND_UP, Decimal

PER_MILLION = Decimal(1_000_000)
MICRO = Decimal("0.000001")  # llm_usage.cost_usd numeric(12,6)

BUILTIN_PRICES: dict[str, tuple[float, float]] = {"fake-1": (0.0, 0.0)}


class PriceTable:
    def __init__(self, prices: Mapping[str, tuple[float, float] | list[float]] | None = None) -> None:
        merged: dict[str, tuple[float, float] | list[float]] = {**BUILTIN_PRICES, **(prices or {})}
        self._prices: dict[str, tuple[Decimal, Decimal]] = {}
        for model, pair in merged.items():
            if len(pair) != 2 or any(float(p) < 0 for p in pair):
                raise ValueError(f"price for {model!r} must be [input, output] USD per million tokens, not negative")
            self._prices[model] = (Decimal(str(pair[0])), Decimal(str(pair[1])))

    def has(self, model: str) -> bool:
        return model in self._prices

    def cost(self, model: str, input_tokens: int, output_tokens: int) -> Decimal:
        """Upar ki taraf round (6 decimals): chhoti call kabhi 0 nahi dikhti, budget kabhi kam nahi ginta."""
        if model not in self._prices:
            raise KeyError(f"no price configured for model {model!r}")
        p_in, p_out = self._prices[model]
        raw = (Decimal(input_tokens) * p_in + Decimal(output_tokens) * p_out) / PER_MILLION
        return raw.quantize(MICRO, rounding=ROUND_UP)
