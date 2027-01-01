"""Database models.

Access model: a *library* groups documents; users read a library through their *groups*.
Today a library is built from folders (``LibraryKind.FOLDERS``); the ``kind`` column leaves
room for other kinds of libraries (for example tag-based ones) without changing the access
model.
"""

import enum
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Table,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from folianto.titles import display_title


class Base(DeclarativeBase):
    pass


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


user_groups = Table(
    "user_groups",
    Base.metadata,
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("group_id", ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True),
)

library_groups = Table(
    "library_groups",
    Base.metadata,
    Column("library_id", ForeignKey("libraries.id", ondelete="CASCADE"), primary_key=True),
    Column("group_id", ForeignKey("groups.id", ondelete="CASCADE"), primary_key=True),
)


class AppState(Base):
    """Key-value store for installation-wide state, e.g. whether setup is complete."""

    __tablename__ = "app_state"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    display_name: Mapped[str] = mapped_column(String(128), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    # Where the account comes from: "local" (password in Folianto), "ldap" or "oauth". Only
    # local accounts log in with the password stored here.
    source: Mapped[str] = mapped_column(String(16), default="local", server_default="local")
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Colour theme of the web interface: "system" (follow the browser), "light" or "dark".
    theme: Mapped[str] = mapped_column(String(8), default="system", server_default="system")
    # Allow tokens of the OAuth provider for this account although it is local or an
    # administrator's (other accounts do not need it).
    oauth_login: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Issuer and subject of the OAuth identity that belongs to this account. User names may
    # change hands at the provider, the subject does not.
    oauth_identity: Mapped[str | None] = mapped_column(Text, unique=True)
    created_at: Mapped[datetime] = _now()
    groups: Mapped[list["Group"]] = relationship(
        secondary=user_groups, back_populates="users", lazy="selectin"
    )


class Group(Base):
    __tablename__ = "groups"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    users: Mapped[list[User]] = relationship(
        secondary=user_groups, back_populates="groups", lazy="selectin"
    )


class Session(Base):
    """A login session. Only a hash of the token is stored."""

    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = _now()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    user: Mapped[User] = relationship(lazy="joined")


class ApiToken(Base):
    """A personal access token for agents and scripts. Only a hash of the token is stored."""

    __tablename__ = "api_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(128))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    prefix: Mapped[str] = mapped_column(String(16))
    scopes: Mapped[list[str]] = mapped_column(ARRAY(String(64)))
    created_at: Mapped[datetime] = _now()
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user: Mapped[User] = relationship(lazy="joined")


class LibraryKind(enum.StrEnum):
    FOLDERS = "folders"


class Library(Base):
    __tablename__ = "libraries"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(128), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[LibraryKind] = mapped_column(
        Enum(LibraryKind, name="library_kind", values_callable=lambda e: [m.value for m in e]),
        default=LibraryKind.FOLDERS,
    )
    created_at: Mapped[datetime] = _now()
    folders: Mapped[list["LibraryFolder"]] = relationship(
        back_populates="library",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="LibraryFolder.path",
    )
    groups: Mapped[list[Group]] = relationship(secondary=library_groups, lazy="selectin")


class LibraryFolder(Base):
    """A folder on the server that belongs to a library. Folianto only ever reads it."""

    __tablename__ = "library_folders"
    __table_args__ = (UniqueConstraint("library_id", "path"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    library_id: Mapped[int] = mapped_column(ForeignKey("libraries.id", ondelete="CASCADE"))
    path: Mapped[str] = mapped_column(Text)
    last_scan_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Why the last scan was not possible or not complete.
    scan_problem: Mapped[str | None] = mapped_column(Text)
    # The folder is suddenly empty: an administrator has to confirm that before the scanner
    # removes its documents.
    scan_needs_confirmation: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    library: Mapped[Library] = relationship(back_populates="folders")


class DocumentStatus(enum.StrEnum):
    PENDING = "pending"
    INDEXED = "indexed"
    FAILED = "failed"


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("folder_id", "relative_path"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    folder_id: Mapped[int] = mapped_column(
        ForeignKey("library_folders.id", ondelete="CASCADE"), index=True
    )
    relative_path: Mapped[str] = mapped_column(Text)
    size: Mapped[int] = mapped_column(BigInteger)
    mtime: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    sha256: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[DocumentStatus] = mapped_column(
        Enum(
            DocumentStatus, name="document_status", values_callable=lambda e: [m.value for m in e]
        ),
        default=DocumentStatus.PENDING,
    )
    error: Mapped[str | None] = mapped_column(Text)
    page_count: Mapped[int | None] = mapped_column(Integer)
    metadata_title: Mapped[str | None] = mapped_column(Text)
    author: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(8))
    search_config: Mapped[str] = mapped_column(String(32), default="simple")
    needs_ocr: Mapped[bool] = mapped_column(Boolean, default=False)
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When OCR last ran on the current file (None: not yet, or the file has a text layer).
    ocr_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _now()
    folder: Mapped[LibraryFolder] = relationship(lazy="joined")

    @property
    def text_source(self) -> str:
        """Where the indexed text comes from: the PDF's text layer ("pdf") or OCR ("ocr")."""
        return "ocr" if self.ocr_at is not None and not self.needs_ocr else "pdf"

    @property
    def title(self) -> str:
        """The metadata title if it is meaningful, otherwise one made from the file name."""
        return display_title(self.metadata_title, self.relative_path)

    pages: Mapped[list["Page"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )


class Page(Base):
    """Extracted text of one page, with its full-text search vector."""

    __tablename__ = "pages"
    __table_args__ = (
        Index("ix_pages_tsv", "tsv", postgresql_using="gin"),
        Index("ix_pages_simple_tsv", "simple_tsv", postgresql_using="gin"),
    )
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    number: Mapped[int] = mapped_column(Integer, primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    # Search vectors: in the document's language, and language-neutral ("simple") for names
    # and model numbers that stemming would change.
    tsv: Mapped[str] = mapped_column(TSVECTOR)
    simple_tsv: Mapped[str] = mapped_column(TSVECTOR)
    document: Mapped[Document] = relationship(back_populates="pages")


class Thumbnail(Base):
    """A small JPEG of a document's first page, for lists and search results."""

    __tablename__ = "thumbnails"
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    # Checksum of the file the image was rendered from; a changed file gets a new thumbnail.
    sha256: Mapped[str | None] = mapped_column(String(64))
    image: Mapped[bytes] = mapped_column(LargeBinary)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = _now()
