import base64
import json
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core.tokens import (
    TokenError,
    create_access_token,
    decode_access_token,
    hash_token,
    new_refresh_token,
)

SECRET = "x" * 40
UID = uuid.uuid4()


def test_access_token_roundtrip():
    token = create_access_token(UID, "user", SECRET, minutes=15)
    claims = decode_access_token(token, SECRET)
    assert claims["sub"] == str(UID)
    assert claims["role"] == "user"
    assert claims["type"] == "access"


def test_expired_token_rejected():
    past = datetime.now(timezone.utc) - timedelta(hours=1)
    token = create_access_token(UID, "user", SECRET, minutes=15, now=past)
    with pytest.raises(TokenError):
        decode_access_token(token, SECRET)


def test_wrong_secret_rejected():
    token = create_access_token(UID, "user", SECRET, minutes=15)
    with pytest.raises(TokenError):
        decode_access_token(token, "y" * 40)


def test_tampered_payload_rejected():
    token = create_access_token(UID, "user", SECRET, minutes=15)
    header, payload, sig = token.split(".")
    data = json.loads(base64.urlsafe_b64decode(payload + "=="))
    data["role"] = "admin"
    forged = base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()
    with pytest.raises(TokenError):
        decode_access_token(f"{header}.{forged}.{sig}", SECRET)


def test_alg_none_rejected():
    now = datetime.now(timezone.utc)
    unsigned = jwt.encode(
        {"sub": str(UID), "type": "access", "iat": now, "exp": now + timedelta(minutes=5)}, None, algorithm="none"
    )
    with pytest.raises(TokenError):
        decode_access_token(unsigned, SECRET)


def test_wrong_type_rejected():
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": str(UID), "type": "refresh", "iat": now, "exp": now + timedelta(minutes=5)}, SECRET, algorithm="HS256"
    )
    with pytest.raises(TokenError):
        decode_access_token(token, SECRET)


def test_missing_sub_rejected():
    now = datetime.now(timezone.utc)
    token = jwt.encode({"type": "access", "iat": now, "exp": now + timedelta(minutes=5)}, SECRET, algorithm="HS256")
    with pytest.raises(TokenError):
        decode_access_token(token, SECRET)


def test_garbage_rejected():
    with pytest.raises(TokenError):
        decode_access_token("not-a-jwt", SECRET)


def test_refresh_tokens_unique_and_long():
    a, b = new_refresh_token(), new_refresh_token()
    assert a != b and len(a) >= 60


def test_hash_token_is_deterministic_and_hides_raw():
    raw = new_refresh_token()
    assert hash_token(raw) == hash_token(raw)
    assert hash_token(raw) != raw
    assert len(hash_token(raw)) == 64
    assert hash_token(raw) != hash_token(raw + "x")
