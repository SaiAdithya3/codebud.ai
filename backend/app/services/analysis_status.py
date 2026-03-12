"""In-memory analysis status tracker for dependency agent runs."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any
from uuid import UUID


class AnalysisRun:
    """Tracks a single dependency analysis run."""

    def __init__(self, org_id: UUID) -> None:
        self.org_id = org_id
        self.status: str = "running"  # running | completed | failed
        self.started_at: str = datetime.now(timezone.utc).isoformat()
        self.completed_at: str | None = None
        self.current_step: str = "Initializing..."
        self.steps: list[str] = []
        self.progress: dict[str, int] = {"current": 0, "total": 0}
        self.result: dict[str, Any] | None = None
        self.error: str | None = None

    def add_step(self, msg: str) -> None:
        self.current_step = msg
        self.steps.append(msg)

    def set_progress(self, current: int, total: int) -> None:
        self.progress = {"current": current, "total": total}

    def complete(self, result: dict[str, Any]) -> None:
        self.status = "completed"
        self.completed_at = datetime.now(timezone.utc).isoformat()
        self.result = result

    def fail(self, error: str) -> None:
        self.status = "failed"
        self.completed_at = datetime.now(timezone.utc).isoformat()
        self.error = error

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "startedAt": self.started_at,
            "completedAt": self.completed_at,
            "currentStep": self.current_step,
            "steps": self.steps,
            "progress": self.progress,
            "result": self.result,
            "error": self.error,
        }


# Global store: org_id -> latest AnalysisRun
_runs: dict[UUID, AnalysisRun] = {}
_lock = asyncio.Lock()


async def start_run(org_id: UUID) -> AnalysisRun:
    """Start a new analysis run for an org. Returns the run object."""
    async with _lock:
        run = AnalysisRun(org_id)
        _runs[org_id] = run
        return run


def get_run(org_id: UUID) -> AnalysisRun | None:
    """Get the latest analysis run for an org."""
    return _runs.get(org_id)


def is_running(org_id: UUID) -> bool:
    """Check if an analysis is currently running for this org."""
    run = _runs.get(org_id)
    return run is not None and run.status == "running"
