"""Application settings, read from environment variables prefixed with ``FOLIANTO_``.

Settings come, in order of precedence, from the environment, from ``.env`` in the working
directory and from the configuration file ``/etc/folianto/folianto.env`` (or the file named by
``FOLIANTO_CONFIG_FILE``). Files that do not exist or cannot be read are skipped.
"""

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_CONFIG_FILE = Path("/etc/folianto/folianto.env")
DEFAULT_BACKUP_DIR = Path("/var/backups/folianto")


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
    tls_dir: Path | None = None  # default: <data directory>/tls
    tls_hostnames: list[str] = []  # default: this machine's names and loopback addresses
    static_dir: Path | None = None
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["text", "json"] = "text"
    session_days: int = 14
    # Failed logins allowed within 15 minutes, per user name and address and per address in
    # total; 0 switches a limit off.
    login_max_failures: int = 10
    login_max_failures_per_address: int = 100
    # Reverse proxies (addresses or networks, or "*") whose X-Forwarded-For and
    # X-Forwarded-Proto headers are believed.
    trusted_proxies: list[str] = ["127.0.0.1", "::1"]
    # OCR of scans without a text layer (needs Tesseract and its language data).
    ocr_enabled: bool = True
    ocr_languages: str = "deu+eng"  # Tesseract language codes, joined with "+"
    ocr_dpi: int = 300
    # OCR of one document may take this long.
    ocr_timeout_minutes: int = Field(default=60, ge=1)
    # Limits for reading one PDF file: time for its text, and memory (0: no limit).
    pdf_timeout_seconds: int = Field(default=300, ge=1)
    pdf_memory_mb: int = Field(default=2048, ge=0)
    # Semantic search: an OpenAI-compatible embeddings endpoint (e.g. Ollama's
    # http://localhost:11434/v1) and the model to use. Off while the URL is unset.
    embedding_url: str | None = None
    embedding_model: str = "bge-m3"
    embedding_api_key: SecretStr | None = None
    embedding_max_chars: int = 4000  # text per page sent to the model
    # Send the session cookie over HTTPS only. Default: if Folianto serves HTTPS itself, if the
    # public URL starts with https://, or if the login came in over HTTPS.
    cookie_secure: bool | None = None
    # The code for creating the first administrator. Default: a random one, which is logged.
    setup_code: SecretStr | None = Field(default=None, min_length=8)
    scan_interval_minutes: int = 60

    # Folianto's own files (e.g. the self-signed certificate). Default: the systemd state
    # directory ($STATE_DIRECTORY, /var/lib/folianto), else ~/.local/state/folianto.
    data_dir: Path | None = None
    # Database backups are written here. Their schedule is set in the web interface.
    backup_dir: Path = DEFAULT_BACKUP_DIR
    pg_dump: str = "pg_dump"
    pg_restore: str = "pg_restore"

    # Public base URL (e.g. https://folianto.example.org), used in OAuth metadata. Without it
    # the URL of the incoming request is used.
    public_url: str | None = None

    # External OAuth 2.1 authorization server (OpenID Connect provider). Folianto only
    # validates its access tokens; it never issues any.
    oauth_issuer: str | None = None
    # Required with an issuer: providers also issue tokens for other applications.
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

    # LDAP login (off while FOLIANTO_LDAP_URL is unset). Users log in with their directory
    # account; local accounts such as the first administrator keep working as a fallback.
    ldap_url: str | None = None  # ldaps://ldap.example.org or ldap://ldap.example.org
    ldap_start_tls: bool = False  # upgrade an ldap:// connection with StartTLS
    ldap_ca_cert: Path | None = None  # CA certificates (PEM); default: the system's bundle
    ldap_tls_verify: bool = True
    ldap_timeout_seconds: float = 10.0
    # Account for searching users and groups; without it, searches are anonymous.
    ldap_bind_dn: str | None = None
    ldap_bind_password: SecretStr | None = None
    ldap_user_base: str | None = None
    ldap_user_filter: str = "(objectClass=inetOrgPerson)"
    ldap_username_attribute: str = "uid"
    ldap_display_name_attribute: str = "cn"
    # Groups: without a group base, no groups are read.
    ldap_group_base: str | None = None
    ldap_group_filter: str = (
        "(|(objectClass=groupOfNames)(objectClass=groupOfUniqueNames)(objectClass=posixGroup))"
    )
    ldap_group_name_attribute: str = "cn"
    # Default: member and uniqueMember hold the user's DN, memberUid the username. Set one of
    # them to use only that attribute.
    ldap_group_member_attribute: str | None = None
    ldap_required_group: str | None = None  # only its members may log in
    ldap_admin_group: str | None = None  # its members are administrators
    ldap_auto_provision: bool = True  # create the Folianto user on the first login
    ldap_sync_groups: bool = True  # memberships of Folianto groups named like LDAP groups
    ldap_create_groups: bool = False  # create a Folianto group for every LDAP group of a user
    ldap_sync_interval_minutes: int = 15  # re-check LDAP users in the background; 0: off
    # The re-check disables nobody if more users than this share seem to have lost access.
    ldap_sync_max_disabled_percent: int = Field(default=50, ge=0, le=100)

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

    @model_validator(mode="after")
    def _oauth_settings(self) -> Self:
        if self.oauth_issuer is not None and not self.oauth_audience:
            raise ValueError(
                "FOLIANTO_OAUTH_AUDIENCE must be set together with FOLIANTO_OAUTH_ISSUER: without "
                "it, tokens that the provider issued for other applications would be accepted"
            )
        return self

    @model_validator(mode="after")
    def _ldap_settings(self) -> Self:
        if self.ldap_url is None:
            return self
        scheme = self.ldap_url.partition("://")[0].lower()
        if scheme not in ("ldap", "ldaps"):
            raise ValueError("FOLIANTO_LDAP_URL must start with ldap:// or ldaps://")
        if self.ldap_start_tls and scheme == "ldaps":
            raise ValueError("FOLIANTO_LDAP_START_TLS needs an ldap:// URL, not ldaps://")
        if not self.ldap_user_base:
            raise ValueError("FOLIANTO_LDAP_USER_BASE must be set together with FOLIANTO_LDAP_URL")
        if (self.ldap_required_group or self.ldap_admin_group) and not self.ldap_group_base:
            raise ValueError(
                "FOLIANTO_LDAP_REQUIRED_GROUP and FOLIANTO_LDAP_ADMIN_GROUP need "
                "FOLIANTO_LDAP_GROUP_BASE"
            )
        if (self.ldap_bind_dn is None) != (self.ldap_bind_password is None):
            raise ValueError("FOLIANTO_LDAP_BIND_DN and FOLIANTO_LDAP_BIND_PASSWORD go together")
        return self

    @property
    def ldap_enabled(self) -> bool:
        return self.ldap_url is not None

    @property
    def oauth_enabled(self) -> bool:
        return self.oauth_issuer is not None

    @property
    def tls_enabled(self) -> bool:
        return self.tls_cert is not None or self.tls_self_signed

    @property
    def https_expected(self) -> bool:
        """Whether browsers reach Folianto over HTTPS, as far as the settings tell."""
        return self.tls_enabled or (self.public_url or "").lower().startswith("https://")

    @property
    def state_dir(self) -> Path:
        """The data directory: ``FOLIANTO_DATA_DIR``, ``$STATE_DIRECTORY`` (systemd) or
        ``~/.local/state/folianto``."""
        if self.data_dir is not None:
            return self.data_dir
        state = os.environ.get("STATE_DIRECTORY")
        # systemd may pass several colon-separated directories; the first is ours.
        return Path(state.split(":")[0]) if state else Path.home() / ".local/state/folianto"

    @property
    def libpq_dsn(self) -> str:
        """The database URL without the SQLAlchemy driver suffix, as libpq expects it."""
        return self.database_url.replace("postgresql+psycopg://", "postgresql://", 1)


def config_files() -> tuple[Path, ...]:
    """The readable configuration files, lowest precedence first."""
    candidates = [Path(os.environ.get("FOLIANTO_CONFIG_FILE", DEFAULT_CONFIG_FILE)), Path(".env")]
    return tuple(path for path in candidates if path.is_file() and os.access(path, os.R_OK))


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings (cached)."""
    return Settings(_env_file=config_files())
