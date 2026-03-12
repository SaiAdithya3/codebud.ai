"""Pydantic schemas for GitHub webhook payloads."""

from pydantic import BaseModel


class WebhookUser(BaseModel):
    """GitHub user in webhook payload."""

    id: int
    login: str
    email: str | None = None
    avatar_url: str | None = None


class WebhookRepository(BaseModel):
    """GitHub repository in webhook payload."""

    id: int
    name: str
    full_name: str
    clone_url: str | None = None
    default_branch: str | None = None
    private: bool = False


class WebhookPullRequest(BaseModel):
    """GitHub pull request in webhook payload."""

    id: int
    number: int
    title: str
    body: str | None = None
    user: WebhookUser
    head: dict | None = None
    base: dict | None = None
    state: str | None = None
    merged: bool = False
    additions: int | None = None
    deletions: int | None = None
    changed_files: int | None = None


class WebhookComment(BaseModel):
    """GitHub issue/PR comment in webhook payload."""

    id: int
    body: str
    user: WebhookUser
    created_at: str | None = None
    updated_at: str | None = None
    html_url: str | None = None
    # For pull_request_review_comment events:
    path: str | None = None
    line: int | None = None
    pull_request_review_id: int | None = None


class WebhookIssue(BaseModel):
    """GitHub issue (also used for PR context in issue_comment events)."""

    id: int
    number: int
    title: str
    body: str | None = None
    user: WebhookUser
    state: str | None = None
    pull_request: dict | None = None  # present if this issue is a PR


class GitHubWebhookPayload(BaseModel):
    """Top-level GitHub webhook payload."""

    action: str | None = None
    repository: WebhookRepository | None = None
    pull_request: WebhookPullRequest | None = None
    sender: WebhookUser | None = None
    organization: dict | None = None
    comment: WebhookComment | None = None
    issue: WebhookIssue | None = None
    installation: dict | None = None
    repositories: list[dict] | None = None
    repositories_added: list[dict] | None = None
    repositories_removed: list[dict] | None = None


# Keep old name as alias for backward compat
GiteaWebhookPayload = GitHubWebhookPayload


class WebhookResponse(BaseModel):
    """Response schema for webhook processing."""

    status: str
    message: str
