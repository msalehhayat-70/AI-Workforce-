"""Asli local SMTP aur HTTP servers par test (koi network nahi)."""
import json
import socketserver
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.delivery.senders import DeliveryError, EmailSender, SmtpConfig, WebhookSender, sign, validate_webhook_url, verify_signature

PAYLOAD = {"subject": "[Sample] Hi", "body": "Body line", "sample": True}


class _Smtp(socketserver.StreamRequestHandler):
    def handle(self):
        srv = self.server
        w = lambda s: self.wfile.write((s + "\r\n").encode())  # noqa: E731
        w("220 test")
        data_mode, buf = False, []
        for raw in self.rfile:
            line = raw.decode().rstrip("\r\n")
            if data_mode:
                if line == ".":
                    srv.messages.append("\n".join(buf)); data_mode = False; w("250 ok")
                else:
                    buf.append(line)
                continue
            up = line.upper()
            if up.startswith("EHLO"):
                self.wfile.write(b"250-test\r\n250 AUTH PLAIN\r\n")
            elif up.startswith("AUTH"):
                w("235 ok" if srv.accept_login else "535 bad")
            elif up.startswith("RCPT") and srv.refuse_rcpt:
                w("550 no such user")
            elif up.startswith("RCPT"):
                srv.rcpts.append(line); w("250 ok")
            elif up.startswith("DATA"):
                if srv.fail_data:
                    w("451 try later"); continue
                data_mode = True; buf = []; w("354 go")
            elif up.startswith("QUIT"):
                w("221 bye"); return
            else:
                w("250 ok")


class SmtpServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Smtp)
        self.messages, self.rcpts = [], []
        self.accept_login, self.refuse_rcpt, self.fail_data = True, False, False
        threading.Thread(target=self.serve_forever, daemon=True).start()


@pytest.fixture
def smtp():
    s = SmtpServer()
    yield s
    s.shutdown(); s.server_close()


def _email(smtp, **kw):
    cfg = SmtpConfig("127.0.0.1", smtp.server_address[1], kw.get("user"), "pw", "none", "AI Workforce <noreply@example.com>", 3.0)
    return EmailSender(cfg)


def test_email_is_really_sent_with_banner_and_footer(smtp):
    _email(smtp).send("me@example.com", PAYLOAD)
    assert len(smtp.messages) == 1 and "me@example.com" in smtp.rcpts[0]
    m = smtp.messages[0]
    assert "Subject: [Sample] Hi" in m and "SAMPLE:" in m and "Body line" in m and "after you approved" in m


def test_email_login_and_error_mapping(smtp):
    _email(smtp, user="u").send("me@example.com", PAYLOAD)
    assert len(smtp.messages) == 1
    smtp.accept_login = False
    with pytest.raises(DeliveryError) as e:
        _email(smtp, user="u").send("me@example.com", PAYLOAD)
    assert not e.value.retryable and "login" in e.value.user_message and "pw" not in e.value.user_message
    smtp.accept_login, smtp.refuse_rcpt = True, True
    with pytest.raises(DeliveryError) as e:
        _email(smtp).send("nobody@example.com", PAYLOAD)
    assert not e.value.retryable
    smtp.refuse_rcpt, smtp.fail_data = False, True
    with pytest.raises(DeliveryError) as e:
        _email(smtp).send("me@example.com", PAYLOAD)
    assert e.value.retryable  # 4xx = baad mein dobara


def test_email_unreachable_server_is_retryable_with_safe_message():
    cfg = SmtpConfig("127.0.0.1", 1, None, None, "none", "a@b.co", 1.0)
    with pytest.raises(DeliveryError) as e:
        EmailSender(cfg).send("me@example.com", PAYLOAD)
    assert e.value.retryable and "127.0.0.1" not in e.value.user_message


def test_header_injection_cannot_add_recipients(smtp):
    bad = dict(PAYLOAD, subject="x\r\nBcc: evil@x.co")
    try:
        _email(smtp).send("me@example.com", bad)
    except Exception:
        pass
    assert all("evil@x.co" not in r for r in smtp.rcpts) and not any(l.startswith("Bcc:") for m in smtp.messages for l in m.splitlines())


class _Hook(BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers["Content-Length"]); body = self.rfile.read(n)
        self.server.seen.append(({k.lower(): v for k, v in self.headers.items()}, body))
        code = self.server.code
        self.send_response(code)
        if code in (301, 302):
            self.send_header("Location", "http://127.0.0.1:9/x")
        self.end_headers()

    def log_message(self, *a): ...


@pytest.fixture
def hook():
    s = HTTPServer(("127.0.0.1", 0), _Hook); s.seen, s.code = [], 200
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown(); s.server_close()


SECRET = "s" * 24


def _wh(hook):
    return WebhookSender(f"http://127.0.0.1:{hook.server_address[1]}/in", SECRET, timeout=3.0, allow_insecure_localhost=True)


def test_webhook_is_signed_and_verifiable(hook):
    _wh(hook).send("evt-1", PAYLOAD, now=1_700_000_000)
    headers, body = hook.seen[0]
    assert headers["x-aiw-event-id"] == "evt-1" and headers["x-aiw-timestamp"] == "1700000000"
    assert verify_signature(SECRET, headers["x-aiw-timestamp"], body, headers["x-aiw-signature"], now=1_700_000_100)
    d = json.loads(body)
    assert d["subject"] == "[Sample] Hi" and d["sample"] is True and d["id"] == "evt-1"


def test_verify_signature_rejects_tamper_wrong_secret_and_replay():
    body = b'{"a":1}'
    sig = sign(SECRET, "1000", body)
    assert verify_signature(SECRET, "1000", body, sig, now=1000)
    assert not verify_signature(SECRET, "1000", body + b" ", sig, now=1000)
    assert not verify_signature("x" * 24, "1000", body, sig, now=1000)
    assert not verify_signature(SECRET, "1000", body, sig, now=1000 + 301)
    assert not verify_signature(SECRET, "abc", body, sig, now=1000) and not verify_signature(SECRET, "1000", body, "", now=1000)


@pytest.mark.parametrize("code,retry", [(500, True), (503, True), (429, True), (400, False), (404, False), (401, False)])
def test_webhook_status_mapping(hook, code, retry):
    hook.code = code
    with pytest.raises(DeliveryError) as e:
        _wh(hook).send("e", PAYLOAD)
    assert e.value.retryable is retry


def test_webhook_redirect_not_followed(hook):
    hook.code = 302
    with pytest.raises(DeliveryError) as e:
        _wh(hook).send("e", PAYLOAD)
    assert not e.value.retryable and len(hook.seen) == 1


def test_webhook_unreachable_is_retryable():
    with pytest.raises(DeliveryError) as e:
        WebhookSender("http://127.0.0.1:1/x", SECRET, timeout=1.0, allow_insecure_localhost=True).send("e", PAYLOAD)
    assert e.value.retryable


@pytest.mark.parametrize("url,ok", [
    ("https://hooks.example.com/x", True), ("http://hooks.example.com/x", False), ("http://localhost:8000/x", False),
    ("https://user:pw@hooks.example.com/x", False), ("ftp://x.com/y", False), ("", False), ("https:///nohost", False),
])
def test_webhook_url_rules(url, ok):
    if ok:
        assert validate_webhook_url(url, allow_insecure_localhost=False) == url
    else:
        with pytest.raises(ValueError):
            validate_webhook_url(url, allow_insecure_localhost=False)


def test_http_localhost_only_when_allowed():
    assert validate_webhook_url("http://localhost:8000/x", allow_insecure_localhost=True)
    with pytest.raises(ValueError):
        validate_webhook_url("http://evil.com/x", allow_insecure_localhost=True)
