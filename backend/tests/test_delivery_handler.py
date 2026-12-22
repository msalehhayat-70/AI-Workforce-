"""Handler result mein `deliverable` aata hai (queue ise approval mein badalti hai); schema ke delivery rules."""
import pytest
from pydantic import ValidationError

from app.schemas.task import DeliverySpec, TaskCreate
from tests.test_manager_handler import RulesPlanner, Store, _run


class Content:
    """Har agent ke liye ek asli-jaisa output: content step body deta hai."""

    def run(self, step, inputs):
        if step.agent == "content":
            return {"simulated": False, "title": "Solar report", "body": "Panels got cheaper.", "citations": []}
        if step.agent == "research":
            return {"simulated": False, "summary": "Prices fell.", "findings": [], "sources": []}
        return {"simulated": False}


def test_result_carries_the_deliverable_from_the_content_step():
    q, _ = _run("Research solar panels then write a post", Content())
    kind, result = q.log[-1]
    assert kind == "complete" and result["deliverable"] == {"title": "Solar report", "body": "Panels got cheaper.", "sample": False}


def test_simulated_content_is_marked_sample():
    class Sim(Content):
        def run(self, step, inputs):
            out = super().run(step, inputs)
            return {**out, "simulated": True}
    q, _ = _run("Research solar panels then write a post", Sim())
    assert q.log[-1][1]["deliverable"]["sample"] is True


def test_no_deliverable_when_no_step_produced_anything_sendable():
    class Nothing:
        def run(self, step, inputs):
            return {"simulated": False}
    q, _ = _run("Research solar panels then write a post", Nothing())
    assert "deliverable" not in q.log[-1][1]


def test_without_a_runner_there_is_no_deliverable():
    from tests.test_worker_runner import FakeQueue, claim, worker
    from app.manager.handler import make_manager_handler
    q = FakeQueue([claim()]); worker(q, make_manager_handler(RulesPlanner(), Store())).run_once()
    assert "deliverable" not in q.log[-1][1]


REQ = "Write a short summary about solar panels"


def test_delivery_spec_email_is_validated_and_normalised():
    assert TaskCreate(request=REQ, delivery={"channel": "email", "to": " me@example.com "}).delivery.to == "me@example.com"  # type: ignore[union-attr]
    for bad in ({"channel": "email"}, {"channel": "email", "to": "nope"}, {"channel": "email", "to": "a@b.co\nBcc: x@y.co"}, {"channel": "sms", "to": "1"}):
        with pytest.raises(ValidationError):
            TaskCreate(request=REQ, delivery=bad)


def test_webhook_takes_no_recipient_url_never_comes_from_user():
    assert DeliverySpec(channel="webhook").to is None
    with pytest.raises(ValidationError):
        DeliverySpec(channel="webhook", to="https://evil.example.com/steal")
    assert TaskCreate(request=REQ).delivery is None
