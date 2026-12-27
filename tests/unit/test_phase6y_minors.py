"""Tests for Phase 6y minor fixes (M3, M10, M11)."""

from __future__ import annotations

import logging

import pytest

from endless_library.security.archive_safety import (
    ArchiveSafetyError,
    _check_member_safe,
)

# ============ M10: backslash normalization in _check_member_safe ============


def test_check_member_safe_accepts_windows_backslash_paths():
    """M10: Windows CBR archives use backslash separators; should not raise."""
    _check_member_safe(r"chapter01\page01.jpg")
    _check_member_safe(r"ch01\pg01.jpg")


def test_check_member_safe_still_blocks_traversal_after_backslash_norm():
    """M10: Path traversal via backslash still caught after normalization."""
    with pytest.raises(ArchiveSafetyError):
        _check_member_safe(r"..\evil.epub")


def test_check_member_safe_still_blocks_absolute_path():
    """M10: Absolute paths still caught after normalization."""
    with pytest.raises(ArchiveSafetyError):
        _check_member_safe("/etc/passwd")


# ============ M11: OpenSlumMonitor failure escalation ============







def test_bulk_delete_filter_matches_real_row(tmp_path):
    """m-NEW-2: POST /api/books/bulk_delete?created_after= soft-deletes matching row."""
    import sqlite3
    from types import SimpleNamespace

    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from endless_library.db.schema import init_db
    from endless_library.web import api as api_mod

    db_path = tmp_path / "library.db"
    init_db(db_path)

    # Insert one book with a known created_at
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "INSERT INTO books (title, status, source, goodreads_id, created_at, updated_at) "
        "VALUES ('Test Book', 'queued', 'test', 'gr-001', '2026-03-01 00:00:00', '2026-03-01 00:00:00')"
    )
    conn.commit()
    conn.close()

    books_dir = tmp_path / "books"
    books_dir.mkdir()

    from endless_library.config import Config, GeneralCfg

    cfg = Config(general=GeneralCfg(books_dir=str(books_dir)))

    deps = SimpleNamespace(
        cfg=cfg,
        db_path=db_path,
        books=SimpleNamespace(pending=lambda **kw: []),
    )
    app = FastAPI()
    app.state.deps = deps
    app.state.config_path = tmp_path / "config.yaml"
    (tmp_path / "config.yaml").write_text("general:\n  books_dir: placeholder\n")
    app.state.scheduler = SimpleNamespace(running=True)
    api_mod.register(app)

    client = TestClient(app)
    resp = client.post(
        "/api/books/bulk_delete",
        json={"created_after": "2026-01-01T00:00:00"},
    )
    assert resp.status_code == 200, resp.text

    # Verify the row was soft-deleted
    conn = sqlite3.connect(str(db_path))
    row = conn.execute("SELECT status FROM books WHERE goodreads_id='gr-001'").fetchone()
    conn.close()
    assert row is not None
    assert row[0] == "skipped", f"Expected status='skipped', got {row[0]!r}"


