"""Source poll-error persistence + dashboard health snapshot.

Regression context: Goodreads RSS returned 404 every 30 minutes for
months and the UI showed nothing, because poll failures were only
written to the events log. last_error is now persisted on the source
row and surfaced via the dashboard snapshot.
"""

from __future__ import annotations

from endless_library.db.schema import connect, init_db
from endless_library.db.sources import SourceAccountRepo
from endless_library.web.api import compute_dashboard_snapshot


def _repo(tmp_path) -> tuple[SourceAccountRepo, int]:
    db = tmp_path / "library.db"
    init_db(db)
    repo = SourceAccountRepo(db)
    sid = repo.add(source="goodreads", identifier="1:to-read", token=None)
    return repo, sid


def test_mark_failed_persists_error(tmp_path):
    repo, sid = _repo(tmp_path)
    repo.mark_failed(sid, "HTTPStatusError: 404 Not Found")
    row = repo.get(sid)
    assert row is not None
    assert row.last_error == "HTTPStatusError: 404 Not Found"
    assert row.last_error_at is not None


def test_mark_polled_clears_error(tmp_path):
    repo, sid = _repo(tmp_path)
    repo.mark_failed(sid, "boom")
    repo.mark_polled(sid)
    row = repo.get(sid)
    assert row is not None
    assert row.last_error is None
    assert row.last_error_at is None
    assert row.last_polled_at is not None


def test_dashboard_health_reports_failing_sources_and_last_delivery(tmp_path):
    db = tmp_path / "library.db"
    init_db(db)
    repo = SourceAccountRepo(db)
    sid = repo.add(source="goodreads", identifier="1:to-read", token=None)
    repo.mark_failed(sid, "HTTPStatusError: 404")
    with connect(db) as conn:
        conn.execute(
            "INSERT INTO books (title, source, status, sent_at) "
            "VALUES ('Old Book', 'manual', 'kindled', '2026-10-27 20:03:48')"
        )
    snap = compute_dashboard_snapshot(db)
    assert snap["health"]["last_delivery_at"] == "2026-10-27 20:03:48"
    failing = snap["health"]["failing_sources"]
    assert len(failing) == 1
    assert failing[0]["source"] == "goodreads"
    assert "404" in failing[0]["last_error"]


def test_migration_clears_annas_pick_on_unfinished_books(tmp_path):
    db = tmp_path / "library.db"
    init_db(db)
    with connect(db) as conn:
        conn.execute(
            "INSERT INTO books (id, title, source, status) VALUES (1, 'Stuck', 'manual', 'failed')"
        )
        conn.execute(
            "INSERT INTO books (id, title, source, status) VALUES (2, 'Done', 'manual', 'kindled')"
        )
        for bid in (1, 2):
            conn.execute(
                "INSERT INTO candidates (id, book_id, provider, detail_url) "
                "VALUES (?, ?, 'annas', 'https://annas-archive.gl/md5/x')",
                (bid, bid),
            )
            conn.execute("UPDATE books SET picked_candidate_id = ? WHERE id = ?", (bid, bid))
    # Re-running init_db applies the migration.
    init_db(db)
    with connect(db) as conn:
        rows = {
            r["id"]: r["picked_candidate_id"]
            for r in conn.execute("SELECT id, picked_candidate_id FROM books")
        }
    assert rows[1] is None  # unfinished: pick cleared, will re-search
    assert rows[2] == 2  # delivered: history untouched
