"""Repository complexity and importance scoring service."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession


class RepositoryRanker:
    """Computes complexity and importance scores for repositories."""

    def __init__(self, db: AsyncSession) -> None:
        """Initialize the ranker.

        Args:
            db: Async database session.
        """
        self.db = db

    async def compute_complexity_score(self, repo_id: UUID) -> float:
        """Compute a complexity score (0-100) for a repository.

        Factors: number of entities, average cyclomatic complexity,
        dependency density, file count, and language diversity.

        Args:
            repo_id: The repository UUID.

        Returns:
            Complexity score between 0 and 100.
        """
        ...

    async def compute_importance_score(self, repo_id: UUID) -> float:
        """Compute an importance score (0-100) for a repository.

        Factors: number of dependents (other repos importing from this one),
        PR frequency, contributor count, and cross-repo dependency count.

        Args:
            repo_id: The repository UUID.

        Returns:
            Importance score between 0 and 100.
        """
        ...

    async def rank_repositories(self, org_id: UUID) -> list[dict]:
        """Rank all repositories in an organization by combined score.

        Args:
            org_id: The organization UUID.

        Returns:
            List of repositories with their scores, sorted by rank.
        """
        ...
