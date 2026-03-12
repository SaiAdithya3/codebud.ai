"""Worker configuration via pydantic-settings.

All settings are read from environment variables with the ``CODEBUD_`` prefix.
A ``.env`` file in the workers directory is loaded automatically when present.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, RedisDsn
from pydantic_settings import BaseSettings, SettingsConfigDict

# Look for .env in project root (two levels up from workers/worker/)
_env_file = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """Central configuration for the ARQ worker process."""

    model_config = SettingsConfigDict(
        env_prefix="CODEBUD_",
        env_file=str(_env_file),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # -- Redis / ARQ ----------------------------------------------------------
    redis_url: RedisDsn = Field(
        default="redis://localhost:6379/0",
        description="Redis connection URL used by ARQ for task queuing.",
    )

    # -- Database -------------------------------------------------------------
    database_url: str = Field(
        default="postgresql+asyncpg://codebud:codebud@localhost:5432/codebud",
        description="Async SQLAlchemy database URL (asyncpg driver).",
    )

    # -- GitHub ---------------------------------------------------------------
    github_token: str = Field(
        default="",
        description="GitHub personal access token for authenticated requests.",
    )

    # -- GitHub App (bot identity) --------------------------------------------
    github_app_id: int = Field(
        default=0,
        description="GitHub App ID for bot identity.",
    )
    github_app_installation_id: int = Field(
        default=0,
        description="GitHub App Installation ID.",
    )
    github_app_private_key_path: str = Field(
        default="",
        description="Path to GitHub App private key .pem file.",
    )

    # -- Worker tuning --------------------------------------------------------
    max_jobs: int = Field(
        default=10,
        description="Maximum number of concurrent ARQ jobs.",
    )
    job_timeout_seconds: int = Field(
        default=600,
        description="Default timeout for a single job in seconds.",
    )

    # -- AI Providers ---------------------------------------------------------
    gemini_api_key: str = Field(
        default="",
        description="Google Gemini API key for AI-powered reviews.",
    )
    openclaw_api_token: str = Field(
        default="",
        description="OpenClaw gateway token — fallback AI when Gemini is rate-limited.",
    )
    openclaw_base_url: str = Field(
        default="https://ai.dealpulley.com/v1",
        description="OpenClaw OpenAI-compatible gateway base URL.",
    )
    openclaw_agent_id: str = Field(
        default="main",
        description="OpenClaw agent ID sent via x-openclaw-agent-id header.",
    )

    # -- Clone / Indexing -----------------------------------------------------
    clone_base_dir: str = Field(
        default="/tmp/codebud-clones",
        description="Directory where repos are cloned for indexing.",
    )

    @property
    def redis_url_str(self) -> str:
        """Return the Redis URL as a plain string (arq expects ``str``)."""
        return str(self.redis_url)


settings = Settings()
