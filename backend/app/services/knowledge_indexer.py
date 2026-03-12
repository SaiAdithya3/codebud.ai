"""Bottom-up knowledge graph indexer.

Walks the repository directory tree from leaf files upward, generating
LLM summaries at each level (file → folder → repo → org) and storing
them as KnowledgeNode records.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from uuid import UUID

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.knowledge import KnowledgeNode
from app.models.repository import Repository
from app.providers.base import MODEL_TIERS, Message
from app.services.knowledge_llm import KnowledgeLLM

logger = logging.getLogger(__name__)

# File extensions we understand and will index
SUPPORTED_EXTENSIONS: set[str] = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java",
    ".kt", ".rb", ".php", ".c", ".cpp", ".h", ".hpp", ".cs",
    ".swift", ".m", ".scala", ".ex", ".exs", ".hs", ".lua",
    ".sh", ".bash", ".zsh", ".sql", ".graphql", ".proto",
    ".yaml", ".yml", ".toml", ".json", ".xml", ".html", ".css",
    ".scss", ".less", ".md", ".rst", ".txt", ".dockerfile",
    ".tf", ".hcl", ".nix",
}

# Directories to always skip
SKIP_DIRS: set[str] = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", "env",
    ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    "dist", "build", ".next", ".nuxt", "target", "out",
    "vendor", ".idea", ".vscode", "coverage", ".turbo",
}

# Max file size to read (100 KB)
MAX_FILE_BYTES = 100_000


class KnowledgeIndexer:
    """Indexes a repository into a hierarchical knowledge graph.

    Walks the directory tree bottom-up:
    1. Summarize each source file (Level 0)
    2. Summarize each folder from its children (Level 1..N)
    3. Summarize the repo from top-level folders (repo level)
    """

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.llm = KnowledgeLLM()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def index_repository(
        self, repo_id: UUID, repo_path: Path, *, full_reindex: bool = False
    ) -> int:
        """Index an entire repository bottom-up.

        Args:
            repo_id: The repository UUID.
            repo_path: Local filesystem path to the cloned repo.
            full_reindex: If True, clear existing nodes and rebuild.

        Returns:
            Number of knowledge nodes created or updated.
        """
        repo = await self._get_repo(repo_id)
        if repo is None:
            raise ValueError(f"Repository {repo_id} not found")

        if full_reindex:
            await self.clear_nodes(repo_id)

        count = 0

        # Step 1: Walk the tree bottom-up and collect the directory structure
        tree = self._scan_directory(repo_path)

        # Step 2: Index files (leaves)
        for file_path in tree["files"]:
            rel_path = str(file_path.relative_to(repo_path))
            node = await self._index_file(
                org_id=repo.org_id,
                repo_id=repo_id,
                repo_path=repo_path,
                file_path=file_path,
                rel_path=rel_path,
            )
            if node is not None:
                count += 1

        # Step 3: Index folders bottom-up (deepest first)
        for folder_path in tree["folders_bottom_up"]:
            rel_path = str(folder_path.relative_to(repo_path))
            if rel_path == ".":
                rel_path = ""
            node = await self._index_folder(
                org_id=repo.org_id,
                repo_id=repo_id,
                folder_path=rel_path,
            )
            if node is not None:
                count += 1

        # Step 4: Index the repo-level node
        repo_node = await self._index_repo_level(
            org_id=repo.org_id, repo_id=repo_id, repo=repo
        )
        if repo_node is not None:
            count += 1

        await self.db.flush()
        logger.info("Indexed %d knowledge nodes for repo %s", count, repo.full_name)
        return count

    async def index_org(self, org_id: UUID) -> KnowledgeNode | None:
        """Create or update the org-level knowledge node.

        Aggregates all repo-level summaries for the org.

        Args:
            org_id: The organization UUID.

        Returns:
            The org-level KnowledgeNode, or None on failure.
        """
        result = await self.db.execute(
            select(KnowledgeNode).where(
                KnowledgeNode.org_id == org_id,
                KnowledgeNode.node_type == "repo",
            )
        )
        repo_nodes = list(result.scalars().all())
        if not repo_nodes:
            return None

        summaries = []
        for rn in repo_nodes:
            summaries.append(f"**{rn.name}**: {rn.summary or 'No summary yet'}")

        combined = "\n\n".join(summaries)
        content_hash = self._hash_text(combined)

        existing = await self._get_node(org_id=org_id, node_type="org", path="org")
        if existing and existing.content_hash == content_hash:
            return existing

        org_summary = await self.llm.summarize_org(combined)

        if existing:
            existing.summary = org_summary
            existing.content_hash = content_hash
            existing.child_count = len(repo_nodes)
            existing.is_stale = False
            self.db.add(existing)
            return existing

        node = KnowledgeNode(
            org_id=org_id,
            repo_id=None,
            parent_id=None,
            node_type="org",
            path="org",
            name="organization",
            summary=org_summary,
            content_hash=content_hash,
            depth=0,
            child_count=len(repo_nodes),
            is_stale=False,
        )
        self.db.add(node)
        return node

    async def incremental_update(
        self, repo_id: UUID, repo_path: Path, changed_files: list[str]
    ) -> int:
        """Re-index only changed files and propagate summaries upward.

        Args:
            repo_id: The repository UUID.
            repo_path: Local filesystem path to the cloned repo.
            changed_files: List of relative file paths that changed.

        Returns:
            Number of nodes updated.
        """
        repo = await self._get_repo(repo_id)
        if repo is None:
            raise ValueError(f"Repository {repo_id} not found")

        count = 0
        stale_folders: set[str] = set()

        for rel_path in changed_files:
            file_path = repo_path / rel_path
            if file_path.exists() and file_path.suffix in SUPPORTED_EXTENSIONS:
                node = await self._index_file(
                    org_id=repo.org_id,
                    repo_id=repo_id,
                    repo_path=repo_path,
                    file_path=file_path,
                    rel_path=rel_path,
                )
                if node is not None:
                    count += 1
            else:
                # File was deleted — remove its node
                await self._delete_node(repo_id, rel_path)

            # Mark parent folders as stale
            parts = Path(rel_path).parts
            for i in range(len(parts) - 1, 0, -1):
                folder = str(Path(*parts[:i]))
                stale_folders.add(folder)
            stale_folders.add("")  # repo root

        # Re-summarize stale folders bottom-up (sort by depth descending)
        sorted_folders = sorted(stale_folders, key=lambda f: f.count("/"), reverse=True)
        for folder_path in sorted_folders:
            node = await self._index_folder(
                org_id=repo.org_id,
                repo_id=repo_id,
                folder_path=folder_path,
            )
            if node is not None:
                count += 1

        # Re-summarize the repo level
        repo_node = await self._index_repo_level(
            org_id=repo.org_id, repo_id=repo_id, repo=repo
        )
        if repo_node is not None:
            count += 1

        await self.db.flush()
        logger.info(
            "Incremental update: %d nodes for repo %s", count, repo.full_name
        )
        return count

    async def clear_nodes(self, repo_id: UUID) -> int:
        """Remove all knowledge nodes for a repository.

        Args:
            repo_id: The repository UUID.

        Returns:
            Number of nodes removed.
        """
        result = await self.db.execute(
            delete(KnowledgeNode).where(KnowledgeNode.repo_id == repo_id)
        )
        return result.rowcount  # type: ignore[return-value]

    # ------------------------------------------------------------------
    # Private: File-level indexing
    # ------------------------------------------------------------------

    async def _index_file(
        self,
        org_id: UUID,
        repo_id: UUID,
        repo_path: Path,
        file_path: Path,
        rel_path: str,
    ) -> KnowledgeNode | None:
        """Summarize a single source file."""
        if file_path.suffix not in SUPPORTED_EXTENSIONS:
            return None

        try:
            content = file_path.read_text(errors="replace")
        except OSError:
            logger.warning("Cannot read file: %s", file_path)
            return None

        if len(content.encode()) > MAX_FILE_BYTES:
            content = content[:MAX_FILE_BYTES] + "\n... (truncated)"

        content_hash = self._hash_text(content)

        # Check if already indexed with same hash
        existing = await self._get_node(
            org_id=org_id, repo_id=repo_id, node_type="file", path=rel_path
        )
        if existing and existing.content_hash == content_hash and not existing.is_stale:
            return None  # Already up to date

        # Get parent folder node id
        parent_path = str(Path(rel_path).parent)
        if parent_path == ".":
            parent_path = ""
        parent_id = await self._get_node_id(
            org_id=org_id, repo_id=repo_id, node_type="folder", path=parent_path
        )

        # Summarize via LLM
        summary, entities = await self.llm.summarize_file(rel_path, content)

        line_count = content.count("\n") + 1
        language = self._detect_language(file_path.suffix)

        if existing:
            existing.summary = summary
            existing.entities = entities
            existing.content_hash = content_hash
            existing.is_stale = False
            existing.line_count = line_count
            existing.language = language
            existing.parent_id = parent_id
            self.db.add(existing)
            return existing

        node = KnowledgeNode(
            org_id=org_id,
            repo_id=repo_id,
            parent_id=parent_id,
            node_type="file",
            path=rel_path,
            name=file_path.name,
            summary=summary,
            entities=entities,
            content_hash=content_hash,
            depth=len(Path(rel_path).parts),
            child_count=0,
            is_stale=False,
            line_count=line_count,
            language=language,
        )
        self.db.add(node)
        return node

    # ------------------------------------------------------------------
    # Private: Folder-level rollup
    # ------------------------------------------------------------------

    async def _index_folder(
        self,
        org_id: UUID,
        repo_id: UUID,
        folder_path: str,
    ) -> KnowledgeNode | None:
        """Summarize a folder by aggregating its children's summaries."""
        # Fetch direct children (files and sub-folders)
        result = await self.db.execute(
            select(KnowledgeNode).where(
                KnowledgeNode.repo_id == repo_id,
                KnowledgeNode.node_type.in_(["file", "folder"]),
            )
        )
        all_nodes = list(result.scalars().all())

        # Filter to direct children of this folder
        children = []
        for n in all_nodes:
            node_parent = str(Path(n.path).parent) if n.path else ""
            if node_parent == ".":
                node_parent = ""
            if node_parent == folder_path:
                children.append(n)

        if not children:
            return None

        # Build combined summary from children
        child_summaries = []
        for c in children:
            prefix = "[file]" if c.node_type == "file" else "[folder]"
            child_summaries.append(
                f"{prefix} {c.name}: {c.summary or 'No summary'}"
            )
        combined = "\n".join(child_summaries)
        content_hash = self._hash_text(combined)

        existing = await self._get_node(
            org_id=org_id, repo_id=repo_id, node_type="folder", path=folder_path
        )
        if existing and existing.content_hash == content_hash and not existing.is_stale:
            return None  # Already up to date

        folder_summary = await self.llm.summarize_folder(
            folder_path or "(root)", child_summaries
        )

        # Aggregate entities from children
        aggregated_entities = self._aggregate_entities(children)

        # Get parent folder
        parent_path = str(Path(folder_path).parent) if folder_path else None
        if parent_path == ".":
            parent_path = ""
        parent_id = None
        if parent_path is not None and folder_path != "":
            parent_id = await self._get_node_id(
                org_id=org_id, repo_id=repo_id, node_type="folder", path=parent_path
            )

        folder_name = Path(folder_path).name if folder_path else "(root)"
        depth = len(Path(folder_path).parts) if folder_path else 0

        if existing:
            existing.summary = folder_summary
            existing.entities = aggregated_entities
            existing.content_hash = content_hash
            existing.child_count = len(children)
            existing.is_stale = False
            existing.parent_id = parent_id
            self.db.add(existing)
            return existing

        node = KnowledgeNode(
            org_id=org_id,
            repo_id=repo_id,
            parent_id=parent_id,
            node_type="folder",
            path=folder_path,
            name=folder_name,
            summary=folder_summary,
            entities=aggregated_entities,
            content_hash=content_hash,
            depth=depth,
            child_count=len(children),
            is_stale=False,
        )
        self.db.add(node)
        return node

    # ------------------------------------------------------------------
    # Private: Repo-level rollup
    # ------------------------------------------------------------------

    async def _index_repo_level(
        self,
        org_id: UUID,
        repo_id: UUID,
        repo: Repository,
    ) -> KnowledgeNode | None:
        """Summarize an entire repo from its top-level folder summaries."""
        result = await self.db.execute(
            select(KnowledgeNode).where(
                KnowledgeNode.repo_id == repo_id,
                KnowledgeNode.node_type == "folder",
                KnowledgeNode.depth == 0,
            )
        )
        top_folders = list(result.scalars().all())

        # Also include root-level files
        result2 = await self.db.execute(
            select(KnowledgeNode).where(
                KnowledgeNode.repo_id == repo_id,
                KnowledgeNode.node_type == "file",
                KnowledgeNode.depth == 1,  # files at root have depth=1 (1 path component)
            )
        )
        root_files = list(result2.scalars().all())

        all_top = top_folders + root_files
        if not all_top:
            return None

        child_summaries = []
        for c in all_top:
            prefix = "[folder]" if c.node_type == "folder" else "[file]"
            child_summaries.append(
                f"{prefix} {c.name}: {c.summary or 'No summary'}"
            )

        combined = "\n".join(child_summaries)
        content_hash = self._hash_text(combined)

        existing = await self._get_node(
            org_id=org_id, repo_id=repo_id, node_type="repo", path=repo.full_name
        )
        if existing and existing.content_hash == content_hash and not existing.is_stale:
            return None

        repo_summary = await self.llm.summarize_repo(
            repo.full_name, repo.language or "unknown", child_summaries
        )

        if existing:
            existing.summary = repo_summary
            existing.content_hash = content_hash
            existing.child_count = len(all_top)
            existing.is_stale = False
            existing.language = repo.language
            self.db.add(existing)
            return existing

        node = KnowledgeNode(
            org_id=org_id,
            repo_id=repo_id,
            parent_id=None,
            node_type="repo",
            path=repo.full_name,
            name=repo.name,
            summary=repo_summary,
            content_hash=content_hash,
            depth=0,
            child_count=len(all_top),
            is_stale=False,
            language=repo.language,
        )
        self.db.add(node)
        return node

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _scan_directory(self, repo_path: Path) -> dict:
        """Walk the directory tree and return files + folders sorted bottom-up."""
        files: list[Path] = []
        folders: set[Path] = set()

        for item in repo_path.rglob("*"):
            # Skip ignored directories
            if any(part in SKIP_DIRS for part in item.parts):
                continue
            if item.is_file() and item.suffix in SUPPORTED_EXTENSIONS:
                files.append(item)
                # Collect all parent folders
                parent = item.parent
                while parent != repo_path and parent != parent.parent:
                    folders.add(parent)
                    parent = parent.parent

        # Sort folders by depth descending (deepest first = bottom-up)
        folders_bottom_up = sorted(
            folders, key=lambda p: len(p.parts), reverse=True
        )

        return {"files": files, "folders_bottom_up": folders_bottom_up}

    async def _get_repo(self, repo_id: UUID) -> Repository | None:
        result = await self.db.execute(
            select(Repository).where(Repository.id == repo_id)
        )
        return result.scalar_one_or_none()

    async def _get_node(
        self,
        org_id: UUID,
        node_type: str,
        path: str,
        repo_id: UUID | None = None,
    ) -> KnowledgeNode | None:
        stmt = select(KnowledgeNode).where(
            KnowledgeNode.org_id == org_id,
            KnowledgeNode.node_type == node_type,
            KnowledgeNode.path == path,
        )
        if repo_id is not None:
            stmt = stmt.where(KnowledgeNode.repo_id == repo_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def _get_node_id(
        self,
        org_id: UUID,
        repo_id: UUID,
        node_type: str,
        path: str,
    ) -> UUID | None:
        node = await self._get_node(
            org_id=org_id, repo_id=repo_id, node_type=node_type, path=path
        )
        return node.id if node else None

    async def _delete_node(self, repo_id: UUID, path: str) -> None:
        await self.db.execute(
            delete(KnowledgeNode).where(
                KnowledgeNode.repo_id == repo_id,
                KnowledgeNode.path == path,
            )
        )

    def _aggregate_entities(self, children: list[KnowledgeNode]) -> dict:
        """Merge entity dicts from child nodes."""
        functions: list[str] = []
        classes: list[str] = []
        exports: list[str] = []
        imports: list[str] = []

        for c in children:
            if not c.entities:
                continue
            functions.extend(c.entities.get("functions", []))
            classes.extend(c.entities.get("classes", []))
            exports.extend(c.entities.get("exports", []))
            imports.extend(c.entities.get("imports", []))

        return {
            "functions": functions[:100],  # Cap to avoid bloat
            "classes": classes[:100],
            "exports": exports[:100],
            "imports": list(set(imports))[:100],
        }

    @staticmethod
    def _hash_text(text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()

    @staticmethod
    def _detect_language(suffix: str) -> str | None:
        mapping = {
            ".py": "python", ".js": "javascript", ".ts": "typescript",
            ".tsx": "typescriptreact", ".jsx": "javascriptreact",
            ".go": "go", ".rs": "rust", ".java": "java", ".kt": "kotlin",
            ".rb": "ruby", ".php": "php", ".c": "c", ".cpp": "cpp",
            ".cs": "csharp", ".swift": "swift", ".scala": "scala",
            ".ex": "elixir", ".hs": "haskell", ".lua": "lua",
            ".sh": "shell", ".sql": "sql", ".html": "html",
            ".css": "css", ".scss": "scss", ".md": "markdown",
            ".yaml": "yaml", ".yml": "yaml", ".toml": "toml",
            ".json": "json", ".xml": "xml", ".tf": "terraform",
            ".proto": "protobuf", ".graphql": "graphql",
        }
        return mapping.get(suffix)
