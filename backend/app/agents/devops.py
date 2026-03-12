"""DevOps Agent: analyzes infrastructure, CI/CD, and deployment changes."""

from app.agents.base import AgentResult, BaseAgent, Finding, ReviewContext
from app.providers.base import Message


class DevOpsAgent(BaseAgent):
    """Analyzes DevOps and infrastructure-related changes in a PR.

    Checks for:
    - Dockerfile best practices (multi-stage, layer caching, security)
    - CI/CD pipeline correctness (missing steps, secret exposure)
    - Terraform / IaC misconfigurations
    - Kubernetes manifest issues
    - Environment variable handling
    - Container security (running as root, exposed ports)
    - Deployment configuration problems
    """

    name = "devops"
    description = (
        "Analyze infrastructure, CI/CD pipelines, Docker, Kubernetes, "
        "and deployment configuration changes"
    )
    model_tier = "balanced"

    def __init__(self, devops_files: list[str] | None = None) -> None:
        """Initialize with classified DevOps file list.

        Args:
            devops_files: Paths classified as DevOps/infra files in this PR.
        """
        self.devops_files = devops_files or []

    async def analyze(self, context: ReviewContext) -> AgentResult:
        """Analyze DevOps file changes for issues.

        Args:
            context: The shared review context with PR and diff data.

        Returns:
            AgentResult with DevOps findings.
        """
        findings: list[Finding] = []

        if not self.devops_files:
            return AgentResult(
                agent_name=self.name,
                summary="No DevOps files changed.",
            )

        # Quick static checks (no LLM cost)
        findings.extend(self._static_checks(context))

        # Use LLM for deeper analysis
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

        return AgentResult(
            agent_name=self.name,
            findings=findings,
            summary=f"Analyzed {len(self.devops_files)} DevOps/infra file(s)",
        )

    def build_prompt(self, context: ReviewContext) -> list[Message]:
        """Build the DevOps analysis prompt.

        Args:
            context: The shared review context.

        Returns:
            Messages for the AI model.
        """
        diff_content = self._build_diff_text(context)
        if not diff_content:
            return []

        system_msg = (
            "You are a DevOps and infrastructure expert reviewing a pull request. "
            "Analyze the changed files for issues and best practice violations.\n\n"
            "Focus on:\n"
            "1. **Docker**: Multi-stage builds, layer caching, running as non-root, "
            "image pinning, secrets in build args, .dockerignore\n"
            "2. **CI/CD**: Missing steps, secret exposure in logs, caching, "
            "artifact handling, environment promotion\n"
            "3. **IaC (Terraform/K8s)**: Security groups, IAM permissions, "
            "resource limits, network policies, RBAC\n"
            "4. **Kubernetes**: Resource requests/limits, liveness/readiness probes, "
            "pod security context, ingress TLS\n"
            "5. **Environment**: Secrets in plain text, missing env validation, "
            "hardcoded values that should be configurable\n"
            "6. **Deployment**: Zero-downtime strategies, rollback plans, "
            "health checks, dependency ordering\n\n"
            "Return findings as a JSON array:\n"
            '[\n  {\n    "severity": "warning|error|critical|info",\n'
            '    "title": "short title",\n'
            '    "description": "detailed explanation",\n'
            '    "file_path": "path/to/file",\n'
            '    "category": "docker|cicd|iac|kubernetes|environment|deployment|security",\n'
            '    "suggestion": "optional fix suggestion"\n  }\n]'
        )

        user_msg = f"## DevOps files changed in this PR\n\n{diff_content}"

        # Add knowledge context if available
        knowledge = context.repo_context.get("knowledge", {})
        if knowledge:
            repo_ctx = knowledge.get("repo_context", "")
            if repo_ctx:
                user_msg += f"\n\n## Repository Context\n{repo_ctx}"

        return [
            Message(role="system", content=system_msg),
            Message(role="user", content=user_msg),
        ]

    def _build_diff_text(self, context: ReviewContext) -> str:
        """Build diff text for DevOps files only."""
        parts = []
        devops_set = set(self.devops_files)
        for f in context.diff.files:
            if f.file_path in devops_set:
                parts.append(
                    f"### {f.file_path} ({f.status}, +{f.additions}/-{f.deletions})"
                )
                if hasattr(f, "patch") and f.patch:
                    parts.append(f.patch)
        return "\n\n".join(parts)

    def _static_checks(self, context: ReviewContext) -> list[Finding]:
        """Run quick static checks on DevOps files (no LLM cost)."""
        findings: list[Finding] = []

        for path in self.devops_files:
            name = path.rsplit("/", 1)[-1] if "/" in path else path
            lower = name.lower()

            # Check for .env files committed
            if lower == ".env" or (lower.startswith(".env") and "example" not in lower):
                findings.append(
                    Finding(
                        agent_type=self.name,
                        severity="critical",
                        category="security",
                        title=f"Environment file committed: {name}",
                        description=(
                            f"`{path}` appears to be a real environment file. "
                            f"This may contain secrets. Use `.env.example` instead "
                            f"and add `.env` to `.gitignore`."
                        ),
                        file_path=path,
                        confidence=0.9,
                    )
                )

            # Check for Dockerfile without .dockerignore
            if lower.startswith("dockerfile"):
                has_dockerignore = any(
                    p.rsplit("/", 1)[-1].lower() == ".dockerignore"
                    for p in self.devops_files
                )
                if not has_dockerignore:
                    findings.append(
                        Finding(
                            agent_type=self.name,
                            severity="info",
                            category="docker",
                            title="Consider adding .dockerignore",
                            description=(
                                f"Dockerfile `{path}` found but no .dockerignore "
                                f"in this PR. Ensure a .dockerignore exists to "
                                f"exclude unnecessary files from the build context."
                            ),
                            file_path=path,
                            confidence=0.5,
                        )
                    )

        return findings

    def _parse_llm_response(self, response: str) -> list[Finding]:
        """Parse LLM response into findings."""
        import json

        findings: list[Finding] = []
        try:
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
                        category=item.get("category", "devops"),
                        title=item.get("title", "DevOps issue"),
                        description=item.get("description", ""),
                        file_path=item.get("file_path"),
                        suggestion=item.get("suggestion"),
                        confidence=0.65,
                    )
                )
        except (json.JSONDecodeError, KeyError):
            pass
        return findings
