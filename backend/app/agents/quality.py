"""Code Quality Agent: assesses maintainability and style."""

from app.agents.base import AgentResult, BaseAgent, ReviewContext
from app.providers.base import Message


class QualityAgent(BaseAgent):
    """Analyzes code quality, style, and maintainability.

    Checks for complexity, naming conventions, dead code,
    duplication, error handling, type safety, and documentation gaps.
    """

    name = "quality"
    description = "Assess code quality including complexity, naming, and maintainability"
    model_tier = "balanced"

    async def analyze(self, context: ReviewContext) -> AgentResult:
        """Analyze the diff for code quality issues.

        Args:
            context: The shared review context.

        Returns:
            AgentResult with quality findings and file:line references.
        """
        ...

    def build_prompt(self, context: ReviewContext) -> list[Message]:
        """Build the code quality analysis prompt.

        Args:
            context: The shared review context.

        Returns:
            Messages for the AI model.
        """
        ...
