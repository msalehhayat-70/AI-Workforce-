"""Email (SMTP) aur signed webhook bhejne wale. Sirf standard library.
Safety: webhook URL operator ke config se aata hai (user se nahi) => SSRF nahi; redirect follow nahi hota; error messages mein host/password nahi."""
import hashlib
import hmac
import json
import smtplib
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Any, Callable

from app.delivery.message import email_text

LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")


class DeliveryError(Exception):
    def __init__(self, user_message: str, *, retryable: bool) -> None:
        super().__init__(user_message)
        self.user_message = user_message
        self.retryable = retryable


@dataclass(frozen=True)
class SmtpConfig:
    host: str
    port: int
    username: str | None
    password: str | None
    security: str  # "starttls" | "ssl" | "none"
    sender: str
    timeout: float = 15.0


class EmailSender:
    def __init__(self, cfg: SmtpConfig, *, smtp_factory: Callable[..., Any] | None = None) -> None:
        self._cfg = cfg
        self._factory = smtp_factory

    def send(self, to: str, payload: dict[str, Any]) -> None:
        subject, body = email_text(payload)
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self._cfg.sender, to, subject  # EmailMessage newline wali header value khud rad karta hai
        msg.set_content(body)
        c = self._cfg
        try:
            if c.security == "ssl":
                smtp = (self._factory or smtplib.SMTP_SSL)(c.host, c.port, timeout=c.timeout, context=ssl.create_default_context())
            else:
                smtp = (self._factory or smtplib.SMTP)(c.host, c.port, timeout=c.timeout)
            with smtp:
                if c.security == "starttls":
                    smtp.starttls(context=ssl.create_default_context())
                if c.username:
                    smtp.login(c.username, c.password or "")
                smtp.send_message(msg)
        except smtplib.SMTPAuthenticationError as exc:
            raise DeliveryError("The email server rejected our login. Check the SMTP username and password.", retryable=False) from exc
        except smtplib.SMTPRecipientsRefused as exc:
            raise DeliveryError("The email server did not accept this recipient address.", retryable=False) from exc
        except smtplib.SMTPResponseException as exc:
            raise DeliveryError("The email server refused the message.", retryable=500 > exc.smtp_code >= 400) from exc
        except (smtplib.SMTPException, OSError, ssl.SSLError, TimeoutError) as exc:
            raise DeliveryError("Could not reach the email server. It will be tried again.", retryable=True) from exc


def sign(secret: str, timestamp: str, body: bytes) -> str:
    mac = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    return "sha256=" + mac


def verify_signature(secret: str, timestamp: str, body: bytes, signature: str, *, tolerance: int = 300, now: float | None = None) -> bool:
    """Receiver ke liye helper: signature theek ho aur timestamp 5 minute ke andar ho (replay se bachao)."""
    try:
        age = abs((time.time() if now is None else now) - int(timestamp))
    except (TypeError, ValueError):
        return False
    return age <= tolerance and hmac.compare_digest(sign(secret, timestamp, body), signature or "")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a: Any, **k: Any) -> None:  # redirect = ghalat jagah bhejna ho sakta hai: follow nahi
        return None


def validate_webhook_url(url: str, *, allow_insecure_localhost: bool) -> str:
    p = urllib.parse.urlsplit(url or "")
    local = (p.hostname or "") in LOCAL_HOSTS
    if p.username or p.password or not p.hostname:
        raise ValueError("Webhook URL must not contain credentials and needs a host.")
    if p.scheme != "https" and not (p.scheme == "http" and local and allow_insecure_localhost):
        raise ValueError("Webhook URL must use https.")
    return url


class WebhookSender:
    def __init__(self, url: str, secret: str, *, timeout: float = 10.0, allow_insecure_localhost: bool = False) -> None:
        self._url = validate_webhook_url(url, allow_insecure_localhost=allow_insecure_localhost)
        self._secret = secret
        self._timeout = timeout
        self._opener = urllib.request.build_opener(_NoRedirect)

    def send(self, event_id: str, payload: dict[str, Any], *, now: float | None = None) -> None:
        body = json.dumps(
            {"event": "task.result_approved", "id": event_id, "subject": payload.get("subject"), "body": payload.get("body"), "sample": bool(payload.get("sample"))},
            separators=(",", ":"), ensure_ascii=False,
        ).encode()
        ts = str(int(time.time() if now is None else now))
        req = urllib.request.Request(
            self._url, data=body, method="POST",
            headers={"Content-Type": "application/json", "X-AIW-Timestamp": ts, "X-AIW-Signature": sign(self._secret, ts, body), "X-AIW-Event-Id": event_id},
        )
        try:
            with self._opener.open(req, timeout=self._timeout) as resp:
                code = resp.status
        except urllib.error.HTTPError as exc:
            code = exc.code
            exc.close()
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            raise DeliveryError("Could not reach the webhook. It will be tried again.", retryable=True) from exc
        if 200 <= code < 300:
            return
        if 300 <= code < 400:
            raise DeliveryError("The webhook answered with a redirect, which is not followed. Update the webhook URL.", retryable=False)
        raise DeliveryError(f"The webhook answered with an error ({code}).", retryable=code >= 500 or code in (408, 425, 429))
