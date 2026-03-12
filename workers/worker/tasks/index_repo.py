"""Task: clone and index a repository using tree-sitter.

Clones the repository to a temporary directory, walks the source tree, and
uses tree-sitter to parse each supported file into an AST.  Extracted
entities (functions, classes, modules) and their relationships are persisted
to the ``code_entities`` and ``dependencies`` tables in Postgres.
"""

from __future__ import annotations

import asyncio
import logging
import shutil
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from worker.config import settings

logger = logging.getLogger("codebud.worker.index_repo")

# File extensions we attempt to parse — extend as tree-sitter grammars are added.
SUPPORTED_EXTENSIONS: frozenset[str] = frozenset({
    ".py", ".js", ".ts", ".tsx", ".jsx",
    ".go", ".rs", ".java", ".c", ".cpp", ".h",
    ".rb", ".php", ".cs", ".swift", ".kt",
})


async def _clone_repo(repo_clone_url: str, dest: Path) -> Path:
    """Clone *repo_clone_url* into *dest* using ``git clone --depth 1``.

    Returns the path to the cloned repository root.
    """
    logger.info("Cloning %s → %s", repo_clone_url, dest)
    proc = await asyncio.create_subprocess_exec(
        "git", "clone", "--depth", "1", repo_clone_url, str(dest),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(
            f"git clone failed (rc={proc.returncode}): {stderr.decode()}"
        )
    return dest


def _collect_source_files(repo_dir: Path) -> list[Path]:
    """Walk *repo_dir* and return paths with supported extensions."""
    return [
        p for p in repo_dir.rglob("*")
        if p.is_file() and p.suffix in SUPPORTED_EXTENSIONS
    ]


async def _parse_file(file_path: Path) -> list[dict[str, Any]]:
    """Parse a single source file with tree-sitter and extract code entities.

    Returns a list of entity dicts ready for DB insertion::

        {
            "name": "my_function",
            "kind": "function",
            "file_path": "src/utils.py",
            "start_line": 10,
            "end_line": 25,
            "language": "python",
        }

    .. note:: This is a stub — the real implementation will load the
       appropriate tree-sitter grammar and walk the AST.
    """
    # TODO: initialise tree-sitter Language/Parser for the file's language
    # TODO: walk the AST to extract function_definition, class_definition, etc.
    logger.debug("Parsing %s (stub)", file_path)
    return []


async def _persist_entities(
    session_factory: async_sessionmaker[AsyncSession],
    repo_id: int,
    entities: list[dict[str, Any]],
) -> int:
    """Upsert extracted entities into the ``code_entities`` table.

    Returns the number of entities written.
    """
    # TODO: build CodeEntity ORM instances and bulk upsert
    logger.debug("Persisting %d entities for repo %d (stub)", len(entities), repo_id)
    return len(entities)


async def index_repo(
    ctx: dict[str, Any],
    *,
    repo_id: int,
    repo_clone_url: str,
    repo_full_name: str,
) -> dict[str, Any]:
    """Clone a repository and index its source code with tree-sitter.

    Parameters
    ----------
    ctx:
        ARQ worker context containing ``db_session_factory`` and ``http_client``.
    repo_id:
        Primary-key ID of the repository in Postgres.
    repo_clone_url:
        Git-clonable URL (e.g. ``http://gitea:3000/org/repo.git``).
    repo_full_name:
        Human-readable ``org/repo`` identifier used in logs.

    Returns
    -------
    dict
        Summary of the indexing result: ``{"repo_id", "files_parsed", "entities_found"}``.
    """
    session_factory: async_sessionmaker[AsyncSession] = ctx["db_session_factory"]
    clone_dest = Path(settings.clone_base_dir) / repo_full_name.replace("/", "_")

    try:
        # 1. Clone
        await _clone_repo(repo_clone_url, clone_dest)

        # 2. Collect files
        source_files = _collect_source_files(clone_dest)
        logger.info("Found %d source files in %s", len(source_files), repo_full_name)

        # 3. Parse each file
        all_entities: list[dict[str, Any]] = []
        for sf in source_files:
            entities = await _parse_file(sf)
            all_entities.extend(entities)

        # 4. Persist
        written = await _persist_entities(session_factory, repo_id, all_entities)

        return {
            "repo_id": repo_id,
            "files_parsed": len(source_files),
            "entities_found": written,
        }
    finally:
        # Always clean up the clone directory
        if clone_dest.exists():
            shutil.rmtree(clone_dest, ignore_errors=True)
