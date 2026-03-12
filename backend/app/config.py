"""Application settings using pydantic-settings."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Look for .env in project root (one level up from backend/)
_env_file = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=str(_env_file),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_name: str = "CodeBud"
    debug: bool = False
    secret_key: str = "change-me-in-production"
    auth_disabled: bool = True  # When True, API accepts requests without JWT and uses first user (dev only)

    # Database
    database_url: str = "postgresql+asyncpg://codebud:codebud@localhost:5432/codebud"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # URLs
    frontend_url: str = "http://localhost:3000"
    backend_url: str = "http://localhost:8000"

    # Gitea
    gitea_url: str = ""
    gitea_client_id: str = ""
    gitea_client_secret: str = ""
    gitea_webhook_secret: str = ""

    # GitHub
    github_client_id: str = ""
    github_client_secret: str = ""
    github_webhook_secret: str = ""
    github_token: str = ""

    # GitHub App (bot identity for PR comments)
    github_app_id: int = 0
    github_app_installation_id: int = 0
    github_app_private_key_path: str = ""
    github_app_slug: str = "codebud-ai"
    github_app_client_id: str = ""
    github_app_client_secret: str = ""

    @property
    def available_git_providers(self) -> list[dict]:
        """Return list of preconfigured git providers."""
        providers = []
        if self.github_app_id and self.github_app_slug:
            providers.append({
                "provider_type": "github",
                "display_name": "GitHub",
                "base_url": "https://github.com",
            })
        return providers

    # SMTP
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_pass: str = ""
    smtp_from: str = ""
    smtp_secure: bool = False

    # JWT
    jwt_secret: str = "change-me-to-a-random-secret-at-least-32-chars"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    jwt_refresh_token_expire_days: int = 30

    # AI Providers (all optional — only configured ones are used)
    claude_api_key: str = ""
    openai_api_key: str = ""
    gemini_api_key: str = ""
    mistral_api_key: str = ""
    groq_api_key: str = ""

    # CORS
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:3001"]

    @property
    def available_providers(self) -> list[str]:
        """Return list of provider names that have API keys configured."""
        providers = []
        if self.claude_api_key:
            providers.append("claude")
        if self.openai_api_key:
            providers.append("openai")
        if self.gemini_api_key:
            providers.append("gemini")
        if self.mistral_api_key:
            providers.append("mistral")
        if self.groq_api_key:
            providers.append("groq")
        return providers


settings = Settings()
