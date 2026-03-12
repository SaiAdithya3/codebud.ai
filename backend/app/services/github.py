"""GitHub API client for interacting with GitHub instances."""

import logging
from typing import Any

import httpx

from app.core.exceptions import CodeBudException

logger = logging.getLogger(__name__)


class GitHubAPIError(CodeBudException):
    """Raised when a GitHub API call fails."""

    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        super().__init__(
            message=f"GitHub API error ({status_code}): {message}",
            code="GITHUB_API_ERROR",
        )


class GitHubClient:
    """Async HTTP client for the GitHub REST API."""

    def __init__(
        self, access_token: str, base_url: str = "https://api.github.com"
    ) -> None:
        """Initialize the GitHub client.

        Args:
            access_token: OAuth access token for authenticated requests.
            base_url: The API base URL (default: https://api.github.com).
        """
        self.base_url = base_url.rstrip("/")
        self.access_token = access_token

    def _headers(self) -> dict[str, str]:
        """Build request headers with authorization."""
        return {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self.access_token}",
        }

    def _raise_for_status(self, response: httpx.Response) -> None:
        """Raise GitHubAPIError if the response status is not 2xx."""
        if response.status_code >= 400:
            try:
                detail = response.json().get("message", response.text)
            except Exception:
                detail = response.text
            raise GitHubAPIError(response.status_code, detail)

    async def get_user(self) -> dict[str, Any]:
        """Get the authenticated user's profile.

        Returns:
            User profile data from GitHub.
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                f"{self.base_url}/user",
                headers=self._headers(),
            )
            self._raise_for_status(resp)
            return resp.json()

    async def list_user_orgs(self) -> list[dict[str, Any]]:
        """List organizations the authenticated user belongs to.

        Returns:
            List of organization data.
        """
        all_orgs: list[dict[str, Any]] = []
        page = 1
        per_page = 100
        async with httpx.AsyncClient(timeout=30.0) as client:
            while True:
                resp = await client.get(
                    f"{self.base_url}/user/orgs",
                    headers=self._headers(),
                    params={"page": page, "per_page": per_page},
                )
                self._raise_for_status(resp)
                orgs = resp.json()
                if not orgs:
                    break
                all_orgs.extend(orgs)
                if len(orgs) < per_page:
                    break
                page += 1
        return all_orgs

    async def list_org_repos(self, org: str) -> list[dict[str, Any]]:
        """List all repositories for an organization.

        Args:
            org: The organization name/slug.

        Returns:
            List of repository data.
        """
        all_repos: list[dict[str, Any]] = []
        page = 1
        per_page = 100
        async with httpx.AsyncClient(timeout=30.0) as client:
            while True:
                resp = await client.get(
                    f"{self.base_url}/orgs/{org}/repos",
                    headers=self._headers(),
                    params={"page": page, "per_page": per_page},
                )
                self._raise_for_status(resp)
                repos = resp.json()
                if not repos:
                    break
                all_repos.extend(repos)
                if len(repos) < per_page:
                    break
                page += 1
        return all_repos

    async def check_connectivity(self) -> bool:
        """Check if the GitHub instance is reachable with valid credentials.

        Returns:
            True if reachable and authenticated, False otherwise.
        """
        try:
            await self.get_user()
            return True
        except (GitHubAPIError, httpx.RequestError, httpx.TimeoutException):
            return False
