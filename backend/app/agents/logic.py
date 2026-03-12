"""Logic Agent: detects logic errors and edge cases."""

from app.agents.base import AgentResult, BaseAgent, ReviewContext
from app.providers.base import Message


class LogicAgent(BaseAgent):
    """Detects logic errors, edge cases, and potential bugs.

    Checks for off-by-one errors, null handling, race conditions,
    incorrect boolean logic, missing edge cases, infinite loops,
    and state mutation issues.
    """

    name = "logic"
    description = "Detect logic errors, edge cases, race conditions, and potential bugs"
    model_tier = "powerful"

    async def analyze(self, context: ReviewContext) -> AgentResult:
        """Analyze the diff for logic errors and edge cases.

        Args:
            context: The shared review context.

        Returns:
            AgentResult with logic findings and suggested fixes.
        """
        ...

    def build_prompt(self, context: ReviewContext) -> list[Message]:
        """Build the logic analysis prompt.

        Args:
            context: The shared review context.

        Returns:
            Messages for the AI model.
        """
        ...
