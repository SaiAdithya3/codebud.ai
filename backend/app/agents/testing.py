"""Testing Agent: analyzes test coverage, quality, and gaps in PR changes."""

from app.agents.base import AgentResult, BaseAgent, Finding, ReviewContext
from app.providers.base import Message


class TestingAgent(BaseAgent):
    """Analyzes test-related changes and identifies testing gaps.

    Checks for:
    - Missing test coverage for new/changed source files
    - Test quality: assertions, edge cases, mocking patterns
    - Test file structure and naming conventions
    - Flaky test patterns (sleep, timing, order-dependent)
    - Changed source code without corresponding test updates
    - Test configuration issues
    """

    name = "testing"
    description = (
        "Analyze test coverage gaps, test quality, and identify "
        "missing tests for changed source code"
    )
    model_tier = "balanced"

    def __init__(
        self,
        test_files: list[str] | None = None,
        source_without_tests: list[str] | None = None,
    ) -> None:
        """Initialize with classified file lists.

        Args:
            test_files: Paths classified as test files in this PR.
            source_without_tests: Source files changed without test changes.
        """
        self.test_files = test_files or []
        self.source_without_tests = source_without_tests or []

    async def analyze(self, context: ReviewContext) -> AgentResult:
        """Analyze test coverage and quality for the PR.

        Args:
            context: The shared review context with PR and diff data.

        Returns:
            AgentResult with testing findings.
        """
        findings: list[Finding] = []

        # Flag source files that changed without test updates
        for src_path in self.source_without_tests:
            findings.append(
                Finding(
                    agent_type=self.name,
                    severity="warning",
                    category="missing_test",
                    title=f"No test changes for {src_path.rsplit('/', 1)[-1]}",
                    description=(
                        f"Source file `{src_path}` was modified but no "
                        f"corresponding test file was changed in this PR. "
                        f"Consider adding or updating tests."
                    ),
                    file_path=src_path,
                    confidence=0.6,
                )
            )

        # Use LLM for deeper analysis if there are test files or source changes
        if self.test_files or self.source_without_tests:
            messages = self.build_prompt(context)
            if messages:
                from app.services.llm_provider import call_llm

                response = await call_llm(
                    messages=messages,
                    model_tier=self.model_tier,
                )
                if response:
                    llm_findings = self._parse_llm_response(response)
                    findings.extend(llm_findings)

        summary_parts = []
        if self.source_without_tests:
            summary_parts.append(
                f"{len(self.source_without_tests)} source file(s) changed without test updates"
            )
        if self.test_files:
            summary_parts.append(f"{len(self.test_files)} test file(s) modified")

        return AgentResult(
            agent_name=self.name,
            findings=findings,
            summary="; ".join(summary_parts) if summary_parts else "No testing concerns",
        )

    def build_prompt(self, context: ReviewContext) -> list[Message]:
        """Build the testing analysis prompt.

        Args:
            context: The shared review context.

        Returns:
            Messages for the AI model.
        """
        diff_content = self._build_diff_text(context)
        if not diff_content:
            return []

        system_msg = (
            "You are a testing expert reviewing a pull request. "
            "Analyze the code changes and identify testing issues.\n\n"
            "Focus on:\n"
            "1. **Missing tests**: Source files changed without corresponding test updates\n"
            "2. **Test quality**: Weak assertions, missing edge cases, inadequate mocking\n"
            "3. **Flaky patterns**: Tests using sleep/timers, order-dependent tests, non-deterministic\n"
            "4. **Test structure**: Naming conventions, setup/teardown, test isolation\n"
            "5. **Coverage gaps**: Critical paths not covered by tests\n\n"
            "Return findings as a JSON array:\n"
            '[\n  {\n    "severity": "warning|error|info",\n'
            '    "title": "short title",\n'
            '    "description": "detailed explanation",\n'
            '    "file_path": "path/to/file",\n'
            '    "category": "missing_test|test_quality|flaky_test|test_structure|coverage_gap",\n'
            '    "suggestion": "optional fix suggestion"\n  }\n]'
        )

        user_msg = f"## Changed files in this PR\n\n{diff_content}"

        if self.source_without_tests:
            user_msg += "\n\n## Source files without test changes\n"
            for p in self.source_without_tests:
                user_msg += f"- {p}\n"

        if self.test_files:
            user_msg += "\n\n## Test files modified\n"
            for p in self.test_files:
                user_msg += f"- {p}\n"

        # Add knowledge context if available
        knowledge = context.repo_context.get("knowledge", {})
        if knowledge:
            user_msg += "\n\n## Knowledge Context\n"
            for fc in knowledge.get("changed_file_summaries", []):
                user_msg += f"- **{fc['path']}**: {fc.get('summary', 'N/A')}\n"
            affected = knowledge.get("affected_files", [])
            if affected:
                user_msg += "\n### Affected files (blast radius)\n"
                for af in affected:
                    path = af.get("path", af) if isinstance(af, dict) else af
                    user_msg += f"- {path}\n"

        return [
            Message(role="system", content=system_msg),
            Message(role="user", content=user_msg),
        ]

    def _build_diff_text(self, context: ReviewContext) -> str:
        """Build diff text from context."""
        parts = []
        for f in context.diff.files:
            parts.append(f"### {f.file_path} ({f.status}, +{f.additions}/-{f.deletions})")
            if hasattr(f, "patch") and f.patch:
                parts.append(f.patch)
        return "\n\n".join(parts)

    def _parse_llm_response(self, response: str) -> list[Finding]:
        """Parse LLM response into findings."""
        import json

        findings: list[Finding] = []
        try:
            # Strip markdown code fences if present
            text = response.strip()
            if text.startswith("```"):
                text = text.split("\n", 1)[1] if "\n" in text else text[3:]
                if text.endswith("```"):
                    text = text[:-3]
                text = text.strip()

            items = json.loads(text)
            if not isinstance(items, list):
                return findings

            for item in items:
                findings.append(
                    Finding(
                        agent_type=self.name,
                        severity=item.get("severity", "warning"),
                        category=item.get("category", "test_quality"),
                        title=item.get("title", "Testing issue"),
                        description=item.get("description", ""),
                        file_path=item.get("file_path"),
                        suggestion=item.get("suggestion"),
                        confidence=0.65,
                    )
                )
        except (json.JSONDecodeError, KeyError):
            pass
        return findings
