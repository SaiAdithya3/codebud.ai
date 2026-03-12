"""Security Agent: detects security vulnerabilities in code changes."""

from app.agents.base import AgentResult, BaseAgent, ReviewContext
from app.providers.base import Message


class SecurityAgent(BaseAgent):
    """Scans code changes for security vulnerabilities.

    Checks for hardcoded secrets, injection attacks, auth bypass,
    insecure crypto, sensitive data exposure, and dependency CVEs.
    """

    name = "security"
    description = "Detect security vulnerabilities including injections, secrets, and auth issues"
    model_tier = "powerful"

    async def analyze(self, context: ReviewContext) -> AgentResult:
        """Analyze the diff for security vulnerabilities.

        Args:
            context: The shared review context.

        Returns:
            AgentResult with security findings and CWE references.
        """
        ...

    def build_prompt(self, context: ReviewContext) -> list[Message]:
        """Build the security analysis prompt.

        Args:
            context: The shared review context.

        Returns:
            Messages for the AI model.
        """
        ...
