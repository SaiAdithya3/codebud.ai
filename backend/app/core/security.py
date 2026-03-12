"""Password hashing and token validation utilities."""

import hashlib
import hmac

import bcrypt

from app.config import settings


def hash_password(password: str) -> str:
    """Hash a password using bcrypt."""
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain password against a bcrypt hash."""
    return bcrypt.checkpw(plain_password.encode(), hashed_password.encode())


def verify_webhook_signature(payload: bytes, signature: str) -> bool:
    """Verify a GitHub webhook HMAC-SHA256 signature.

    GitHub sends signatures as 'sha256=<hex_digest>'.
    Falls back to Gitea-style (plain hex) if no prefix.
    """
    secret = settings.github_webhook_secret or settings.gitea_webhook_secret
    expected = hmac.new(
        secret.encode(),
        payload,
        hashlib.sha256,
    ).hexdigest()

    # GitHub uses 'sha256=' prefix
    if signature.startswith("sha256="):
        return hmac.compare_digest(f"sha256={expected}", signature)
    # Gitea sends plain hex
    return hmac.compare_digest(expected, signature)
