from datetime import datetime, timezone
import os
from pathlib import Path
import tempfile

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    Integer,
    JSON,
    String,
    Text,
    create_engine,
)
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from app.config import settings


def _sqlite_file_path(url: str) -> Path | None:
    if not url.startswith("sqlite:///"):
        return None
    raw = url[len("sqlite:///"):]
    if not raw or raw == ":memory:" or raw.startswith(":memory:"):
        return None
    return Path(raw)


def _fallback_temp_sqlite_url() -> str:
    temp_path = Path(tempfile.gettempdir()) / "leadpilot.db"
    temp_path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{temp_path.as_posix()}"


def _is_writable_sqlite_target(db_path: Path) -> bool:
    try:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        if db_path.exists():
            return os.access(db_path, os.W_OK)
        if not os.access(db_path.parent, os.W_OK):
            return False
        probe = db_path.parent / f".leadpilot_write_probe_{os.getpid()}"
        probe.touch()
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _running_on_readonly_repo_mount() -> bool:
    cwd_str = str(Path.cwd()).replace("\\", "/")
    file_str = str(Path(__file__).resolve()).replace("\\", "/")
    return (
        Path("/mount/src").exists()
        or cwd_str.startswith("/mount/src")
        or file_str.startswith("/mount/src")
    )


def resolve_database_url(configured_url: str | None = None) -> str:
    url = configured_url or os.getenv("DATABASE_URL") or settings.database_url
    sqlite_path = _sqlite_file_path(url)
    if sqlite_path is None:
        return url

    explicit_env = bool(os.getenv("DATABASE_URL"))
    is_default_relative = url == "sqlite:///./leadpilot.db"

    # On Streamlit Community Cloud (/mount/src), store demo SQLite state in /tmp
    # instead of writing inside the repository mount.
    if not explicit_env and is_default_relative and _running_on_readonly_repo_mount():
        return _fallback_temp_sqlite_url()

    if not _is_writable_sqlite_target(sqlite_path):
        if not explicit_env:
            return _fallback_temp_sqlite_url()

    return url


ACTIVE_DATABASE_URL = resolve_database_url()
connect_args = {"check_same_thread": False} if ACTIVE_DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(ACTIVE_DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


class Lead(Base):
    __tablename__ = "leads"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(30), index=True)
    external_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(200), unique=True, nullable=True)
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), index=True, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), index=True, nullable=True)
    company: Mapped[str | None] = mapped_column(String(200), nullable=True)
    message: Mapped[str] = mapped_column(Text)
    qualification: Mapped[dict] = mapped_column(JSON, default=dict)
    temperature: Mapped[str | None] = mapped_column(String(20), nullable=True)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="New", index=True)
    owner: Mapped[str | None] = mapped_column(String(200), nullable=True)
    opted_out: Mapped[bool] = mapped_column(Boolean, default=False)
    automated_message_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class Activity(Base):
    __tablename__ = "activities"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(Integer, index=True)
    event_type: Mapped[str] = mapped_column(String(80))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class ErrorQueue(Base):
    __tablename__ = "error_queue"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stage: Mapped[str] = mapped_column(String(80))
    error: Mapped[str] = mapped_column(Text)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


def init_db():
    global engine, ACTIVE_DATABASE_URL
    try:
        Base.metadata.create_all(bind=engine)
    except OperationalError:
        if os.getenv("DATABASE_URL") or not ACTIVE_DATABASE_URL.startswith("sqlite"):
            raise
        fallback_url = _fallback_temp_sqlite_url()
        if fallback_url == ACTIVE_DATABASE_URL:
            raise
        engine.dispose()
        ACTIVE_DATABASE_URL = fallback_url
        engine = create_engine(
            ACTIVE_DATABASE_URL,
            connect_args={"check_same_thread": False},
        )
        SessionLocal.configure(bind=engine)
        Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
