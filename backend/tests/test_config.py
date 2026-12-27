import pytest
from pydantic import ValidationError

from app.core.config import DEV_JWT_SECRET, Settings


def test_default_settings_ok_in_development():
    s = Settings(_env_file=None)
    assert s.environment == "development" and s.access_token_minutes == 15


def test_production_refuses_dev_secret():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="production")


def test_production_accepts_real_secret():
    s = Settings(_env_file=None, environment="production", jwt_secret="a" * 48, cors_origins=["https://example.com"], delivery_allow_insecure_localhost=False, rate_limit_enabled=True)
    assert s.jwt_secret != DEV_JWT_SECRET


def test_short_secret_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, jwt_secret="short")


def test_llm_defaults_are_fake_and_free():
    s = Settings(_env_file=None)
    assert s.llm_provider == "fake" and s.llm_model == "" and s.llm_prices == {} and s.gemini_api_key is None


def test_api_keys_are_hidden_when_printed_and_prices_parse():
    s = Settings(_env_file=None, gemini_api_key="AIza-secret", llm_prices={"m": [0.25, 1.5]})
    assert "AIza-secret" not in repr(s) and "AIza-secret" not in str(s.gemini_api_key)
    assert s.gemini_api_key.get_secret_value() == "AIza-secret" and s.llm_prices["m"] == (0.25, 1.5)


def test_unknown_llm_provider_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, llm_provider="openai")
