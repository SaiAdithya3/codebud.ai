"""Background tasks registered with the ARQ worker.

Each sub-module exposes a single async function that arq invokes.
Import them here for convenient access::

    from worker.tasks import index_repo, review_pr, sync_repos, build_graph
"""

from worker.tasks.build_graph import build_graph
from worker.tasks.index_repo import index_repo
from worker.tasks.review_pr import review_pr
from worker.tasks.sync_repos import sync_repos

__all__ = [
    "build_graph",
    "index_repo",
    "review_pr",
    "sync_repos",
]
