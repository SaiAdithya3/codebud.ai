"""GitHub App authentication — JWT + installation token flow.

This module lets CodeBud authenticate as a GitHub App (bot identity)
so that PR comments appear as 'CodeBud[bot]' instead of a personal user.

Flow:
1. Generate a short-lived JWT signed with the App's private key
2. Exchange the JWT for an installation access token
3. Use the installation token for API calls (valid ~1 hour)
"""

import logging
import time
from pathlib import Path

import httpx
import jwt

logger = logging.getLogger(__name__)

# Cache the installation token to avoid re-fetching on every request
_cached_token: str = ""
_cached_token_expires_at: float = 0.0


def _load_private_key(key_path: str) -> str:
    """Load the PEM private key from disk."""
    path = Path(key_path)
    if not path.is_absolute():
        # Try relative to project root (works from backend/ or workers/)
        for parents_up in [3, 2, 1, 0]:
            candidate = Path(__file__).resolve().parents[parents_up] / key_path if parents_up > 0 else Path.cwd() / key_path
            if candidate.exists():
                path = candidate
                break
        else:
            # Last resort: relative to cwd
            path = Path.cwd() / key_path
    logger.debug("Loading GitHub App private key from: %s", path)
    return path.read_text()


def _generate_jwt(app_id: int, private_key: str) -> str:
    """Generate a short-lived JWT for GitHub App authentication.

    The JWT is valid for 10 minutes (GitHub's max).
    """
    now = int(time.time())
    payload = {
        "iat": now - 60,        # issued at (60s in past to handle clock drift)
        "exp": now + (10 * 60), # expires in 10 minutes
        "iss": str(app_id),     # issuer = App ID
    }
    return jwt.encode(payload, private_key, algorithm="RS256")


async def get_installation_token(
    app_id: int,
    installation_id: int,
    private_key_path: str,
) -> str:
    """Get a GitHub App installation access token.

    Returns a cached token if still valid, otherwise fetches a new one.
    The token is used as a Bearer token for GitHub API calls and lets
    CodeBud post comments as 'CodeBud[bot]'.
    """
    global _cached_token, _cached_token_expires_at

    # Return cached token if still valid (with 5 min buffer)
    if _cached_token and time.time() < (_cached_token_expires_at - 300):
        return _cached_token

    logger.debug("Fetching new GitHub App installation token (app_id=%d, installation_id=%d)", app_id, installation_id)

    private_key = _load_private_key(private_key_path)
    app_jwt = _generate_jwt(app_id, private_key)

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            f"https://api.github.com/app/installations/{installation_id}/access_tokens",
            headers={
                "Authorization": f"Bearer {app_jwt}",
                "Accept": "application/vnd.github.v3+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        resp.raise_for_status()
        data = resp.json()

    _cached_token = data["token"]
    # Token expires in ~1 hour; parse the expiry or default to 55 min from now
    _cached_token_expires_at = time.time() + 3300

    logger.info("Obtained GitHub App installation token (expires in ~55 min)")
    return _cached_token


async def list_installation_repos(
    app_id: int,
    installation_id: int,
    private_key_path: str,
) -> list[dict]:
    """List all repositories accessible to an installation (paginated)."""
    token = await get_installation_token(app_id, installation_id, private_key_path)
    all_repos = []
    page = 1
    async with httpx.AsyncClient(timeout=30.0) as client:
        while True:
            resp = await client.get(
                "https://api.github.com/installation/repositories",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github.v3+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
                params={"per_page": 100, "page": page},
            )
            resp.raise_for_status()
            data = resp.json()
            repos = data.get("repositories", [])
            all_repos.extend(repos)
            if len(repos) < 100:
                break
            page += 1
    return all_repos
