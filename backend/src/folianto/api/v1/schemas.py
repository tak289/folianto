"""Request and response bodies of the API."""

from datetime import datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator

from folianto.models import DocumentStatus
from folianto.security import MIN_PASSWORD_LENGTH

Theme = Literal["system", "light", "dark"]
Username = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._@-]+$")
Password = Field(min_length=MIN_PASSWORD_LENGTH, max_length=1024)


class Problem(BaseModel):
    detail: str


def problems(*codes: int) -> dict[int | str, dict[str, Any]]:
    """OpenAPI ``responses`` entry documenting error codes with a :class:`Problem` body."""
    return {code: {"model": Problem} for code in codes}


class SetupStatus(BaseModel):
    setup_required: bool


class SetupRequest(BaseModel):
    setup_code: str = Field(
        max_length=128, description="Proves access to the server; logged at its start."
    )
    username: str = Username
    password: str = Password
    display_name: str = Field(default="", max_length=128)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=1024)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=1024)
    new_password: str = Password
    revoke_tokens: bool = Field(
        default=True, description="With a new password, also revoke all access tokens of the user."
    )


class GroupRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    display_name: str
    source: Literal["local", "ldap", "oauth"]
    is_admin: bool
    is_active: bool
    oauth_login: bool = Field(
        description="Tokens of the OAuth provider are allowed although the account is local or "
        "an administrator's."
    )
    oauth_identity: str | None = Field(
        description="Issuer and subject of the linked identity at the OAuth provider."
    )
    theme: Theme
    groups: list[GroupRef]


class Preferences(BaseModel):
    """Personal settings of the logged-in user."""

    theme: Theme = Field(
        description="Colour theme: `system` follows the browser's light or dark setting."
    )


class UserCreate(BaseModel):
    username: str = Username
    password: str = Password
    display_name: str = Field(default="", max_length=128)
    is_admin: bool = False
    group_ids: list[int] = []


class UserUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=128)
    password: str | None = Field(default=None, min_length=MIN_PASSWORD_LENGTH, max_length=1024)
    revoke_tokens: bool | None = Field(
        default=None,
        description="With a new password, also revoke all access tokens of the user "
        "(default: true).",
    )
    is_admin: bool | None = None
    is_active: bool | None = None
    oauth_login: bool | None = Field(
        default=None,
        description="Allow or forbid OAuth login; `false` also unlinks the current identity.",
    )
    group_ids: list[int] | None = None


class GroupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    description: str


class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=1000)


class FolderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    path: str
    last_scan_at: datetime | None
    scan_problem: str | None = Field(
        description="Why the last scan was not possible or not complete."
    )
    scan_needs_confirmation: bool = Field(
        description="The folder is suddenly empty. Its documents are kept until a scan with "
        "`allow_empty` confirms that it was emptied on purpose."
    )


class LibraryOut(BaseModel):
    id: int
    name: str
    description: str
    kind: str
    document_count: int
    folders: list[FolderOut] | None = Field(
        default=None, description="Only shown to administrators."
    )
    groups: list[GroupRef] | None = Field(default=None, description="Only shown to administrators.")


class LibraryIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=1000)
    folders: list[str] = Field(min_length=1, description="Absolute paths on the server.")
    group_ids: list[int] = Field(default=[], description="Groups that may read the library.")


class ScanQueued(BaseModel):
    queued: bool


class DocumentOut(BaseModel):
    id: int
    library_id: int
    library_name: str
    path: str = Field(description="Path relative to its library folder.")
    title: str = Field(
        description="The title from the PDF metadata if it is meaningful, otherwise one made "
        "from the file name."
    )
    metadata_title: str | None = Field(description="The title as stored in the PDF.")
    author: str | None
    page_count: int | None
    size: int
    modified: datetime
    language: str | None
    status: DocumentStatus
    needs_ocr: bool = Field(
        description="A scan without a text layer whose text could not be recognised (yet)."
    )
    text_source: Literal["pdf", "ocr"] = Field(
        description="Where the indexed text comes from: the PDF's text layer, or OCR of a scan."
    )
    error: str | None
    indexed_at: datetime | None


class DocumentPage(BaseModel):
    items: list[DocumentOut]
    total: int


class SearchHit(BaseModel):
    document: DocumentOut
    page: int
    rank: float
    snippet: str = Field(
        description="Text around the match. Matched words are enclosed in the characters "
        "U+0002 (start) and U+0003 (end); escape the text before turning them into markup."
    )
    match: Literal["text", "semantic", "both"] = Field(
        description="Found by its words, by its meaning (no highlighted words), or both."
    )


class SearchResult(BaseModel):
    query: str
    hits: list[SearchHit]


class SystemInfo(BaseModel):
    version: str
    database: str
    ldap_enabled: bool
    oauth_enabled: bool
    documents: int
    documents_pending: int


class Health(BaseModel):
    status: str


class TokenOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    prefix: str = Field(description="First characters of the token, to recognise it.")
    scopes: list[str]
    created_at: datetime
    expires_at: datetime | None
    last_used_at: datetime | None


class TokenCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128, description="What the token is for.")
    scopes: list[str] = Field(default=["documents:read"], min_length=1)
    expires_days: int | None = Field(
        default=90, ge=1, le=3650, description="Days until the token expires; null: never."
    )


class TokenCreated(TokenOut):
    token: str = Field(description="The token. It is shown only once.")


class BackupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    size: int = Field(description="Size in bytes")
    created: datetime
    kind: Literal["manual", "scheduled"]


class BackupSchedule(BaseModel):
    """When the worker makes backups by itself."""

    model_config = ConfigDict(from_attributes=True)

    enabled: bool = False
    frequency: Literal["daily", "weekly"] = "daily"
    time: str = Field(default="02:30", pattern=r"^([01]\d|2[0-3]):[0-5]\d$", description="HH:MM")
    weekday: int = Field(default=6, ge=0, le=6, description="Weekly: 0 is Monday, 6 is Sunday")
    timezone: str = Field(default="UTC", max_length=64, description="IANA time zone")
    keep: int = Field(default=7, ge=1, le=1000, description="Scheduled backups to keep")

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise ValueError(f"unknown time zone {value!r}") from error
        return value


class BackupOverview(BaseModel):
    directory: str = Field(description="Backup directory on the server")
    schedule: BackupSchedule
    running: bool = Field(description="Whether a backup is being written right now")
    last_attempt: datetime | None
    last_success: datetime | None
    last_error: str | None = Field(description="Error of the last attempt, if it failed")
    backups: list[BackupOut]


class BackupQueued(BaseModel):
    queued: bool
