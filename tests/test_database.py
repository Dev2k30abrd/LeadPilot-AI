from pathlib import Path
import tempfile

from sqlalchemy.exc import OperationalError

import app.database as db_mod


def test_resolve_database_url_preserves_local_writable_default(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db_mod, "_running_on_readonly_repo_mount", lambda: False)
    monkeypatch.setattr(db_mod, "_is_writable_sqlite_target", lambda _p: True)

    resolved = db_mod.resolve_database_url("sqlite:///./leadpilot.db")
    assert resolved == "sqlite:///./leadpilot.db"


def test_resolve_database_url_uses_temp_on_readonly_or_cloud_mount(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db_mod, "_running_on_readonly_repo_mount", lambda: True)

    expected_prefix = f"sqlite:///{(Path(tempfile.gettempdir()) / 'leadpilot.db').as_posix()}"
    assert db_mod.resolve_database_url("sqlite:///./leadpilot.db") == expected_prefix

    monkeypatch.setattr(db_mod, "_running_on_readonly_repo_mount", lambda: False)
    monkeypatch.setattr(db_mod, "_is_writable_sqlite_target", lambda _p: False)
    assert db_mod.resolve_database_url("sqlite:///./leadpilot.db") == expected_prefix


def test_resolve_database_url_creates_parent_dir_for_explicit_sqlite(tmp_path, monkeypatch):
    nested_db = tmp_path / "nested" / "dir" / "custom.db"
    url = f"sqlite:///{nested_db.as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)

    resolved = db_mod.resolve_database_url()
    assert resolved == url
    assert nested_db.parent.exists()


def test_init_db_recovers_to_temp_on_operational_error(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    orig_engine = db_mod.engine
    orig_url = db_mod.ACTIVE_DATABASE_URL

    calls = []
    real_create_all = db_mod.Base.metadata.create_all

    def flaky_create_all(*args, **kwargs):
        calls.append(kwargs.get("bind"))
        if len(calls) == 1:
            raise OperationalError("SELECT 1", {}, Exception("readonly database"))
        return real_create_all(*args, **kwargs)

    fallback_db = tmp_path / "fallback.db"
    monkeypatch.setattr(
        db_mod,
        "_fallback_temp_sqlite_url",
        lambda: f"sqlite:///{fallback_db.as_posix()}",
    )
    monkeypatch.setattr(db_mod.Base.metadata, "create_all", flaky_create_all)
    monkeypatch.setattr(db_mod, "ACTIVE_DATABASE_URL", "sqlite:///./leadpilot.db")

    try:
        db_mod.init_db()
        assert len(calls) == 2
        assert db_mod.ACTIVE_DATABASE_URL == f"sqlite:///{fallback_db.as_posix()}"
    finally:
        db_mod.engine.dispose()
        db_mod.engine = orig_engine
        db_mod.ACTIVE_DATABASE_URL = orig_url
        db_mod.SessionLocal.configure(bind=orig_engine)
