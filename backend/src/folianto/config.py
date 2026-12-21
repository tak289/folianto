"""Application settings, read from environment variables prefixed with ``FOLIANTO_``."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All runtime configuration. Every field maps to ``FOLIANTO_<NAME>``."""

    model_config = SettingsConfigDict(env_prefix="FOLIANTO_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://folianto:folianto@localhost:5432/folianto"
    host: str = "127.0.0.1"
    port: int = 8000
    tls_cert: Path | None = None
    tls_key: Path | None = None
    # Serve HTTPS with a certificate that Folianto creates and renews itself.
    tls_self_signed: bool = False
    tls_dir: Path | None = None  # default: the state directory, see folianto.tls
    tls_hostnames: list[str] = []  # default: this machine's names and loopback addresses
    static_dir: Path | None = None
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["text", "json"] = "text"
    session_days: int = 14
    # OCR of scans without a text layer (needs Tesseract and its language data).
    ocr_enabled: bool = True
    ocr_languages: str = "deu+eng"  # Tesseract language codes, joined with "+"
    ocr_dpi: int = 300
    # Semantic search: an OpenAI-compatible embeddings endpoint (e.g. Ollama's
    # http://localhost:11434/v1) and the model to use. Off while the URL is unset.
    embedding_url: str | None = None
    embedding_model: str = "bge-m3"
    embedding_api_key: SecretStr | None = None
    embedding_max_chars: int = 4000  # text per page sent to the model
    cookie_secure: bool = False
    scan_interval_minutes: int = 60

    # Public base URL (e.g. https://folianto.example.org), used in OAuth metadata. Without it
    # the URL of the incoming request is used.
    public_url: str | None = None

    # External OAuth 2.1 authorization server (OpenID Connect provider). Folianto only
    # validates its access tokens; it never issues any.
    oauth_issuer: str | None = None
    oauth_audience: str | None = None
    oauth_jwks_url: str | None = None  # default: from the issuer's discovery document
    oauth_required_scopes: list[str] = ["documents:read"]
    oauth_username_claim: str = "preferred_username"
    oauth_auto_provision: bool = False
    oauth_algorithms: list[str] = ["RS256", "RS384", "RS512", "ES256", "ES384", "PS256", "EdDSA"]
    # Optional: validate opaque tokens through RFC 7662 token introspection instead of JWKS.
    oauth_introspection_url: str | None = None
    oauth_client_id: str | None = None
    oauth_client_secret: SecretStr | None = None

    # MCP endpoint
    mcp_allowed_origins: list[str] = []
    mcp_rate_limit_per_minute: int = 120
    mcp_token: SecretStr | None = None  # personal access token for ``folianto mcp --stdio``

    @model_validator(mode="after")
    def _tls_needs_both_files(self) -> Self:
        if (self.tls_cert is None) != (self.tls_key is None):
            raise ValueError("FOLIANTO_TLS_CERT and FOLIANTO_TLS_KEY must be set together")
        if self.tls_self_signed and self.tls_cert is not None:
            raise ValueError(
                "set either FOLIANTO_TLS_CERT and FOLIANTO_TLS_KEY or FOLIANTO_TLS_SELF_SIGNED"
            )
        return self

    @property
    def oauth_enabled(self) -> bool:
        return self.oauth_issuer is not None

    @property
    def tls_enabled(self) -> bool:
        return self.tls_cert is not None or self.tls_self_signed

    @property
    def libpq_dsn(self) -> str:
        """The database URL without the SQLAlchemy driver suffix, as libpq expects it."""
        return self.database_url.replace("postgresql+psycopg://", "postgresql://", 1)


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings (cached)."""
    return Settings()
