"""Task: reply to a user's comment on a PR.

Fetches the PR diff + full file contents + conversation thread, sends to Gemini
for a contextual reply. When the user asks to "fix" something, returns structured
suggestions that are posted as GitHub committable inline review comments.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

import httpx

from worker.config import settings

logger = logging.getLogger("codebud.worker.reply_comment")
logger.setLevel(logging.DEBUG)

# ── Keywords that signal "please make the actual code change" ────────────────
_FIX_KEYWORDS = re.compile(
    r"\b(fix|resolve|implement|apply|push|commit|correct|update|change|remove|delete|refactor)\b",
    re.IGNORECASE,
)

# ── System prompts ────────────────────────────────────────────────────────────

REPLY_SYSTEM_PROMPT = """\
You are CodeBud, an AI code review assistant embedded in GitHub. You are replying to a \
comment on a pull request. You have full access to:
1. The PR diff (exact code changes, file paths, line numbers)
2. The FULL content of every changed file (so you can see what surrounds the diff)
3. Your previous CodeBud AI Review posted on this PR (labeled [YOUR PREVIOUS REVIEW])
4. The full conversation history

CRITICAL RULES:
- NEVER ask the user to clarify. Use the diff + full file + previous review to answer.
- ALWAYS reference specific file paths and exact line numbers.
- When making code suggestions, write the EXACT replacement lines — not pseudocode, \
not comments like "remove this line", but the literal code that should exist after the fix.
- Use ```language code blocks for all code.
- Be direct and actionable. No hedging.
- Do NOT return JSON — write natural GitHub-flavored markdown.
- Do NOT include a heading or title — start with the response body.
"""

FIX_SYSTEM_PROMPT = """\
You are CodeBud, an AI code review assistant. The user wants you to fix code issues in \
a pull request. You have the full file contents for every changed file.

Return ONLY valid JSON with this exact structure:
{
  "message": "Brief explanation of what you're fixing and why",
  "suggestions": [
    {
      "file_path": "path/to/file.rs",
      "start_line": <integer — first line of the range to replace in the CURRENT file>,
      "end_line": <integer — last line of the range to replace in the CURRENT file>,
      "replacement": "<exact replacement code — complete lines, no ellipsis>",
      "note": "one-line explanation of this specific change"
    }
  ]
}

RULES:
- start_line and end_line are line numbers in the CURRENT HEAD file content (use the numbered \
  file listing provided — strip the "  N | " prefix to get the real line number).
- replacement must be the COMPLETE replacement for lines start_line through end_line.
- If removing lines entirely, set replacement to "" (empty string).
- Do NOT use pseudocode — write real, compilable code.
- IMPORTANT: GitHub committable suggestions only work on lines that EXIST in the new version of \
  the file. If the PR deletes lines and the user wants to RESTORE them, you CANNOT use an inline \
  suggestion — the deleted lines no longer exist in the new file. Instead, for restoring deleted \
  code, provide the complete replacement as a single suggestion spanning the insertion point.
- Look through the FULL FILE CONTENTS to find every occurrence that needs fixing.
- If there is nothing to fix, return suggestions as an empty array and explain in message.
- Return ONLY valid JSON, no markdown fences, no extra text.
"""


# ── GitHub API helpers ────────────────────────────────────────────────────────

async def _fetch_pr_data(
    http_client: httpx.AsyncClient, owner: str, repo: str, pr_number: int
) -> tuple[str, str]:
    """Return (diff_text, commit_sha)."""
    pr_resp = await http_client.get(f"/repos/{owner}/{repo}/pulls/{pr_number}")
    pr_resp.raise_for_status()
    commit_sha = pr_resp.json()["head"]["sha"]

    diff_resp = await http_client.get(
        f"/repos/{owner}/{repo}/pulls/{pr_number}",
        headers={"Accept": "application/vnd.github.v3.diff"},
    )
    diff_resp.raise_for_status()
    return diff_resp.text, commit_sha


async def _fetch_changed_files(
    http_client: httpx.AsyncClient, owner: str, repo: str, pr_number: int
) -> dict[str, str]:
    """Return {filename: full_content} for each file changed in the PR."""
    files: dict[str, str] = {}
    try:
        resp = await http_client.get(
            f"/repos/{owner}/{repo}/pulls/{pr_number}/files",
            params={"per_page": 30},
        )
        if resp.status_code != 200:
            return files
        for f in resp.json():
            filename = f.get("filename", "")
            if f.get("status") == "removed":
                files[filename] = "(file deleted in this PR)"
                continue
            raw_url = f.get("raw_url", "")
            if not raw_url:
                continue
            content_resp = await http_client.get(raw_url)
            if content_resp.status_code == 200:
                content = content_resp.text
                if len(content) > 100_000:
                    content = content[:100_000] + "\n... (truncated)"
                files[filename] = content
    except Exception as exc:
        logger.warning("Failed to fetch changed files: %s", exc)
    return files


async def _fetch_comment_thread(
    http_client: httpx.AsyncClient,
    owner: str,
    repo: str,
    pr_number: int,
) -> list[dict[str, str]]:
    """Fetch issue comments + review comments sorted chronologically."""
    thread: list[dict[str, str]] = []

    try:
        resp = await http_client.get(
            f"/repos/{owner}/{repo}/issues/{pr_number}/comments",
            params={"per_page": 100},
        )
        resp.raise_for_status()
        for c in resp.json():
            login = c.get("user", {}).get("login", "")
            is_bot = login.endswith("[bot]") or "codebud" in login.lower()
            thread.append({
                "role": "assistant" if is_bot else "user",
                "author": login,
                "body": c.get("body", ""),
                "sort_key": c.get("created_at", ""),
            })
    except Exception as exc:
        logger.warning("Failed to fetch issue comments: %s", exc)

    try:
        resp = await http_client.get(
            f"/repos/{owner}/{repo}/pulls/{pr_number}/comments",
            params={"per_page": 100},
        )
        resp.raise_for_status()
        for c in resp.json():
            login = c.get("user", {}).get("login", "")
            is_bot = login.endswith("[bot]") or "codebud" in login.lower()
            path = c.get("path", "")
            line = c.get("line")
            location = f" (on `{path}:{line}`)" if path else ""
            thread.append({
                "role": "assistant" if is_bot else "user",
                "author": login,
                "body": c.get("body", "") + location,
                "sort_key": c.get("created_at", ""),
            })
    except Exception as exc:
        logger.warning("Failed to fetch review comments: %s", exc)

    thread.sort(key=lambda x: x.get("sort_key", ""))
    return thread


# ── Context builders ──────────────────────────────────────────────────────────

def _build_reply_context(
    diff: str,
    file_contents: dict[str, str],
    thread: list[dict[str, str]],
    user_question: str,
    repo_full_name: str,
    pr_number: int,
    pr_title: str,
) -> str:
    context = f"## PR CONTEXT\nRepository: {repo_full_name}\nPR #{pr_number}: {pr_title}\n\n"

    max_diff = 60_000
    if len(diff) > max_diff:
        diff = diff[:max_diff] + "\n... (diff truncated)"
    context += f"## DIFF (what changed)\n```diff\n{diff}\n```\n\n"

    if file_contents:
        context += "## FULL FILE CONTENTS\n"
        for filename, content in file_contents.items():
            lang = filename.rsplit(".", 1)[-1] if "." in filename else ""
            context += f"### {filename}\n```{lang}\n{content}\n```\n\n"

    # Separate previous CodeBud review from conversation
    bot_review = None
    other_comments = []
    for c in thread:
        body = c.get("body", "")
        if c.get("role") == "assistant" and "CodeBud AI Review" in body:
            bot_review = body
        else:
            other_comments.append(c)

    if bot_review:
        context += f"## [YOUR PREVIOUS REVIEW]\n{bot_review[:4000]}\n\n"

    recent = other_comments[-15:]
    if recent:
        context += "## CONVERSATION HISTORY\n"
        for c in recent:
            author = c.get("author", "unknown")
            body = c.get("body", "")[:1500]
            label = "CodeBud" if c.get("role") == "assistant" else author
            context += f"**{label}:** {body}\n\n"

    context += f"## USER'S REQUEST\n{user_question}\n"
    return context


def _build_fix_context(
    diff: str,
    file_contents: dict[str, str],
    thread: list[dict[str, str]],
    user_question: str,
    repo_full_name: str,
    pr_number: int,
    pr_title: str,
) -> str:
    """Slimmer context focused on file content for fix mode."""
    context = f"Repository: {repo_full_name} | PR #{pr_number}: {pr_title}\n\n"

    if not _diff_has_additions(diff):
        context += "⚠️ NOTE: This is a DELETION-ONLY pull request — the diff has no added lines. \
GitHub committable suggestions cannot be used here (they require lines to exist in the new file). \
Instead, provide suggestions that show what code to ADD BACK as a complete block the user can paste.\n\n"

    max_diff = 30_000
    if len(diff) > max_diff:
        diff = diff[:max_diff] + "\n... (truncated)"
    context += f"## DIFF\n```diff\n{diff}\n```\n\n"

    if file_contents:
        context += "## FULL FILE CONTENTS (use these to find every line that needs fixing)\n"
        for filename, content in file_contents.items():
            lang = filename.rsplit(".", 1)[-1] if "." in filename else ""
            # Include line numbers so the AI can give precise start_line/end_line
            numbered = "\n".join(f"{i+1:4d} | {line}" for i, line in enumerate(content.splitlines()))
            context += f"### {filename}\n```{lang}\n{numbered}\n```\n\n"

    # Previous review findings
    for c in thread:
        if c.get("role") == "assistant" and "CodeBud AI Review" in c.get("body", ""):
            context += f"## YOUR PREVIOUS REVIEW (findings to fix)\n{c['body'][:3000]}\n\n"
            break

    context += f"## USER REQUEST\n{user_question}\n"
    return context


# ── AI callers ────────────────────────────────────────────────────────────────

async def _call_gemini(system_prompt: str, context: str, json_mode: bool, repo_full_name: str, pr_number: int) -> str:
    """Call Gemini with retry+backoff, fallback to OpenClaw on exhaustion."""
    api_key = settings.gemini_api_key
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not configured")

    gen_config: dict[str, Any] = {"temperature": 0.2, "maxOutputTokens": 4096}
    if json_mode:
        gen_config["responseMimeType"] = "application/json"

    payload = {
        "contents": [{"parts": [{"text": context}], "role": "user"}],
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "generationConfig": gen_config,
    }

    model = "gemini-2.5-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    backoff_delays = [5, 15, 30]
    data: dict = {}

    for attempt in range(3):
        async with httpx.AsyncClient(timeout=90.0) as client:
            resp = await client.post(url, json=payload)

        if resp.status_code == 429:
            wait = backoff_delays[attempt]
            logger.warning("Gemini 429 for reply on %s #%d (attempt %d/3) — waiting %ds", repo_full_name, pr_number, attempt + 1, wait)
            if attempt < 2:
                await asyncio.sleep(wait)
                continue
            logger.warning("Gemini exhausted retries, falling back to OpenClaw")
            return await _call_openclaw(system_prompt, context, json_mode)

        resp.raise_for_status()
        data = resp.json()
        break

    content = ""
    try:
        for part in data["candidates"][0]["content"]["parts"]:
            content += part.get("text", "")
    except (KeyError, IndexError, TypeError):
        logger.warning("Unexpected Gemini response structure: %s", str(data)[:200])
    return content


async def _call_openclaw(system_prompt: str, context: str, json_mode: bool) -> str:
    """Fallback: call OpenClaw gateway (Claude) when Gemini is rate-limited."""
    token = settings.openclaw_api_token
    if not token:
        raise RuntimeError("OPENCLAW_API_TOKEN not configured")

    payload: dict[str, Any] = {
        "model": "openclaw",
        "max_tokens": 4096,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": context},
        ],
    }

    url = f"{settings.openclaw_base_url}/chat/completions"
    async with httpx.AsyncClient(timeout=90.0) as client:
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
    return resp.json()["choices"][0]["message"]["content"]


# ── Posting helpers ───────────────────────────────────────────────────────────

def _parse_diff_valid_lines(diff: str) -> dict[str, set[int]]:
    """Return {filename: set_of_new_side_line_numbers} from a unified diff.

    Only + (added) and context lines count — deleted (-) lines don't exist
    in the new file and GitHub rejects inline suggestions targeting them.
    """
    valid: dict[str, set[int]] = {}
    current_file: str | None = None
    new_line = 0

    for raw in diff.split("\n"):
        m = re.match(r"^diff --git a/.+ b/(.+)$", raw)
        if m:
            current_file = m.group(1)
            valid.setdefault(current_file, set())
            continue
        hunk = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", raw)
        if hunk:
            new_line = int(hunk.group(1))
            continue
        if current_file is None:
            continue
        if raw.startswith("+"):
            valid[current_file].add(new_line)
            new_line += 1
        elif raw.startswith(" "):
            valid[current_file].add(new_line)
            new_line += 1
        # "-" lines: don't add to valid, don't increment new_line

    return valid


def _diff_has_additions(diff: str) -> bool:
    """Return True if the diff contains any added lines (+)."""
    return any(line.startswith("+") and not line.startswith("+++") for line in diff.splitlines())


async def _post_fix_suggestions(
    http_client: httpx.AsyncClient,
    owner: str,
    repo: str,
    pr_number: int,
    commit_id: str,
    diff: str,
    suggestions: list[dict[str, Any]],
) -> tuple[int, list[dict[str, Any]]]:
    """Post fix suggestions as GitHub committable inline review comments.

    Returns (posted_count, fallback_suggestions) where fallback_suggestions
    are those whose lines weren't in the diff (can't be posted inline).

    GitHub ONLY supports committable suggestions on lines that appear on the
    right side (new file) of the diff. Deletion-only PRs have no such lines,
    so all suggestions fall back to code blocks in the issue comment.
    """
    # Deletion-only PR: no new-side lines exist → inline suggestions will always fail
    if not _diff_has_additions(diff):
        logger.debug("Deletion-only diff — routing all suggestions to fallback (no new-side lines)")
        return 0, suggestions

    valid_lines = _parse_diff_valid_lines(diff)
    inline_comments = []
    fallback = []

    for s in suggestions:
        file_path = s.get("file_path", "")
        start_line = s.get("start_line")
        end_line = s.get("end_line", start_line)
        replacement = s.get("replacement", "")
        note = s.get("note", "")

        if not file_path or not end_line:
            fallback.append(s)
            continue

        # Check if end_line is in the diff
        file_valid = valid_lines.get(file_path, set())
        if end_line not in file_valid:
            # Try nearest valid line within ±5
            nearest = next(
                (end_line + off for off in range(1, 6) if (end_line + off) in file_valid or (end_line - off) in file_valid),
                None,
            )
            if nearest is None:
                logger.debug("Line %d of %s not in diff — adding to fallback", end_line, file_path)
                fallback.append(s)
                continue
            end_line = nearest
            if start_line and start_line > end_line:
                start_line = end_line

        # Build committable suggestion body
        code = replacement.rstrip("\n") + "\n" if replacement else ""
        body = f"**Fix:** {note}\n\n```suggestion\n{code}```"

        comment: dict[str, Any] = {"path": file_path, "line": end_line, "body": body}
        if start_line and start_line < end_line:
            comment["start_line"] = start_line

        inline_comments.append(comment)

    if not inline_comments:
        return 0, fallback

    try:
        resp = await http_client.post(
            f"/repos/{owner}/{repo}/pulls/{pr_number}/reviews",
            json={"commit_id": commit_id, "event": "COMMENT", "comments": inline_comments},
        )
        resp.raise_for_status()
        logger.info("Posted %d committable fix suggestions on %s/%s #%d", len(inline_comments), owner, repo, pr_number)
        return len(inline_comments), fallback
    except httpx.HTTPStatusError as exc:
        logger.warning("Failed to post inline fix suggestions: %s %s", exc.response.status_code, exc.response.text[:300])
        fallback.extend(suggestions)
        return 0, fallback


def _format_fallback_suggestions(suggestions: list[dict[str, Any]]) -> str:
    """Format suggestions that couldn't be posted inline as markdown code blocks."""
    lines = ["**Suggested code changes** (apply manually — these lines aren't in the current diff):\n"]
    for s in suggestions:
        file_path = s.get("file_path", "unknown")
        start_line = s.get("start_line", "?")
        end_line = s.get("end_line", start_line)
        replacement = s.get("replacement", "")
        note = s.get("note", "")
        lang = file_path.rsplit(".", 1)[-1] if "." in file_path else ""

        lines.append(f"**`{file_path}` lines {start_line}–{end_line}** — {note}")
        if replacement:
            lines.append(f"```{lang}\n{replacement}\n```")
        else:
            lines.append("_(delete these lines)_")
        lines.append("")
    return "\n".join(lines)


# ── Main task ─────────────────────────────────────────────────────────────────

async def reply_comment(
    ctx: dict[str, Any],
    *,
    owner: str,
    repo: str,
    pr_number: int,
    pr_title: str,
    repo_full_name: str,
    comment_id: int,
    user_question: str,
    user_login: str,
) -> dict[str, Any]:
    http_client: httpx.AsyncClient = ctx["http_client"]
    logger.info("=== REPLYING to %s on %s #%d ===", user_login, repo_full_name, pr_number)

    is_fix_request = bool(_FIX_KEYWORDS.search(user_question))
    logger.debug("Fix request detected: %s | question: %s", is_fix_request, user_question[:100])

    # 1. Fetch PR data
    try:
        diff, commit_id = await _fetch_pr_data(http_client, owner, repo, pr_number)
    except Exception as exc:
        logger.error("Failed to fetch PR data: %s", exc)
        diff, commit_id = "(diff unavailable)", ""

    # 2. Fetch full file contents
    file_contents: dict[str, str] = {}
    try:
        file_contents = await _fetch_changed_files(http_client, owner, repo, pr_number)
        logger.debug("Fetched %d changed files", len(file_contents))
    except Exception as exc:
        logger.warning("Failed to fetch file contents: %s", exc)

    # 3. Fetch conversation thread
    try:
        thread = await _fetch_comment_thread(http_client, owner, repo, pr_number)
        logger.debug("Fetched %d comments in thread", len(thread))
    except Exception as exc:
        logger.error("Failed to fetch thread: %s", exc)
        thread = []

    reply_body = ""
    inline_posted = 0

    if is_fix_request and commit_id:
        # ── FIX MODE: ask for structured JSON with exact line replacements ──
        context = _build_fix_context(diff, file_contents, thread, user_question, repo_full_name, pr_number, pr_title)
        try:
            raw = await _call_gemini(FIX_SYSTEM_PROMPT, context, json_mode=True, repo_full_name=repo_full_name, pr_number=pr_number)
            # Strip markdown fences if present
            cleaned = raw.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[1] if "\n" in cleaned else cleaned[3:]
            if cleaned.endswith("```"):
                cleaned = cleaned[:-3]
            result = json.loads(cleaned.strip())
        except Exception as exc:
            logger.error("Fix-mode AI call failed: %s", exc, exc_info=True)
            result = {"message": "Sorry, I encountered an error generating the fix.", "suggestions": []}

        message = result.get("message", "")
        suggestions = result.get("suggestions", [])
        logger.info("Fix mode: %d suggestions from AI", len(suggestions))

        if suggestions and commit_id:
            inline_posted, fallback = await _post_fix_suggestions(
                http_client, owner, repo, pr_number, commit_id, diff, suggestions
            )
        else:
            fallback = suggestions

        # Build the summary issue comment
        reply_body = message
        if inline_posted:
            reply_body += f"\n\nI've posted **{inline_posted} committable suggestion{'s' if inline_posted != 1 else ''}** above — click **\"Commit suggestion\"** on each one to apply it directly."
        if fallback:
            reply_body += "\n\n" + _format_fallback_suggestions(fallback)

    else:
        # ── ANSWER MODE: natural language reply ──
        context = _build_reply_context(diff, file_contents, thread, user_question, repo_full_name, pr_number, pr_title)
        try:
            reply_body = await _call_gemini(REPLY_SYSTEM_PROMPT, context, json_mode=False, repo_full_name=repo_full_name, pr_number=pr_number)
        except Exception as exc:
            logger.error("Answer-mode AI call failed: %s", exc, exc_info=True)
            reply_body = "Sorry, I encountered an error. Please try again."

    # Sanitize + post
    reply_body = reply_body.encode("utf-8", errors="replace").decode("utf-8").strip()
    body = f"@{user_login}\n\n{reply_body}\n\n---\n*Powered by CodeBud AI*"

    try:
        resp = await http_client.post(
            f"/repos/{owner}/{repo}/issues/{pr_number}/comments",
            json={"body": body},
        )
        resp.raise_for_status()
        logger.info("Posted reply to %s/%s #%d (fix_mode=%s, inline=%d)", owner, repo, pr_number, is_fix_request, inline_posted)
    except Exception as exc:
        logger.error("Failed to post reply: %s", exc, exc_info=True)

    return {"status": "replied", "pr_number": pr_number, "fix_mode": is_fix_request, "inline_suggestions": inline_posted}
