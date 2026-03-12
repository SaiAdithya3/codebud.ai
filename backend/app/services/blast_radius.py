"""Change impact analysis service."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.diff_parser import ParsedDiff
from app.services.graph import DependencyGraphService


class BlastRadiusAnalyzer:
    """Analyzes the impact of code changes across the dependency graph."""

    def __init__(self, db: AsyncSession) -> None:
        """Initialize the blast radius analyzer.

        Args:
            db: Async database session.
        """
        self.db = db
        self.graph_service = DependencyGraphService(db)

    async def analyze(
        self, repo_id: UUID, parsed_diff: ParsedDiff
    ) -> dict:
        """Analyze the blast radius of changes in a diff.

        Maps changed files/lines to code entities, then walks the
        dependency graph to find all affected downstream entities.

        Args:
            repo_id: The repository UUID.
            parsed_diff: The structured diff data.

        Returns:
            Dictionary with affected entities, risk score, and graph data.
        """
        ...

    async def map_diff_to_entities(
        self, repo_id: UUID, parsed_diff: ParsedDiff
    ) -> list[UUID]:
        """Map changed files and lines to affected code entity IDs.

        Args:
            repo_id: The repository UUID.
            parsed_diff: The structured diff.

        Returns:
            List of affected entity UUIDs.
        """
        ...

    def compute_risk_score(
        self, affected_count: int, total_entities: int, max_depth: int
    ) -> float:
        """Compute a risk score (0-100) based on blast radius metrics.

        Args:
            affected_count: Number of affected entities.
            total_entities: Total entities in the repository.
            max_depth: Maximum depth reached in graph traversal.

        Returns:
            Risk score between 0 and 100.
        """
        ...
