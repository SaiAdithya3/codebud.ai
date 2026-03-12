"""Context Agent: builds rich context for other agents."""

from app.agents.base import AgentResult, BaseAgent, ReviewContext
from app.providers.base import Message


class ContextAgent(BaseAgent):
    """Gathers repo context and summarizes what the PR does.

    Runs FIRST before other agents. Its output is appended to ReviewContext
    as enriched_summary for other agents to consume.
    """

    name = "context"
    description = "Build rich context for other agents by summarizing PR scope and affected areas"
    model_tier = "fast"

    async def analyze(self, context: ReviewContext) -> AgentResult:
        """Analyze the PR to build context for other agents.

        Generates a summary of what the PR does, affected areas,
        and related files not in the diff.

        Args:
            context: The shared review context.

        Returns:
            AgentResult with a summary (no findings).
        """
        ...

    def build_prompt(self, context: ReviewContext) -> list[Message]:
        """Build the context analysis prompt.

        Args:
            context: The shared review context.

        Returns:
            Messages for the AI model.
        """
        ...
