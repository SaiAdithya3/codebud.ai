"""Task: build the dependency graph from indexed code entities.

Reads code entities from Postgres (produced by ``index_repo``), resolves
import / call / inheritance relationships, and writes dependency edges into
the ``dependencies`` table.  The resulting graph powers blast-radius analysis
and the dependency visualisation on the dashboard.
"""

from __future__ import annotations

import logging
from enum import StrEnum
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

logger = logging.getLogger("codebud.worker.build_graph")


class EdgeKind(StrEnum):
    """Types of dependency edges stored in the graph."""

    IMPORTS = "imports"
    CALLS = "calls"
    INHERITS = "inherits"
    USES = "uses"


async def _load_entities(
    session_factory: async_sessionmaker[AsyncSession],
    repo_id: int,
) -> list[dict[str, Any]]:
    """Load all code entities for *repo_id* from the ``code_entities`` table.

    Returns a list of entity dicts with ``id``, ``name``, ``kind``,
    ``file_path``, ``language``, etc.
    """
    # TODO: SELECT * FROM code_entities WHERE repo_id = :repo_id
    logger.debug("Loading entities for repo %d (stub)", repo_id)
    return []


async def _resolve_edges(
    entities: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Analyse entities to discover dependency edges.

    Uses import statements, function calls, and class inheritance captured
    during tree-sitter parsing to build a list of directed edges::

        {
            "source_entity_id": 1,
            "target_entity_id": 2,
            "kind": "imports",
        }

    Returns the list of resolved edge dicts.
    """
    # TODO: for each entity, match its references against the entity name index
    logger.debug("Resolving edges for %d entities (stub)", len(entities))
    return []


async def _persist_edges(
    session_factory: async_sessionmaker[AsyncSession],
    repo_id: int,
    edges: list[dict[str, Any]],
) -> int:
    """Write dependency edges into the ``dependencies`` table.

    Performs a bulk upsert (delete old edges for the repo, then insert new
    ones) to keep the graph in sync with the latest indexing.

    Returns the number of edges written.
    """
    # TODO: DELETE FROM dependencies WHERE repo_id = :repo_id; INSERT …
    logger.debug("Persisting %d edges for repo %d (stub)", len(edges), repo_id)
    return len(edges)


async def _refresh_materialized_views(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Refresh any materialized views that depend on the dependency graph.

    Used to keep pre-computed paths and blast-radius data up to date.
    """
    # TODO: REFRESH MATERIALIZED VIEW CONCURRENTLY mv_blast_radius;
    logger.debug("Refreshing materialized views (stub)")


async def build_graph(
    ctx: dict[str, Any],
    *,
    repo_id: int,
    repo_full_name: str,
) -> dict[str, Any]:
    """Build the dependency graph for a repository.

    Should be enqueued after ``index_repo`` has finished populating the
    ``code_entities`` table for the given repository.

    Parameters
    ----------
    ctx:
        ARQ context with ``db_session_factory``.
    repo_id:
        Database primary-key of the repository.
    repo_full_name:
        ``owner/repo`` identifier for logging.

    Returns
    -------
    dict
        ``{"repo_id", "entities_loaded", "edges_created"}``.
    """
    session_factory: async_sessionmaker[AsyncSession] = ctx["db_session_factory"]

    # 1. Load indexed entities
    entities = await _load_entities(session_factory, repo_id)
    logger.info("Loaded %d entities for %s", len(entities), repo_full_name)

    # 2. Resolve dependency edges
    edges = await _resolve_edges(entities)
    logger.info("Resolved %d edges for %s", len(edges), repo_full_name)

    # 3. Persist edges
    written = await _persist_edges(session_factory, repo_id, edges)

    # 4. Refresh downstream materialised views
    await _refresh_materialized_views(session_factory)

    return {
        "repo_id": repo_id,
        "entities_loaded": len(entities),
        "edges_created": written,
    }
