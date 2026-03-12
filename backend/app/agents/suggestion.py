"""Suggestion Agent: generates concrete code improvement suggestions."""

from app.agents.base import AgentResult, BaseAgent, Finding, ReviewContext
from app.providers.base import Message


class SuggestionAgent(BaseAgent):
    """Generates concrete code fix suggestions for high-confidence findings.

    Takes findings from all other agents and produces code suggestions
    in unified diff format that can be applied as commits.
    """

    name = "suggestion"
    description = "Generate concrete code improvement suggestions for high-confidence findings"
    model_tier = "powerful"

    def __init__(self, prior_findings: list[Finding] | None = None) -> None:
        """Initialize the suggestion agent.

        Args:
            prior_findings: Findings from other agents to generate suggestions for.
        """
        self.prior_findings = prior_findings or []

    async def analyze(self, context: ReviewContext) -> AgentResult:
        """Generate code suggestions based on prior agent findings.

        Args:
            context: The shared review context.

        Returns:
            AgentResult with code suggestions in diff format.
        """
        ...

    def build_prompt(self, context: ReviewContext) -> list[Message]:
        """Build the suggestion generation prompt.

        Args:
            context: The shared review context.

        Returns:
            Messages for the AI model.
        """
        ...
