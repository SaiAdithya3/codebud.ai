"""Gitea API client for interacting with the Gitea instance."""

import logging
from typing import Any

import httpx

from app.core.exceptions import CodeBudException

logger = logging.getLogger(__name__)


class GiteaAPIError(CodeBudException):
    """Raised when a Gitea API call fails."""

    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        super().__init__(message=f"Gitea API error ({status_code}): {message}", code="GITEA_API_ERROR")


class GiteaClient:
    """Async HTTP client for the Gitea REST API."""

    def __init__(self, base_url: str, access_token: str | None = None) -> None:
        """Initialize the Gitea client.

        Args:
            base_url: The base URL of the Gitea instance (e.g. http://localhost:3000).
            access_token: Optional user access token for authenticated requests.
        """
        self.base_url = base_url.rstrip("/")
        self.access_token = access_token

    def _headers(self) -> dict[str, str]:
        """Build request headers with optional authorization."""
        headers: dict[str, str] = {"Accept": "application/json"}
        if self.access_token:
            headers["Authorization"] = f"token {self.access_token}"
        return headers

    def _raise_for_status(self, response: httpx.Response) -> None:
        """Raise GiteaAPIError if the response status is not 2xx."""
        if response.status_code >= 400:
            try:
                detail = response.json().get("message", response.text)
            except Exception:
                detail = response.text
            raise GiteaAPIError(response.status_code, detail)

    async def check_connectivity(self) -> bool:
        """Check if the Gitea instance is reachable.

        Returns:
            True if reachable, False otherwise.
        """
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    f"{self.base_url}/api/v1/version",
                    headers={"Accept": "application/json"},
                )
                return resp.status_code == 200
        except (httpx.RequestError, httpx.TimeoutException):
            return False

    async def exchange_oauth_code(
        self, code: str, client_id: str, client_secret: str, redirect_uri: str
    ) -> dict[str, Any]:
        """Exchange an OAuth2 authorization code for access/refresh tokens.

        Args:
            code: The authorization code from Gitea.
            client_id: The OAuth2 client ID.
            client_secret: The OAuth2 client secret.
            redirect_uri: The redirect URI used in the authorization request.

        Returns:
            Token response with access_token and refresh_token.
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{self.base_url}/login/oauth/access_token",
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "client_id": client_id,
                    "client_secret": client_secret,
                    "redirect_uri": redirect_uri,
                },
                headers={"Accept": "application/json"},
            )
            self._raise_for_status(resp)
            return resp.json()

    async def get_user(self) -> dict[str, Any]:
        """Get the authenticated user's profile.

        Returns:
            User profile data from Gitea.
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                f"{self.base_url}/api/v1/user",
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
        limit = 50
        async with httpx.AsyncClient(timeout=30.0) as client:
            while True:
                resp = await client.get(
                    f"{self.base_url}/api/v1/user/orgs",
                    headers=self._headers(),
                    params={"page": page, "limit": limit},
                )
                self._raise_for_status(resp)
                orgs = resp.json()
                if not orgs:
                    break
                all_orgs.extend(orgs)
                if len(orgs) < limit:
                    break
                page += 1
        return all_orgs

    async def list_org_repos(self, org_name: str) -> list[dict[str, Any]]:
        """List all repositories for an organization.

        Args:
            org_name: The organization name/slug.

        Returns:
            List of repository data.
        """
        all_repos: list[dict[str, Any]] = []
        page = 1
        limit = 50
        async with httpx.AsyncClient(timeout=30.0) as client:
            while True:
                resp = await client.get(
                    f"{self.base_url}/api/v1/orgs/{org_name}/repos",
                    headers=self._headers(),
                    params={"page": page, "limit": limit},
                )
                self._raise_for_status(resp)
                repos = resp.json()
                if not repos:
                    break
                all_repos.extend(repos)
                if len(repos) < limit:
                    break
                page += 1
        return all_repos

    async def list_repo_pulls(
        self, owner: str, repo: str, state: str = "open"
    ) -> list[dict[str, Any]]:
        """List pull requests for a repository.

        Args:
            owner: Repository owner (user or org).
            repo: Repository name.
            state: PR state filter (open, closed, all).

        Returns:
            List of pull request data.
        """
        all_prs: list[dict[str, Any]] = []
        page = 1
        limit = 50
        async with httpx.AsyncClient(timeout=30.0) as client:
            while True:
                resp = await client.get(
                    f"{self.base_url}/api/v1/repos/{owner}/{repo}/pulls",
                    headers=self._headers(),
                    params={"state": state, "page": page, "limit": limit},
                )
                if resp.status_code == 404:
                    break
                self._raise_for_status(resp)
                prs = resp.json()
                if not prs:
                    break
                all_prs.extend(prs)
                if len(prs) < limit:
                    break
                page += 1
        return all_prs

    async def get_repo(self, owner: str, repo: str) -> dict[str, Any]:
        """Get a single repository's details.

        Args:
            owner: Repository owner (user or org).
            repo: Repository name.

        Returns:
            Repository data.
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                f"{self.base_url}/api/v1/repos/{owner}/{repo}",
                headers=self._headers(),
            )
            self._raise_for_status(resp)
            return resp.json()

    async def get_pr_diff(self, owner: str, repo: str, pr_number: int) -> str:
        """Get the raw diff for a pull request.

        Args:
            owner: Repository owner.
            repo: Repository name.
            pr_number: PR number in Gitea.

        Returns:
            Raw unified diff string.
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                f"{self.base_url}/api/v1/repos/{owner}/{repo}/pulls/{pr_number}.diff",
                headers=self._headers(),
            )
            self._raise_for_status(resp)
            return resp.text

    async def get_pull_request(self, owner: str, repo: str, pr_number: int) -> dict[str, Any]:
        """Get a single pull request's details.

        Args:
            owner: Repository owner.
            repo: Repository name.
            pr_number: PR number in Gitea.

        Returns:
            Pull request data.
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                f"{self.base_url}/api/v1/repos/{owner}/{repo}/pulls/{pr_number}",
                headers=self._headers(),
            )
            self._raise_for_status(resp)
            return resp.json()

    async def post_pr_comment(
        self, owner: str, repo: str, pr_number: int, body: str
    ) -> dict[str, Any]:
        """Post a comment on a pull request.

        Args:
            owner: Repository owner.
            repo: Repository name.
            pr_number: PR number.
            body: Comment body in markdown.

        Returns:
            Created comment data.
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{self.base_url}/api/v1/repos/{owner}/{repo}/issues/{pr_number}/comments",
                headers=self._headers(),
                json={"body": body},
            )
            self._raise_for_status(resp)
            return resp.json()

    async def post_pr_review(
        self,
        owner: str,
        repo: str,
        pr_number: int,
        body: str,
        comments: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Post a review on a pull request with optional inline comments.

        Args:
            owner: Repository owner.
            repo: Repository name.
            pr_number: PR number.
            body: Review summary body.
            comments: Optional list of inline review comments.

        Returns:
            Created review data.
        """
        payload: dict[str, Any] = {
            "body": body,
            "event": "COMMENT",
        }
        if comments:
            payload["comments"] = comments
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{self.base_url}/api/v1/repos/{owner}/{repo}/pulls/{pr_number}/reviews",
                headers=self._headers(),
                json=payload,
            )
            self._raise_for_status(resp)
            return resp.json()

    async def create_org_webhook(
        self, org_name: str, target_url: str, secret: str, events: list[str]
    ) -> dict[str, Any]:
        """Create a webhook on an organization.

        Args:
            org_name: The organization name.
            target_url: The URL to send webhook events to.
            secret: The webhook secret for HMAC signing.
            events: List of event types to subscribe to.

        Returns:
            Created webhook data.
        """
        payload = {
            "type": "gitea",
            "active": True,
            "events": events,
            "config": {
                "url": target_url,
                "content_type": "json",
                "secret": secret,
            },
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{self.base_url}/api/v1/orgs/{org_name}/hooks",
                headers=self._headers(),
                json=payload,
            )
            self._raise_for_status(resp)
            return resp.json()

    async def create_repo_webhook(
        self, owner: str, repo: str, target_url: str, secret: str, events: list[str]
    ) -> dict[str, Any]:
        """Create a webhook on a repository.

        Args:
            owner: Repository owner.
            repo: Repository name.
            target_url: The URL to send webhook events to.
            secret: The webhook secret for HMAC signing.
            events: List of event types to subscribe to.

        Returns:
            Created webhook data.
        """
        payload = {
            "type": "gitea",
            "active": True,
            "events": events,
            "config": {
                "url": target_url,
                "content_type": "json",
                "secret": secret,
            },
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{self.base_url}/api/v1/repos/{owner}/{repo}/hooks",
                headers=self._headers(),
                json=payload,
            )
            self._raise_for_status(resp)
            return resp.json()

    async def list_repo_languages(self, owner: str, repo: str) -> dict[str, Any]:
        """Get the language breakdown for a repository.

        Args:
            owner: Repository owner.
            repo: Repository name.

        Returns:
            Dictionary mapping language names to byte counts.
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                f"{self.base_url}/api/v1/repos/{owner}/{repo}/languages",
                headers=self._headers(),
            )
            self._raise_for_status(resp)
            return resp.json()

    async def clone_repo_archive(self, owner: str, repo: str, ref: str = "main") -> bytes:
        """Download a repository archive (tar.gz) for indexing.

        Args:
            owner: Repository owner.
            repo: Repository name.
            ref: Git ref (branch, tag, or commit SHA).

        Returns:
            Raw archive bytes.
        """
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.get(
                f"{self.base_url}/api/v1/repos/{owner}/{repo}/archive/{ref}.tar.gz",
                headers=self._headers(),
                follow_redirects=True,
            )
            self._raise_for_status(resp)
            return resp.content
