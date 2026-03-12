"""Dependency graph builder and query service."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.code_entity import CodeEntity
from app.models.dependency import Dependency


class DependencyGraphService:
    """Builds and queries the code dependency graph stored in PostgreSQL."""

    def __init__(self, db: AsyncSession) -> None:
        """Initialize the graph service.

        Args:
            db: Async database session.
        """
        self.db = db

    async def build_graph(self, repo_id: UUID) -> int:
        """Build dependency edges between code entities for a repository.

        Analyzes imports, function calls, inheritance, and usage patterns
        to create edges in the dependencies table.

        Args:
            repo_id: The repository UUID.

        Returns:
            Number of dependency edges created.
        """
        ...

    async def get_graph(self, repo_id: UUID) -> dict:
        """Get the full dependency graph for a repository.

        Args:
            repo_id: The repository UUID.

        Returns:
            Dictionary with 'nodes' and 'edges' lists.
        """
        ...

    async def get_blast_radius(
        self, entity_ids: list[UUID], max_depth: int = 5
    ) -> dict:
        """Compute the blast radius for a set of entities.

        Uses recursive CTEs to walk the dependency graph and find
        all downstream entities that could be affected.

        Args:
            entity_ids: List of entity UUIDs to start from.
            max_depth: Maximum graph traversal depth.

        Returns:
            Dictionary with affected nodes, edges, and impact score.
        """
        ...

    async def get_neighbors(
        self, entity_id: UUID, direction: str = "both"
    ) -> list[CodeEntity]:
        """Get immediate neighbors of an entity in the dependency graph.

        Args:
            entity_id: The entity UUID.
            direction: 'incoming', 'outgoing', or 'both'.

        Returns:
            List of neighboring code entities.
        """
        ...

    async def clear_graph(self, repo_id: UUID) -> int:
        """Remove all dependency edges for a repository.

        Args:
            repo_id: The repository UUID.

        Returns:
            Number of edges removed.
        """
        ...
