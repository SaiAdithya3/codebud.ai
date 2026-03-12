"""Base agent class and shared data structures for the review system."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal

from app.models.code_entity import CodeEntity
from app.models.policy import Policy
from app.models.pull_request import PullRequest
from app.models.repository import Repository
from app.models.review import Review
from app.providers.base import Message
from app.services.diff_parser import ParsedDiff


@dataclass
class ReviewContext:
    """Shared input context passed to all review agents."""

    pr: PullRequest
    diff: ParsedDiff
    repo: Repository
    affected_entities: list[CodeEntity] = field(default_factory=list)
    dependency_graph: dict = field(default_factory=dict)
    org_policies: list[Policy] = field(default_factory=list)
    repo_context: dict = field(default_factory=dict)
    recent_reviews: list[Review] = field(default_factory=list)
    enriched_summary: str | None = None


@dataclass
class Finding:
    """A single finding from an agent's analysis."""

    agent_type: str
    severity: Literal["info", "warning", "error", "critical"]
    category: str
    title: str
    description: str = ""
    file_path: str | None = None
    start_line: int | None = None
    end_line: int | None = None
    suggestion: str | None = None
    confidence: float = 0.5


@dataclass
class AgentResult:
    """Result returned by an agent after analysis."""

    agent_name: str
    findings: list[Finding] = field(default_factory=list)
    summary: str = ""
    token_usage: dict = field(default_factory=dict)
    error: str | None = None


class BaseAgent(ABC):
    """Abstract base class for all AI review agents.

    Each agent specializes in a particular type of code analysis
    (security, quality, logic, etc.) and produces findings.
    """

    name: str
    """Agent identifier."""

    description: str
    """Human-readable description of what this agent does."""

    model_tier: Literal["fast", "balanced", "powerful"]
    """The AI model tier this agent should use."""

    @abstractmethod
    async def analyze(self, context: ReviewContext) -> AgentResult:
        """Run the agent's analysis on the review context.

        Args:
            context: The shared review context with PR, diff, and repo data.

        Returns:
            AgentResult with findings and summary.
        """
        ...

    @abstractmethod
    def build_prompt(self, context: ReviewContext) -> list[Message]:
        """Build the prompt messages for the AI model.

        Args:
            context: The shared review context.

        Returns:
            List of messages to send to the AI model.
        """
        ...
