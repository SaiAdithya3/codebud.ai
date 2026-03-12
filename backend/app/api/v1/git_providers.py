"""Git provider management routes with OAuth App installation flow.

Flow:
1. GET /git-providers/available — shows preconfigured providers from env vars
2. POST /organizations/{org_id}/git-providers/install/{provider_type} — creates record + redirects to OAuth
3. GET /git-providers/callback — OAuth callback, stores tokens
4. GET /git-providers/{id}/orgs — lists orgs from provider so user can pick
5. POST /git-providers/{id}/sync — syncs repos from a chosen provider org
"""

import logging
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from uuid import UUID

import httpx
from fastapi import APIRouter, Query
from fastapi.responses import RedirectResponse
from sqlalchemy import and_, select

from app.api.deps import CurrentUser, DbSession
from app.config import settings
from app.core.exceptions import AuthorizationError, NotFoundError, CodeBudException
from app.models.git_provider import GitProvider
from app.models.organization import OrgMember, Organization
from app.models.pull_request import PullRequest
from app.models.repository import Repository
from app.schemas.git_provider import (
    GitProviderRead,
    GitProviderTestResponse,
)
from app.services.gitea import GiteaClient

logger = logging.getLogger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_provider_credentials(provider_type: str) -> dict:
    """Get OAuth credentials for a provider type from env vars."""
    if provider_type == "gitea":
        if not settings.gitea_client_id or not settings.gitea_url:
            raise CodeBudException("Gitea is not configured", code="PROVIDER_NOT_CONFIGURED")
        return {
            "base_url": settings.gitea_url,
            "client_id": settings.gitea_client_id,
            "client_secret": settings.gitea_client_secret,
            "webhook_secret": settings.gitea_webhook_secret,
        }
    elif provider_type == "github":
        if not settings.github_client_id:
            raise CodeBudException("GitHub is not configured", code="PROVIDER_NOT_CONFIGURED")
        return {
            "base_url": "https://github.com",
            "client_id": settings.github_client_id,
            "client_secret": settings.github_client_secret,
            "webhook_secret": "",
        }
    raise CodeBudException(f"Unknown provider type: {provider_type}", code="INVALID_PROVIDER")


async def _verify_org_membership(db, user_id: UUID, org_id: UUID) -> OrgMember:
    result = await db.execute(
        select(OrgMember).where(
            and_(OrgMember.user_id == user_id, OrgMember.org_id == org_id)
        )
    )
    membership = result.scalar_one_or_none()
    if membership is None:
        raise AuthorizationError("You are not a member of this organization")
    return membership


async def _get_provider_or_404(db, provider_id: UUID) -> GitProvider:
    result = await db.execute(select(GitProvider).where(GitProvider.id == provider_id))
    provider = result.scalar_one_or_none()
    if provider is None:
        raise NotFoundError("GitProvider", str(provider_id))
    return provider


def _build_authorize_url(provider_type: str, client_id: str, base_url: str, state: str) -> str:
    redirect_uri = f"{settings.backend_url}/api/v1/git-providers/callback"

    if provider_type == "gitea":
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "state": state,
        }
        return f"{base_url.rstrip('/')}/login/oauth/authorize?{urlencode(params)}"

    elif provider_type == "github":
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": "repo,read:org,read:user",
            "state": state,
        }
        return f"https://github.com/login/oauth/authorize?{urlencode(params)}"

    raise CodeBudException(f"Unsupported provider type: {provider_type}")


async def _exchange_code_for_tokens(provider: GitProvider, code: str) -> dict:
    redirect_uri = f"{settings.backend_url}/api/v1/git-providers/callback"
    creds = _get_provider_credentials(provider.provider_type)

    if provider.provider_type == "gitea":
        url = f"{creds['base_url'].rstrip('/')}/login/oauth/access_token"
        data = {
            "grant_type": "authorization_code",
            "code": code,
            "client_id": creds["client_id"],
            "client_secret": creds["client_secret"],
            "redirect_uri": redirect_uri,
        }
    elif provider.provider_type == "github":
        url = "https://github.com/login/oauth/access_token"
        data = {
            "client_id": creds["client_id"],
            "client_secret": creds["client_secret"],
            "code": code,
        }
    else:
        raise CodeBudException(f"Unsupported provider: {provider.provider_type}")

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, data=data, headers={"Accept": "application/json"})
        resp.raise_for_status()
        return resp.json()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get("/git-providers/available")
async def list_available_providers() -> dict:
    """List preconfigured VCS providers from environment variables.

    No auth required — used by the connect page to show available options.
    """
    return {"providers": settings.available_git_providers}


@router.post("/organizations/{org_id}/git-providers/install/{provider_type}")
async def install_provider(
    org_id: UUID,
    provider_type: str,
    current_user: CurrentUser,
    db: DbSession,
) -> dict:
    """One-click install: creates provider record and returns OAuth URL.

    Provider credentials come from env vars — user just clicks install.
    Frontend redirects the browser to the returned authorize_url.
    """
    await _verify_org_membership(db, current_user.id, org_id)
    creds = _get_provider_credentials(provider_type)

    # Check if already installed for this org
    existing = await db.execute(
        select(GitProvider).where(
            and_(GitProvider.org_id == org_id, GitProvider.provider_type == provider_type)
        )
    )
    provider = existing.scalar_one_or_none()

    if provider is None:
        provider = GitProvider(
            org_id=org_id,
            provider_type=provider_type,
            display_name=provider_type.capitalize(),
            base_url=creds["base_url"],
            client_id=creds["client_id"],
            client_secret=creds["client_secret"],
            webhook_secret=creds.get("webhook_secret", ""),
            installation_status="pending",
            is_active=True,
        )
        db.add(provider)
        await db.flush()
        await db.refresh(provider)
    elif provider.installation_status == "installed":
        return {
            "already_installed": True,
            "provider_id": str(provider.id),
        }

    authorize_url = _build_authorize_url(
        provider_type, creds["client_id"], creds["base_url"], str(provider.id)
    )
    return {"authorize_url": authorize_url, "provider_id": str(provider.id)}


@router.get("/git-providers/callback")
async def oauth_callback(
    db: DbSession,
    code: str = Query(...),
    state: str = Query(...),
) -> RedirectResponse:
    """OAuth callback — exchanges code for tokens, redirects to frontend.

    No auth required — this is a redirect from the provider.
    """
    try:
        provider_id = UUID(state)
    except ValueError:
        return RedirectResponse(
            url=f"{settings.frontend_url}/dashboard/connect?error=invalid_state",
            status_code=302,
        )

    provider = (await db.execute(
        select(GitProvider).where(GitProvider.id == provider_id)
    )).scalar_one_or_none()

    if provider is None:
        return RedirectResponse(
            url=f"{settings.frontend_url}/dashboard/connect?error=provider_not_found",
            status_code=302,
        )

    try:
        token_data = await _exchange_code_for_tokens(provider, code)
    except Exception as exc:
        logger.error("OAuth token exchange failed for %s: %s", provider_id, exc)
        provider.installation_status = "error"
        await db.flush()
        return RedirectResponse(
            url=f"{settings.frontend_url}/dashboard/connect?error=token_exchange_failed",
            status_code=302,
        )

    provider.access_token = token_data.get("access_token")
    provider.refresh_token = token_data.get("refresh_token")
    provider.scopes = token_data.get("scope") or token_data.get("scopes")

    expires_in = token_data.get("expires_in")
    if expires_in:
        try:
            provider.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(expires_in))
        except (ValueError, TypeError):
            pass

    provider.installation_status = "installed"
    await db.flush()

    logger.info("OAuth installed: %s (%s)", provider.display_name, provider_id)
    return RedirectResponse(
        url=f"{settings.frontend_url}/dashboard/connect?installed={provider_id}",
        status_code=302,
    )


@router.get("/git-providers/{provider_id}/orgs")
async def list_provider_orgs(
    provider_id: UUID, current_user: CurrentUser, db: DbSession
) -> dict:
    """List organizations/groups available on a provider after OAuth install.

    User picks which org to sync repos from.
    """
    provider = await _get_provider_or_404(db, provider_id)
    await _verify_org_membership(db, current_user.id, provider.org_id)

    if provider.installation_status != "installed":
        raise CodeBudException("Provider not installed yet", code="PROVIDER_NOT_INSTALLED")

    orgs = []

    if provider.provider_type == "gitea":
        client = GiteaClient(base_url=provider.base_url, access_token=provider.access_token)
        gitea_orgs = await client.list_user_orgs()
        user_info = await client.get_user()
        orgs = [
            {"id": o["id"], "name": o.get("username", o.get("name", "")),
             "description": o.get("description", ""), "avatar_url": o.get("avatar_url", ""),
             "type": "organization"}
            for o in gitea_orgs
        ]
        orgs.insert(0, {
            "id": user_info["id"],
            "name": user_info.get("login", user_info.get("username", "")),
            "description": "Personal repositories",
            "avatar_url": user_info.get("avatar_url", ""),
            "type": "user",
        })

    elif provider.provider_type == "github":
        headers = {"Accept": "application/vnd.github+json", "Authorization": f"Bearer {provider.access_token}"}
        async with httpx.AsyncClient(timeout=30.0) as client:
            # Get user
            user_resp = await client.get("https://api.github.com/user", headers=headers)
            if user_resp.status_code == 200:
                user = user_resp.json()
                orgs.append({
                    "id": user["id"], "name": user["login"],
                    "description": "Personal repositories",
                    "avatar_url": user.get("avatar_url", ""), "type": "user",
                })
            # Get orgs
            org_resp = await client.get("https://api.github.com/user/orgs", headers=headers, params={"per_page": 100})
            if org_resp.status_code == 200:
                for o in org_resp.json():
                    orgs.append({
                        "id": o["id"], "name": o["login"],
                        "description": o.get("description", ""),
                        "avatar_url": o.get("avatar_url", ""), "type": "organization",
                    })

    return {"orgs": orgs, "provider_id": str(provider_id), "provider_type": provider.provider_type}


@router.post("/git-providers/{provider_id}/sync")
async def sync_provider_repos(
    provider_id: UUID,
    current_user: CurrentUser,
    db: DbSession,
    org_name: str = Query(..., description="Organization/user name on the provider to sync from"),
) -> dict:
    """Fast sync: pulls repo metadata only. PRs come via webhooks."""
    provider = await _get_provider_or_404(db, provider_id)
    await _verify_org_membership(db, current_user.id, provider.org_id)

    if provider.installation_status != "installed":
        raise CodeBudException("Provider not installed", code="PROVIDER_NOT_INSTALLED")

    codebud_org_id = provider.org_id
    synced_count = 0

    async def _upsert_repo(gr: dict):
        nonlocal synced_count
        repo_result = await db.execute(
            select(Repository).where(
                and_(Repository.gitea_id == gr["id"], Repository.org_id == codebud_org_id)
            )
        )
        repo = repo_result.scalar_one_or_none()
        if repo is None:
            repo = Repository(
                org_id=codebud_org_id, gitea_id=gr["id"], name=gr["name"],
                full_name=gr["full_name"], description=gr.get("description"),
                default_branch=gr.get("default_branch", "main"), language=gr.get("language"),
                clone_url=gr.get("clone_url"), is_private=gr.get("private", False),
                is_archived=gr.get("archived", False),
            )
            db.add(repo)
        else:
            repo.name = gr["name"]
            repo.full_name = gr["full_name"]
            repo.description = gr.get("description")
            repo.clone_url = gr.get("clone_url")
            repo.language = gr.get("language")
        synced_count += 1

    if provider.provider_type == "gitea":
        client = GiteaClient(base_url=provider.base_url, access_token=provider.access_token)
        try:
            repos_data = await client.list_org_repos(org_name)
        except Exception:
            repos_data = []
            page = 1
            async with httpx.AsyncClient(timeout=30.0) as hc:
                while True:
                    resp = await hc.get(
                        f"{provider.base_url.rstrip('/')}/api/v1/users/{org_name}/repos",
                        headers={"Authorization": f"token {provider.access_token}", "Accept": "application/json"},
                        params={"page": page, "limit": 50},
                    )
                    if resp.status_code != 200:
                        break
                    batch = resp.json()
                    if not batch:
                        break
                    repos_data.extend(batch)
                    if len(batch) < 50:
                        break
                    page += 1
        for gr in repos_data:
            await _upsert_repo(gr)

    elif provider.provider_type == "github":
        headers = {"Accept": "application/vnd.github+json", "Authorization": f"Bearer {provider.access_token}"}
        page = 1
        async with httpx.AsyncClient(timeout=30.0) as client:
            while True:
                resp = await client.get(
                    f"https://api.github.com/orgs/{org_name}/repos",
                    headers=headers, params={"page": page, "per_page": 100},
                )
                if resp.status_code == 404:
                    resp = await client.get(
                        f"https://api.github.com/users/{org_name}/repos",
                        headers=headers, params={"page": page, "per_page": 100},
                    )
                if resp.status_code != 200:
                    break
                repos = resp.json()
                if not repos:
                    break
                for gr in repos:
                    await _upsert_repo(gr)
                if len(repos) < 100:
                    break
                page += 1

    await db.flush()

    # --- Also sync open PRs for all repos in this org ---
    pr_count = 0
    # Re-fetch repos to get their IDs
    repo_result = await db.execute(
        select(Repository).where(Repository.org_id == codebud_org_id)
    )
    all_repos = repo_result.scalars().all()

    for repo in all_repos:
        try:
            pr_list = []
            owner = repo.full_name.split("/")[0] if "/" in repo.full_name else org_name
            repo_name = repo.full_name.split("/")[1] if "/" in repo.full_name else repo.name

            if provider.provider_type == "gitea":
                async with httpx.AsyncClient(timeout=30.0) as hc:
                    page = 1
                    while True:
                        resp = await hc.get(
                            f"{provider.base_url.rstrip('/')}/api/v1/repos/{owner}/{repo_name}/pulls",
                            headers={"Authorization": f"token {provider.access_token}", "Accept": "application/json"},
                            params={"state": "open", "page": page, "limit": 50},
                        )
                        if resp.status_code != 200:
                            break
                        batch = resp.json()
                        if not batch:
                            break
                        pr_list.extend(batch)
                        if len(batch) < 50:
                            break
                        page += 1

            elif provider.provider_type == "github":
                async with httpx.AsyncClient(timeout=30.0) as hc:
                    page = 1
                    while True:
                        resp = await hc.get(
                            f"https://api.github.com/repos/{owner}/{repo_name}/pulls",
                            headers={"Accept": "application/vnd.github+json", "Authorization": f"Bearer {provider.access_token}"},
                            params={"state": "open", "page": page, "per_page": 100},
                        )
                        if resp.status_code != 200:
                            break
                        batch = resp.json()
                        if not batch:
                            break
                        pr_list.extend(batch)
                        if len(batch) < 100:
                            break
                        page += 1

            for pr_data in pr_list:
                pr_number = pr_data.get("number", 0)
                existing = await db.execute(
                    select(PullRequest).where(
                        and_(PullRequest.repo_id == repo.id, PullRequest.gitea_number == pr_number)
                    )
                )
                pr = existing.scalar_one_or_none()

                # Extract branches
                head = pr_data.get("head") or {}
                base = pr_data.get("base") or {}
                source_branch = head.get("ref", head.get("label", "")) if isinstance(head, dict) else ""
                target_branch = base.get("ref", base.get("label", "")) if isinstance(base, dict) else ""

                # Extract author
                user_data = pr_data.get("user") or {}
                author = user_data.get("login", user_data.get("username", "unknown"))

                # Diff stats
                diff_stats = None
                if pr_data.get("additions") is not None or pr_data.get("deletions") is not None:
                    diff_stats = {
                        "additions": pr_data.get("additions", 0),
                        "deletions": pr_data.get("deletions", 0),
                        "files_changed": pr_data.get("changed_files", 0),
                    }

                status = pr_data.get("state", "open")
                if pr_data.get("merged"):
                    status = "merged"

                if pr is None:
                    pr = PullRequest(
                        repo_id=repo.id,
                        gitea_number=pr_number,
                        title=pr_data.get("title", ""),
                        description=pr_data.get("body"),
                        author=author,
                        source_branch=source_branch,
                        target_branch=target_branch,
                        status=status,
                        diff_stats=diff_stats,
                    )
                    db.add(pr)
                    pr_count += 1
                else:
                    pr.title = pr_data.get("title", pr.title)
                    pr.description = pr_data.get("body", pr.description)
                    pr.source_branch = source_branch
                    pr.target_branch = target_branch
                    pr.status = status
                    if diff_stats:
                        pr.diff_stats = diff_stats

        except Exception as exc:
            logger.warning("Failed to sync PRs for %s: %s", repo.full_name, exc)
            continue

    await db.flush()
    provider.last_synced_at = datetime.now(timezone.utc)
    await db.flush()

    return {
        "message": f"Synced {synced_count} repositories and {pr_count} pull requests",
        "synced_count": synced_count,
        "pr_count": pr_count,
    }


@router.get("/organizations/{org_id}/git-providers", response_model=list[GitProviderRead])
async def list_git_providers(
    org_id: UUID, current_user: CurrentUser, db: DbSession
) -> list[GitProviderRead]:
    await _verify_org_membership(db, current_user.id, org_id)
    result = await db.execute(select(GitProvider).where(GitProvider.org_id == org_id))
    return [GitProviderRead.model_validate(p) for p in result.scalars().all()]


@router.delete("/git-providers/{provider_id}", status_code=204)
async def delete_git_provider(
    provider_id: UUID, current_user: CurrentUser, db: DbSession
) -> None:
    provider = await _get_provider_or_404(db, provider_id)
    await _verify_org_membership(db, current_user.id, provider.org_id)
    await db.delete(provider)
    await db.flush()


@router.post("/git-providers/{provider_id}/test", response_model=GitProviderTestResponse)
async def test_git_provider(
    provider_id: UUID, current_user: CurrentUser, db: DbSession
) -> GitProviderTestResponse:
    provider = await _get_provider_or_404(db, provider_id)
    await _verify_org_membership(db, current_user.id, provider.org_id)

    headers: dict[str, str] = {"Accept": "application/json"}
    if provider.access_token:
        if provider.provider_type == "gitea":
            headers["Authorization"] = f"token {provider.access_token}"
        else:
            headers["Authorization"] = f"Bearer {provider.access_token}"

    url_map = {
        "gitea": f"{provider.base_url.rstrip('/')}/api/v1/version",
        "github": "https://api.github.com",
    }
    target_url = url_map.get(provider.provider_type, "")

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(target_url, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                version = data.get("version") or data.get("git_commit_id")
                return GitProviderTestResponse(connected=True, version=version)
            return GitProviderTestResponse(connected=False, error=f"HTTP {resp.status_code}")
    except Exception as exc:
        return GitProviderTestResponse(connected=False, error=str(exc))
