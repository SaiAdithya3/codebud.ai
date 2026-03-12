"""PR Impact Agent — posts a Mermaid dependency graph comment on new PRs.

When a PR is opened, this agent:
1. Looks up the repo in the dependency graph
2. Finds all directly connected repos (consumers + providers)
3. Builds a Mermaid diagram highlighting the PR repo and likely-impacted repos
4. Posts the diagram as a GitHub PR comment
"""

import logging
from uuid import UUID

import httpx
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.repo_dependency import RepoDependency
from app.models.repository import Repository

logger = logging.getLogger(__name__)

# Dependency type labels for the diagram
DEP_TYPE_LABELS = {
    "api_consumer": "API",
    "package": "Package",
    "env_config": "Env/Config",
    "docker": "Docker",
    "shared_db": "Shared DB",
    "shared_schema": "Schema",
    "unknown": "Link",
}

# Mermaid edge styles per dependency type
DEP_TYPE_STYLES = {
    "api_consumer": "-.->",   # dashed = API call
    "package": "-->",          # solid = package import
    "env_config": "-..->",     # dotted
    "docker": "-->",
    "shared_db": "<-->",       # bidirectional
    "shared_schema": "<-->",
    "unknown": "-->",
}


async def build_impact_mermaid(
    db: AsyncSession,
    repo_id: UUID,
    org_id: UUID,
) -> tuple[str, list[str]] | None:
    """Build a Mermaid diagram of repos impacted by changes to the given repo.

    Returns (mermaid_string, list_of_impacted_repo_names) or None if no edges.
    """
    # Fetch all edges involving this repo (as source or target)
    result = await db.execute(
        select(RepoDependency).where(
            RepoDependency.org_id == org_id,
            or_(
                RepoDependency.source_repo_id == repo_id,
                RepoDependency.target_repo_id == repo_id,
            ),
        )
    )
    direct_edges = result.scalars().all()

    if not direct_edges:
        return None

    # Collect all repo IDs we need
    repo_ids: set[UUID] = {repo_id}
    for edge in direct_edges:
        repo_ids.add(edge.source_repo_id)
        repo_ids.add(edge.target_repo_id)

    # Also fetch 2nd-degree edges (repos connected to the direct neighbors)
    neighbor_ids = repo_ids - {repo_id}
    second_degree_edges: list[RepoDependency] = []
    if neighbor_ids:
        result2 = await db.execute(
            select(RepoDependency).where(
                RepoDependency.org_id == org_id,
                or_(
                    RepoDependency.source_repo_id.in_(neighbor_ids),
                    RepoDependency.target_repo_id.in_(neighbor_ids),
                ),
            )
        )
        second_degree_edges = list(result2.scalars().all())
        for edge in second_degree_edges:
            repo_ids.add(edge.source_repo_id)
            repo_ids.add(edge.target_repo_id)

    all_edges = list(direct_edges) + second_degree_edges

    # Deduplicate edges
    seen_edge_keys: set[tuple[UUID, UUID, str]] = set()
    unique_edges: list[RepoDependency] = []
    for edge in all_edges:
        key = (edge.source_repo_id, edge.target_repo_id, edge.dependency_type)
        if key not in seen_edge_keys:
            seen_edge_keys.add(key)
            unique_edges.append(edge)

    # Load repo names
    result = await db.execute(
        select(Repository).where(Repository.id.in_(repo_ids))
    )
    repos = {r.id: r for r in result.scalars().all()}

    if len(repos) < 2:
        return None

    pr_repo = repos.get(repo_id)
    if not pr_repo:
        return None

    # Identify impacted repos: consumers of this repo (source_repo depends on this repo)
    # i.e. edges where target_repo_id == repo_id → source is a consumer that may need updating
    impacted_ids: set[UUID] = set()
    for edge in direct_edges:
        if edge.target_repo_id == repo_id:
            # source_repo consumes this repo → impacted
            impacted_ids.add(edge.source_repo_id)
        if edge.source_repo_id == repo_id:
            # this repo consumes target → provider (show but not "impacted")
            pass

    impacted_names = [repos[rid].name for rid in impacted_ids if rid in repos]

    # Build Mermaid flowchart
    lines = ["flowchart LR"]

    # Sanitize node id for mermaid (no hyphens, dots etc)
    def node_id(rid: UUID) -> str:
        r = repos.get(rid)
        if not r:
            return f"unknown_{str(rid)[:8]}"
        return r.name.replace("-", "_").replace(".", "_").replace(" ", "_")

    def node_label(rid: UUID) -> str:
        r = repos.get(rid)
        return r.name if r else "?"

    # Define nodes with styles
    for rid, r in repos.items():
        nid = node_id(rid)
        lang = r.language or ""
        lang_suffix = f"\\n({lang})" if lang else ""
        if rid == repo_id:
            # PR repo — highlight with double-bracket shape
            lines.append(f'    {nid}[["🔀 {r.name}{lang_suffix}"]]')
        elif rid in impacted_ids:
            # Impacted — stadium shape (rounded)
            lines.append(f'    {nid}(["⚠️ {r.name}{lang_suffix}"])')
        else:
            lines.append(f'    {nid}["{r.name}{lang_suffix}"]')

    # Define edges
    for edge in unique_edges:
        src = node_id(edge.source_repo_id)
        tgt = node_id(edge.target_repo_id)
        arrow = DEP_TYPE_STYLES.get(edge.dependency_type, "-->")
        label = DEP_TYPE_LABELS.get(edge.dependency_type, edge.dependency_type)
        lines.append(f"    {src} {arrow}|{label}| {tgt}")

    # Style classes
    lines.append("")
    lines.append(f"    style {node_id(repo_id)} fill:#3b82f6,stroke:#1d4ed8,color:#fff,stroke-width:3px")
    for rid in impacted_ids:
        lines.append(f"    style {node_id(rid)} fill:#f59e0b,stroke:#d97706,color:#fff,stroke-width:2px")

    mermaid = "\n".join(lines)
    return mermaid, impacted_names


def format_impact_comment(
    repo_name: str,
    pr_number: int,
    mermaid: str,
    impacted_names: list[str],
) -> str:
    """Format the PR impact comment body with Mermaid diagram."""
    impact_section = ""
    if impacted_names:
        repos_list = ", ".join(f"**{name}**" for name in impacted_names)
        impact_section = (
            f"\n### ⚠️ Likely Repos to Update\n\n"
            f"Changes in `{repo_name}` may affect: {repos_list}\n\n"
            f"These repos consume `{repo_name}` — verify they still work after this PR merges.\n"
        )
    else:
        impact_section = (
            f"\n> No downstream consumers found — this PR is unlikely to break other repos.\n"
        )

    return (
        f"## 🗺️ Dependency Impact Map\n\n"
        f"```mermaid\n{mermaid}\n```\n"
        f"{impact_section}\n"
        f"---\n"
        f"<sub>🤖 Generated by **CodeBud** dependency agent</sub>"
    )


async def post_impact_comment(
    owner: str,
    repo_name: str,
    pr_number: int,
    comment_body: str,
    github_token: str,
) -> int | None:
    """Post (or update) the impact comment on the PR."""
    headers = {
        "Authorization": f"Bearer {github_token}",
        "Accept": "application/vnd.github.v3+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    # Check if we already posted an impact comment on this PR
    existing_comment_id = None
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"https://api.github.com/repos/{owner}/{repo_name}/issues/{pr_number}/comments",
                headers=headers,
                params={"per_page": 100},
            )
            if resp.status_code == 200:
                for comment in resp.json():
                    if "Dependency Impact Map" in comment.get("body", ""):
                        existing_comment_id = comment["id"]
                        break
    except Exception as exc:
        logger.warning("Failed to check existing impact comments: %s", exc)

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            if existing_comment_id:
                # Update existing
                resp = await client.patch(
                    f"https://api.github.com/repos/{owner}/{repo_name}/issues/comments/{existing_comment_id}",
                    headers=headers,
                    json={"body": comment_body},
                )
            else:
                # Post new
                resp = await client.post(
                    f"https://api.github.com/repos/{owner}/{repo_name}/issues/{pr_number}/comments",
                    headers=headers,
                    json={"body": comment_body},
                )
            resp.raise_for_status()
            comment_id = resp.json().get("id")
            logger.info(
                "Posted impact comment on %s/%s #%d (comment_id=%s)",
                owner, repo_name, pr_number, comment_id,
            )
            return comment_id
    except Exception as exc:
        logger.error(
            "Failed to post impact comment on %s/%s #%d: %s",
            owner, repo_name, pr_number, exc,
        )
        return None


async def run_pr_impact_agent(
    db: AsyncSession,
    owner: str,
    repo_name: str,
    repo_full_name: str,
    pr_number: int,
    github_token: str,
) -> bool:
    """Main entry point: look up repo, build impact diagram, post comment.

    Returns True if a comment was posted, False otherwise.
    """
    # Find the repo in DB
    result = await db.execute(
        select(Repository).where(Repository.full_name == repo_full_name)
    )
    repo = result.scalar_one_or_none()

    if not repo:
        logger.info("PR impact agent: repo %s not found in DB, skipping", repo_full_name)
        return False

    # Build the mermaid diagram
    impact = await build_impact_mermaid(db, repo.id, repo.org_id)

    if not impact:
        logger.info("PR impact agent: no dependency edges for %s, skipping comment", repo_full_name)
        return False

    mermaid, impacted_names = impact

    # Format and post
    comment_body = format_impact_comment(repo_name, pr_number, mermaid, impacted_names)

    comment_id = await post_impact_comment(
        owner, repo_name, pr_number, comment_body, github_token,
    )

    return comment_id is not None
