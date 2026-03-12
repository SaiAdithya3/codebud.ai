"""Knowledge Agent: queries the knowledge graph for PR context and impact.

Unlike other agents that analyze the diff directly, the Knowledge Agent
provides *context* from the pre-built knowledge graph. It:
1. Looks up summaries for changed files.
2. Finds dependent files via the dependency graph.
3. Walks up the tree (folder → repo → org) to gather context.
4. Produces a blast radius report with affected files and risk areas.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import AgentResult, BaseAgent, Finding, ReviewContext
from app.models.code_entity import CodeEntity
from app.models.dependency import Dependency
from app.models.knowledge import KnowledgeNode
from app.providers.base import Message

logger = logging.getLogger(__name__)


@dataclass
class KnowledgeContext:
    """Rich context from the knowledge graph, attached to ReviewContext."""

    changed_file_summaries: list[dict] = field(default_factory=list)
    affected_files: list[dict] = field(default_factory=list)
    folder_context: str = ""
    repo_context: str = ""
    org_context: str = ""
    cross_repo_impacts: list[dict] = field(default_factory=list)
    blast_radius_summary: str = ""
    overall_risk: str = "low"


class KnowledgeAgent(BaseAgent):
    """Queries the pre-built knowledge graph to provide rich PR context.

    Runs BEFORE other review agents (alongside or after ContextAgent).
    Its output is attached to ReviewContext so all other agents can see
    the full picture: what code does, how files relate, and what might break.
    """

    name = "knowledge"
    description = (
        "Query the code knowledge graph to identify blast radius, "
        "affected files, and provide rich context for other agents"
    )
    model_tier = "balanced"

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def analyze(self, context: ReviewContext) -> AgentResult:
        """Query the knowledge graph and produce impact findings.

        Args:
            context: The shared review context with PR and diff data.

        Returns:
            AgentResult with blast radius findings and a KnowledgeContext summary.
        """
        repo_id = context.repo.id
        org_id = context.repo.org_id

        # Get changed file paths from the diff
        changed_paths = [f.file_path for f in context.diff.files]
        if not changed_paths:
            return AgentResult(
                agent_name=self.name,
                summary="No files changed in this PR.",
            )

        # Step 1: Look up knowledge for changed files
        changed_file_contexts = await self._get_file_contexts(
            repo_id, changed_paths
        )

        # Step 2: Find dependent files (who imports/calls the changed files)
        dependent_contexts = await self._find_dependents(
            repo_id, org_id, changed_paths
        )

        # Step 3: Gather folder + repo + org context (walk up the tree)
        folder_context = await self._get_folder_context(
            repo_id, changed_paths
        )
        repo_context = await self._get_repo_context(repo_id)
        org_context = await self._get_org_context(org_id)

        # Step 4: Find cross-repo impacts
        cross_repo_impacts = await self._find_cross_repo_impacts(
            org_id, repo_id, changed_paths
        )

        # Compute risk from DB data (no LLM call — free)
        overall_risk = self._compute_risk(
            dependent_contexts, cross_repo_impacts, changed_paths
        )
        blast_summary = self._compute_blast_summary(
            changed_paths, dependent_contexts, cross_repo_impacts
        )

        # Build affected_files list from dependents
        affected_files = [
            {
                "path": d["path"],
                "reason": d["reason"],
                "risk": "high" if d.get("is_cross_repo") else "medium",
            }
            for d in dependent_contexts
        ]

        # Build findings from DB-derived data
        findings = self._build_findings(
            {"affected_files": affected_files, "risk_areas": []},
            dependent_contexts,
            cross_repo_impacts,
        )

        # Attach to the review context so other agents can use it
        context.repo_context["knowledge"] = {
            "changed_file_summaries": changed_file_contexts,
            "affected_files": affected_files,
            "folder_context": folder_context,
            "repo_context": repo_context,
            "org_context": org_context,
            "cross_repo_impacts": cross_repo_impacts,
            "blast_radius_summary": blast_summary,
            "overall_risk": overall_risk,
        }

        summary_parts = [
            f"**Blast Radius**: {blast_summary}",
            f"**Overall Risk**: {overall_risk}",
            f"**Directly Affected Files**: {len(dependent_contexts)}",
        ]
        if cross_repo_impacts:
            summary_parts.append(
                f"**Cross-Repo Impacts**: {len(cross_repo_impacts)} repos affected"
            )

        return AgentResult(
            agent_name=self.name,
            findings=findings,
            summary="\n".join(summary_parts),
        )

    def build_prompt(self, context: ReviewContext) -> list[Message]:
        """Not used directly — KnowledgeAgent queries the DB, not just LLM."""
        return []

    # ------------------------------------------------------------------
    # Step 1: Changed file context lookup
    # ------------------------------------------------------------------

    async def _get_file_contexts(
        self, repo_id: UUID, changed_paths: list[str]
    ) -> list[dict]:
        """Look up knowledge nodes for the changed files."""
        result = await self.db.execute(
            select(KnowledgeNode).where(
                KnowledgeNode.repo_id == repo_id,
                KnowledgeNode.node_type == "file",
                KnowledgeNode.path.in_(changed_paths),
            )
        )
        nodes = list(result.scalars().all())

        contexts = []
        for node in nodes:
            contexts.append({
                "path": node.path,
                "summary": node.summary or "No summary available",
                "entities": node.entities or {},
                "language": node.language,
            })

        # For files not yet in the knowledge graph, add a placeholder
        known_paths = {n.path for n in nodes}
        for path in changed_paths:
            if path not in known_paths:
                contexts.append({
                    "path": path,
                    "summary": "File not yet indexed in knowledge graph",
                    "entities": {},
                    "language": None,
                })

        return contexts

    # ------------------------------------------------------------------
    # Step 2: Dependency-based impact (within repo)
    # ------------------------------------------------------------------

    async def _find_dependents(
        self, repo_id: UUID, org_id: UUID, changed_paths: list[str]
    ) -> list[dict]:
        """Find files that depend on the changed files.

        Uses the code entity dependency graph to find incoming edges.
        """
        # Find code entities in the changed files
        result = await self.db.execute(
            select(CodeEntity).where(
                CodeEntity.repo_id == repo_id,
                CodeEntity.file_path.in_(changed_paths),
            )
        )
        changed_entities = list(result.scalars().all())
        if not changed_entities:
            return []

        entity_ids = [e.id for e in changed_entities]

        # Find all entities that depend on (import/call) the changed entities
        result = await self.db.execute(
            select(Dependency).where(
                Dependency.target_entity_id.in_(entity_ids),
            )
        )
        deps = list(result.scalars().all())
        if not deps:
            return []

        # Get the source entities (the dependents)
        source_ids = [d.source_entity_id for d in deps]
        result = await self.db.execute(
            select(CodeEntity).where(CodeEntity.id.in_(source_ids))
        )
        dependent_entities = list(result.scalars().all())

        # Deduplicate by file path
        seen_paths: set[str] = set()
        dependents: list[dict] = []

        for entity in dependent_entities:
            if entity.file_path in seen_paths or entity.file_path in changed_paths:
                continue
            seen_paths.add(entity.file_path)

            # Look up the knowledge node for this file
            kn_result = await self.db.execute(
                select(KnowledgeNode).where(
                    KnowledgeNode.repo_id == entity.repo_id,
                    KnowledgeNode.node_type == "file",
                    KnowledgeNode.path == entity.file_path,
                )
            )
            kn = kn_result.scalar_one_or_none()

            # Find the specific dependency type
            dep_type = "unknown"
            for d in deps:
                if d.source_entity_id == entity.id:
                    dep_type = d.dependency_type
                    break

            dependents.append({
                "path": entity.file_path,
                "summary": kn.summary if kn else "No knowledge node",
                "reason": f"{dep_type} dependency on changed code",
                "repo_id": str(entity.repo_id),
                "is_cross_repo": entity.repo_id != entity.repo_id,
            })

        return dependents

    # ------------------------------------------------------------------
    # Step 3: Walk up the tree
    # ------------------------------------------------------------------

    async def _get_folder_context(
        self, repo_id: UUID, changed_paths: list[str]
    ) -> str:
        """Get folder-level summaries for the changed files' parent folders."""
        from pathlib import PurePosixPath

        folder_paths: set[str] = set()
        for path in changed_paths:
            parent = str(PurePosixPath(path).parent)
            if parent == ".":
                parent = ""
            folder_paths.add(parent)

        if not folder_paths:
            return ""

        result = await self.db.execute(
            select(KnowledgeNode).where(
                KnowledgeNode.repo_id == repo_id,
                KnowledgeNode.node_type == "folder",
                KnowledgeNode.path.in_(list(folder_paths)),
            )
        )
        nodes = list(result.scalars().all())

        if not nodes:
            return "No folder context available."

        parts = []
        for node in nodes:
            parts.append(f"**{node.path or '(root)'}**: {node.summary or 'No summary'}")
        return "\n".join(parts)

    async def _get_repo_context(self, repo_id: UUID) -> str:
        """Get the repo-level summary."""
        result = await self.db.execute(
            select(KnowledgeNode).where(
                KnowledgeNode.repo_id == repo_id,
                KnowledgeNode.node_type == "repo",
            )
        )
        node = result.scalar_one_or_none()
        return node.summary if node else "No repo context available."

    async def _get_org_context(self, org_id: UUID) -> str:
        """Get the org-level summary."""
        result = await self.db.execute(
            select(KnowledgeNode).where(
                KnowledgeNode.org_id == org_id,
                KnowledgeNode.node_type == "org",
            )
        )
        node = result.scalar_one_or_none()
        return node.summary if node else "No org context available."

    # ------------------------------------------------------------------
    # Step 4: Cross-repo impact
    # ------------------------------------------------------------------

    async def _find_cross_repo_impacts(
        self, org_id: UUID, source_repo_id: UUID, changed_paths: list[str]
    ) -> list[dict]:
        """Find impacts in OTHER repos that depend on the changed code.

        Checks:
        1. Cross-repo dependency edges in the code entity graph.
        2. Knowledge nodes in other repos whose imports reference changed files.
        """
        # Find cross-repo dependency edges
        result = await self.db.execute(
            select(CodeEntity).where(
                CodeEntity.repo_id == source_repo_id,
                CodeEntity.file_path.in_(changed_paths),
            )
        )
        changed_entities = list(result.scalars().all())
        if not changed_entities:
            return []

        entity_ids = [e.id for e in changed_entities]

        # Find cross-repo dependencies
        result = await self.db.execute(
            select(Dependency).where(
                Dependency.target_entity_id.in_(entity_ids),
                Dependency.is_cross_repo.is_(True),
            )
        )
        cross_deps = list(result.scalars().all())
        if not cross_deps:
            return []

        # Get the source entities from other repos
        source_ids = [d.source_entity_id for d in cross_deps]
        result = await self.db.execute(
            select(CodeEntity).where(CodeEntity.id.in_(source_ids))
        )
        cross_entities = list(result.scalars().all())

        impacts: list[dict] = []
        seen: set[str] = set()

        for entity in cross_entities:
            key = f"{entity.repo_id}:{entity.file_path}"
            if key in seen:
                continue
            seen.add(key)

            # Get the repo name
            from app.models.repository import Repository
            repo_result = await self.db.execute(
                select(Repository).where(Repository.id == entity.repo_id)
            )
            repo = repo_result.scalar_one_or_none()

            # Get knowledge node for context
            kn_result = await self.db.execute(
                select(KnowledgeNode).where(
                    KnowledgeNode.repo_id == entity.repo_id,
                    KnowledgeNode.node_type == "file",
                    KnowledgeNode.path == entity.file_path,
                )
            )
            kn = kn_result.scalar_one_or_none()

            dep_type = "unknown"
            for d in cross_deps:
                if d.source_entity_id == entity.id:
                    dep_type = d.dependency_type
                    break

            impacts.append({
                "repo": repo.full_name if repo else "unknown",
                "repo_id": str(entity.repo_id),
                "file": entity.file_path,
                "summary": kn.summary if kn else "No context available",
                "reason": f"Cross-repo {dep_type} dependency",
                "risk": "high",
            })

        return impacts

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _compute_risk(
        self,
        dependents: list[dict],
        cross_repo_impacts: list[dict],
        changed_paths: list[str],
    ) -> str:
        """Compute overall risk from DB data without LLM.

        Heuristic:
        - critical: cross-repo impacts exist
        - high: >5 dependent files
        - medium: 1-5 dependent files
        - low: no dependents
        """
        if cross_repo_impacts:
            return "critical"
        dep_count = len(dependents)
        if dep_count > 5:
            return "high"
        if dep_count >= 1:
            return "medium"
        return "low"

    def _compute_blast_summary(
        self,
        changed_paths: list[str],
        dependents: list[dict],
        cross_repo_impacts: list[dict],
    ) -> str:
        """Build a blast radius summary string from DB data."""
        parts = [f"{len(changed_paths)} file(s) changed"]
        if dependents:
            parts.append(f"{len(dependents)} dependent file(s) affected")
        if cross_repo_impacts:
            repo_names = {xr.get("repo", "unknown") for xr in cross_repo_impacts}
            parts.append(f"cross-repo impact on {', '.join(repo_names)}")
        return "; ".join(parts)

    def _build_diff_summary(self, context: ReviewContext) -> str:
        """Build a human-readable summary of the diff."""
        parts = [
            f"PR: {context.pr.title}",
            f"Files changed: {context.diff.total_files_changed}",
            f"Additions: {context.diff.total_additions}",
            f"Deletions: {context.diff.total_deletions}",
            "",
            "Changed files:",
        ]
        for f in context.diff.files:
            parts.append(
                f"  - {f.file_path} ({f.status}, +{f.additions}/-{f.deletions})"
            )
        return "\n".join(parts)

    def _build_findings(
        self,
        impact: dict,
        dependent_contexts: list[dict],
        cross_repo_impacts: list[dict],
    ) -> list[Finding]:
        """Convert impact analysis into structured findings."""
        findings: list[Finding] = []

        # Findings for affected files within the repo
        for affected in impact.get("affected_files", []):
            risk = affected.get("risk", "medium")
            severity = {
                "low": "info",
                "medium": "warning",
                "high": "error",
                "critical": "critical",
            }.get(risk, "warning")

            findings.append(Finding(
                agent_type=self.name,
                severity=severity,
                category="blast_radius",
                title=f"Affected: {affected.get('path', 'unknown')}",
                description=affected.get("reason", "Potentially affected by this change"),
                file_path=affected.get("path"),
                confidence=0.7,
            ))

        # Findings for cross-repo impacts
        for xr in cross_repo_impacts:
            findings.append(Finding(
                agent_type=self.name,
                severity="error",
                category="cross_repo_impact",
                title=f"Cross-repo impact: {xr['repo']} — {xr['file']}",
                description=(
                    f"{xr['reason']}. "
                    f"Context: {xr.get('summary', 'N/A')}"
                ),
                file_path=xr.get("file"),
                confidence=0.8,
            ))

        # Risk area findings
        for risk_area in impact.get("risk_areas", []):
            findings.append(Finding(
                agent_type=self.name,
                severity="warning",
                category="risk_area",
                title="Risk area identified",
                description=risk_area,
                confidence=0.6,
            ))

        return findings
