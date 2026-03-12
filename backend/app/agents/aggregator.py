"""Aggregator Agent: combines all agent results into a coherent review."""

from app.agents.base import AgentResult, BaseAgent, ReviewContext
from app.providers.base import Message


class AggregatorAgent(BaseAgent):
    """Combines results from all review agents into a final review.

    Deduplicates overlapping findings, resolves conflicts, assigns
    final severity scores, computes overall PR risk score, generates
    a markdown summary, and formats inline comments for Gitea.
    """

    name = "aggregator"
    description = "Combine all agent results into a coherent final review"
    model_tier = "balanced"

    async def analyze(self, context: ReviewContext) -> AgentResult:
        """Not used directly -- use aggregate() instead.

        Args:
            context: The shared review context.

        Returns:
            AgentResult (empty).
        """
        ...

    async def aggregate(
        self, context: ReviewContext, agent_results: list[AgentResult]
    ) -> dict:
        """Aggregate all agent results into a final review.

        Steps:
        1. Collect all findings from all agents
        2. Deduplicate overlapping findings
        3. Resolve conflicting findings
        4. Assign final severity scores
        5. Compute overall PR risk score (0-100)
        6. Generate review summary in markdown
        7. Format inline comments for Gitea

        Args:
            context: The shared review context.
            agent_results: Results from all individual agents.

        Returns:
            Dictionary with 'summary', 'findings', 'risk_score',
            'risk_level', 'inline_comments', and 'token_usage'.
        """
        ...

    def build_prompt(self, context: ReviewContext) -> list[Message]:
        """Build the aggregation prompt.

        Args:
            context: The shared review context.

        Returns:
            Messages for the AI model.
        """
        ...

    def _deduplicate_findings(self, agent_results: list[AgentResult]) -> list[dict]:
        """Remove duplicate or overlapping findings across agents.

        Args:
            agent_results: All agent results to deduplicate.

        Returns:
            Deduplicated list of finding dictionaries.
        """
        ...

    def _compute_risk_score(self, findings: list[dict]) -> float:
        """Compute overall PR risk score from aggregated findings.

        Args:
            findings: Deduplicated findings list.

        Returns:
            Risk score between 0 and 100.
        """
        ...

    def _determine_risk_level(self, score: float) -> str:
        """Map a numeric risk score to a risk level label.

        Args:
            score: Risk score (0-100).

        Returns:
            One of 'low', 'medium', 'high', 'critical'.
        """
        ...
