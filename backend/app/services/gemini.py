"""Gemini AI client for dependency analysis."""

import json
import logging
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"


async def call_gemini(prompt: str) -> str:
    """Send a prompt to Gemini and return the text response."""
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured")

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 8192,
            "responseMimeType": "application/json",
        },
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(
            GEMINI_API_URL,
            params={"key": settings.gemini_api_key},
            json=payload,
        )
        if resp.status_code != 200:
            logger.error("Gemini API error %d: %s", resp.status_code, resp.text[:500])
            raise RuntimeError(f"Gemini API error: {resp.status_code}")

        data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return text


async def analyze_repo_dependencies(repo_signals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Use Gemini to analyze IntentGraph signals and infer inter-repo dependencies.

    Takes enriched signals from IntentGraph (imports, exports, symbols, dependencies)
    and uses AI to cross-reference and find inter-repo links.
    """
    # Summarize signals to fit in context — keep only the relevant parts
    summaries = []
    for sig in repo_signals:
        summary = {
            "repo_name": sig["repo_name"],
            "files_analyzed": sig.get("files_analyzed", 0),
            "imports": sig.get("imports", [])[:25],
            "exports": sig.get("exports", [])[:25],
            "cross_repo_refs": sig.get("cross_repo_refs", [])[:20],
            "api_routes": sig.get("api_routes", [])[:15],
            "packages_used": sig.get("packages_used", [])[:15],
            "dependencies": sig.get("dependencies", [])[:20],
            "symbols": [s for s in sig.get("symbols", [])[:20] if s.get("type") in ("function", "class", "method")],
        }
        summaries.append(summary)

    prompt = f"""You are an expert software architect. Analyze the following IntentGraph static analysis data from multiple repositories in an organization. Identify ALL inter-repository dependencies — including multi-level chains (A→B→C).

The data comes from IntentGraph's AST analysis and includes:
- **imports**: What each file imports (modules, packages)
- **exports**: What each file exports (functions, classes, variables)
- **cross_repo_refs**: Imports that match another repository's name
- **api_routes**: Functions that look like API route handlers
- **packages_used**: Package manager dependencies
- **dependencies**: File-level dependency graph within each repo
- **symbols**: Key functions/classes/methods defined

REPOSITORY DATA:
{json.dumps(summaries, indent=2)}

ANALYSIS RULES:
1. **Cross-repo imports**: If repo A imports a module/package matching repo B's name, A depends on B (type: "package")
2. **API route matching**: If repo A has HTTP client code / fetch calls and repo B defines route handlers, check if they match (type: "api_consumer")
3. **Shared packages**: If two repos use the same internal/org-scoped package, they share a dependency (type: "package")
4. **Env var service links**: If repos reference env vars like *_URL, *_HOST, *_API_KEY pointing at each other (type: "env_config")
5. **Shared infrastructure**: Repos using same database, Redis, or message queue (type: "shared_db")
6. **Docker/deployment**: Service names, depends_on relationships (type: "docker")
7. **Multi-level**: If A→B and B→C, report BOTH edges.

For each dependency found:
- source_repo: repo name that DEPENDS ON the target (consumer/client)
- target_repo: repo name being depended on (provider/server)
- dependency_type: one of "api_consumer", "package", "env_config", "docker", "shared_db", "shared_schema"
- evidence: {{"file": "path/to/file", "detail": "what was found"}}
- confidence: 0.0-1.0
- description: clear human-readable WHY explanation

Return a JSON array. Empty array [] if no dependencies found.
Example: [{{"source_repo": "frontend", "target_repo": "backend", "dependency_type": "api_consumer", "evidence": {{"file": "src/lib/api.ts", "detail": "imports axios and calls /api/v1/users matching backend routes"}}, "confidence": 0.9, "description": "Frontend makes HTTP calls to API routes defined by backend"}}]"""

    try:
        response_text = await call_gemini(prompt)
        dependencies = json.loads(response_text)
        if not isinstance(dependencies, list):
            logger.warning("Gemini returned non-list response, wrapping")
            dependencies = [dependencies] if isinstance(dependencies, dict) else []
        return dependencies
    except json.JSONDecodeError:
        logger.error("Failed to parse Gemini response as JSON: %s", response_text[:500])
        return []
    except Exception as e:
        logger.error("Gemini analysis failed: %s", e)
        return []
