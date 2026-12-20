"""Delivery pump: approved + queued rows ko ek ek kar ke bhejta hai. DB se bandha nahi (store inject hota hai) => fakes se test hota hai.
Sirf wahi row bheji jati hai jo store.claim() de; claim sirf `status='approved'` rows deta hai (sql.py)."""
import logging
import threading
from dataclasses import dataclass
from typing import Any, Protocol

from app.delivery.senders import DeliveryError, EmailSender, WebhookSender

log = logging.getLogger("aiw.delivery")
MAX_ATTEMPTS = 3
BACKOFF_SECONDS = (30, 120)  # pehli nakami ke baad 30s, doosri ke baad 2 min, teesri par final


@dataclass(frozen=True)
class DeliveryClaim:
    id: str
    task_id: str
    action_type: str
    payload: dict[str, Any]
    attempts: int


class DeliveryStore(Protocol):
    def fail_stale(self) -> int: ...
    def claim(self, lease_seconds: int) -> DeliveryClaim | None: ...
    def mark_sent(self, approval_id: str) -> bool: ...
    def mark_failed(self, approval_id: str, error: str, retry_in_seconds: int | None) -> bool: ...


class DeliveryPump:
    def __init__(self, store: DeliveryStore, *, email: EmailSender | None, webhook: WebhookSender | None, lease_seconds: int = 120, poll_seconds: float = 2.0) -> None:
        self._store, self._email, self._webhook = store, email, webhook
        self._lease, self._poll = lease_seconds, poll_seconds

    def _send(self, c: DeliveryClaim) -> None:
        if c.action_type == "send_email":
            to = c.payload.get("to")
            if self._email is None or not isinstance(to, str):
                raise DeliveryError("Email delivery is not set up on this server.", retryable=False)
            self._email.send(to, c.payload)
        elif c.action_type == "send_webhook":
            if self._webhook is None:
                raise DeliveryError("Webhook delivery is not set up on this server.", retryable=False)
            self._webhook.send(c.id, c.payload)
        else:
            raise DeliveryError("This kind of delivery is not supported.", retryable=False)

    def run_once(self) -> bool:
        """True = ek row par kaam hua (nakami bhi), False = kuch nahi tha."""
        self._store.fail_stale()
        c = self._store.claim(self._lease)
        if c is None:
            return False
        try:
            self._send(c)
        except DeliveryError as exc:
            retry = BACKOFF_SECONDS[min(c.attempts - 1, len(BACKOFF_SECONDS) - 1)] if exc.retryable and c.attempts < MAX_ATTEMPTS else None
            self._store.mark_failed(c.id, exc.user_message, retry)
            log.warning("delivery failed", extra={"approval": c.id, "retry_in": retry})
        except Exception:  # noqa: BLE001 - bahar kuch na nikle; ghalat andaza (resend) se behtar hai ke user ko batayen
            log.exception("delivery crashed", extra={"approval": c.id})
            self._store.mark_failed(c.id, "Delivery failed unexpectedly. It may or may not have been sent.", None)
        else:
            self._store.mark_sent(c.id)
        return True

    def run_forever(self, stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                worked = self.run_once()
            except Exception:  # noqa: BLE001 - DB hiccup pump ko marne na de
                log.exception("delivery pump error")
                worked = False
            if not worked:
                stop.wait(self._poll)
