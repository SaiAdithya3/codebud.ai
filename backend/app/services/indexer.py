"""Repository indexing engine using Tree-sitter for AST parsing."""

from pathlib import Path
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.code_entity import CodeEntity


class RepositoryIndexer:
    """Indexes a repository by parsing source files into code entities."""

    def __init__(self, db: AsyncSession) -> None:
        """Initialize the indexer.

        Args:
            db: Async database session.
        """
        self.db = db

    async def index_repository(self, repo_id: UUID, repo_path: Path) -> int:
        """Index all source files in a repository.

        Parses each file using Tree-sitter to extract functions, classes,
        modules, and other code entities. Stores them in the database.

        Args:
            repo_id: The repository UUID.
            repo_path: Local filesystem path to the cloned repository.

        Returns:
            Number of entities indexed.
        """
        ...

    async def parse_file(
        self, repo_id: UUID, file_path: Path, language: str
    ) -> list[CodeEntity]:
        """Parse a single source file and extract code entities.

        Args:
            repo_id: The repository UUID.
            file_path: Path to the source file.
            language: Programming language identifier.

        Returns:
            List of extracted CodeEntity objects.
        """
        ...

    def detect_language(self, file_path: Path) -> str | None:
        """Detect the programming language from file extension.

        Args:
            file_path: Path to the file.

        Returns:
            Language identifier string, or None if unsupported.
        """
        ...

    async def clear_entities(self, repo_id: UUID) -> int:
        """Remove all existing code entities for a repository before re-indexing.

        Args:
            repo_id: The repository UUID.

        Returns:
            Number of entities removed.
        """
        ...
