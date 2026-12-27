"""Tests ke liye: rate limit band (warna ek hi IP se bahut saare register/login wali API tests 429 khati). Security ke asli tests
`test_security_*.py` mein limiter ko seedha chalate hain. Ye environment variable config import se pehle lagna zaroori hai."""
import os

os.environ.setdefault("AIW_RATE_LIMIT_ENABLED", "false")
