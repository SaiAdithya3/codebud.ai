"""LLM helper for the knowledge graph indexer.

Handles all LLM calls for summarizing files, folders, repos, and orgs.
Uses the provider tier system to select the right model.
"""

from __future__ import annotations

import json
import logging

from app.providers.base import MODEL_TIERS, Message

logger = logging.getLogger(__name__)


class KnowledgeLLM:
    """Wraps LLM calls used during knowledge indexing.

    All methods return structured data extracted from LLM responses.
    Falls back to simple extraction if the LLM is unavailable.
    """

    async def _call_llm(
        self, messages: list[Message], tier: str = "fast"
    ) -> str:
        """Call the LLM using the provider tier system.

        Args:
            messages: Conversation messages.
            tier: Model tier to use (fast/balanced/powerful).

        Returns:
            The LLM response content string.
        """
        # Try each provider in the tier until one works
        from app.config import settings

        tier_models = MODEL_TIERS.get(tier, MODEL_TIERS["fast"])

        for provider_name, model_id in tier_models:
            if provider_name not in settings.available_providers:
                continue

            try:
                provider = self._get_provider(provider_name)
                if provider is None:
                    continue
                response = await provider.complete(
                    messages=messages,
                    model=model_id,
                    temperature=0.0,
                    max_tokens=1024,
                )
                return response.content
            except Exception:
                logger.warning(
                    "Provider %s failed for knowledge indexing, trying next",
                    provider_name,
                    exc_info=True,
                )
                continue

        # Fallback: return empty if no provider works
        logger.error("No LLM provider available for knowledge indexing")
        return ""

    def _get_provider(self, name: str):  # noqa: ANN201
        """Instantiate a provider by name."""
        from app.config import settings
        from app.providers.claude import ClaudeProvider
        from app.providers.gemini import GeminiProvider
        from app.providers.groq import GroqProvider
        from app.providers.mistral import MistralProvider
        from app.providers.openai import OpenAIProvider

        providers = {
            "claude": lambda: ClaudeProvider(api_key=settings.claude_api_key),
            "openai": lambda: OpenAIProvider(api_key=settings.openai_api_key),
            "gemini": lambda: GeminiProvider(api_key=settings.gemini_api_key),
            "mistral": lambda: MistralProvider(api_key=settings.mistral_api_key),
            "groq": lambda: GroqProvider(api_key=settings.groq_api_key),
        }
        factory = providers.get(name)
        if factory is None:
            return None
        try:
            p = factory()
            return p if p.is_configured() else None
        except Exception:
            return None

    # ------------------------------------------------------------------
    # Summarization methods
    # ------------------------------------------------------------------

    async def summarize_file(
        self, file_path: str, content: str
    ) -> tuple[str, dict]:
        """Summarize a single source file.

        Args:
            file_path: Relative path of the file.
            content: The file's source code.

        Returns:
            Tuple of (summary_text, entities_dict).
        """
        messages = [
            Message(
                role="system",
                content=(
                    "You are a code analysis assistant. Given a source file, "
                    "produce a concise summary and extract key entities.\n\n"
                    "Respond in JSON with exactly these keys:\n"
                    '- "summary": A 1-3 sentence description of what this file does.\n'
                    '- "functions": List of function/method names defined here.\n'
                    '- "classes": List of class names defined here.\n'
                    '- "exports": List of public exports (if applicable).\n'
                    '- "imports": List of modules/packages this file imports from.\n\n'
                    "Respond ONLY with valid JSON, no markdown fences."
                ),
            ),
            Message(
                role="user",
                content=f"File: {file_path}\n\n```\n{content[:8000]}\n```",
            ),
        ]

        raw = await self._call_llm(messages, tier="fast")
        return self._parse_file_response(raw, file_path, content)

    async def summarize_folder(
        self, folder_path: str, child_summaries: list[str]
    ) -> str:
        """Summarize a folder from its children's summaries.

        Args:
            folder_path: Relative path of the folder.
            child_summaries: List of child summary strings.

        Returns:
            A summary string for this folder.
        """
        children_text = "\n".join(f"- {s}" for s in child_summaries)
        messages = [
            Message(
                role="system",
                content=(
                    "You are a code analysis assistant. Given a folder name "
                    "and summaries of its contents, write a concise 2-4 sentence "
                    "summary of what this folder/module does as a whole. "
                    "Focus on the overall purpose and how the pieces fit together. "
                    "Respond with ONLY the summary text, no JSON or markdown."
                ),
            ),
            Message(
                role="user",
                content=f"Folder: {folder_path}\n\nContents:\n{children_text}",
            ),
        ]

        result = await self._call_llm(messages, tier="fast")
        return result.strip() if result else f"Folder containing {len(child_summaries)} items."

    async def summarize_repo(
        self, repo_name: str, language: str, child_summaries: list[str]
    ) -> str:
        """Summarize an entire repository from its top-level structure.

        Args:
            repo_name: Repository full name (e.g. org/repo).
            language: Primary programming language.
            child_summaries: Top-level folder/file summaries.

        Returns:
            A summary string for the repository.
        """
        children_text = "\n".join(f"- {s}" for s in child_summaries)
        messages = [
            Message(
                role="system",
                content=(
                    "You are a code analysis assistant. Given a repository name, "
                    "its primary language, and summaries of its top-level structure, "
                    "write a concise 3-5 sentence summary of what this repository does, "
                    "its architecture, and key components. "
                    "Respond with ONLY the summary text."
                ),
            ),
            Message(
                role="user",
                content=(
                    f"Repository: {repo_name}\n"
                    f"Primary language: {language}\n\n"
                    f"Structure:\n{children_text}"
                ),
            ),
        ]

        result = await self._call_llm(messages, tier="balanced")
        return result.strip() if result else f"Repository {repo_name}."

    async def summarize_org(self, repo_summaries: str) -> str:
        """Summarize an organization from its repository summaries.

        Args:
            repo_summaries: Combined markdown of all repo summaries.

        Returns:
            A summary string for the organization.
        """
        messages = [
            Message(
                role="system",
                content=(
                    "You are a code analysis assistant. Given summaries of all "
                    "repositories in an organization, write a concise 3-5 sentence "
                    "overview of what this organization builds, how the repos relate, "
                    "and the overall tech stack. "
                    "Respond with ONLY the summary text."
                ),
            ),
            Message(role="user", content=repo_summaries),
        ]

        result = await self._call_llm(messages, tier="balanced")
        return result.strip() if result else "Organization."

    async def analyze_pr_impact(
        self,
        diff_summary: str,
        changed_file_contexts: list[dict],
        dependent_contexts: list[dict],
        folder_context: str,
        repo_context: str,
    ) -> dict:
        """Analyze the impact of a PR using the knowledge graph context.

        Args:
            diff_summary: Human-readable summary of the diff.
            changed_file_contexts: Knowledge nodes for changed files.
            dependent_contexts: Knowledge nodes for dependent files.
            folder_context: Summary of the containing folder.
            repo_context: Summary of the repository.

        Returns:
            Dict with affected_files, risk_areas, and suggestions.
        """
        changed_ctx = "\n".join(
            f"- {c['path']}: {c['summary']}" for c in changed_file_contexts
        )
        dep_ctx = "\n".join(
            f"- {d['path']}: {d['summary']} (depends via: {d.get('reason', 'import')})"
            for d in dependent_contexts
        )

        messages = [
            Message(
                role="system",
                content=(
                    "You are a code impact analysis assistant. Given a PR diff, "
                    "knowledge about the changed files, their dependents, and "
                    "surrounding context, analyze the blast radius.\n\n"
                    "Respond in JSON with these keys:\n"
                    '- "affected_files": List of objects with "path", "reason", '
                    'and "risk" (low/medium/high).\n'
                    '- "risk_areas": List of strings describing risk areas.\n'
                    '- "suggestions": List of strings with recommendations.\n'
                    '- "overall_risk": "low" | "medium" | "high" | "critical"\n'
                    '- "summary": A 2-3 sentence impact summary.\n\n'
                    "Respond ONLY with valid JSON, no markdown fences."
                ),
            ),
            Message(
                role="user",
                content=(
                    f"## PR Changes\n{diff_summary}\n\n"
                    f"## Changed Files Context\n{changed_ctx}\n\n"
                    f"## Dependent Files\n{dep_ctx}\n\n"
                    f"## Folder Context\n{folder_context}\n\n"
                    f"## Repository Context\n{repo_context}"
                ),
            ),
        ]

        raw = await self._call_llm(messages, tier="balanced")
        return self._parse_impact_response(raw)

    # ------------------------------------------------------------------
    # Response parsing helpers
    # ------------------------------------------------------------------

    def _parse_file_response(
        self, raw: str, file_path: str, content: str
    ) -> tuple[str, dict]:
        """Parse LLM response for file summarization."""
        if not raw:
            return self._fallback_file_summary(file_path, content)

        try:
            # Strip markdown fences if present
            cleaned = raw.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned
                if cleaned.endswith("```"):
                    cleaned = cleaned[:-3]
                cleaned = cleaned.strip()

            data = json.loads(cleaned)
            summary = data.get("summary", f"Source file: {file_path}")
            entities = {
                "functions": data.get("functions", []),
                "classes": data.get("classes", []),
                "exports": data.get("exports", []),
                "imports": data.get("imports", []),
            }
            return summary, entities
        except (json.JSONDecodeError, AttributeError):
            return self._fallback_file_summary(file_path, content)

    @staticmethod
    def _fallback_file_summary(file_path: str, content: str) -> tuple[str, dict]:
        """Simple heuristic summary when LLM is unavailable."""
        lines = content.split("\n")
        line_count = len(lines)

        # Extract basic entities via simple pattern matching
        functions = []
        classes = []
        imports = []

        for line in lines:
            stripped = line.strip()
            if stripped.startswith("def "):
                name = stripped[4:].split("(")[0].strip()
                if name:
                    functions.append(name)
            elif stripped.startswith("class "):
                name = stripped[6:].split("(")[0].split(":")[0].strip()
                if name:
                    classes.append(name)
            elif stripped.startswith(("import ", "from ")):
                imports.append(stripped)
            elif stripped.startswith(("const ", "function ", "export ")):
                parts = stripped.split(" ")
                if len(parts) >= 2:
                    functions.append(parts[1].split("(")[0].split("=")[0].strip())

        summary = (
            f"Source file with {line_count} lines. "
            f"Contains {len(functions)} functions and {len(classes)} classes."
        )
        entities = {
            "functions": functions[:50],
            "classes": classes[:50],
            "exports": [],
            "imports": imports[:50],
        }
        return summary, entities

    @staticmethod
    def _parse_impact_response(raw: str) -> dict:
        """Parse LLM response for PR impact analysis."""
        fallback = {
            "affected_files": [],
            "risk_areas": [],
            "suggestions": [],
            "overall_risk": "medium",
            "summary": "Unable to analyze impact.",
        }
        if not raw:
            return fallback

        try:
            cleaned = raw.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned
                if cleaned.endswith("```"):
                    cleaned = cleaned[:-3]
                cleaned = cleaned.strip()
            return json.loads(cleaned)
        except (json.JSONDecodeError, AttributeError):
            return fallback
