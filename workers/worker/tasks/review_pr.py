"""Task: run the full PR review pipeline.

Fetches the diff from GitHub, sends it to Gemini for AI review,
and posts the aggregated review back to the PR as comments.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from worker.config import settings

logger = logging.getLogger("codebud.worker.review_pr")
logger.setLevel(logging.DEBUG)

# The system prompt instructs Gemini to act as a code reviewer
REVIEW_SYSTEM_PROMPT = """\
You are CodeBud, an expert AI code reviewer. You review pull request diffs and provide \
actionable, constructive feedback.

Your review MUST be returned as valid JSON with this exact structure:
{
  "summary": "A 2-3 sentence overall assessment of the PR",
  "risk_level": "low" | "medium" | "high" | "critical",
  "overall_score": <float 0-10, where 10 is perfect>,
  "findings": [
    {
      "severity": "info" | "warning" | "error" | "critical",
      "category": "<e.g. security, quality, logic, performance, style>",
      "title": "<short title>",
      "description": "<detailed explanation>",
      "file_path": "<path/to/file — REQUIRED for all code findings>",
      "start_line": <first line number of the code to replace (new file side), or same as line_number for single line>,
      "line_number": <last line number of the code to replace (new file side)>,
      "suggestion": "<text explanation of suggested fix>",
      "suggested_code": "<the EXACT replacement code — see rules below>"
    }
  ]
}

CRITICAL RULES for suggested_code (committable GitHub suggestions):
- ALWAYS provide suggested_code for any finding where you can suggest a concrete code fix.
- suggested_code replaces ALL lines from start_line to line_number (inclusive).
- Write the COMPLETE replacement code — not a description, not a diff, just the raw code.
- Do NOT include diff markers (+/-), line numbers, or markdown fences.
- Do NOT include surrounding context lines — ONLY the replacement for the specified lines.
- If the fix is to ADD missing code (e.g. a missing struct definition), set line_number to \
the line BEFORE where the code should be inserted, and put the new code + that original line \
in suggested_code.
- If the fix is to DELETE lines, set suggested_code to an empty string "".
- Use start_line and line_number to define multi-line replacements. For single-line changes, \
set start_line equal to line_number.
- The line numbers MUST refer to lines that appear in the diff (added or context lines in \
the new file). Check the @@ hunk headers to get correct line numbers.

Example single-line fix:
  "file_path": "src/utils.py", "start_line": 42, "line_number": 42,
  "suggested_code": "    return sanitize(user_input)"

Example multi-line fix (replacing lines 10-12):
  "file_path": "src/app.rs", "start_line": 10, "line_number": 12,
  "suggested_code": "    let config = Config::new();\\n    config.validate()?;\\n    Ok(config)"

Other guidelines:
- You are given BOTH the diff AND the full file contents. Use the full file to understand what the \
diff breaks — deleted initializations that are still referenced elsewhere, removed functions that \
are still called, missing error handling, etc.
- A small deletion-only diff can still be HIGH RISK if the removed code is still depended upon \
somewhere else in the same file or called in ways the diff alone doesn't show.
- Focus on bugs, security issues, logic errors, and significant quality concerns.
- Don't nitpick trivial style issues unless they hurt readability.
- Be specific: reference file paths and line numbers from the diff AND from the full file context.
- Provide actionable suggestions, not vague complaints.
- If the diff looks good after checking the full file, say so with a short positive summary.
- Return ONLY valid JSON, no markdown fences, no extra text.
"""


async def _fetch_pr(
    http_client: httpx.AsyncClient, owner: str, repo: str, pr_number: int
) -> tuple[str, str]:
    """Fetch the PR diff and head commit SHA.

    Returns (diff_text, commit_sha).
    commit_sha is required by GitHub's review API to resolve line numbers.
    """
    # Fetch JSON first to get head SHA
    pr_resp = await http_client.get(f"/repos/{owner}/{repo}/pulls/{pr_number}")
    pr_resp.raise_for_status()
    pr_data = pr_resp.json()
    commit_sha = pr_data["head"]["sha"]

    # Fetch diff
    diff_resp = await http_client.get(
        f"/repos/{owner}/{repo}/pulls/{pr_number}",
        headers={"Accept": "application/vnd.github.v3.diff"},
    )
    diff_resp.raise_for_status()
    return diff_resp.text, commit_sha


async def _fetch_diff(http_client: httpx.AsyncClient, owner: str, repo: str, pr_number: int) -> str:
    """Fetch the unified diff for a pull request from the GitHub API."""
    diff, _ = await _fetch_pr(http_client, owner, repo, pr_number)
    return diff


async def _fetch_changed_files(
    http_client: httpx.AsyncClient, owner: str, repo: str, pr_number: int
) -> dict[str, str]:
    """Fetch full content of each file changed in the PR.

    Returns {filename: content_str}. Files larger than 100 KB are skipped.
    This gives the AI full context beyond the ±3 line diff window so it can
    detect bugs in the surrounding code (e.g. deleted init that's still called elsewhere).
    """
    files: dict[str, str] = {}
    try:
        resp = await http_client.get(
            f"/repos/{owner}/{repo}/pulls/{pr_number}/files",
            params={"per_page": 30},
        )
        if resp.status_code != 200:
            return files
        pr_files = resp.json()
    except Exception as exc:
        logger.warning("Failed to fetch PR file list: %s", exc)
        return files

    for f in pr_files:
        filename = f.get("filename", "")
        status = f.get("status", "")
        # Skip deleted files (no content to show) and binary files
        if status == "removed":
            files[filename] = "(file deleted)"
            continue
        raw_url = f.get("raw_url", "")
        if not raw_url:
            continue
        try:
            content_resp = await http_client.get(raw_url)
            if content_resp.status_code == 200:
                content = content_resp.text
                if len(content) > 100_000:
                    content = content[:100_000] + "\n... (file truncated at 100KB)"
                files[filename] = content
        except Exception as exc:
            logger.debug("Could not fetch content for %s: %s", filename, exc)

    logger.debug("Fetched full content for %d changed files", len(files))
    return files


async def _find_existing_bot_comment(
    http_client: httpx.AsyncClient, owner: str, repo: str, pr_number: int
) -> int | None:
    """Search for an existing CodeBud review summary comment to edit instead of creating a new one."""
    try:
        resp = await http_client.get(
            f"/repos/{owner}/{repo}/issues/{pr_number}/comments",
            params={"per_page": 100},
        )
        if resp.status_code != 200:
            return None
        for comment in resp.json():
            user_login = comment.get("user", {}).get("login", "")
            body = comment.get("body", "")
            is_bot = user_login.endswith("[bot]") or "codebud" in user_login.lower()
            if is_bot and "## \U0001f916 CodeBud AI Review" in body:
                logger.debug("Found existing bot review comment %d on %s/%s #%d", comment["id"], owner, repo, pr_number)
                return comment["id"]
    except Exception as exc:
        logger.warning("Failed to search for existing bot comment: %s", exc)
    return None


def _build_review_messages(
    diff: str, repo_full_name: str, pr_number: int, pr_title: str,
    system_prompt: str, truncated: bool,
    file_contents: dict[str, str] | None = None,
) -> tuple[str, str]:
    """Build the system prompt and user message for any AI provider."""
    user_message = "Review this pull request:\n\n"
    user_message += f"**Repository:** {repo_full_name}\n"
    user_message += f"**PR #{pr_number}:** {pr_title}\n"
    if truncated:
        user_message += "**Note:** The diff was truncated (too large). Review what is shown.\n"
    user_message += f"\n## DIFF (what changed)\n```diff\n{diff}\n```\n"

    # Include full file contents so the AI sees what surrounds the changes
    if file_contents:
        user_message += "\n## FULL FILE CONTENTS (for complete context)\n"
        user_message += "Use these to understand the impact of the changes — deleted code, uncalled functions, broken references, etc.\n\n"
        for filename, content in file_contents.items():
            lang = filename.rsplit(".", 1)[-1] if "." in filename else ""
            user_message += f"### {filename}\n```{lang}\n{content}\n```\n\n"

    return system_prompt, user_message


def _parse_review_json(content: str) -> dict[str, Any]:
    """Parse JSON review from AI response, stripping markdown fences if present."""
    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned[3:]
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3]
    return json.loads(cleaned.strip())


async def _call_openclaw(
    diff: str, repo_full_name: str, pr_number: int, pr_title: str,
    system_prompt: str, truncated: bool,
    file_contents: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Fallback: call OpenClaw gateway (Claude) for review when Gemini is rate-limited."""
    token = settings.openclaw_api_token
    if not token:
        raise RuntimeError("OPENCLAW_API_TOKEN not configured")

    _, user_message = _build_review_messages(diff, repo_full_name, pr_number, pr_title, system_prompt, truncated, file_contents)

    payload = {
        "model": "openclaw",
        "max_tokens": 8192,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
    }

    url = f"{settings.openclaw_base_url}/chat/completions"
    logger.info("Calling OpenClaw fallback for %s #%d", repo_full_name, pr_number)
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(
            url,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "x-openclaw-agent-id": settings.openclaw_agent_id,
            },
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()

    content = data["choices"][0]["message"]["content"]
    usage = data.get("usage", {})
    logger.info("OpenClaw review for %s #%d: %d input, %d output tokens",
                repo_full_name, pr_number, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0))

    review = _parse_review_json(content)
    review["_token_usage"] = {"openclaw": {"input_tokens": usage.get("prompt_tokens", 0),
                                            "output_tokens": usage.get("completion_tokens", 0)}}
    return review


async def _call_gemini(
    diff: str, repo_full_name: str, pr_number: int, pr_title: str,
    policies: list[dict[str, Any]] | None = None,
    file_contents: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Send the diff + full file context to Gemini for review.

    - Retries up to 3 times on 429 with exponential backoff (5s, 15s, 30s).
    - Falls back to OpenAI after 3 failed attempts.
    """
    api_key = settings.gemini_api_key
    if not api_key:
        logger.error("GEMINI_API_KEY not configured — skipping AI review")
        return {
            "summary": "AI review skipped: Gemini API key not configured.",
            "risk_level": "low",
            "overall_score": 0.0,
            "findings": [],
        }

    # Truncate very large diffs to stay within context limits (~150k chars)
    max_diff_chars = 150_000
    truncated = False
    if len(diff) > max_diff_chars:
        diff = diff[:max_diff_chars]
        truncated = True

    # Build system prompt with policies appended
    system_prompt = REVIEW_SYSTEM_PROMPT
    if policies:
        policy_section = _build_policy_prompt(policies)
        system_prompt += policy_section
        logger.debug("Injected %d policies into review prompt", len(policies))

    _, user_message = _build_review_messages(diff, repo_full_name, pr_number, pr_title, system_prompt, truncated, file_contents)

    payload = {
        "contents": [{"parts": [{"text": user_message}], "role": "user"}],
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "generationConfig": {
            "temperature": 0.0,
            "maxOutputTokens": 8192,
            "responseMimeType": "application/json",
        },
    }

    model = "gemini-2.5-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"

    max_retries = 3
    backoff_delays = [5, 15, 30]  # seconds between retries on 429

    for attempt in range(max_retries):
        logger.debug("Calling Gemini API: attempt=%d/%d model=%s", attempt + 1, max_retries, model)
        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                resp = await client.post(url, json=payload)

            if resp.status_code == 429:
                wait = backoff_delays[attempt]
                logger.warning(
                    "Gemini 429 rate-limited for %s #%d (attempt %d/%d) — waiting %ds",
                    repo_full_name, pr_number, attempt + 1, max_retries, wait,
                )
                if attempt < max_retries - 1:
                    await asyncio.sleep(wait)
                    continue
                else:
                    # All retries exhausted — fall back to OpenAI
                    logger.warning("Gemini exhausted %d retries, falling back to OpenClaw", max_retries)
                    try:
                        return await _call_openclaw(diff, repo_full_name, pr_number, pr_title, system_prompt, truncated, file_contents)
                    except Exception as exc:
                        logger.error("OpenClaw fallback also failed: %s", exc)
                        return {
                            "summary": "AI review unavailable: both Gemini and OpenAI failed.",
                            "risk_level": "low",
                            "overall_score": 0.0,
                            "findings": [],
                        }

            resp.raise_for_status()
            data = resp.json()
            break  # success

        except httpx.HTTPStatusError:
            raise
        except Exception as exc:
            logger.warning("Gemini attempt %d failed: %s", attempt + 1, exc)
            if attempt < max_retries - 1:
                await asyncio.sleep(backoff_delays[attempt])
                continue
            raise
    else:
        # Should not reach here but guard anyway
        return {"summary": "AI review failed.", "risk_level": "low", "overall_score": 0.0, "findings": []}

    logger.debug("Gemini response keys: %s", list(data.keys()))

    # Extract text content from Gemini response
    content = ""
    try:
        candidates = data.get("candidates", [])
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            for part in parts:
                content += part.get("text", "")
    except (IndexError, KeyError, TypeError):
        logger.warning("Unexpected Gemini response structure: %s", data)

    # Token usage from Gemini
    usage_metadata = data.get("usageMetadata", {})
    input_tokens = usage_metadata.get("promptTokenCount", 0)
    output_tokens = usage_metadata.get("candidatesTokenCount", 0)
    logger.info(
        "Gemini review for %s #%d: %d input tokens, %d output tokens",
        repo_full_name, pr_number, input_tokens, output_tokens,
    )

    # Parse the JSON response
    try:
        # Strip markdown code fences if Gemini wrapped the response
        cleaned = content.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned[3:]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        review = json.loads(cleaned.strip())
    except (json.JSONDecodeError, IndexError) as exc:
        logger.warning("Failed to parse Gemini response as JSON: %s", exc)
        review = {
            "summary": content[:500] if content else "Failed to parse AI review.",
            "risk_level": "low",
            "overall_score": 0.0,
            "findings": [],
        }

    review["_token_usage"] = {
        "gemini": {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
        }
    }
    return review


def _format_review_comment(review: dict[str, Any], policies: list[dict[str, Any]] | None = None) -> str:
    """Format the review into a polished markdown comment body for GitHub."""
    summary = review.get("summary", "No summary available.")
    findings = review.get("findings", [])
    risk = review.get("risk_level", "low")

    # Risk badge
    risk_badge = {
        "low": "\U0001f7e2 Low Risk",
        "medium": "\U0001f7e1 Medium Risk",
        "high": "\U0001f7e0 High Risk",
        "critical": "\U0001f534 Critical Risk",
    }.get(risk, "\u26aa Unknown")

    # Count severities
    sev_counts = {}
    policy_violations = 0
    for f in findings:
        s = f.get("severity", "info")
        sev_counts[s] = sev_counts.get(s, 0) + 1
        if f.get("category") == "policy":
            policy_violations += 1

    lines = [
        "## \U0001f916 CodeBud AI Review",
        "",
        f"> {summary}",
        "",
        f"| | |",
        f"|---|---|",
        f"| **Risk** | {risk_badge} |",
        f"| **Findings** | {len(findings)} |",
    ]

    # Add severity breakdown if there are findings
    if sev_counts:
        breakdown_parts = []
        for sev_key, icon in [("critical", "\U0001f534"), ("error", "\U0001f7e0"), ("warning", "\U0001f7e1"), ("info", "\U0001f535")]:
            if sev_key in sev_counts:
                breakdown_parts.append(f"{icon} {sev_counts[sev_key]} {sev_key}")
        if breakdown_parts:
            lines.append(f"| **Breakdown** | {' \u2022 '.join(breakdown_parts)} |")

    # Show policies checked
    if policies:
        policy_names = ", ".join(p["name"] for p in policies)
        status = f"\U0001f534 {policy_violations} violations" if policy_violations else "\U0001f7e2 All passed"
        lines.append(f"| **Policies** | {len(policies)} checked ({status}) |")

    lines.append("")

    if findings:
        severity_icons = {
            "critical": "\U0001f534",
            "error": "\U0001f7e0",
            "warning": "\U0001f7e1",
            "info": "\U0001f535",
        }

        for i, f in enumerate(findings, 1):
            sev = f.get("severity", "info")
            icon = severity_icons.get(sev, "\u2022")
            title = f.get("title", "Untitled")
            desc = f.get("description", "")
            file_path = f.get("file_path")
            line_num = f.get("line_number")
            suggestion = f.get("suggestion")
            suggested_code = f.get("suggested_code")
            category = f.get("category", "")

            # Location link
            location = ""
            if file_path:
                location = f" \u2014 `{file_path}"
                if line_num:
                    location += f":{line_num}"
                location += "`"

            # Collapsible finding
            lines.append(f"<details>")
            lines.append(f"<summary>{icon} <b>{title}</b> <code>{category}</code>{location}</summary>")
            lines.append(f"")
            if desc:
                lines.append(f"{desc}")
                lines.append(f"")
            if suggested_code:
                lines.append(f"**Suggested fix:**")
                lines.append(f"```")
                lines.append(suggested_code)
                lines.append(f"```")
                lines.append(f"")
            elif suggestion:
                lines.append(f"**Suggestion:** {suggestion}")
                lines.append(f"")
            lines.append(f"</details>")
            lines.append(f"")
    else:
        lines.append("\u2705 **No issues found** \u2014 this PR looks good!")
        lines.append("")

    lines.append("---")
    lines.append("<sub>\U0001f916 Powered by <b>CodeBud AI</b> \u2022 Reply with <code>@CodeBud</code> to ask questions</sub>")

    return "\n".join(lines)


def _parse_diff_lines(diff: str) -> dict[str, set[int]]:
    """Parse a unified diff and return a mapping of file_path -> set of valid new-side line numbers.

    GitHub's PR review API only accepts ``line`` values that appear in the diff.
    """
    import re

    valid: dict[str, set[int]] = {}
    current_file: str | None = None
    new_line = 0

    for raw_line in diff.split("\n"):
        # diff --git a/path b/path
        if raw_line.startswith("diff --git"):
            m = re.match(r"^diff --git a/.+ b/(.+)$", raw_line)
            if m:
                current_file = m.group(1)
                valid.setdefault(current_file, set())
            continue

        # @@ hunk header
        hunk_m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", raw_line)
        if hunk_m:
            new_line = int(hunk_m.group(1))
            continue

        if current_file is None:
            continue

        if raw_line.startswith("+"):
            valid[current_file].add(new_line)
            new_line += 1
        elif raw_line.startswith("-"):
            # Deleted lines don't increment new_line
            pass
        elif raw_line.startswith(" "):
            valid[current_file].add(new_line)
            new_line += 1

    return valid


def _build_inline_comments(review: dict[str, Any], diff: str) -> list[dict[str, Any]]:
    """Convert findings with file/line info into GitHub PR review comments.

    Uses GitHub's committable suggestion syntax when suggested_code is available:
    ```suggestion
    replacement code here
    ```
    This lets the PR author click "Commit suggestion" to apply the fix directly.

    Supports multi-line suggestions via start_line + line_number range.
    Only includes comments for lines that actually appear in the diff (GitHub rejects others).
    """
    valid_lines = _parse_diff_lines(diff)

    comments: list[dict[str, Any]] = []
    for finding in review.get("findings", []):
        file_path = finding.get("file_path")
        line_num = finding.get("line_number")
        if not file_path or not line_num:
            continue

        start_line = finding.get("start_line", line_num)

        # Validate that the end line is in the diff — GitHub API rejects invalid lines
        file_valid = valid_lines.get(file_path, set())
        if line_num not in file_valid:
            # Try to find the nearest valid line within 3 lines
            nearest = None
            for offset in range(0, 4):
                if (line_num + offset) in file_valid:
                    nearest = line_num + offset
                    break
                if (line_num - offset) in file_valid:
                    nearest = line_num - offset
                    break
            if nearest is not None:
                logger.debug("Adjusted line %d -> %d for %s (nearest valid)", line_num, nearest, file_path)
                line_num = nearest
                if start_line > line_num:
                    start_line = line_num
            else:
                logger.debug(
                    "Skipping inline comment for %s:%d — not in diff (valid lines: %d total)",
                    file_path, line_num, len(file_valid),
                )
                continue

        sev = finding.get("severity", "info").upper()
        title = finding.get("title", "")
        desc = finding.get("description", "")
        suggestion = finding.get("suggestion", "")
        suggested_code = finding.get("suggested_code")

        body = f"**[{sev}] {title}**\n\n{desc}"

        if suggested_code is not None and suggested_code != "":
            # GitHub committable suggestion — user can click "Commit suggestion"
            # Ensure suggested_code ends with newline for proper rendering
            code = suggested_code.rstrip("\n") + "\n"
            body += f"\n\n```suggestion\n{code}```"
        elif suggestion:
            # Plain text suggestion as fallback
            body += f"\n\n**Suggestion:** {suggestion}"

        comment: dict[str, Any] = {
            "path": file_path,
            "line": line_num,
            "body": body,
        }

        # Add start_line for multi-line suggestions
        if start_line and start_line < line_num:
            comment["start_line"] = start_line

        comments.append(comment)

    logger.info("Built %d inline comments from %d findings", len(comments), len(review.get("findings", [])))
    return comments


async def _post_inline_comments(
    http_client: httpx.AsyncClient,
    owner: str,
    repo: str,
    pr_number: int,
    review: dict[str, Any],
    diff: str,
    commit_id: str = "",
) -> None:
    """Post inline review comments on the PR using GitHub's pull request review API.

    Uses ``POST /repos/{owner}/{repo}/pulls/{pr_number}/reviews`` to attach
    comments to specific lines in the diff, enabling committable suggestions.
    commit_id (the PR head SHA) is REQUIRED by GitHub to resolve line numbers.
    """
    comments = _build_inline_comments(review, diff)
    if not comments:
        logger.debug("No inline comments to post for %s/%s #%d", owner, repo, pr_number)
        return

    if not commit_id:
        logger.warning("No commit_id provided for inline comments on %s/%s #%d — skipping (would 422)", owner, repo, pr_number)
        return

    # GitHub limits to 30-ish comments per review; batch if needed
    batch_size = 25
    for i in range(0, len(comments), batch_size):
        batch = comments[i : i + batch_size]
        payload = {
            "commit_id": commit_id,
            "event": "COMMENT",
            "comments": batch,
        }

        try:
            resp = await http_client.post(
                f"/repos/{owner}/{repo}/pulls/{pr_number}/reviews",
                json=payload,
            )
            resp.raise_for_status()
            logger.info(
                "Posted %d inline comments on %s/%s #%d (batch %d, commit %s)",
                len(batch), owner, repo, pr_number, i // batch_size + 1, commit_id[:7],
            )
        except httpx.HTTPStatusError as exc:
            logger.warning(
                "Failed to post inline comments on %s/%s #%d: %s %s",
                owner, repo, pr_number, exc.response.status_code, exc.response.text[:300],
            )


async def _post_review(
    http_client: httpx.AsyncClient,
    owner: str,
    repo: str,
    pr_number: int,
    review: dict[str, Any],
    diff: str = "",
    commit_id: str = "",
    started_comment_id: int | None = None,
    policies: list[dict[str, Any]] | None = None,
) -> None:
    """Update the existing CodeBud review comment (edit in place), or create a new one.

    Priority order for finding the comment to edit:
    1. started_comment_id (passed from webhook handler)
    2. Existing CodeBud review comment already on the PR (idempotent re-runs)
    3. Create a new comment

    Also posts inline diff comments for findings that have file/line info.
    """
    summary_body = _format_review_comment(review, policies=policies)
    # Sanitize any surrogate characters that break UTF-8 encoding
    summary_body = summary_body.encode("utf-8", errors="replace").decode("utf-8")

    # Resolve which comment to edit: prefer started_comment_id, then search for existing
    edit_comment_id = started_comment_id
    if not edit_comment_id:
        edit_comment_id = await _find_existing_bot_comment(http_client, owner, repo, pr_number)

    if edit_comment_id:
        try:
            resp = await http_client.patch(
                f"/repos/{owner}/{repo}/issues/comments/{edit_comment_id}",
                json={"body": summary_body},
            )
            resp.raise_for_status()
            logger.info("Edited existing review comment %d on %s/%s #%d", edit_comment_id, owner, repo, pr_number)
        except httpx.HTTPStatusError as exc:
            logger.warning(
                "Failed to edit comment %d (%s) — posting new comment: %s",
                edit_comment_id, exc.response.status_code, exc.response.text[:200],
            )
            edit_comment_id = None  # fall through to create new

    if not edit_comment_id:
        try:
            resp = await http_client.post(
                f"/repos/{owner}/{repo}/issues/{pr_number}/comments",
                json={"body": summary_body},
            )
            resp.raise_for_status()
            logger.info("Posted new review comment to %s/%s #%d", owner, repo, pr_number)
        except httpx.HTTPStatusError as exc:
            logger.error("Failed to post review comment to %s/%s #%d: %s %s",
                          owner, repo, pr_number, exc.response.status_code, exc.response.text[:200])

    # Post inline comments on the diff (requires commit_id to resolve line numbers)
    if diff and commit_id:
        await _post_inline_comments(http_client, owner, repo, pr_number, review, diff, commit_id)


async def _fetch_policies(
    session_factory: async_sessionmaker[AsyncSession],
    pr_id: str,
) -> list[dict[str, Any]]:
    """Fetch all active policies applicable to a PR's repository.

    Returns org-level policies + repo-specific policies, merged.
    """
    import sys
    import os

    backend_path = os.path.join(os.path.dirname(__file__), "..", "..", "..", "backend")
    if backend_path not in sys.path:
        sys.path.insert(0, os.path.abspath(backend_path))

    from sqlalchemy import select, and_, or_
    from app.models.policy import Policy
    from app.models.pull_request import PullRequest
    from app.models.repository import Repository

    async with session_factory() as session:
        # Get the repo's org_id from PR -> Repo
        pr_result = await session.execute(
            select(PullRequest).where(
                PullRequest.id == uuid.UUID(str(pr_id))
            )
        )
        pr = pr_result.scalar_one_or_none()
        if not pr:
            logger.warning("PR %s not found, skipping policy fetch", pr_id)
            return []

        repo_result = await session.execute(
            select(Repository).where(Repository.id == pr.repo_id)
        )
        repo = repo_result.scalar_one_or_none()
        if not repo:
            logger.warning("Repo for PR %s not found, skipping policy fetch", pr_id)
            return []

        # Fetch active policies: org-wide + repo-specific
        policy_result = await session.execute(
            select(Policy).where(
                and_(
                    Policy.org_id == repo.org_id,
                    Policy.is_active == True,  # noqa: E712
                    or_(
                        Policy.repo_id.is_(None),  # org-level
                        Policy.repo_id == repo.id,  # repo-level
                    ),
                )
            ).order_by(Policy.severity.desc(), Policy.name)
        )
        policies = policy_result.scalars().all()

    result = []
    for p in policies:
        result.append({
            "name": p.name,
            "description": p.description or "",
            "rules": p.rules or {},
            "severity": p.severity,
            "scope": p.scope,
        })

    logger.info("Fetched %d active policies for PR %s", len(result), pr_id)
    return result


def _build_policy_prompt(policies: list[dict[str, Any]]) -> str:
    """Build a prompt section describing the active policies for the reviewer."""
    if not policies:
        return ""

    lines = [
        "\n\nACTIVE POLICIES — You MUST evaluate the code against these policies and report violations as findings:",
        "",
    ]

    for i, p in enumerate(policies, 1):
        severity = p.get("severity", "warning").upper()
        scope = p.get("scope", "organization")
        lines.append(f"### Policy {i}: {p['name']} [{severity}] ({scope}-level)")
        if p.get("description"):
            lines.append(f"Description: {p['description']}")

        rules = p.get("rules", {})
        if isinstance(rules, dict):
            # Support structured rules: {"must": [...], "must_not": [...], "prefer": [...]}
            for rule_type in ["must", "must_not", "prefer", "custom"]:
                rule_list = rules.get(rule_type, [])
                if rule_list:
                    label = rule_type.replace("_", " ").upper()
                    for rule in rule_list:
                        lines.append(f"  - [{label}] {rule}")
            # Also support flat rules as a list or string
            if "items" in rules:
                for rule in rules["items"]:
                    lines.append(f"  - {rule}")
            # Support description-only rules (simple string value)
            if "text" in rules:
                lines.append(f"  - {rules['text']}")
        elif isinstance(rules, list):
            for rule in rules:
                lines.append(f"  - {rule}")

        lines.append("")

    lines.append(
        "For each policy violation found, include it as a finding with:\n"
        '- category: "policy"\n'
        "- severity matching the policy's severity level\n"
        '- title prefixed with "Policy: "\n'
        "- description explaining which policy was violated and why\n"
    )

    return "\n".join(lines)


async def _persist_review(
    session_factory: async_sessionmaker[AsyncSession],
    pr_id: str,
    review: dict[str, Any],
    commit_sha: str = "HEAD",
) -> str:
    """Store the review and findings in Postgres."""
    import sys
    import os

    # Add backend to path if not already there
    backend_path = os.path.join(os.path.dirname(__file__), "..", "..", "..", "backend")
    if backend_path not in sys.path:
        sys.path.insert(0, os.path.abspath(backend_path))

    from app.models.review import Review, ReviewFinding, ReviewComment

    now = datetime.now(timezone.utc)
    review_id = uuid.uuid4()

    async with session_factory() as session:
        async with session.begin():
            review_obj = Review(
                id=review_id,
                pr_id=uuid.UUID(str(pr_id)) if not isinstance(pr_id, uuid.UUID) else pr_id,
                commit_sha=commit_sha,
                status="completed",
                started_at=now,
                completed_at=now,
                summary=review.get("summary", ""),
                overall_score=review.get("overall_score"),
                risk_level=review.get("risk_level", "low"),
                token_usage=review.get("_token_usage"),
            )
            session.add(review_obj)

            for finding in review.get("findings", []):
                finding_obj = ReviewFinding(
                    id=uuid.uuid4(),
                    review_id=review_id,
                    agent_type="gemini_review",
                    severity=finding.get("severity", "info"),
                    category=finding.get("category", "general"),
                    title=finding.get("title", "Untitled"),
                    description=finding.get("description"),
                    file_path=finding.get("file_path"),
                    start_line=finding.get("line_number"),
                    end_line=finding.get("line_number"),
                    suggestion=finding.get("suggestion"),
                    confidence=0.8,
                )
                session.add(finding_obj)

            comment_obj = ReviewComment(
                id=uuid.uuid4(),
                review_id=review_id,
                comment_type="summary",
                body=review.get("summary", ""),
                posted_at=now,
            )
            session.add(comment_obj)

    logger.info("Persisted review %s for PR %s (%d findings)", review_id, pr_id, len(review.get("findings", [])))
    return str(review_id)


async def review_pr(
    ctx: dict[str, Any],
    *,
    pr_id: str,
    owner: str,
    repo: str,
    pr_number: int,
    pr_title: str = "",
    repo_full_name: str,
    started_comment_id: int | None = None,
) -> dict[str, Any]:
    """Run the full PR review pipeline.

    1. Fetch diff from GitHub.
    2. Send to Gemini for AI review.
    3. Update the started comment with the full review.
    4. Persist review in the database.
    """
    http_client: httpx.AsyncClient = ctx["http_client"]
    session_factory: async_sessionmaker[AsyncSession] = ctx["db_session_factory"]

    logger.info("=== STARTING REVIEW PIPELINE for %s #%d ===", repo_full_name, pr_number)
    logger.debug("Task params: pr_id=%s owner=%s repo=%s pr_number=%d pr_title='%s'",
                  pr_id, owner, repo, pr_number, pr_title)
    logger.debug("HTTP client base_url=%s", http_client.base_url)
    logger.debug("Gemini API key configured: %s", bool(settings.gemini_api_key))
    logger.debug("GitHub token configured: %s", bool(settings.github_token))

    # 1. Fetch diff + PR head SHA (commit_id required for inline suggestions)
    logger.debug("[Step 1/4] Fetching diff + head SHA from GitHub: /repos/%s/%s/pulls/%d", owner, repo, pr_number)
    commit_id = ""
    try:
        diff, commit_id = await _fetch_pr(http_client, owner, repo, pr_number)
    except httpx.HTTPStatusError as exc:
        logger.error("Failed to fetch diff for %s #%d: status=%s body=%s",
                      repo_full_name, pr_number, exc.response.status_code, exc.response.text[:300])
        return {"pr_id": pr_id, "status": "failed", "error": f"Failed to fetch diff: {exc}"}
    except Exception as exc:
        logger.error("Unexpected error fetching diff for %s #%d: %s", repo_full_name, pr_number, exc, exc_info=True)
        return {"pr_id": pr_id, "status": "failed", "error": f"Failed to fetch diff: {exc}"}

    logger.info("[Step 1/4] Fetched diff for %s #%d (%d bytes, commit=%s)", repo_full_name, pr_number, len(diff), commit_id[:7] if commit_id else "?")
    logger.debug("Diff preview (first 200 chars): %s", diff[:200])

    if not diff.strip():
        logger.info("Empty diff for %s #%d, skipping review", repo_full_name, pr_number)
        return {"pr_id": pr_id, "status": "skipped", "findings_count": 0}

    # 1b. Fetch full file contents for changed files (gives AI full context beyond the diff)
    file_contents: dict[str, str] = {}
    try:
        file_contents = await _fetch_changed_files(http_client, owner, repo, pr_number)
        logger.info("[Step 1b] Fetched full content for %d changed files", len(file_contents))
    except Exception as exc:
        logger.warning("Failed to fetch full file contents (continuing with diff only): %s", exc)

    # 1c. Fetch applicable policies
    policies = []
    try:
        policies = await _fetch_policies(session_factory, pr_id)
        if policies:
            logger.info("Loaded %d policies for review", len(policies))
    except Exception as exc:
        logger.warning("Failed to fetch policies (continuing without): %s", exc)

    # 2. Send to Gemini for review
    logger.debug("[Step 2/4] Sending diff+context to Gemini for review (%d chars diff, %d files, %d policies)", len(diff), len(file_contents), len(policies))
    try:
        review = await _call_gemini(diff, repo_full_name, pr_number, pr_title, policies=policies, file_contents=file_contents)
    except Exception as exc:
        logger.error("Gemini review failed for %s #%d: %s", repo_full_name, pr_number, exc, exc_info=True)
        return {"pr_id": pr_id, "status": "failed", "error": f"AI review failed: {exc}"}

    logger.info("[Step 2/4] Gemini review complete: score=%s risk=%s findings=%d",
                review.get("overall_score"), review.get("risk_level"), len(review.get("findings", [])))
    logger.debug("Review summary: %s", review.get("summary", "")[:200])

    # 3. Post back to GitHub
    logger.debug("[Step 3/4] Posting review to GitHub %s/%s #%d", owner, repo, pr_number)
    try:
        await _post_review(http_client, owner, repo, pr_number, review, diff, commit_id, started_comment_id, policies=policies)
        logger.info("[Step 3/4] Review posted to GitHub successfully")
    except Exception as exc:
        logger.error("Failed to post review to GitHub for %s #%d: %s", repo_full_name, pr_number, exc, exc_info=True)

    # 4. Persist in database
    logger.debug("[Step 4/4] Persisting review to database for pr_id=%s", pr_id)
    try:
        review_id = await _persist_review(session_factory, pr_id, review, commit_sha=commit_id)
        logger.info("[Step 4/4] Review persisted: review_id=%s", review_id)
    except Exception as exc:
        logger.error("Failed to persist review for %s #%d: %s", repo_full_name, pr_number, exc, exc_info=True)
        review_id = None

    total_findings = len(review.get("findings", []))
    logger.info("=== REVIEW PIPELINE COMPLETE for %s #%d — %d findings ===", repo_full_name, pr_number, total_findings)
    return {
        "pr_id": pr_id,
        "review_id": review_id,
        "status": "completed",
        "findings_count": total_findings,
    }
