"""Repository scorer: rates repos on a 0-10 scale using DB data only.

Factors:
1. Dependency Health (20%)
2. Security & Financial Risk (25%)
3. Code Complexity (20%)
4. Cross-Repo Impact (15%)
5. Documentation (20%)

All computations use existing knowledge_nodes, code_entities, and
dependencies tables. Zero LLM calls.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.code_entity import CodeEntity
from app.models.dependency import Dependency
from app.models.knowledge import KnowledgeNode

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Patterns for security / financial risk detection
# ---------------------------------------------------------------------------

FINANCIAL_KEYWORDS: set[str] = {
    "payment", "pay", "charge", "billing", "invoice", "transaction",
    "wallet", "transfer", "withdraw", "deposit", "refund", "checkout",
    "stripe", "razorpay", "paypal", "braintree", "adyen",
    "currency", "price", "amount", "balance", "ledger", "accounting",
    "subscription", "plan", "pricing", "revenue", "fee",
    "token", "mint", "swap", "stake", "vault", "treasury",
    "bank", "credit", "debit", "fund", "escrow",
}

SECURITY_KEYWORDS: set[str] = {
    "auth", "login", "password", "secret", "credential", "token",
    "jwt", "oauth", "session", "permission", "rbac", "acl",
    "encrypt", "decrypt", "cipher", "hash", "hmac", "sign",
    "certificate", "tls", "ssl", "cors", "csrf", "xss",
    "sanitize", "validate", "firewall", "middleware",
    "private_key", "public_key", "api_key", "access_key",
}

SECURITY_PATH_PATTERNS: list[str] = [
    r"auth", r"security", r"crypto", r"permissions",
    r"middleware", r"guard", r"interceptor",
    r"payment", r"billing", r"checkout", r"wallet",
    r"transaction", r"transfer", r"stripe", r"razorpay",
]


@dataclass
class FactorScore:
    """Score for a single scoring factor."""

    name: str
    score: float  # 0.0 - 10.0
    weight: float
    details: str = ""


@dataclass
class RepoScore:
    """Complete repo score with breakdown."""

    repo_id: UUID
    overall_score: float  # 0.0 - 10.0
    rating: str  # Excellent / Good / Fair / Needs Improvement / Critical
    factors: list[FactorScore] = field(default_factory=list)
    total_files: int = 0
    total_entities: int = 0


class RepoScorer:
    """Scores a repository on a 0-10 scale from DB data.

    All data comes from knowledge_nodes, code_entities, and dependencies
    tables that were populated during indexing. No LLM calls.
    """

    # Factor weights (must sum to 1.0)
    WEIGHTS = {
        "dependency": 0.20,
        "security": 0.25,
        "complexity": 0.20,
        "cross_repo": 0.15,
        "documentation": 0.20,
    }

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def score_repository(self, repo_id: UUID) -> RepoScore:
        """Compute the full score for a repository.

        Args:
            repo_id: The repository UUID.

        Returns:
            RepoScore with overall score and per-factor breakdown.
        """
        # Fetch all knowledge nodes for this repo
        result = await self.db.execute(
            select(KnowledgeNode).where(KnowledgeNode.repo_id == repo_id)
        )
        nodes = list(result.scalars().all())

        if not nodes:
            return RepoScore(
                repo_id=repo_id,
                overall_score=0.0,
                rating="Not Indexed",
            )

        file_nodes = [n for n in nodes if n.node_type == "file"]
        folder_nodes = [n for n in nodes if n.node_type == "folder"]

        # Count entities
        entity_count_result = await self.db.execute(
            select(func.count()).select_from(CodeEntity).where(
                CodeEntity.repo_id == repo_id
            )
        )
        total_entities = entity_count_result.scalar() or 0

        # Compute each factor
        dep_score = await self._score_dependency(repo_id, file_nodes)
        sec_score = self._score_security(file_nodes, folder_nodes)
        complex_score = self._score_complexity(file_nodes, folder_nodes)
        cross_score = await self._score_cross_repo(repo_id)
        doc_score = self._score_documentation(nodes, file_nodes)

        factors = [dep_score, sec_score, complex_score, cross_score, doc_score]

        # Weighted average
        overall = sum(f.score * f.weight for f in factors)
        overall = round(min(max(overall, 0.0), 10.0), 1)

        rating = self._get_rating(overall)

        return RepoScore(
            repo_id=repo_id,
            overall_score=overall,
            rating=rating,
            factors=factors,
            total_files=len(file_nodes),
            total_entities=total_entities,
        )

    # ------------------------------------------------------------------
    # Factor 1: Dependency Health
    # ------------------------------------------------------------------

    async def _score_dependency(
        self, repo_id: UUID, file_nodes: list[KnowledgeNode]
    ) -> FactorScore:
        """Score based on dependency health.

        Penalties:
        - High avg dependencies per file
        - Circular dependencies
        - Files with excessive imports (>15)
        """
        if not file_nodes:
            return FactorScore(
                name="dependency",
                score=10.0,
                weight=self.WEIGHTS["dependency"],
                details="No files to analyze",
            )

        # Count dependencies per file from knowledge nodes
        total_deps = 0
        high_dep_files = 0
        for node in file_nodes:
            deps = node.dependencies or {}
            imports = deps.get("imports", [])
            dep_count = len(imports) if isinstance(imports, list) else 0
            total_deps += dep_count
            if dep_count > 15:
                high_dep_files += 1

        avg_deps = total_deps / len(file_nodes) if file_nodes else 0

        # Check for circular dependencies
        circular_count = await self._count_circular_deps(repo_id)

        # Scoring
        score = 10.0

        # Penalize high avg deps (>8 avg = -2, >12 = -4)
        if avg_deps > 12:
            score -= 4.0
        elif avg_deps > 8:
            score -= 2.0
        elif avg_deps > 5:
            score -= 1.0

        # Penalize files with excessive imports
        high_dep_ratio = high_dep_files / len(file_nodes) if file_nodes else 0
        if high_dep_ratio > 0.3:
            score -= 3.0
        elif high_dep_ratio > 0.1:
            score -= 1.5

        # Penalize circular deps
        if circular_count > 5:
            score -= 3.0
        elif circular_count > 0:
            score -= 1.5

        score = max(score, 0.0)

        details = (
            f"Avg deps/file: {avg_deps:.1f}, "
            f"files with >15 imports: {high_dep_files}, "
            f"circular deps: {circular_count}"
        )

        return FactorScore(
            name="dependency",
            score=round(score, 1),
            weight=self.WEIGHTS["dependency"],
            details=details,
        )

    async def _count_circular_deps(self, repo_id: UUID) -> int:
        """Count circular dependency pairs (A→B and B→A)."""
        # Get all entities for this repo
        result = await self.db.execute(
            select(CodeEntity.id).where(CodeEntity.repo_id == repo_id)
        )
        entity_ids = [row[0] for row in result.all()]
        if not entity_ids:
            return 0

        # Find dependencies where both source and target are in this repo
        result = await self.db.execute(
            select(
                Dependency.source_entity_id,
                Dependency.target_entity_id,
            ).where(
                Dependency.source_entity_id.in_(entity_ids),
                Dependency.target_entity_id.in_(entity_ids),
            )
        )
        edges = result.all()

        # Build adjacency set and check for bidirectional edges
        edge_set = {(e[0], e[1]) for e in edges}
        circular = 0
        seen: set[tuple] = set()
        for src, tgt in edge_set:
            pair = (min(src, tgt), max(src, tgt))
            if pair in seen:
                continue
            if (tgt, src) in edge_set:
                circular += 1
                seen.add(pair)

        return circular

    # ------------------------------------------------------------------
    # Factor 2: Security & Financial Risk
    # ------------------------------------------------------------------

    def _score_security(
        self,
        file_nodes: list[KnowledgeNode],
        folder_nodes: list[KnowledgeNode],
    ) -> FactorScore:
        """Score based on security and financial risk exposure.

        Higher score = BETTER (less risk). Penalizes:
        - Files in auth/payment/crypto paths without proper handling
        - High entity count in sensitive files (more attack surface)
        - Financial-related code (payment, billing, wallet, etc.)
        """
        if not file_nodes:
            return FactorScore(
                name="security",
                score=10.0,
                weight=self.WEIGHTS["security"],
                details="No files to analyze",
            )

        sensitive_files: list[str] = []
        financial_files: list[str] = []
        high_risk_entities = 0

        for node in file_nodes:
            path_lower = node.path.lower()
            summary_lower = (node.summary or "").lower()
            entities = node.entities or {}

            # Check path patterns
            is_security = any(
                re.search(pat, path_lower) for pat in SECURITY_PATH_PATTERNS
            )

            # Check summary for financial/security keywords
            has_financial = any(kw in summary_lower for kw in FINANCIAL_KEYWORDS)
            has_financial = has_financial or any(
                kw in path_lower for kw in FINANCIAL_KEYWORDS
            )

            has_security = any(kw in summary_lower for kw in SECURITY_KEYWORDS)
            has_security = has_security or is_security

            if has_security:
                sensitive_files.append(node.path)
                # Count entities in sensitive files (attack surface)
                funcs = entities.get("functions", [])
                classes = entities.get("classes", [])
                high_risk_entities += len(funcs) + len(classes)

            if has_financial:
                financial_files.append(node.path)

        # Scoring
        score = 10.0
        total = len(file_nodes)

        # Penalize high ratio of sensitive files
        sensitive_ratio = len(sensitive_files) / total if total else 0
        if sensitive_ratio > 0.4:
            score -= 3.0
        elif sensitive_ratio > 0.2:
            score -= 1.5
        elif sensitive_ratio > 0.1:
            score -= 0.5

        # Penalize financial code exposure
        if len(financial_files) > 10:
            score -= 3.0
        elif len(financial_files) > 5:
            score -= 2.0
        elif len(financial_files) > 0:
            score -= 1.0

        # Penalize high entity count in sensitive files
        if high_risk_entities > 50:
            score -= 2.0
        elif high_risk_entities > 20:
            score -= 1.0

        score = max(score, 0.0)

        details = (
            f"Sensitive files: {len(sensitive_files)}, "
            f"financial files: {len(financial_files)}, "
            f"high-risk entities: {high_risk_entities}"
        )

        return FactorScore(
            name="security",
            score=round(score, 1),
            weight=self.WEIGHTS["security"],
            details=details,
        )

    # ------------------------------------------------------------------
    # Factor 3: Code Complexity
    # ------------------------------------------------------------------

    def _score_complexity(
        self,
        file_nodes: list[KnowledgeNode],
        folder_nodes: list[KnowledgeNode],
    ) -> FactorScore:
        """Score based on code complexity.

        Penalizes:
        - Large files (>500 lines)
        - Very small files (<10 lines, indicates fragmentation)
        - Deep folder nesting (>5 levels)
        - High avg file size
        """
        if not file_nodes:
            return FactorScore(
                name="complexity",
                score=10.0,
                weight=self.WEIGHTS["complexity"],
                details="No files to analyze",
            )

        line_counts = [n.line_count for n in file_nodes if n.line_count]
        if not line_counts:
            return FactorScore(
                name="complexity",
                score=7.0,
                weight=self.WEIGHTS["complexity"],
                details="No line count data available",
            )

        avg_lines = sum(line_counts) / len(line_counts)
        large_files = sum(1 for lc in line_counts if lc > 500)
        very_large_files = sum(1 for lc in line_counts if lc > 1000)
        max_depth = max((n.depth for n in file_nodes), default=0)

        # Entity density (functions + classes per file)
        entity_counts = []
        for node in file_nodes:
            entities = node.entities or {}
            funcs = len(entities.get("functions", []))
            classes = len(entities.get("classes", []))
            entity_counts.append(funcs + classes)
        avg_entities = sum(entity_counts) / len(entity_counts) if entity_counts else 0

        # Scoring
        score = 10.0

        # Penalize large avg file size
        if avg_lines > 400:
            score -= 3.0
        elif avg_lines > 250:
            score -= 1.5
        elif avg_lines > 150:
            score -= 0.5

        # Penalize large files
        large_ratio = large_files / len(file_nodes) if file_nodes else 0
        if large_ratio > 0.2:
            score -= 2.0
        elif large_ratio > 0.1:
            score -= 1.0

        # Extra penalty for very large files
        if very_large_files > 3:
            score -= 1.5
        elif very_large_files > 0:
            score -= 0.5

        # Penalize deep nesting
        if max_depth > 8:
            score -= 2.0
        elif max_depth > 5:
            score -= 1.0

        # Penalize high entity density
        if avg_entities > 15:
            score -= 1.5
        elif avg_entities > 10:
            score -= 0.5

        score = max(score, 0.0)

        details = (
            f"Avg lines/file: {avg_lines:.0f}, "
            f"large files (>500): {large_files}, "
            f"max depth: {max_depth}, "
            f"avg entities/file: {avg_entities:.1f}"
        )

        return FactorScore(
            name="complexity",
            score=round(score, 1),
            weight=self.WEIGHTS["complexity"],
            details=details,
        )

    # ------------------------------------------------------------------
    # Factor 4: Cross-Repo Impact
    # ------------------------------------------------------------------

    async def _score_cross_repo(self, repo_id: UUID) -> FactorScore:
        """Score based on cross-repo impact.

        Higher score = more isolated (less risk to other repos).
        Penalizes repos that many others depend on (high blast radius).
        """
        # Find entities in this repo
        result = await self.db.execute(
            select(CodeEntity.id).where(CodeEntity.repo_id == repo_id)
        )
        entity_ids = [row[0] for row in result.all()]

        if not entity_ids:
            return FactorScore(
                name="cross_repo",
                score=10.0,
                weight=self.WEIGHTS["cross_repo"],
                details="No entities found, fully isolated",
            )

        # Count cross-repo deps where this repo is the TARGET (others depend on us)
        consumers_result = await self.db.execute(
            select(func.count()).select_from(Dependency).where(
                Dependency.target_entity_id.in_(entity_ids),
                Dependency.is_cross_repo.is_(True),
            )
        )
        consumer_count = consumers_result.scalar() or 0

        # Count cross-repo deps where this repo is the SOURCE (we depend on others)
        providers_result = await self.db.execute(
            select(func.count()).select_from(Dependency).where(
                Dependency.source_entity_id.in_(entity_ids),
                Dependency.is_cross_repo.is_(True),
            )
        )
        provider_count = providers_result.scalar() or 0

        # Scoring — more consumers = higher blast radius = lower score
        score = 10.0

        if consumer_count > 20:
            score -= 4.0
        elif consumer_count > 10:
            score -= 2.5
        elif consumer_count > 5:
            score -= 1.5
        elif consumer_count > 0:
            score -= 0.5

        # Also penalize heavy external dependencies
        if provider_count > 15:
            score -= 2.0
        elif provider_count > 5:
            score -= 1.0

        score = max(score, 0.0)

        details = (
            f"Other repos depend on us: {consumer_count} edges, "
            f"we depend on others: {provider_count} edges"
        )

        return FactorScore(
            name="cross_repo",
            score=round(score, 1),
            weight=self.WEIGHTS["cross_repo"],
            details=details,
        )

    # ------------------------------------------------------------------
    # Factor 5: Documentation
    # ------------------------------------------------------------------

    def _score_documentation(
        self,
        all_nodes: list[KnowledgeNode],
        file_nodes: list[KnowledgeNode],
    ) -> FactorScore:
        """Score based on documentation quality.

        Checks:
        - Presence of README file
        - Presence of docs/ folder
        - % of files with meaningful summaries
        - Summary quality (length, detail)
        """
        if not file_nodes:
            return FactorScore(
                name="documentation",
                score=0.0,
                weight=self.WEIGHTS["documentation"],
                details="No files to analyze",
            )

        has_readme = any(
            n.path.lower().rsplit("/", 1)[-1].startswith("readme")
            for n in file_nodes
        )
        has_docs = any(
            "docs/" in n.path.lower() or "documentation/" in n.path.lower()
            for n in all_nodes
        )

        # Check summary quality
        files_with_summary = 0
        rich_summaries = 0
        for node in file_nodes:
            if node.summary and len(node.summary) > 10:
                files_with_summary += 1
                # Rich = more than just "Source file with N lines"
                if len(node.summary) > 50:
                    rich_summaries += 1

        summary_ratio = files_with_summary / len(file_nodes) if file_nodes else 0
        rich_ratio = rich_summaries / len(file_nodes) if file_nodes else 0

        # Scoring
        score = 0.0

        # README: +2
        if has_readme:
            score += 2.0

        # docs/ folder: +1.5
        if has_docs:
            score += 1.5

        # Summary coverage: up to +4
        score += min(summary_ratio * 4.0, 4.0)

        # Rich summary quality: up to +2.5
        score += min(rich_ratio * 2.5, 2.5)

        score = min(score, 10.0)

        details = (
            f"README: {'yes' if has_readme else 'no'}, "
            f"docs/: {'yes' if has_docs else 'no'}, "
            f"files with summary: {files_with_summary}/{len(file_nodes)}, "
            f"rich summaries: {rich_summaries}"
        )

        return FactorScore(
            name="documentation",
            score=round(score, 1),
            weight=self.WEIGHTS["documentation"],
            details=details,
        )

    # ------------------------------------------------------------------
    # Rating label
    # ------------------------------------------------------------------

    @staticmethod
    def _get_rating(score: float) -> str:
        """Map a 0-10 score to a rating label."""
        if score >= 9.0:
            return "Excellent"
        if score >= 7.5:
            return "Good"
        if score >= 6.0:
            return "Fair"
        if score >= 4.0:
            return "Needs Improvement"
        return "Critical"
