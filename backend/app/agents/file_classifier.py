"""File classifier: determines which agents should run based on changed file paths."""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field


# ---------------------------------------------------------------------------
# Pattern definitions
# ---------------------------------------------------------------------------

TESTING_PATTERNS: list[str] = [
    # Test files
    "**/test_*",
    "**/*_test.*",
    "**/*.test.*",
    "**/*.spec.*",
    "**/tests/**",
    "**/__tests__/**",
    "**/test/**",
    # Test config
    "jest.config.*",
    "vitest.config.*",
    "pytest.ini",
    "pyproject.toml",
    "setup.cfg",
    ".coveragerc",
    "coverage/**",
    ".nycrc",
    "karma.conf.*",
    "cypress.config.*",
    "playwright.config.*",
    # Test fixtures
    "**/fixtures/**",
    "**/mocks/**",
    "**/__mocks__/**",
    "**/factories/**",
    "**/conftest.py",
]

DEVOPS_PATTERNS: list[str] = [
    # Docker
    "Dockerfile*",
    "docker-compose*",
    ".dockerignore",
    # CI/CD
    ".github/**",
    ".gitlab-ci*",
    "Jenkinsfile*",
    ".circleci/**",
    ".travis.yml",
    "bitbucket-pipelines.yml",
    "azure-pipelines.yml",
    ".buildkite/**",
    # Infrastructure as Code
    "*.tf",
    "*.tfvars",
    "terraform/**",
    "*.hcl",
    "pulumi/**",
    "cdk/**",
    # Cloud config
    ".aws/**",
    "aws/**",
    "cloudformation/**",
    "serverless.yml",
    "serverless.ts",
    "sam.yml",
    "template.yaml",
    # Kubernetes / Helm
    "k8s/**",
    "kubernetes/**",
    "helm/**",
    "charts/**",
    "**/deployment.yaml",
    "**/deployment.yml",
    "**/service.yaml",
    "**/service.yml",
    "**/ingress.yaml",
    "**/ingress.yml",
    # Ansible / Config management
    "ansible/**",
    "playbooks/**",
    "roles/**",
    # Build / Deploy
    "Makefile",
    "Procfile",
    "Vagrantfile",
    "nginx.conf",
    "nginx/**",
    "*.nginx",
    # Environment
    ".env",
    ".env.*",
    "*.env",
    # Package / dependency manager config (overlap with devops)
    "package.json",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "Cargo.toml",
    "Cargo.lock",
    "go.mod",
    "go.sum",
    "requirements.txt",
    "Pipfile",
    "Pipfile.lock",
    "poetry.lock",
    # Git hooks
    ".husky/**",
    ".pre-commit-config.yaml",
]

SECURITY_PATTERNS: list[str] = [
    # Auth / security specific directories
    "**/auth/**",
    "**/authentication/**",
    "**/authorization/**",
    "**/security/**",
    "**/crypto/**",
    "**/encryption/**",
    "**/permissions/**",
    "**/rbac/**",
    "**/acl/**",
    "**/middleware/**",
    "**/cors/**",
    # Secrets / certs
    "*.pem",
    "*.key",
    "*.cert",
    "*.crt",
    "*.p12",
    "*.pfx",
    "*.jks",
    ".env",
    ".env.*",
    "**/secrets/**",
    # OAuth / SSO config
    "**/oauth/**",
    "**/sso/**",
    "**/jwt/**",
    "**/token/**",
    # Security config files
    "**/*security*",
    "**/*auth*",
    "**/passport*",
    "**/guard*",
]

# Code quality runs on ALL source code — these are the source extensions
SOURCE_EXTENSIONS: set[str] = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".rs", ".go", ".java",
    ".kt", ".kts", ".scala", ".rb", ".php", ".cs", ".cpp", ".c",
    ".h", ".hpp", ".swift", ".m", ".mm", ".sol", ".vy", ".move",
    ".dart", ".lua", ".ex", ".exs", ".erl", ".hs", ".ml", ".mli",
    ".clj", ".cljs", ".r", ".R", ".jl", ".sh", ".bash", ".zsh",
    ".pl", ".pm", ".v", ".sv", ".vhd", ".zig", ".nim",
}


@dataclass
class FileClassification:
    """Result of classifying changed files into agent categories."""

    testing: list[str] = field(default_factory=list)
    devops: list[str] = field(default_factory=list)
    security: list[str] = field(default_factory=list)
    code_quality: list[str] = field(default_factory=list)

    # Agents that should run based on classification
    should_run_testing: bool = False
    should_run_devops: bool = False
    should_run_security: bool = False
    should_run_code_quality: bool = False

    # Source files that changed but have no corresponding test changes
    source_without_tests: list[str] = field(default_factory=list)


def _matches_any(path: str, patterns: list[str]) -> bool:
    """Check if a file path matches any of the glob patterns."""
    for pattern in patterns:
        if fnmatch.fnmatch(path, pattern):
            return True
        # Also match without leading **/ for simple patterns
        if "/" not in pattern and fnmatch.fnmatch(path.rsplit("/", 1)[-1], pattern):
            return True
    return False


def _is_source_file(path: str) -> bool:
    """Check if a file is a source code file based on extension."""
    dot_pos = path.rfind(".")
    if dot_pos == -1:
        return False
    ext = path[dot_pos:]
    return ext in SOURCE_EXTENSIONS


def _is_test_file(path: str) -> bool:
    """Check if a file is specifically a test file."""
    name = path.rsplit("/", 1)[-1] if "/" in path else path
    lower = name.lower()
    return (
        lower.startswith("test_")
        or "_test." in lower
        or ".test." in lower
        or ".spec." in lower
        or "/tests/" in path
        or "/__tests__/" in path
        or "/test/" in path
    )


def classify_changed_files(changed_paths: list[str]) -> FileClassification:
    """Classify changed files to determine which agents should run.

    A single file can belong to multiple categories (e.g. auth/test_login.py
    matches both testing and security).

    Args:
        changed_paths: List of file paths changed in the PR.

    Returns:
        FileClassification with categorized files and routing flags.
    """
    result = FileClassification()

    test_paths: set[str] = set()
    source_paths: set[str] = set()

    for path in changed_paths:
        # Testing
        if _matches_any(path, TESTING_PATTERNS) or _is_test_file(path):
            result.testing.append(path)
            test_paths.add(path)

        # DevOps
        if _matches_any(path, DEVOPS_PATTERNS):
            result.devops.append(path)

        # Security
        if _matches_any(path, SECURITY_PATTERNS):
            result.security.append(path)

        # Code quality — all source code files
        if _is_source_file(path):
            result.code_quality.append(path)
            if not _is_test_file(path):
                source_paths.add(path)

    # Detect source files changed without corresponding test changes
    for src in source_paths:
        if src not in test_paths:
            result.source_without_tests.append(src)

    # Set routing flags
    result.should_run_testing = bool(result.testing) or bool(result.source_without_tests)
    result.should_run_devops = bool(result.devops)
    # Security always runs if any source code changed (LLM scans for vulns)
    result.should_run_security = bool(result.code_quality) or bool(result.security)
    result.should_run_code_quality = bool(result.code_quality)

    return result
