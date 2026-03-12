"""Orchestrator: coordinates the multi-agent review pipeline with smart routing."""

import asyncio
import logging
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.aggregator import AggregatorAgent
from app.agents.base import AgentResult, BaseAgent, ReviewContext
from app.agents.context import ContextAgent
from app.agents.dependency import DependencyAgent
from app.agents.devops import DevOpsAgent
from app.agents.file_classifier import FileClassification, classify_changed_files
from app.agents.knowledge import KnowledgeAgent
from app.agents.logic import LogicAgent
from app.agents.policy import PolicyAgent
from app.agents.quality import QualityAgent
from app.agents.security import SecurityAgent
from app.agents.suggestion import SuggestionAgent
from app.agents.testing import TestingAgent

logger = logging.getLogger(__name__)


class Orchestrator:
    """Coordinates the multi-agent review pipeline with smart routing.

    Pipeline:
    1. Build ReviewContext (PR, diff, repo, entities, graph, policies)
    2. Classify changed files to determine which agents to run
    3. Run Knowledge Agent (DB-only, no LLM cost) to enrich context
    4. Run selected agents concurrently based on file classification
    5. Aggregate results through Aggregator Agent
    6. Post review to Gitea and store in database
    """

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def review_pr(self, pr_id: UUID) -> dict:
        """Execute the full review pipeline for a pull request.

        Args:
            pr_id: The pull request UUID.

        Returns:
            Final review data dictionary.
        """
        ...

    async def build_review_context(self, pr_id: UUID) -> ReviewContext:
        """Build the shared ReviewContext for all agents.

        Fetches the PR, diff, repository data, affected entities,
        dependency graph subgraph, org policies, and repo context.

        Args:
            pr_id: The pull request UUID.

        Returns:
            Populated ReviewContext instance.
        """
        ...

    def classify_files(self, context: ReviewContext) -> FileClassification:
        """Classify changed files to determine which agents should run.

        Uses pattern matching on file paths — no LLM cost.

        Args:
            context: The review context with parsed diff.

        Returns:
            FileClassification with routing flags and categorized file lists.
        """
        changed_paths = [f.file_path for f in context.diff.files]
        classification = classify_changed_files(changed_paths)

        logger.info(
            "File classification: testing=%d devops=%d security=%d quality=%d "
            "| run_testing=%s run_devops=%s run_security=%s run_quality=%s",
            len(classification.testing),
            len(classification.devops),
            len(classification.security),
            len(classification.code_quality),
            classification.should_run_testing,
            classification.should_run_devops,
            classification.should_run_security,
            classification.should_run_code_quality,
        )
        return classification

    async def _run_knowledge_agent(
        self, context: ReviewContext
    ) -> AgentResult:
        """Run the Knowledge Agent to enrich context from the knowledge graph.

        DB queries only — no LLM cost. Runs BEFORE parallel agents so they
        can access blast radius, affected files, and cross-repo impacts.

        Args:
            context: The review context to enrich.

        Returns:
            Knowledge agent result with blast radius findings.
        """
        agent = KnowledgeAgent(self.db)
        try:
            return await agent.analyze(context)
        except Exception as exc:
            logger.warning("Knowledge agent failed: %s", exc)
            return AgentResult(agent_name="knowledge", error=str(exc))

    async def _run_parallel_agents(
        self,
        context: ReviewContext,
        classification: FileClassification,
    ) -> list[AgentResult]:
        """Run selected analysis agents concurrently based on file classification.

        Only agents relevant to the changed files are executed, saving
        LLM costs and reducing noise.

        Args:
            context: The enriched review context.
            classification: File classification with routing flags.

        Returns:
            List of agent results.
        """
        agents: list[BaseAgent] = []

        # Always run these core agents
        agents.append(LogicAgent())
        agents.append(DependencyAgent())
        agents.append(PolicyAgent())

        # Conditionally add specialized agents
        if classification.should_run_testing:
            agents.append(
                TestingAgent(
                    test_files=classification.testing,
                    source_without_tests=classification.source_without_tests,
                )
            )
            logger.info(
                "Testing agent enabled: %d test files, %d source files without tests",
                len(classification.testing),
                len(classification.source_without_tests),
            )

        if classification.should_run_devops:
            agents.append(DevOpsAgent(devops_files=classification.devops))
            logger.info(
                "DevOps agent enabled: %d infra files",
                len(classification.devops),
            )

        if classification.should_run_security:
            agents.append(SecurityAgent())
            logger.info("Security agent enabled")

        if classification.should_run_code_quality:
            agents.append(QualityAgent())
            logger.info("Quality agent enabled")

        logger.info(
            "Running %d agents: %s",
            len(agents),
            ", ".join(a.name for a in agents),
        )

        results = await asyncio.gather(
            *[agent.analyze(context) for agent in agents],
            return_exceptions=True,
        )

        agent_results: list[AgentResult] = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(
                    "Agent %s failed: %s", agents[i].name, result
                )
                agent_results.append(
                    AgentResult(
                        agent_name=agents[i].name,
                        error=str(result),
                    )
                )
            else:
                agent_results.append(result)
        return agent_results

    async def post_review_to_gitea(self, pr_id: UUID, review: dict) -> None:
        """Post the final review to Gitea as PR comments.

        Args:
            pr_id: The pull request UUID.
            review: The aggregated review data.
        """
        ...

    async def save_review(self, pr_id: UUID, review: dict) -> UUID:
        """Persist the review and its findings to the database.

        Args:
            pr_id: The pull request UUID.
            review: The aggregated review data.

        Returns:
            The created Review UUID.
        """
        ...
