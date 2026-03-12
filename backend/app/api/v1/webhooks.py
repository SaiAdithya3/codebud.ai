"""GitHub webhook receiver routes."""

import asyncio
import hashlib
import hmac
import json
import logging

import httpx
from arq import create_pool
from arq.connections import RedisSettings
from fastapi import APIRouter, Header, Request
from sqlalchemy import select, and_

from app.api.deps import DbSession
from app.config import settings
from app.core.exceptions import WebhookValidationError
from app.core.github_app import get_installation_token, list_installation_repos
from app.database import async_session_factory
from app.models.organization import Organization
from app.models.pull_request import PullRequest
from app.models.repository import Repository
from app.schemas.webhook import GitHubWebhookPayload, WebhookResponse
from app.services.pr_impact_agent import run_pr_impact_agent

logger = logging.getLogger(__name__)
logging.getLogger(__name__).setLevel(logging.DEBUG)

router = APIRouter()


def _verify_github_signature(payload: bytes, signature: str | None) -> bool:
    """Verify a GitHub webhook HMAC-SHA256 signature."""
    if not settings.github_webhook_secret:
        return True  # No secret configured, skip verification
    if not signature or not signature.startswith("sha256="):
        return False
    expected = hmac.new(
        settings.github_webhook_secret.encode(),
        payload,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(f"sha256={expected}", signature)


async def _get_arq_pool():
    """Create an ARQ Redis pool for enqueuing tasks."""
    _rs = RedisSettings.from_dsn(settings.redis_url)
    return await create_pool(RedisSettings(
        host=_rs.host, port=_rs.port, password=_rs.password,
        username=_rs.username, database=_rs.database,
        conn_timeout=10, conn_retries=5,
    ))


async def _get_github_token() -> str | None:
    """Get a GitHub App installation token for bot identity.

    Only uses the GitHub App token — never falls back to PAT so all
    actions (comments, reviews) appear as codebud-ai[bot].
    """
    if not (settings.github_app_id and settings.github_app_installation_id and settings.github_app_private_key_path):
        logger.error("GitHub App not configured — set GITHUB_APP_ID, GITHUB_APP_INSTALLATION_ID, GITHUB_APP_PRIVATE_KEY_PATH")
        return None
    try:
        return await get_installation_token(
            settings.github_app_id,
            settings.github_app_installation_id,
            settings.github_app_private_key_path,
        )
    except Exception as exc:
        logger.error("Failed to get GitHub App token: %s", exc)
        return None


async def _find_bot_comment(owner: str, repo_name: str, pr_number: int) -> int | None:
    """Find the existing CodeBud review comment on a PR.

    Returns the comment ID if found, None otherwise.
    Looks for comments from bot accounts that contain the CodeBud header.
    """
    github_token = await _get_github_token()
    if not github_token:
        return None

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"https://api.github.com/repos/{owner}/{repo_name}/issues/{pr_number}/comments",
                headers={
                    "Authorization": f"Bearer {github_token}",
                    "Accept": "application/vnd.github.v3+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
                params={"per_page": 100},
            )
            resp.raise_for_status()
            comments = resp.json()

        # Find the most recent comment with our header (bot or PAT user)
        for comment in reversed(comments):
            user_login = comment.get("user", {}).get("login", "")
            body = comment.get("body", "")
            has_header = "CodeBud AI Review" in body
            if has_header:
                logger.debug("Found existing CodeBud comment %d from %s", comment["id"], user_login)
                return comment["id"]
    except Exception as exc:
        logger.warning("Failed to search for existing bot comment: %s", exc)

    return None


async def _post_started_comment(owner: str, repo_name: str, pr_number: int) -> int | None:
    """Post an immediate 'AI Review Started' comment on the PR via GitHub API.

    Returns the comment ID so the worker can edit it later with the full review.
    """
    github_token = await _get_github_token()
    if not github_token:
        logger.warning("No GitHub token available — cannot post started comment")
        return None

    body = (
        "## \U0001f916 CodeBud AI Review\n\n"
        "> \u23f3 Analyzing your pull request...\n\n"
        "<sub>This comment will be updated with the full review shortly.</sub>"
    )

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"https://api.github.com/repos/{owner}/{repo_name}/issues/{pr_number}/comments",
                headers={
                    "Authorization": f"Bearer {github_token}",
                    "Accept": "application/vnd.github.v3+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
                json={"body": body},
            )
            resp.raise_for_status()
            comment_id = resp.json().get("id")
            logger.info("Posted 'AI Review Started' comment on %s/%s #%d (comment_id=%s)", owner, repo_name, pr_number, comment_id)
            return comment_id
    except Exception as exc:
        logger.error("Failed to post started comment on %s/%s #%d: %s", owner, repo_name, pr_number, exc)
        return None


@router.post("/github", response_model=WebhookResponse)
async def receive_github_webhook(
    request: Request,
    db: DbSession,
    x_hub_signature_256: str | None = Header(None),
    x_github_event: str | None = Header(None),
) -> WebhookResponse:
    """Receive and process webhooks from GitHub.

    Validates the webhook signature and dispatches the event
    to the appropriate handler (PR events, repo events).
    """
    raw_body = await request.body()
    logger.debug("Webhook raw body length: %d bytes", len(raw_body))

    # Validate signature
    if not _verify_github_signature(raw_body, x_hub_signature_256):
        logger.warning("Webhook signature verification FAILED (sig=%s)", x_hub_signature_256)
        raise WebhookValidationError()
    logger.debug("Webhook signature verified OK")

    payload_data = json.loads(raw_body)
    payload = GitHubWebhookPayload(**payload_data)

    event_type = x_github_event or ""
    action = payload.action or ""

    logger.info(
        "Received GitHub webhook: event=%s action=%s repo=%s sender=%s",
        event_type, action,
        payload.repository.full_name if payload.repository else "unknown",
        payload.sender.login if payload.sender else "unknown",
    )

    if event_type == "pull_request":
        return await _handle_pull_request_event(payload, action, db)
    elif event_type == "issue_comment":
        return await _handle_issue_comment_event(payload, action, db)
    elif event_type == "pull_request_review_comment":
        return await _handle_review_comment_event(payload, action, db)
    elif event_type == "repository":
        return await _handle_repository_event(payload, action, db)
    elif event_type == "installation":
        return await _handle_installation_event(payload, action, db)
    else:
        logger.info("Ignoring unhandled webhook event: %s", event_type)
        return WebhookResponse(status="ignored", message=f"Event '{event_type}' not handled")


# Keep the old Gitea endpoint for backwards compatibility
@router.post("/gitea", response_model=WebhookResponse)
async def receive_gitea_webhook(
    request: Request,
    db: DbSession,
    x_gitea_signature: str | None = Header(None),
    x_gitea_event: str | None = Header(None),
) -> WebhookResponse:
    """Legacy Gitea webhook endpoint — redirects to GitHub handler logic."""
    return WebhookResponse(status="ignored", message="Gitea webhooks deprecated, use GitHub")


async def _handle_issue_comment_event(
    payload: GitHubWebhookPayload, action: str, db
) -> WebhookResponse:
    """Handle issue_comment webhook events — reply when users mention/talk to the bot."""
    if action != "created":
        return WebhookResponse(status="ignored", message=f"Comment action '{action}' not handled")

    comment = payload.comment
    issue = payload.issue
    repo_data = payload.repository
    sender = payload.sender

    if not comment or not issue or not repo_data or not sender:
        return WebhookResponse(status="error", message="Missing comment/issue/repo data")

    # Only handle comments on PRs (issues with pull_request field)
    if not issue.pull_request:
        logger.debug("Ignoring comment on non-PR issue #%d", issue.number)
        return WebhookResponse(status="ignored", message="Not a PR comment")

    # Don't reply to bot's own comments (prevent infinite loop)
    if sender.login.endswith("[bot]"):
        logger.debug("Ignoring bot comment from %s", sender.login)
        return WebhookResponse(status="ignored", message="Bot comment ignored")

    # Check if the comment mentions @codebud or is a reply to the bot
    comment_body = comment.body.strip()
    mentions_bot = (
        "@codebud" in comment_body.lower()
        or "@codebud-ai" in comment_body.lower()
        or "codebud" in comment_body.lower().split("@")[-1:]
    )

    if not mentions_bot:
        logger.debug("Comment doesn't mention bot, ignoring: %s", comment_body[:100])
        return WebhookResponse(status="ignored", message="Bot not mentioned")

    logger.info(
        "Bot mentioned in comment on %s #%d by %s: %s",
        repo_data.full_name, issue.number, sender.login, comment_body[:100],
    )

    # Strip the @mention from the question
    user_question = comment_body
    for mention in ["@codebud-ai", "@codebud", "@CodeBud-AI", "@CodeBud"]:
        user_question = user_question.replace(mention, "").strip()

    owner = repo_data.full_name.split("/")[0] if "/" in repo_data.full_name else ""
    repo_name = repo_data.full_name.split("/")[1] if "/" in repo_data.full_name else repo_data.name

    # Add a reaction to the comment so user knows we saw it
    github_token = await _get_github_token()
    if github_token:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.post(
                    f"https://api.github.com/repos/{owner}/{repo_name}/issues/comments/{comment.id}/reactions",
                    headers={
                        "Authorization": f"Bearer {github_token}",
                        "Accept": "application/vnd.github.v3+json",
                        "X-GitHub-Api-Version": "2022-11-28",
                    },
                    json={"content": "eyes"},
                )
        except Exception:
            pass  # Reaction is nice-to-have, don't fail on it

    # Enqueue reply task
    try:
        pool = await _get_arq_pool()
        job = await pool.enqueue_job(
            "reply_comment",
            owner=owner,
            repo=repo_name,
            pr_number=issue.number,
            pr_title=issue.title,
            repo_full_name=repo_data.full_name,
            comment_id=comment.id,
            user_question=user_question,
            user_login=sender.login,
            _job_id=f"reply-{comment.id}",
        )
        await pool.close()
        logger.info("Enqueued reply task for %s #%d (job=%s)", repo_data.full_name, issue.number, job.job_id if job else "none")
    except Exception as exc:
        logger.error("Failed to enqueue reply task: %s", exc, exc_info=True)

    return WebhookResponse(
        status="processed",
        message=f"Reply to comment on {repo_data.full_name} #{issue.number} enqueued",
    )


async def _handle_review_comment_event(
    payload: GitHubWebhookPayload, action: str, db
) -> WebhookResponse:
    """Handle pull_request_review_comment events — reply to inline comments on diffs."""
    if action != "created":
        return WebhookResponse(status="ignored", message=f"Review comment action '{action}' not handled")

    comment = payload.comment
    pr_data = payload.pull_request
    repo_data = payload.repository
    sender = payload.sender

    if not comment or not pr_data or not repo_data or not sender:
        return WebhookResponse(status="error", message="Missing comment/pr/repo data")

    # Don't reply to bot's own comments
    if sender.login.endswith("[bot]"):
        return WebhookResponse(status="ignored", message="Bot comment ignored")

    comment_body = comment.body.strip()
    logger.info(
        "Review comment on %s #%d by %s: %s",
        repo_data.full_name, pr_data.number, sender.login, comment_body[:100],
    )

    # For inline review comments, always reply (the user is commenting on the bot's review)
    # Strip any @mentions
    user_question = comment_body
    for mention in ["@codebud-ai", "@codebud", "@CodeBud-AI", "@CodeBud"]:
        user_question = user_question.replace(mention, "").strip()

    if not user_question:
        return WebhookResponse(status="ignored", message="Empty question after stripping mentions")

    owner = repo_data.full_name.split("/")[0] if "/" in repo_data.full_name else ""
    repo_name = repo_data.full_name.split("/")[1] if "/" in repo_data.full_name else repo_data.name

    # Add a reaction
    github_token = await _get_github_token()
    if github_token:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                await client.post(
                    f"https://api.github.com/repos/{owner}/{repo_name}/pulls/comments/{comment.id}/reactions",
                    headers={
                        "Authorization": f"Bearer {github_token}",
                        "Accept": "application/vnd.github.v3+json",
                        "X-GitHub-Api-Version": "2022-11-28",
                    },
                    json={"content": "eyes"},
                )
        except Exception:
            pass

    # Enqueue reply task
    try:
        pool = await _get_arq_pool()
        job = await pool.enqueue_job(
            "reply_comment",
            owner=owner,
            repo=repo_name,
            pr_number=pr_data.number,
            pr_title=pr_data.title,
            repo_full_name=repo_data.full_name,
            comment_id=comment.id,
            user_question=user_question,
            user_login=sender.login,
            _job_id=f"reply-{comment.id}",
        )
        await pool.close()
        logger.info("Enqueued reply task for review comment on %s #%d (job=%s)", repo_data.full_name, pr_data.number, job.job_id if job else "none")
    except Exception as exc:
        logger.error("Failed to enqueue reply task: %s", exc, exc_info=True)

    return WebhookResponse(
        status="processed",
        message=f"Reply to review comment on {repo_data.full_name} #{pr_data.number} enqueued",
    )


async def _ensure_org_exists(db, org_name: str, payload: GitHubWebhookPayload) -> Organization:
    """Find or auto-create an Organization record from webhook data."""
    result = await db.execute(
        select(Organization).where(Organization.name == org_name)
    )
    org = result.scalar_one_or_none()
    if org is not None:
        return org

    # Auto-create the org
    org_data = payload.organization or {}
    org = Organization(
        name=org_name,
        description=org_data.get("description", ""),
        avatar_url=org_data.get("avatar_url", ""),
    )
    db.add(org)
    await db.flush()
    logger.info("Auto-created organization: %s", org_name)
    return org


async def _ensure_repo_exists(db, repo_data, org: Organization) -> Repository:
    """Find or auto-create a Repository record from webhook data."""
    result = await db.execute(
        select(Repository).where(Repository.gitea_id == repo_data.id)
    )
    repo = result.scalar_one_or_none()
    if repo is not None:
        return repo

    # Auto-create the repo
    repo = Repository(
        org_id=org.id,
        gitea_id=repo_data.id,
        name=repo_data.name,
        full_name=repo_data.full_name,
        clone_url=repo_data.clone_url,
        default_branch=repo_data.default_branch or "main",
        is_private=repo_data.private,
    )
    db.add(repo)
    await db.flush()
    logger.info("Auto-created repository: %s (github_id=%d)", repo_data.full_name, repo_data.id)
    return repo


async def _handle_pull_request_event(
    payload: GitHubWebhookPayload, action: str, db
) -> WebhookResponse:
    """Handle pull_request webhook events (opened, synchronize)."""
    if action not in ("opened", "synchronize", "synchronized", "reopened"):
        logger.info("Ignoring pull_request action: %s", action)
        return WebhookResponse(status="ignored", message=f"PR action '{action}' not handled")

    pr_data = payload.pull_request
    repo_data = payload.repository

    if not pr_data or not repo_data:
        logger.warning("Webhook missing pr_data=%s repo_data=%s", bool(pr_data), bool(repo_data))
        return WebhookResponse(status="error", message="Missing pull_request or repository data")

    logger.debug(
        "PR webhook: repo=%s pr=#%d title='%s' author=%s action=%s",
        repo_data.full_name, pr_data.number, pr_data.title, pr_data.user.login, action,
    )

    # Auto-create org + repo if they don't exist
    org_name = repo_data.full_name.split("/")[0] if "/" in repo_data.full_name else repo_data.name
    logger.debug("Ensuring org '%s' exists...", org_name)
    org = await _ensure_org_exists(db, org_name, payload)
    logger.debug("Ensuring repo '%s' (id=%d) exists...", repo_data.full_name, repo_data.id)
    repo = await _ensure_repo_exists(db, repo_data, org)

    # Upsert pull request (using gitea_number column for PR number)
    pr_result = await db.execute(
        select(PullRequest).where(
            and_(
                PullRequest.repo_id == repo.id,
                PullRequest.gitea_number == pr_data.number,
            )
        ).limit(1)
    )
    pr = pr_result.scalar_one_or_none()

    source_branch = ""
    target_branch = ""
    if pr_data.head and isinstance(pr_data.head, dict):
        source_branch = pr_data.head.get("ref", pr_data.head.get("label", ""))
    if pr_data.base and isinstance(pr_data.base, dict):
        target_branch = pr_data.base.get("ref", pr_data.base.get("label", ""))

    diff_stats = None
    if pr_data.additions is not None or pr_data.deletions is not None or pr_data.changed_files is not None:
        diff_stats = {
            "additions": pr_data.additions or 0,
            "deletions": pr_data.deletions or 0,
            "files_changed": pr_data.changed_files or 0,
        }

    if pr is None:
        pr = PullRequest(
            repo_id=repo.id,
            gitea_number=pr_data.number,
            title=pr_data.title,
            description=pr_data.body,
            author=pr_data.user.login,
            source_branch=source_branch,
            target_branch=target_branch,
            status=pr_data.state or "open",
            diff_stats=diff_stats,
        )
        db.add(pr)
        logger.info("Created PR record: %s #%d", repo.full_name, pr_data.number)
    else:
        pr.title = pr_data.title
        pr.description = pr_data.body
        pr.source_branch = source_branch
        pr.target_branch = target_branch
        pr.status = pr_data.state or "open"
        if diff_stats:
            pr.diff_stats = diff_stats
        logger.info("Updated PR record: %s #%d", repo.full_name, pr_data.number)

    await db.flush()
    logger.debug("DB flush complete for PR #%d (pr.id=%s)", pr_data.number, pr.id)

    # Enqueue AI review task via ARQ
    owner = repo.full_name.split("/")[0] if "/" in repo.full_name else ""
    repo_name = repo.full_name.split("/")[1] if "/" in repo.full_name else repo.name

    # On synchronize (new push), find the existing bot comment to edit.
    # On opened, post a new "started" comment.
    started_comment_id = None
    if action in ("synchronize", "synchronized"):
        started_comment_id = await _find_bot_comment(owner, repo_name, pr_data.number)
        if started_comment_id:
            logger.debug("Found existing bot comment %d to reuse", started_comment_id)
            # Update it to show "re-analyzing"
            github_token = await _get_github_token()
            if github_token:
                try:
                    async with httpx.AsyncClient(timeout=10.0) as client:
                        await client.patch(
                            f"https://api.github.com/repos/{owner}/{repo_name}/issues/comments/{started_comment_id}",
                            headers={
                                "Authorization": f"Bearer {github_token}",
                                "Accept": "application/vnd.github.v3+json",
                                "X-GitHub-Api-Version": "2022-11-28",
                            },
                            json={"body": (
                                "## \U0001f916 CodeBud AI Review\n\n"
                                "> \U0001f504 New commits pushed \u2014 re-analyzing...\n\n"
                                "<sub>This comment will be updated with the new review shortly.</sub>"
                            )},
                        )
                except Exception:
                    pass

    if not started_comment_id:
        logger.debug("Posting new 'AI Review Started' comment to %s/%s #%d", owner, repo_name, pr_data.number)
        started_comment_id = await _post_started_comment(owner, repo_name, pr_data.number)

    logger.debug("Comment ID for review: %s", started_comment_id)

    try:
        logger.debug("Connecting to ARQ Redis pool at %s", settings.redis_url)
        pool = await _get_arq_pool()
        job = await pool.enqueue_job(
            "review_pr",
            pr_id=str(pr.id),
            owner=owner,
            repo=repo_name,
            pr_number=pr_data.number,
            pr_title=pr_data.title,
            repo_full_name=repo.full_name,
            started_comment_id=started_comment_id,
            _job_id=f"review-{repo.full_name}-{pr_data.number}",
        )
        await pool.close()
        logger.info(
            "Enqueued AI review task for %s #%d (job=%s)",
            repo.full_name,
            pr_data.number,
            job.job_id if job else "none",
        )
    except Exception as exc:
        logger.error(
            "Failed to enqueue review task for %s #%d: %s",
            repo.full_name,
            pr_data.number,
            exc,
            exc_info=True,
        )

    # ── PR Impact Agent: post dependency graph on first PR open ─────
    if action == "opened":
        asyncio.create_task(
            _run_pr_impact_background(owner, repo_name, repo.full_name, pr_data.number)
        )

    return WebhookResponse(
        status="processed",
        message=f"PR #{pr_data.number} on {repo.full_name} {action} — AI review enqueued",
    )


async def _run_pr_impact_background(
    owner: str, repo_name: str, repo_full_name: str, pr_number: int,
) -> None:
    """Run the PR impact agent in background (non-blocking)."""
    try:
        github_token = await _get_github_token()
        if not github_token:
            logger.warning("PR impact agent: no GitHub token, skipping")
            return

        async with async_session_factory() as db:
            posted = await run_pr_impact_agent(
                db=db,
                owner=owner,
                repo_name=repo_name,
                repo_full_name=repo_full_name,
                pr_number=pr_number,
                github_token=github_token,
            )
            if posted:
                await db.commit()
                logger.info("PR impact agent posted comment on %s #%d", repo_full_name, pr_number)
            else:
                logger.info("PR impact agent: nothing to post for %s #%d", repo_full_name, pr_number)
    except Exception as exc:
        logger.error("PR impact agent failed for %s #%d: %s", repo_full_name, pr_number, exc, exc_info=True)


async def _handle_repository_event(
    payload: GitHubWebhookPayload, action: str, db
) -> WebhookResponse:
    """Handle repository webhook events (created, deleted)."""
    repo_data = payload.repository
    if not repo_data:
        return WebhookResponse(status="error", message="Missing repository data")

    if action == "created":
        org_name = repo_data.full_name.split("/")[0] if "/" in repo_data.full_name else None
        if not org_name:
            return WebhookResponse(status="skipped", message="Cannot determine org for repo")

        result = await db.execute(
            select(Organization).where(Organization.name == org_name)
        )
        org = result.scalar_one_or_none()
        if org is None:
            logger.info("Repo created in unknown org: %s", org_name)
            return WebhookResponse(
                status="skipped",
                message=f"Organization '{org_name}' not tracked",
            )

        existing = await db.execute(
            select(Repository).where(Repository.gitea_id == repo_data.id)
        )
        if existing.scalar_one_or_none() is not None:
            return WebhookResponse(status="skipped", message="Repository already exists")

        new_repo = Repository(
            org_id=org.id,
            gitea_id=repo_data.id,
            name=repo_data.name,
            full_name=repo_data.full_name,
            clone_url=repo_data.clone_url,
            default_branch=repo_data.default_branch or "main",
            is_private=repo_data.private,
        )
        db.add(new_repo)
        await db.flush()
        logger.info("Created repo record from webhook: %s", repo_data.full_name)
        return WebhookResponse(status="processed", message=f"Repository {repo_data.full_name} created")

    elif action == "deleted":
        result = await db.execute(
            select(Repository).where(Repository.gitea_id == repo_data.id)
        )
        repo = result.scalar_one_or_none()
        if repo is not None:
            await db.delete(repo)
            await db.flush()
            logger.info("Deleted repo record from webhook: %s", repo_data.full_name)
            return WebhookResponse(status="processed", message=f"Repository {repo_data.full_name} deleted")
        return WebhookResponse(status="skipped", message="Repository not found in DB")

    else:
        logger.info("Ignoring repository action: %s", action)
        return WebhookResponse(status="ignored", message=f"Repository action '{action}' not handled")


async def _handle_installation_event(
    payload: GitHubWebhookPayload, action: str, db
) -> WebhookResponse:
    """Handle GitHub App installation events.

    On 'created': auto-import the org and all accessible repos, then enqueue PR sync.
    On 'deleted': clean up org data.
    """
    installation = payload.installation
    if not installation:
        return WebhookResponse(status="error", message="Missing installation data")

    installation_id = installation.get("id")
    account = installation.get("account", {})
    org_name = account.get("login", "")
    account_type = account.get("type", "User")
    avatar_url = account.get("avatar_url", "")

    if not org_name:
        return WebhookResponse(status="error", message="Cannot determine org name from installation")

    logger.info("Installation event: action=%s org=%s installation_id=%s", action, org_name, installation_id)

    if action == "created" or action == "added":
        # 1. Upsert Organization
        from sqlalchemy import and_
        result = await db.execute(select(Organization).where(Organization.name == org_name))
        org = result.scalar_one_or_none()
        if org is None:
            org = Organization(
                name=org_name,
                description=f"GitHub {'Organization' if account_type == 'Organization' else 'User'}: {org_name}",
                avatar_url=avatar_url,
                settings={
                    "github_installation_id": installation_id,
                    "sync_status": "syncing",
                    "sync_repos_total": 0,
                },
            )
            db.add(org)
            await db.flush()
            logger.info("Auto-created org: %s", org_name)
        else:
            current_settings = org.settings or {}
            current_settings["github_installation_id"] = installation_id
            current_settings["sync_status"] = "syncing"
            org.settings = current_settings
            org.avatar_url = avatar_url
            await db.flush()

        org_id = org.id

        # 2. Get full repo list from GitHub API using installation token
        try:
            repos_data = await list_installation_repos(
                settings.github_app_id,
                installation_id,
                settings.github_app_private_key_path,
            )
            logger.info("Fetched %d repos from GitHub API for %s", len(repos_data), org_name)
        except Exception as exc:
            logger.warning("Could not fetch repos from API, using webhook payload: %s", exc)
            repos_data = payload.repositories or []

        # 3. Upsert repos
        repo_count = 0
        for gr in repos_data:
            repo_id = gr.get("id")
            if not repo_id:
                continue
            existing = await db.execute(
                select(Repository).where(Repository.gitea_id == repo_id)
            )
            repo = existing.scalar_one_or_none()
            full_name = gr.get("full_name", "")
            name = gr.get("name", full_name.split("/")[-1] if "/" in full_name else full_name)
            if repo is None:
                repo = Repository(
                    org_id=org_id,
                    gitea_id=repo_id,
                    name=name,
                    full_name=full_name,
                    description=gr.get("description"),
                    clone_url=gr.get("clone_url"),
                    default_branch=gr.get("default_branch", "main"),
                    language=gr.get("language"),
                    is_private=gr.get("private", False),
                    is_archived=gr.get("archived", False),
                )
                db.add(repo)
            else:
                repo.name = name
                repo.full_name = full_name
                repo.description = gr.get("description", repo.description)
                repo.clone_url = gr.get("clone_url", repo.clone_url)
                repo.language = gr.get("language", repo.language)
                repo.org_id = org_id
            repo_count += 1

        await db.flush()

        # Update org settings with total repo count
        current_settings = org.settings or {}
        current_settings["sync_repos_total"] = repo_count
        org.settings = current_settings
        await db.flush()

        logger.info("Upserted %d repos for org %s", repo_count, org_name)

        # 4. Enqueue PR sync worker job
        try:
            pool = await _get_arq_pool()
            job = await pool.enqueue_job(
                "sync_installation_prs",
                org_id=str(org_id),
                org_name=org_name,
                installation_id=installation_id,
                _job_id=f"sync-prs-{org_name}",
            )
            await pool.close()
            logger.info("Enqueued sync_installation_prs for %s (job=%s)", org_name, job.job_id if job else "none")
        except Exception as exc:
            logger.error("Failed to enqueue PR sync for %s: %s", org_name, exc)

        return WebhookResponse(
            status="processed",
            message=f"Installation created for {org_name}: {repo_count} repos imported, PR sync enqueued",
        )

    elif action == "deleted":
        result = await db.execute(select(Organization).where(Organization.name == org_name))
        org = result.scalar_one_or_none()
        if org:
            current_settings = org.settings or {}
            current_settings["sync_status"] = "uninstalled"
            org.settings = current_settings
            await db.flush()
            logger.info("Marked org %s as uninstalled", org_name)
        return WebhookResponse(status="processed", message=f"Installation deleted for {org_name}")

    else:
        return WebhookResponse(status="ignored", message=f"Installation action '{action}' not handled")
