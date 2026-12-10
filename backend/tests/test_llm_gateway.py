"""LLM gateway ke tests: retry, budget, usage, cost. Fake provider aur in-memory store, is liye database/network nahi."""
from decimal import Decimal

import pytest

from app.llm.errors import BudgetExceeded, LLMAuthError, LLMRequestError, RetryableLLMError
from app.llm.gateway import LLMGateway
from app.llm.models import LLMRequest, ProviderReply
from app.llm.pricing import PriceTable
from app.llm.providers.fake import FakeProvider

PRICES = PriceTable({"m": (1.0, 2.0)})  # $1 / $2 per million tokens
REQ = LLMRequest.user("Summarise the pricing of three competitors.")


class MemStore:
    def __init__(self, budget="0.50", spent="0", fail_record=False):
        self.budget, self.spent, self.records, self.fail_record = Decimal(budget), Decimal(spent), [], fail_record

    def budget_and_spent(self, task_id):
        return self.budget, self.spent

    def record(self, usage):
        if self.fail_record:
            raise RuntimeError("db down")
        self.records.append(usage)
        self.spent += usage.cost_usd


def gw(provider, store=None, **kw):
    sleeps: list[float] = []
    g = LLMGateway(
        provider, store or MemStore(), PRICES, default_model="m", sleep=sleeps.append, rand=lambda: 1.0, **kw
    )
    return g, sleeps


def reply(i=1000, o=500):
    return ProviderReply("ok", i, o)


def test_success_records_usage_with_exact_cost():
    store = MemStore()
    g, _ = gw(FakeProvider([reply(1000, 500)]), store)
    r = g.complete(REQ, task_id="t1", step_id="s1")
    assert r.text == "ok" and r.model == "m" and r.provider == "fake"
    assert r.cost_usd == Decimal("0.002000")  # 1000*1/1e6 + 500*2/1e6
    (u,) = store.records
    assert (u.task_id, u.step_id, u.input_tokens, u.output_tokens, u.cost_usd) == ("t1", "s1", 1000, 500, Decimal("0.002000"))


def test_cost_rounds_up_so_tiny_calls_are_never_free():
    assert PRICES.cost("m", 1, 0) == Decimal("0.000001")
    assert PRICES.cost("m", 0, 0) == Decimal("0.000000")
    x = PriceTable({"x": (0.25, 1.5)})
    assert x.cost("x", 1234, 567) == Decimal("0.001159")  # bilkul 1159/1e6: round ki zaroorat nahi
    assert x.cost("x", 1235, 567) == Decimal("0.001160")  # 0.00115925 -> upar round


def test_unknown_model_has_no_price_and_raises():
    assert PRICES.has("fake-1") and not PRICES.has("nope")
    with pytest.raises(KeyError):
        PRICES.cost("nope", 1, 1)


def test_negative_or_malformed_price_rejected():
    with pytest.raises(ValueError):
        PriceTable({"x": (-1, 1)})
    with pytest.raises(ValueError):
        PriceTable({"x": [1]})


def test_retryable_errors_are_retried_with_exponential_backoff_then_succeed():
    store = MemStore()
    p = FakeProvider([RetryableLLMError("429"), RetryableLLMError("503"), reply()])
    g, sleeps = gw(p, store, max_attempts=3, backoff_base=1.0)
    assert g.complete(REQ, task_id="t").text == "ok"
    assert len(p.calls) == 3 and sleeps == [1.0, 2.0]  # rand=1.0 -> jitter factor 1.0
    assert len(store.records) == 1  # sirf kamyab call record hui


def test_gives_up_after_max_attempts_and_records_nothing():
    store = MemStore()
    p = FakeProvider([RetryableLLMError("a"), RetryableLLMError("b"), RetryableLLMError("c")])
    g, sleeps = gw(p, store, max_attempts=3)
    with pytest.raises(RetryableLLMError):
        g.complete(REQ, task_id="t")
    assert len(p.calls) == 3 and len(sleeps) == 2 and store.records == []


def test_retry_after_from_provider_is_honoured_and_capped():
    p = FakeProvider([RetryableLLMError("429", retry_after=7), RetryableLLMError("429", retry_after=9999), reply()])
    g, sleeps = gw(p, max_attempts=3)
    g.max_delay = 30.0
    g.complete(REQ, task_id="t")
    assert sleeps == [7, 30.0]


def test_backoff_has_jitter_and_is_capped():
    g, _ = gw(FakeProvider(), backoff_base=1.0)
    g._rand = lambda: 0.0
    assert g._delay(1, None) == 0.5 and g._delay(3, None) == 2.0  # 0.5x jitter
    g._rand = lambda: 1.0
    assert g._delay(20, None) == 30.0  # cap


@pytest.mark.parametrize("err", [LLMAuthError("401"), LLMRequestError("400")])
def test_non_retryable_errors_fail_immediately(err):
    p = FakeProvider([err, reply()])
    g, sleeps = gw(p)
    with pytest.raises(type(err)):
        g.complete(REQ, task_id="t")
    assert len(p.calls) == 1 and sleeps == []


def test_budget_already_spent_blocks_the_call_entirely():
    p = FakeProvider([reply()])
    g, _ = gw(p, MemStore(budget="0.50", spent="0.50"))
    with pytest.raises(BudgetExceeded) as e:
        g.complete(REQ, task_id="t")
    assert p.calls == [] and e.value.spent == Decimal("0.50") and "budget" in e.value.user_message


def test_budget_runs_out_across_calls():
    store = MemStore(budget="0.003")
    g, _ = gw(FakeProvider([reply(1000, 500), reply(1000, 500)]), store)  # har call $0.002
    g.complete(REQ, task_id="t")  # spent 0.002 < 0.003 -> ok
    g.complete(REQ, task_id="t")  # spent 0.002 < 0.003 -> ok (overshoot ho sakta hai, ye documented hai)
    with pytest.raises(BudgetExceeded):
        g.complete(REQ, task_id="t")  # spent 0.004 >= 0.003


def test_zero_budget_blocks_first_call():
    g, _ = gw(FakeProvider(), MemStore(budget="0"))
    with pytest.raises(BudgetExceeded):
        g.complete(REQ, task_id="t")


def test_record_failure_does_not_lose_the_answer(caplog):
    g, _ = gw(FakeProvider([reply()]), MemStore(fail_record=True))
    with caplog.at_level("ERROR", logger="aiw.llm"):
        assert g.complete(REQ, task_id="t").text == "ok"
    assert any("failed to record llm usage" in r.message for r in caplog.records)


def test_request_model_overrides_default():
    p = FakeProvider([reply()])
    g, _ = gw(p)
    g.prices = PriceTable({"m": (1, 2), "other": (3, 4)})
    r = g.complete(LLMRequest.user("hello there", model="other"), task_id="t")
    assert r.model == "other" and p.calls[0][1] == "other"


def test_fake_provider_default_answer_is_deterministic_and_free():
    g = LLMGateway(FakeProvider(), MemStore(), PriceTable(), default_model="fake-1")
    a = g.complete(LLMRequest.user("Write a haiku"), task_id="t")
    b = g.complete(LLMRequest.user("Write a haiku"), task_id="t")
    assert a.text == b.text and a.text.startswith("[fake answer]") and a.cost_usd == 0 and a.input_tokens > 0


def test_invalid_max_attempts_rejected():
    with pytest.raises(ValueError):
        LLMGateway(FakeProvider(), MemStore(), PRICES, default_model="m", max_attempts=0)


def test_connectivity_check_reports_provider_model_tokens_and_cost():
    from app.llm.check import MemoryStore, run_check

    store = MemoryStore()
    g = LLMGateway(FakeProvider([ProviderReply("ready", 8, 2)]), store, PRICES, default_model="m")
    line = run_check(g)
    assert "provider=fake" in line and "model=m" in line and "answer='ready'" in line and "cost_usd=0.000012" in line
    assert len(store.records) == 1
