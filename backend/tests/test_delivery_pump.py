import threading

from app.delivery.pump import BACKOFF_SECONDS, DeliveryClaim, DeliveryPump
from app.delivery.senders import DeliveryError


class Store:
    def __init__(self, claims):
        self.claims, self.sent, self.failed, self.stale = list(claims), [], [], 0

    def fail_stale(self):
        self.stale += 1; return 0

    def claim(self, lease):
        return self.claims.pop(0) if self.claims else None

    def mark_sent(self, i):
        self.sent.append(i); return True

    def mark_failed(self, i, err, retry):
        self.failed.append((i, err, retry)); return True


class Sender:
    def __init__(self, exc=None):
        self.calls, self.exc = [], exc

    def send(self, *a):
        self.calls.append(a)
        if self.exc:
            raise self.exc


def claim(kind="send_email", attempts=1, payload=None):
    return DeliveryClaim("a1", "t1", kind, payload if payload is not None else {"subject": "S", "body": "B", "to": "x@y.co"}, attempts)


def test_email_success_marks_sent():
    st, em = Store([claim()]), Sender()
    assert DeliveryPump(st, email=em, webhook=None).run_once() is True
    assert st.sent == ["a1"] and st.failed == [] and em.calls[0][0] == "x@y.co"


def test_webhook_success_uses_approval_id_as_event_id():
    st, wh = Store([claim("send_webhook", payload={"subject": "S", "body": "B"})]), Sender()
    DeliveryPump(st, email=None, webhook=wh).run_once()
    assert st.sent == ["a1"] and wh.calls[0][0] == "a1"


def test_nothing_queued_does_nothing_but_checks_stale():
    st = Store([])
    assert DeliveryPump(st, email=Sender(), webhook=None).run_once() is False
    assert st.stale == 1 and st.sent == [] and st.failed == []


def test_retryable_failure_backs_off_then_goes_final_at_max():
    for attempts, want in ((1, BACKOFF_SECONDS[0]), (2, BACKOFF_SECONDS[1]), (3, None)):
        st = Store([claim(attempts=attempts)])
        DeliveryPump(st, email=Sender(DeliveryError("down", retryable=True)), webhook=None).run_once()
        assert st.failed == [("a1", "down", want)] and st.sent == []


def test_permanent_failure_is_final_immediately():
    st = Store([claim()])
    DeliveryPump(st, email=Sender(DeliveryError("bad login", retryable=False)), webhook=None).run_once()
    assert st.failed == [("a1", "bad login", None)]


def test_unexpected_error_is_final_with_honest_message_and_not_marked_sent():
    st = Store([claim()])
    DeliveryPump(st, email=Sender(RuntimeError("secret host details")), webhook=None).run_once()
    assert st.sent == [] and st.failed[0][2] is None and "secret" not in st.failed[0][1] and "may or may not" in st.failed[0][1]


def test_not_configured_and_unknown_kinds_fail_without_sending():
    for c, kw in ((claim(), dict(email=None, webhook=None)), (claim("send_webhook"), dict(email=Sender(), webhook=None)), (claim("send_sms"), dict(email=Sender(), webhook=Sender()))):
        st = Store([c]); DeliveryPump(st, **kw).run_once()
        assert st.sent == [] and st.failed and st.failed[0][2] is None
    em = Sender(); st = Store([claim(payload={"subject": "S", "body": "B"})])  # email row without recipient
    DeliveryPump(st, email=em, webhook=None).run_once()
    assert em.calls == [] and st.failed


def test_run_forever_drains_queue_and_stops():
    st, em = Store([claim(), claim()]), Sender()
    stop = threading.Event()
    p = DeliveryPump(st, email=em, webhook=None, poll_seconds=0.01)
    t = threading.Thread(target=p.run_forever, args=(stop,)); t.start()
    for _ in range(200):
        if len(st.sent) == 2: break
        threading.Event().wait(0.01)
    stop.set(); t.join(2)
    assert len(st.sent) == 2 and not t.is_alive()


def test_run_forever_survives_store_errors():
    class Boom(Store):
        n = 0
        def claim(self, lease):
            Boom.n += 1
            if Boom.n == 1: raise RuntimeError("db down")
            return super().claim(lease)
    st = Boom([claim()]); stop = threading.Event()
    t = threading.Thread(target=DeliveryPump(st, email=Sender(), webhook=None, poll_seconds=0.01).run_forever, args=(stop,)); t.start()
    for _ in range(200):
        if st.sent: break
        threading.Event().wait(0.01)
    stop.set(); t.join(2)
    assert st.sent == ["a1"]
