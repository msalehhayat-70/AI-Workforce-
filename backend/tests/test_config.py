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
    s = Settings(_env_file=None, environment="production", jwt_secret="a" * 48)
    assert s.jwt_secret != DEV_JWT_SECRET


def test_short_secret_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, jwt_secret="short")
