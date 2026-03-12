"""Policy Agent: enforces organization-specific coding rules."""

from app.agents.base import AgentResult, BaseAgent, ReviewContext
from app.providers.base import Message


class PolicyAgent(BaseAgent):
    """Enforces organization-defined coding policies.

    Evaluates the diff against org-specific rules such as auth requirements,
    architecture constraints, type hint mandates, and file length limits.
    """

    name = "policy"
    description = "Enforce organization-specific coding policies and rules"
    model_tier = "balanced"

    async def analyze(self, context: ReviewContext) -> AgentResult:
        """Check the diff against organization policies.

        Args:
            context: The shared review context (includes org_policies).

        Returns:
            AgentResult with policy violation findings.
        """
        ...

    def build_prompt(self, context: ReviewContext) -> list[Message]:
        """Build the policy enforcement prompt.

        Args:
            context: The shared review context.

        Returns:
            Messages for the AI model.
        """
        ...
