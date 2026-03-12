"""Dependency Graph Agent — uses IntentGraph for AST-based inter-repo analysis.

Strategy:
1. Download repo archives from GitHub/Gitea
2. Run IntentGraph static analysis on each (AST, deps, imports, exports)
3. Cross-reference imports/exports/packages across repos to find inter-repo links
4. Send cross-reference signals to OpenAI for AI-powered inference
5. Persist dependency edges to DB
"""

import asyncio
import json
import logging
import re
import shutil
import tarfile
import tempfile
import tomllib
import zipfile
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.repo_dependency import RepoDependency
from app.models.repository import Repository
from app.services.analysis_status import AnalysisRun

logger = logging.getLogger(__name__)


def _canonicalize_name(value: str) -> str:
    """Create a punctuation-insensitive key for fuzzy repo/package matching."""
    return "".join(ch for ch in value.lower() if ch.isalnum())


def _build_repo_alias_map(repos: list[Repository]) -> dict[str, str]:
    """Build alias -> canonical repo name map for robust cross-repo matching."""
    alias_to_repo: dict[str, str] = {}

    def add_alias(repo_name: str, alias: str) -> None:
        cleaned = alias.strip().lower()
        if not cleaned:
            return
        alias_to_repo.setdefault(cleaned, repo_name)
        alias_to_repo.setdefault(_canonicalize_name(cleaned), repo_name)

    for repo in repos:
        repo_name = repo.name
        full = (repo.full_name or "").lower()
        owner = ""
        short = repo_name.lower()
        if "/" in full:
            owner, short_from_full = full.split("/", 1)
            short = short_from_full

        aliases = {
            repo_name.lower(),
            repo_name.lower().replace("-", "_"),
            repo_name.lower().replace("_", "-"),
            repo_name.lower().replace(".", "-"),
            repo_name.lower().replace(".", "_"),
            short,
            short.replace("-", "_"),
            short.replace("_", "-"),
            short.replace(".", "-"),
            short.replace(".", "_"),
        }
        if full:
            aliases.add(full)
            aliases.add(full.replace("/", "-"))
            aliases.add(full.replace("/", "_"))
        if owner:
            aliases.add(f"{owner}/{short}")
            aliases.add(f"@{owner}/{short}")
            aliases.add(f"{owner}-{short}")
            aliases.add(f"{owner}_{short}")
            aliases.add(f"{owner}.{short}")
            aliases.add(f"{short}-{owner}")
            aliases.add(f"{short}_{owner}")

        for alias in aliases:
            add_alias(repo_name, alias)

    return alias_to_repo


def _match_repo_names_in_text(value: str, alias_to_repo: dict[str, str]) -> set[str]:
    """Resolve free-form import/dependency strings to repository names."""
    if not value:
        return set()

    text = value.lower()
    text_space_norm = re.sub(r"\s+", " ", text).strip()
    text_dash_norm = text_space_norm.replace(" ", "-")
    text_us_norm = text_space_norm.replace(" ", "_")
    canon_text = _canonicalize_name(text)
    matches: set[str] = set()

    direct = alias_to_repo.get(text)
    if direct:
        matches.add(direct)
    for candidate in (text_space_norm, text_dash_norm, text_us_norm):
        repo_name = alias_to_repo.get(candidate) or alias_to_repo.get(_canonicalize_name(candidate))
        if repo_name:
            matches.add(repo_name)

    canon_direct = alias_to_repo.get(canon_text)
    if canon_direct:
        matches.add(canon_direct)

    scope_match = re.match(r"^@([a-z0-9_.-]+)/([a-z0-9_.-]+)$", text)
    if scope_match:
        scope, pkg = scope_match.group(1), scope_match.group(2)
        for candidate in (
            f"{scope}/{pkg}",
            f"{scope}-{pkg}",
            f"{scope}_{pkg}",
            f"{scope}.{pkg}",
            pkg,
            pkg.replace("-", "_"),
            pkg.replace("_", "-"),
            f"{scope}.js",
            f"{scope}-js",
            f"{scope}_js",
            scope,
        ):
            repo_name = alias_to_repo.get(candidate) or alias_to_repo.get(_canonicalize_name(candidate))
            if repo_name:
                matches.add(repo_name)

    # Conservative fuzzy contains check using token boundaries to avoid very noisy matches.
    for alias, repo_name in alias_to_repo.items():
        if len(alias) < 4:
            continue
        if alias and re.search(rf"(^|[^a-z0-9]){re.escape(alias)}([^a-z0-9]|$)", text):
            matches.add(repo_name)
            continue
        if len(alias) >= 5 and alias in canon_text:
            matches.add(repo_name)

    return matches


def _extract_manifest_dependencies(repo_path: Path) -> list[dict[str, str]]:
    """Read dependency manifests directly as fallback when AST tools miss package deps."""
    found: list[dict[str, str]] = []

    def add_dep(name: str, file_path: Path) -> None:
        dep_name = (name or "").strip()
        if dep_name:
            found.append({"name": dep_name, "file": str(file_path.relative_to(repo_path))})

    skip_dirs = {"node_modules", "target", ".git", ".next", ".turbo", "dist", "build", "vendor"}

    for pkg_file in repo_path.rglob("package.json"):
        if any(part in skip_dirs for part in pkg_file.parts):
            continue
        try:
            data = json.loads(pkg_file.read_text(encoding="utf-8"))
        except Exception:
            continue
        for key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            deps = data.get(key)
            if isinstance(deps, dict):
                for dep_name in deps.keys():
                    add_dep(dep_name, pkg_file)

    for cargo_file in repo_path.rglob("Cargo.toml"):
        if any(part in skip_dirs for part in cargo_file.parts):
            continue
        try:
            data = tomllib.loads(cargo_file.read_text(encoding="utf-8"))
        except Exception:
            continue

        def add_from_section(section: Any) -> None:
            if not isinstance(section, dict):
                return
            for dep_key, dep_value in section.items():
                add_dep(dep_key, cargo_file)
                if isinstance(dep_value, dict):
                    pkg_name = dep_value.get("package")
                    if isinstance(pkg_name, str):
                        add_dep(pkg_name, cargo_file)

        add_from_section(data.get("dependencies"))
        add_from_section(data.get("dev-dependencies"))
        add_from_section(data.get("build-dependencies"))

        workspace = data.get("workspace")
        if isinstance(workspace, dict):
            add_from_section(workspace.get("dependencies"))

        target = data.get("target")
        if isinstance(target, dict):
            for target_cfg in target.values():
                if isinstance(target_cfg, dict):
                    add_from_section(target_cfg.get("dependencies"))
                    add_from_section(target_cfg.get("dev-dependencies"))
                    add_from_section(target_cfg.get("build-dependencies"))

    return found


def _normalize_route_path(path: str) -> str:
    """Normalize API route templates for overlap matching across repos."""
    if not path:
        return ""
    raw = path.strip()
    if not raw.startswith("/"):
        return ""
    raw = raw.split("?", 1)[0].split("#", 1)[0]
    # Normalize path params across frameworks: :id, {id}, <id>, %s
    raw = re.sub(r"\{[^/{}]+\}", ":param", raw)
    raw = re.sub(r"<[^/<>]+>", ":param", raw)
    raw = re.sub(r":[A-Za-z_][A-Za-z0-9_]*", ":param", raw)
    raw = re.sub(r"/+", "/", raw)
    if raw != "/" and raw.endswith("/"):
        raw = raw[:-1]
    return raw


def _extract_api_route_signals(repo_path: Path) -> dict[str, Any]:
    """Extract likely provided/consumed API routes directly from repository files."""
    provided: list[dict[str, str]] = []
    consumed: list[dict[str, str]] = []
    seen_provided: set[tuple[str, str]] = set()
    seen_consumed: set[tuple[str, str]] = set()

    route_literal_re = re.compile(r"['\"](/[^'\"\\s]{1,160})['\"]")
    provider_hint_re = re.compile(
        r"\b(router|route|routes|get|post|put|patch|delete|head|options|axum|actix|warp|rocket)\b",
        re.IGNORECASE,
    )
    consumer_hint_re = re.compile(
        r"\b(fetch|axios|reqwest|httpx|requests|got|superagent|client\.(get|post|put|patch|delete)|"
        r"invoke|call_api|endpoint|url)\b",
        re.IGNORECASE,
    )
    verb_with_path_re = re.compile(
        r"\b(get|post|put|patch|delete|head|options)\s*\(\s*['\"](/[^'\"\\s]{1,160})['\"]",
        re.IGNORECASE,
    )

    skip_dirs = {".git", "node_modules", "target", ".next", ".turbo", "dist", "build", "vendor"}
    text_ext = {
        ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs",
        ".py", ".rs", ".go", ".java", ".kt",
        ".json", ".toml", ".yaml", ".yml",
    }

    for p in repo_path.rglob("*"):
        if not p.is_file():
            continue
        if any(part in skip_dirs for part in p.parts):
            continue
        if p.suffix.lower() not in text_ext:
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        rel_file = str(p.relative_to(repo_path))
        for idx, line in enumerate(text.splitlines(), start=1):
            line_has_provider_hint = bool(provider_hint_re.search(line))
            line_has_consumer_hint = bool(consumer_hint_re.search(line))
            for m in route_literal_re.finditer(line):
                route = _normalize_route_path(m.group(1))
                if not route or route == "/":
                    continue
                # Classify by hints, otherwise use a weak fallback from HTTP verb form.
                if line_has_provider_hint:
                    key = (route, rel_file)
                    if key not in seen_provided:
                        seen_provided.add(key)
                        provided.append({"path": route, "file": rel_file, "line": str(idx)})
                if line_has_consumer_hint:
                    key = (route, rel_file)
                    if key not in seen_consumed:
                        seen_consumed.add(key)
                        consumed.append({"path": route, "file": rel_file, "line": str(idx)})

            verb_match = verb_with_path_re.search(line)
            if verb_match:
                route = _normalize_route_path(verb_match.group(2))
                if route and route != "/":
                    if line_has_provider_hint:
                        key = (route, rel_file)
                        if key not in seen_provided:
                            seen_provided.add(key)
                            provided.append({"path": route, "file": rel_file, "line": str(idx)})
                    else:
                        key = (route, rel_file)
                        if key not in seen_consumed:
                            seen_consumed.add(key)
                            consumed.append({"path": route, "file": rel_file, "line": str(idx)})

    return {"provided_routes": provided[:120], "consumed_routes": consumed[:120]}


def _extract_llm_doc_refs(
    repo_path: Path,
    repo_name: str,
    alias_to_repo: dict[str, str],
) -> list[dict[str, str]]:
    """Extract cross-repo references from llm/llms.md documentation files."""
    refs: list[dict[str, str]] = []
    # Keep deterministic order and avoid scanning excessive docs.
    seen_paths: set[Path] = set()
    filtered_paths: list[Path] = []
    for p in sorted(_discover_llm_docs(repo_path)):
        if p in seen_paths or not p.is_file():
            continue
        seen_paths.add(p)
        rel = str(p.relative_to(repo_path)).lower()
        if "node_modules/" in rel or "/target/" in rel or rel.startswith(".git/"):
            continue
        filtered_paths.append(p)
    candidate_paths = filtered_paths[:40]
    seen: set[tuple[str, str, str]] = set()
    repo_url_re = re.compile(r"(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)")
    full_name_like_re = re.compile(r"\b([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)\b")

    for doc_path in candidate_paths:
        try:
            text = doc_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        rel_file = str(doc_path.relative_to(repo_path))
        for idx, line in enumerate(text.splitlines(), start=1):
            matches = set(_match_repo_names_in_text(line, alias_to_repo))

            # Explicit full_name references (org/repo), including GitHub URLs.
            for m in repo_url_re.finditer(line):
                full_name = m.group(1).lower()
                repo_match = alias_to_repo.get(full_name) or alias_to_repo.get(_canonicalize_name(full_name))
                if repo_match:
                    matches.add(repo_match)
            for m in full_name_like_re.finditer(line):
                full_name = m.group(1).lower()
                repo_match = alias_to_repo.get(full_name) or alias_to_repo.get(_canonicalize_name(full_name))
                if repo_match:
                    matches.add(repo_match)

            for matched_repo in matches:
                if matched_repo == repo_name:
                    continue
                key = (matched_repo, rel_file, str(idx))
                if key in seen:
                    continue
                seen.add(key)
                refs.append({
                    "matches_repo": matched_repo,
                    "file": rel_file,
                    "line": str(idx),
                    "detail": line.strip()[:220],
                })

    return refs[:80]


def _discover_llm_docs(repo_path: Path) -> list[Path]:
    """Find likely LLM context files in a repository."""
    candidates: list[Path] = []
    candidates.extend(repo_path.glob("**/llm.md"))
    candidates.extend(repo_path.glob("**/LLM.md"))
    candidates.extend(repo_path.glob("**/*.llm.md"))
    candidates.extend(repo_path.glob("**/llm/**/*.md"))
    return candidates


def _infer_api_dependencies(repo_signals: list[dict[str, Any]], valid_repo_names: set[str]) -> list[dict[str, Any]]:
    """Infer consumer->provider edges from overlapping API route paths."""
    edges: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    provided_by_repo: dict[str, dict[str, list[dict[str, str]]]] = {}
    consumed_by_repo: dict[str, dict[str, list[dict[str, str]]]] = {}

    for sig in repo_signals:
        repo = sig.get("repo_name", "")
        if repo not in valid_repo_names:
            continue
        provided_map: dict[str, list[dict[str, str]]] = {}
        for r in sig.get("provided_routes", []):
            path = _normalize_route_path(str(r.get("path", "")))
            if path:
                provided_map.setdefault(path, []).append(r)
        consumed_map: dict[str, list[dict[str, str]]] = {}
        for r in sig.get("consumed_routes", []):
            path = _normalize_route_path(str(r.get("path", "")))
            if path:
                consumed_map.setdefault(path, []).append(r)
        provided_by_repo[repo] = provided_map
        consumed_by_repo[repo] = consumed_map

    for source_repo, consumed_map in consumed_by_repo.items():
        if not consumed_map:
            continue
        for target_repo, provided_map in provided_by_repo.items():
            if source_repo == target_repo or not provided_map:
                continue
            overlap = sorted(set(consumed_map.keys()) & set(provided_map.keys()))
            if not overlap:
                continue
            key = (source_repo, target_repo, "api_consumer")
            if key in seen:
                continue
            seen.add(key)
            overlap_count = len(overlap)
            confidence = min(0.97, 0.72 + 0.06 * min(overlap_count, 4))
            c_evidence = consumed_map[overlap[0]][0]
            p_evidence = provided_map[overlap[0]][0]
            edges.append({
                "source_repo": source_repo,
                "target_repo": target_repo,
                "dependency_type": "api_consumer",
                "evidence": {
                    "file": c_evidence.get("file", "unknown"),
                    "detail": (
                        f"Consumes route {overlap[0]} (consumer {c_evidence.get('file')}:{c_evidence.get('line')}) "
                        f"provided by {target_repo} ({p_evidence.get('file')}:{p_evidence.get('line')})"
                    ),
                },
                "confidence": confidence,
                "description": f"{source_repo} calls API endpoints exposed by {target_repo}",
            })

    return edges


def _infer_llm_doc_dependencies(repo_signals: list[dict[str, Any]], valid_repo_names: set[str]) -> list[dict[str, Any]]:
    """Infer dependency edges from explicit mentions inside llm/llms.md."""
    edges: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()

    for sig in repo_signals:
        source = sig.get("repo_name", "")
        if source not in valid_repo_names:
            continue
        for ref in sig.get("llm_refs", []):
            target = ref.get("matches_repo", "")
            if target not in valid_repo_names or target == source:
                continue
            key = (source, target, "package")
            if key in seen:
                continue
            seen.add(key)
            edges.append({
                "source_repo": source,
                "target_repo": target,
                "dependency_type": "package",
                "evidence": {
                    "file": ref.get("file", "llm/llms.md"),
                    "detail": (
                        f"Referenced in llm doc line {ref.get('line', '?')}: "
                        f"{ref.get('detail', '')}"
                    ),
                },
                "confidence": 0.74,
                "description": f"{source} documentation references {target} as related dependency",
            })

    return edges


def _infer_deterministic_dependencies(
    repo_signals: list[dict[str, Any]],
    valid_repo_names: set[str],
) -> list[dict[str, Any]]:
    """Create deterministic package edges from extracted cross-repo references."""
    edges: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()

    for sig in repo_signals:
        source = sig.get("repo_name", "")
        if source not in valid_repo_names:
            continue
        for ref in sig.get("cross_repo_refs", []):
            target = ref.get("matches_repo", "")
            if target not in valid_repo_names or target == source:
                continue
            key = (source, target, "package")
            if key in seen:
                continue
            seen.add(key)
            edges.append({
                "source_repo": source,
                "target_repo": target,
                "dependency_type": "package",
                "evidence": {
                    "file": ref.get("file", "unknown"),
                    "detail": f"Matched import/package '{ref.get('import', '')}' to repo alias '{target}'",
                },
                "confidence": 0.86,
                "description": f"{source} references package/import likely owned by {target}",
            })

    return edges


# ── Download helpers per provider ──────────────────────────────────────

async def _download_github_repo(
    client: httpx.AsyncClient,
    headers: dict,
    owner: str,
    repo_name: str,
    branch: str,
    dest_dir: Path,
) -> Path | None:
    """Download a repo archive from GitHub API."""
    try:
        resp = await client.get(
            f"https://api.github.com/repos/{owner}/{repo_name}/zipball/{branch}",
            headers=headers,
            follow_redirects=True,
        )
        if resp.status_code != 200:
            body = resp.text[:300] if resp.text else ""
            logger.warning(
                "Failed to download %s/%s from GitHub: %d — %s",
                owner, repo_name, resp.status_code, body,
            )
            return None

        repo_dir = dest_dir / repo_name
        repo_dir.mkdir(parents=True, exist_ok=True)

        zip_bytes = BytesIO(resp.content)
        with zipfile.ZipFile(zip_bytes) as zf:
            # GitHub zipball has a top-level dir like "owner-repo-sha/"
            names = zf.namelist()
            if not names:
                return None
            prefix = names[0].split("/")[0]
            for info in zf.infolist():
                if info.is_dir():
                    continue
                # Strip the prefix directory
                rel_path = info.filename[len(prefix) + 1:]
                if not rel_path:
                    continue
                target = repo_dir / rel_path
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, open(target, "wb") as dst:
                    dst.write(src.read())

        return repo_dir
    except Exception as e:
        logger.warning("Error downloading %s/%s from GitHub: %s", owner, repo_name, e)
        return None


async def _download_gitea_repo(
    client: httpx.AsyncClient,
    base_url: str,
    headers: dict,
    owner: str,
    repo_name: str,
    branch: str,
    dest_dir: Path,
) -> Path | None:
    """Download a repo archive from Gitea API."""
    try:
        resp = await client.get(
            f"{base_url}/api/v1/repos/{owner}/{repo_name}/archive/{branch}.tar.gz",
            headers=headers,
            follow_redirects=True,
        )
        if resp.status_code != 200:
            logger.warning("Failed to download %s/%s from Gitea: %d", owner, repo_name, resp.status_code)
            return None

        repo_dir = dest_dir / repo_name
        repo_dir.mkdir(parents=True, exist_ok=True)

        tar_bytes = BytesIO(resp.content)
        with tarfile.open(fileobj=tar_bytes, mode="r:gz") as tf:
            members = tf.getmembers()
            if not members:
                return None
            prefix = members[0].name.split("/")[0]
            for member in members:
                if member.name == prefix:
                    continue
                member.name = member.name[len(prefix) + 1:]
                if not member.name:
                    continue
                tf.extract(member, repo_dir)

        return repo_dir
    except Exception as e:
        logger.warning("Error downloading %s/%s from Gitea: %s", owner, repo_name, e)
        return None


# ── IntentGraph ────────────────────────────────────────────────────────

def _run_intentgraph_analysis(repo_path: Path) -> dict[str, Any] | None:
    """Run IntentGraph analysis on a local repo directory."""
    try:
        import subprocess

        from intentgraph import RepositoryAnalyzer

        # IntentGraph requires a git repo — init one if not present
        git_dir = repo_path / ".git"
        if not git_dir.exists():
            subprocess.run(["git", "init"], cwd=str(repo_path), capture_output=True, timeout=10)
            subprocess.run(["git", "add", "-A"], cwd=str(repo_path), capture_output=True, timeout=30)
            subprocess.run(
                ["git", "-c", "user.name=agent", "-c", "user.email=agent@codebud",
                 "commit", "-m", "init", "--allow-empty"],
                cwd=str(repo_path), capture_output=True, timeout=30,
            )

        analyzer = RepositoryAnalyzer()
        result = analyzer.analyze(repo_path)

        if result is None:
            return None

        if isinstance(result, dict):
            return result
        if hasattr(result, "model_dump"):
            return result.model_dump()
        if hasattr(result, "dict"):
            return result.dict()
        return json.loads(json.dumps(result, default=str))
    except Exception as e:
        logger.warning("IntentGraph failed for %s: %s", repo_path.name, e)
        return None


def _extract_signals_from_intentgraph(
    ig_result: dict[str, Any],
    repo_name: str,
    repo_id: str,
    alias_to_repo: dict[str, str],
    manifest_deps: list[dict[str, str]] | None = None,
    api_signals: dict[str, Any] | None = None,
    llm_refs: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Extract inter-repo dependency signals from IntentGraph output."""
    signals: dict[str, Any] = {
        "repo_id": repo_id,
        "repo_name": repo_name,
        "imports": [],
        "exports": [],
        "dependencies": [],
        "api_routes": [],
        "packages_used": [],
        "files_analyzed": 0,
        "symbols": [],
        "cross_repo_refs": [],
        "provided_routes": [],
        "consumed_routes": [],
        "llm_refs": [],
    }

    ig_result = ig_result or {}
    files = ig_result.get("files", [])
    signals["files_analyzed"] = len(files)

    for file_info in files:
        if not isinstance(file_info, dict):
            continue
        raw_path = file_info.get("path", "")
        file_path = str(raw_path) if raw_path else ""

        # Imports
        for imp in file_info.get("imports", []):
            if isinstance(imp, str):
                imp_name = imp
            elif isinstance(imp, dict):
                imp_name = imp.get("module", imp.get("name", ""))
            else:
                continue
            if imp_name:
                signals["imports"].append({"file": file_path, "module": imp_name})
                for matched_repo in _match_repo_names_in_text(imp_name, alias_to_repo):
                    signals["cross_repo_refs"].append({
                        "file": file_path, "import": imp_name, "matches_repo": matched_repo,
                    })

        # Symbols
        for sym in file_info.get("symbols", []):
            if isinstance(sym, str):
                sym_name, sym_type = sym, ""
            elif isinstance(sym, dict):
                sym_name, sym_type = sym.get("name", ""), sym.get("type", "")
            else:
                continue
            if sym_name:
                signals["symbols"].append({"file": file_path, "name": sym_name, "type": sym_type})
                if sym_type in ("function", "method") and any(
                    kw in sym_name.lower() for kw in ("route", "endpoint", "handler", "api")
                ):
                    signals["api_routes"].append({"file": file_path, "symbol": sym_name})

        # Dependencies
        for dep in file_info.get("deps", file_info.get("dependencies", [])):
            if isinstance(dep, str):
                dep_path = dep
            elif isinstance(dep, dict):
                dep_path = dep.get("target", dep.get("path", ""))
            else:
                dep_path = str(dep) if dep is not None else ""
            if dep_path:
                signals["dependencies"].append({"file": file_path, "depends_on": dep_path})

        # Exports
        for exp in file_info.get("exports", []):
            if isinstance(exp, str):
                exp_name = exp
            elif isinstance(exp, dict):
                exp_name = exp.get("name", "")
            else:
                continue
            if exp_name:
                signals["exports"].append({"file": file_path, "name": exp_name})

    def _add_package_ref(d_name: str) -> None:
        if not d_name or not isinstance(d_name, str):
            return
        signals["packages_used"].append({"package": d_name})
        normalized = d_name.lstrip("@") if d_name.startswith("@") else d_name
        added_matches: set[str] = set()
        for matched_repo in _match_repo_names_in_text(normalized or d_name, alias_to_repo):
            if matched_repo in added_matches:
                continue
            signals["cross_repo_refs"].append({
                "file": "package-level", "import": d_name, "matches_repo": matched_repo,
            })
            added_matches.add(matched_repo)

    top_deps = ig_result.get("dependencies", ig_result.get("deps", []))
    if isinstance(top_deps, list):
        for d in top_deps:
            if isinstance(d, str):
                d_name = d
            elif isinstance(d, dict):
                d_name = d.get("name", d.get("module", ""))
            else:
                continue
            _add_package_ref(d_name)
    elif isinstance(top_deps, dict):
        for d_name in top_deps:
            _add_package_ref(d_name)
    # Also check nested package/manifest (some analyzers put package.json under a key)
    for manifest_key in ("package", "manifest", "packageJson"):
        manifest = ig_result.get(manifest_key)
        if isinstance(manifest, dict):
            for key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
                sub = manifest.get(key)
                if isinstance(sub, dict):
                    for d_name in sub:
                        _add_package_ref(d_name)

    for dep in manifest_deps or []:
        dep_name = dep.get("name", "")
        dep_file = dep.get("file", "manifest")
        if not dep_name:
            continue
        _add_package_ref(dep_name)
        for matched_repo in _match_repo_names_in_text(dep_name, alias_to_repo):
            signals["cross_repo_refs"].append({
                "file": dep_file,
                "import": dep_name,
                "matches_repo": matched_repo,
            })

    if api_signals:
        signals["provided_routes"] = list(api_signals.get("provided_routes", []))[:80]
        signals["consumed_routes"] = list(api_signals.get("consumed_routes", []))[:80]
    if llm_refs:
        signals["llm_refs"] = list(llm_refs)[:80]

    for key in [
        "imports", "exports", "dependencies", "symbols", "cross_repo_refs", "api_routes",
        "packages_used", "provided_routes", "consumed_routes", "llm_refs",
    ]:
        signals[key] = signals[key][:50]

    return signals


# ── OpenAI AI analysis ─────────────────────────────────────────────────

async def _analyze_with_openai(
    repo_signals: list[dict[str, Any]],
    repo_names: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Use OpenAI to analyze IntentGraph signals and infer inter-repo dependencies."""
    from app.config import settings

    if not settings.openai_api_key:
        logger.error("OPENAI_API_KEY not configured")
        return []

    # Summarize signals to fit in context (include more packages_used and cross_repo_refs)
    summaries = []
    for sig in repo_signals:
        summary = {
            "repo_name": sig["repo_name"],
            "files_analyzed": sig.get("files_analyzed", 0),
            "imports": sig.get("imports", [])[:25],
            "exports": sig.get("exports", [])[:25],
            "cross_repo_refs": sig.get("cross_repo_refs", [])[:30],
            "api_routes": sig.get("api_routes", [])[:15],
            "provided_routes": sig.get("provided_routes", [])[:20],
            "consumed_routes": sig.get("consumed_routes", [])[:20],
            "llm_refs": sig.get("llm_refs", [])[:15],
            "packages_used": sig.get("packages_used", [])[:30],
            "symbols": [s for s in sig.get("symbols", [])[:20] if isinstance(s, dict) and s.get("type") in ("function", "class", "method")],
        }
        summaries.append(summary)

    repo_list_str = ""
    if repo_names:
        repo_list_str = "\n\nUse ONLY these exact repository names for source_repo and target_repo: " + ", ".join(sorted(set(repo_names)))

    system_prompt = """You are an expert software architect. Analyze IntentGraph static analysis data from multiple repositories and identify ALL inter-repository dependencies including multi-level chains.

Rules:
1. Cross-repo imports: If repo A imports a module matching repo B's name → type: "package"
2. API route matching: If repo A consumes endpoint paths and repo B provides same paths, add A → B type: "api_consumer"
3. Shared packages: Same internal/org-scoped package → type: "package"
4. Env var service links: Env vars like *_URL, *_HOST pointing at each other → type: "env_config"
5. Shared infrastructure: Same DB, Redis, queue → type: "shared_db"
6. Docker/deployment: depends_on, service names → type: "docker"
7. Multi-level: If A→B and B→C, report BOTH edges.
8. Scoped packages: @scope/name may map to (a) a repo with full_name "scope/name", or (b) a single SDK/monorepo that publishes multiple @scope/* packages. Infer this dynamically from repository names/full_names, alias patterns (scope-name, scope.name, name-scope), and evidence in imports/manifests. Do not hardcode specific repository names.
9. llm/llms.md references: If a repo's llm/llms.md explicitly references another repo as an upstream/downstream/service dependency, use that as supporting evidence.
""" + repo_list_str + """

Direction is strict:
- source_repo = the consumer that depends on another repo
- target_repo = the provider being depended on

Return ONLY a JSON array. Each element:
{"source_repo": "name", "target_repo": "name", "dependency_type": "api_consumer|package|env_config|docker|shared_db|shared_schema", "evidence": {"file": "path", "detail": "what"}, "confidence": 0.0-1.0, "description": "why"}
Return [] if no dependencies found."""

    user_prompt = f"""Analyze these repositories and find ALL inter-repo dependencies:

{json.dumps(summaries, indent=2, default=str)}"""

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.openai_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "gpt-4o-mini",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.1,
                    "response_format": {"type": "json_object"},
                },
            )

            if resp.status_code != 200:
                logger.error("OpenAI API error %d: %s", resp.status_code, resp.text[:500])
                return []

            data = resp.json()
            text = data["choices"][0]["message"]["content"]
            parsed = json.loads(text)

            # Handle both {"dependencies": [...]} and direct [...]
            if isinstance(parsed, list):
                return parsed
            if isinstance(parsed, dict):
                for key in ("dependencies", "edges", "results", "data"):
                    if key in parsed and isinstance(parsed[key], list):
                        return parsed[key]
                return []
            return []
    except json.JSONDecodeError as e:
        logger.error("Failed to parse OpenAI response as JSON: %s", e)
        return []
    except Exception as e:
        logger.error("OpenAI analysis failed: %s", e)
        return []


# ── Main analysis function ─────────────────────────────────────────────

async def run_dependency_analysis(
    db: AsyncSession,
    org_id: UUID,
    base_url: str,
    access_token: str,
    provider_type: str = "github",
    run: AnalysisRun | None = None,
) -> dict[str, Any]:
    """Run the full dependency graph analysis for an organization."""

    def step(msg: str) -> None:
        logger.info("Dep agent: %s", msg)
        if run:
            run.add_step(msg)

    # ── Step 1: Load repos from DB (deduplicated) ───────────────────
    result = await db.execute(
        select(Repository).where(Repository.org_id == org_id)
    )
    all_repos = result.scalars().all()

    if not all_repos:
        step("No repositories found in DB")
        return {"repos_analyzed": 0, "dependencies_found": 0, "steps": run.steps if run else []}

    # Deduplicate by full_name
    seen_names: dict[str, Repository] = {}
    for r in all_repos:
        key = r.full_name.lower()
        if key not in seen_names or (
            r.updated_at and (not seen_names[key].updated_at or r.updated_at > seen_names[key].updated_at)
        ):
            seen_names[key] = r
    repos = list(seen_names.values())

    step(f"Found {len(all_repos)} repos in DB, {len(repos)} unique (provider: {provider_type})")
    if run:
        run.set_progress(0, len(repos))

    if not base_url and provider_type != "github":
        step("ERROR: No git provider URL configured")
        return {"repos_analyzed": 0, "dependencies_found": 0, "steps": run.steps if run else []}

    # Build robust alias map for matching imports/packages to repositories.
    alias_to_repo = _build_repo_alias_map(repos)

    # Build auth headers per provider
    if provider_type == "github":
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {access_token}",
        }
    else:
        headers = {
            "Accept": "application/json",
            "Authorization": f"token {access_token}",
        }

    # ── Step 2: Download repos and run IntentGraph ──────────────────
    step("Downloading repos and running IntentGraph analysis...")
    tmp_base = Path(tempfile.mkdtemp(prefix="codebud_depgraph_"))
    repo_signals: list[dict[str, Any]] = []
    repos_with_data = 0
    download_ok = 0
    download_fail = 0

    try:
        async with httpx.AsyncClient(timeout=60.0) as http_client:
            for i, repo in enumerate(repos):
                owner = repo.full_name.split("/")[0] if "/" in repo.full_name else ""
                if not owner:
                    continue

                step(f"[{i + 1}/{len(repos)}] Downloading {repo.full_name}...")
                if run:
                    run.set_progress(i + 1, len(repos))

                branch = repo.default_branch or "main"

                if provider_type == "github":
                    repo_dir = await _download_github_repo(
                        http_client, headers, owner, repo.name, branch, tmp_base
                    )
                else:
                    repo_dir = await _download_gitea_repo(
                        http_client, base_url, headers, owner, repo.name, branch, tmp_base
                    )

                if not repo_dir or not repo_dir.exists():
                    download_fail += 1
                    continue
                download_ok += 1

                # Run IntentGraph in a thread
                step(f"  Analyzing {repo.full_name} with IntentGraph...")
                ig_result = await asyncio.to_thread(_run_intentgraph_analysis, repo_dir)
                manifest_deps = await asyncio.to_thread(_extract_manifest_dependencies, repo_dir)
                api_signals = await asyncio.to_thread(_extract_api_route_signals, repo_dir)
                llm_docs_count = await asyncio.to_thread(lambda: len(_discover_llm_docs(repo_dir)))
                llm_refs = await asyncio.to_thread(_extract_llm_doc_refs, repo_dir, repo.name, alias_to_repo)
                if manifest_deps:
                    step(f"  {repo.name}: found {len(manifest_deps)} deps from manifests")
                provided_count = len(api_signals.get("provided_routes", []))
                consumed_count = len(api_signals.get("consumed_routes", []))
                if provided_count or consumed_count:
                    step(
                        f"  {repo.name}: route scan found {provided_count} provided, "
                        f"{consumed_count} consumed endpoints"
                    )
                step(f"  {repo.name}: discovered {llm_docs_count} llm docs")
                if llm_refs:
                    step(f"  {repo.name}: llm docs referenced {len(llm_refs)} repo links")

                if ig_result:
                    signals = _extract_signals_from_intentgraph(
                        ig_result=ig_result,
                        repo_name=repo.name,
                        repo_id=str(repo.id),
                        alias_to_repo=alias_to_repo,
                        manifest_deps=manifest_deps,
                        api_signals=api_signals,
                        llm_refs=llm_refs,
                    )
                    repo_signals.append(signals)

                    has_data = bool(
                        signals["imports"] or signals["exports"]
                        or signals["cross_repo_refs"] or signals["api_routes"]
                        or signals["packages_used"]
                        or signals["provided_routes"] or signals["consumed_routes"]
                        or signals["llm_refs"]
                    )
                    if has_data:
                        repos_with_data += 1
                        step(
                            f"  {repo.name}: {signals['files_analyzed']} files, "
                            f"{len(signals['imports'])} imports, "
                            f"{len(signals['exports'])} exports, "
                            f"{len(signals['cross_repo_refs'])} cross-repo refs"
                        )
                else:
                    if manifest_deps:
                        signals = _extract_signals_from_intentgraph(
                            ig_result={},
                            repo_name=repo.name,
                            repo_id=str(repo.id),
                            alias_to_repo=alias_to_repo,
                            manifest_deps=manifest_deps,
                            api_signals=api_signals,
                            llm_refs=llm_refs,
                        )
                        repo_signals.append(signals)
                        if (
                            signals["cross_repo_refs"] or signals["packages_used"]
                            or signals["provided_routes"] or signals["consumed_routes"]
                            or signals["llm_refs"]
                        ):
                            repos_with_data += 1
                            step(
                                f"  {repo.name}: IntentGraph empty, using manifest signals "
                                f"({len(signals['cross_repo_refs'])} cross-repo refs)"
                            )
                        else:
                            step(f"  {repo.name}: IntentGraph empty and no manifest refs")
                    else:
                        step(f"  {repo.name}: IntentGraph returned no data")

                # Clean up this repo to save disk
                shutil.rmtree(repo_dir, ignore_errors=True)

        step(
            f"Download: {download_ok} ok, {download_fail} failed. "
            f"IntentGraph: {len(repo_signals)} analyzed, {repos_with_data} had signals."
        )

        if repos_with_data == 0:
            step("WARNING: No useful signals from any repo.")
            return {
                "repos_analyzed": len(repos),
                "dependencies_found": 0,
                "steps": run.steps if run else [],
            }

        # ── Step 3: Send to OpenAI for AI analysis ──────────────────
        step("Sending IntentGraph signals to OpenAI for dependency inference...")
        repo_names_for_prompt = [r.name for r in repos] + [r.full_name for r in repos if r.full_name]
        ai_dependencies = await _analyze_with_openai(repo_signals, repo_names=repo_names_for_prompt)
        deterministic_package_edges = _infer_deterministic_dependencies(
            repo_signals,
            valid_repo_names={r.name for r in repos},
        )
        deterministic_api_edges = _infer_api_dependencies(
            repo_signals,
            valid_repo_names={r.name for r in repos},
        )
        deterministic_llm_edges = _infer_llm_doc_dependencies(
            repo_signals,
            valid_repo_names={r.name for r in repos},
        )
        deterministic_edges = (
            deterministic_package_edges
            + deterministic_api_edges
            + deterministic_llm_edges
        )

        # Keep AI edges for infra/env/db classes, but require hard evidence for package/api_consumer.
        deterministic_keys = {
            (e.get("source_repo"), e.get("target_repo"), e.get("dependency_type"))
            for e in deterministic_edges
        }
        filtered_ai: list[dict[str, Any]] = []
        dropped_ai = 0
        for dep in ai_dependencies:
            dep_type = str(dep.get("dependency_type", "unknown"))
            key = (dep.get("source_repo"), dep.get("target_repo"), dep_type)
            if dep_type in {"package", "api_consumer"} and key not in deterministic_keys:
                dropped_ai += 1
                continue
            filtered_ai.append(dep)

        ai_dependencies = filtered_ai + deterministic_edges
        step(
            f"OpenAI kept {len(filtered_ai)} edges (dropped {dropped_ai} unsupported), "
            f"deterministic pass added {len(deterministic_edges)}"
        )

        for dep in ai_dependencies:
            logger.info(
                "  Edge: %s -> %s [%s] (%.0f%%)",
                dep.get("source_repo"), dep.get("target_repo"),
                dep.get("dependency_type"), dep.get("confidence", 0) * 100,
            )

        if not ai_dependencies:
            step("OpenAI found no inter-repo dependencies.")
            return {
                "repos_analyzed": len(repos),
                "dependencies_found": 0,
                "steps": run.steps if run else [],
            }

        # ── Step 4: Persist to DB ───────────────────────────────────
        step("Persisting edges to database...")
        repo_name_to_id: dict[str, UUID] = {}
        for r in repos:
            repo_name_to_id[r.name] = r.id
            repo_name_to_id[r.full_name] = r.id
            repo_name_to_id[r.name.lower()] = r.id
            repo_name_to_id[r.full_name.lower()] = r.id
            repo_name_to_id[r.name.replace("-", "_")] = r.id
            repo_name_to_id[r.name.replace("_", "-")] = r.id

        # Clear old deps
        await db.execute(
            delete(RepoDependency).where(RepoDependency.org_id == org_id)
        )

        created = 0
        skipped = 0
        seen_edges: set[tuple[UUID, UUID, str]] = set()

        for dep in ai_dependencies:
            source_name = dep.get("source_repo", "")
            target_name = dep.get("target_repo", "")

            source_id = repo_name_to_id.get(source_name) or repo_name_to_id.get(source_name.lower())
            target_id = repo_name_to_id.get(target_name) or repo_name_to_id.get(target_name.lower())

            if not source_id or not target_id:
                logger.warning("  Skipping: %s -> %s (not in DB)", source_name, target_name)
                skipped += 1
                continue
            if source_id == target_id:
                continue
            dep_type = str(dep.get("dependency_type", "unknown"))
            edge_key = (source_id, target_id, dep_type)
            if edge_key in seen_edges:
                continue
            seen_edges.add(edge_key)

            db.add(RepoDependency(
                org_id=org_id,
                source_repo_id=source_id,
                target_repo_id=target_id,
                dependency_type=dep_type,
                evidence=dep.get("evidence"),
                description=dep.get("description", ""),
                confidence=min(max(float(dep.get("confidence", 0.5)), 0.0), 1.0),
            ))
            created += 1

        await db.flush()
        step(f"Done! {created} edges persisted ({skipped} skipped)")

        return {
            "repos_analyzed": len(repos),
            "dependencies_found": created,
            "steps": run.steps if run else [],
        }

    finally:
        shutil.rmtree(tmp_base, ignore_errors=True)
