"""Dependency Agent: analyzes dependency and package changes."""

from app.agents.base import AgentResult, BaseAgent, ReviewContext
from app.providers.base import Message


class DependencyAgent(BaseAgent):
    """Analyzes dependency and package changes in the diff.

    Checks for new dependencies, version changes, known vulnerabilities,
    license compatibility, bundle size impact, and deprecated packages.
    """

    name = "dependency"
    description = "Analyze dependency changes, version impacts, and license compatibility"
    model_tier = "fast"

    async def analyze(self, context: ReviewContext) -> AgentResult:
        """Analyze dependency file changes in the diff.

        Args:
            context: The shared review context.

        Returns:
            AgentResult with dependency change findings and risk assessment.
        """
        ...

    def build_prompt(self, context: ReviewContext) -> list[Message]:
        """Build the dependency analysis prompt.

        Args:
            context: The shared review context.

        Returns:
            Messages for the AI model.
        """
        ...
