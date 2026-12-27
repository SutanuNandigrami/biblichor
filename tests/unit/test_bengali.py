"""Tests for the Bengali catalogue dashboard (bengali.py + API routes).

Covers: title normalization (Bengali vowel signs must survive), the
md5/title/local_file join and have semantics, summary breakdowns,
books filtering/search/pagination, gz catalogue loading, the
unavailable-catalogue shape, and the two HTTP endpoints.
"""

from __future__ import annotations

import gzip
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from endless_library.bengali import bengali_books, bengali_summary, normalize_title
from endless_library.config import Config
from endless_library.db.schema import init_db
from endless_library.web import api as api_mod

CATALOG = [
    {  # md5-exact match to a delivered manual book
        "md5": "a" * 32,
        "title": "এপিটাফ",
        "author": "হুমায়ূন আহমেদ",
        "publisher": None,
        "year": 1995,
        "source": "zlib",
        "sources": ["lgli", "zlib"],
        "content_type": "book_fiction",
        "extension": "epub",
        "filesize": 1000,
        "tier": "known",
    },
    {  # title match (punctuation differs) to a kindlebangla book with file
        "md5": "b" * 32,
        "title": "মুক্তা-মালা",
        "author": "ত্রৈলোক্যনাথ মুখোপাধ্যায়",
        "publisher": None,
        "year": None,
        "source": "lgrs",
        "sources": ["lgrs"],
        "content_type": "book_fiction",
        "extension": "pdf",
        "filesize": 2000,
        "tier": "known",
    },
    {  # local_file only — held, but not in the DB
        "md5": "c" * 32,
        "title": "গর্ভধারিণী",
        "author": "সমরেশ মজুমদার",
        "publisher": None,
        "year": 1986,
        "source": "zlib",
        "sources": ["zlib"],
        "content_type": "book_fiction",
        "extension": "epub",
        "filesize": 3000,
        "tier": "script",
        "local_file": "/home/someone/books/গর্ভধারিণী - সমরেশ মজুমদার.epub",
    },
    {  # tracked in DB but failed, no file -> not have
        "md5": "d" * 32,
        "title": "অপেক্ষা",
        "author": "হুমায়ূন আহমেদ",
        "publisher": None,
        "year": 1997,
        "source": "lgrs",
        "sources": ["lgli", "lgrs"],
        "content_type": "book_fiction",
        "extension": "pdf",
        "filesize": 4000,
        "tier": "author",
    },
    {  # entirely missing, transliterated tier
        "md5": "e" * 32,
        "title": "Chokher Bali",
        "author": "Rabindranath Tagore",
        "publisher": None,
        "year": 1903,
        "source": "ia",
        "sources": ["ia"],
        "content_type": "book_fiction",
        "extension": "epub",
        "filesize": 5000,
        "tier": "translit",
    },
]


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db = tmp_path / "library.db"
    init_db(db)
    conn = sqlite3.connect(db)
    conn.executemany(
        "INSERT INTO books (title, author, source, status, md5, file_path,"
        " created_at, updated_at, downloaded_at, sent_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("এপিটাফ", None, "manual", "kindled", "a" * 32, "/data/books/epitaph.epub",
             "2026-01-01 00:00:00", "2026-01-02 00:00:00",
             "2026-01-01 01:00:00", "2026-01-01 02:00:00"),
            ("মুক্তা মালা", None, "kindlebangla", "sent", "f" * 32,
             "/data/books/mukta.epub", "2026-02-01 00:00:00", "2026-02-02 00:00:00",
             "2026-02-01 01:00:00", "2026-02-01 02:00:00"),
            ("অপেক্ষা", None, "kindlebangla", "failed", None, None,
             "2026-03-01 00:00:00", "2026-03-02 00:00:00", None, None),
            # Unrelated English book: must never join the catalogue.
            ("Dune", "Frank Herbert", "goodreads", "kindled", "0" * 32,
             "/data/books/dune.epub", "2026-01-01 00:00:00", "2026-01-01 00:00:00",
             None, None),
        ],
    )
    conn.commit()
    conn.close()

    catalog = tmp_path / "bengali_books.json.gz"
    payload = json.dumps(CATALOG, ensure_ascii=False).encode("utf-8")
    catalog.write_bytes(gzip.compress(payload, mtime=0))
    monkeypatch.setenv("BENGALI_CATALOG_PATH", str(catalog))
    return SimpleNamespace(db=db, catalog=catalog, cfg=Config())


# ------------------------------------------------------------- normalize


def test_normalize_title_keeps_bengali_vowel_signs():
    # \w-based normalization would strip vowel signs/virama and
    # collapse কা/কি; the join key must keep them distinct.
    assert normalize_title("কা") != normalize_title("কি")
    assert normalize_title("মুক্তা-মালা") == normalize_title("মুক্তা মালা")
    assert normalize_title("খণ্ড ৬") == normalize_title("খণ্ড 6")
    assert normalize_title("  Chokher   Bali! ") == "chokher bali"
    assert normalize_title(None) == ""
    assert normalize_title("!!!") == ""


# ------------------------------------------------------------- summary


def test_summary_counts_and_breakdowns(env):
    s = bengali_summary(env.cfg, env.db)
    assert s["available"] is True
    assert s["total"] == 5
    assert s["have"] == 3  # md5 + title + local_file
    assert s["missing"] == 2  # failed-tracked + absent
    assert s["tracked"] == 3
    assert s["coverage_pct"] == 60.0
    assert s["local_file_count"] == 1
    assert s["db_matched_records"] == 3
    assert s["db_matched_books"] == 3

    by_tier = {row["key"]: row for row in s["by_tier"]}
    assert by_tier["known"] == {
        "key": "known", "total": 2, "have": 2, "missing": 0, "coverage_pct": 100.0,
    }
    assert by_tier["translit"]["have"] == 0

    by_aa = {row["key"]: row for row in s["by_aa_source"]}
    assert by_aa["zlib"]["total"] == 2 and by_aa["zlib"]["have"] == 2
    # sources[] multi-count: lgli carries records a + d.
    by_aa_all = {row["key"]: row for row in s["by_aa_source_all"]}
    assert by_aa_all["lgli"]["total"] == 2 and by_aa_all["lgli"]["have"] == 1

    acq = {row["key"]: row["count"] for row in s["by_acquisition_source"]}
    assert acq == {"manual": 1, "kindlebangla": 1, "local_only": 1}
    statuses = {row["key"]: row["count"] for row in s["by_status"]}
    assert statuses == {"kindled": 1, "sent": 1, "failed": 1, "local_only": 1}

    # Recent additions: held DB books only, newest acquisition first.
    recent = s["recent_additions"]
    assert [r["title"] for r in recent] == ["মুক্তা-মালা", "এপিটাফ"]
    assert recent[0]["acquisition_source"] == "kindlebangla"
    assert recent[1]["match_type"] == "md5"

    assert s["filters"]["tiers"] == ["author", "known", "script", "translit"]


def test_summary_unavailable_when_no_catalog(tmp_path, monkeypatch):
    monkeypatch.delenv("BENGALI_CATALOG_PATH", raising=False)
    db = tmp_path / "library.db"
    init_db(db)
    s = bengali_summary(Config(), db)
    assert s["available"] is False
    assert s["total"] == 0 and s["have"] == 0
    assert s["expected_paths"][0].endswith("bengali_books.json.gz")
    assert "BENGALI_CATALOG_PATH" in s["hint"]


def test_catalog_auto_discovered_next_to_db(tmp_path, monkeypatch):
    monkeypatch.delenv("BENGALI_CATALOG_PATH", raising=False)
    db = tmp_path / "library.db"
    init_db(db)
    (tmp_path / "bengali_books.json").write_text(
        json.dumps(CATALOG, ensure_ascii=False), encoding="utf-8"
    )
    s = bengali_summary(Config(), db)
    assert s["available"] is True and s["total"] == 5


def test_malformed_catalog_is_unavailable_not_error(env):
    env.catalog.write_bytes(b"not gzip, not json")
    s = bengali_summary(env.cfg, env.db)
    assert s["available"] is False


# ------------------------------------------------------------- books list


def test_books_join_fields_and_local_path_not_leaked(env):
    out = bengali_books(env.cfg, env.db, limit=50)
    assert out["available"] is True and out["total"] == 5
    by_md5 = {b["md5"]: b for b in out["books"]}
    assert by_md5["a" * 32]["match_type"] == "md5"
    assert by_md5["a" * 32]["have"] is True
    assert by_md5["b" * 32]["match_type"] == "title"
    assert by_md5["b" * 32]["db"]["source"] == "kindlebangla"
    local = by_md5["c" * 32]
    assert local["match_type"] == "local_file" and local["have"] is True
    assert local["acquisition_source"] == "local_only"
    # Only the basename is exposed, never the host path.
    assert local["local_file_name"] == "গর্ভধারিণী - সমরেশ মজুমদার.epub"
    assert "/home/someone" not in json.dumps(out, ensure_ascii=False)
    failed = by_md5["d" * 32]
    assert failed["tracked"] is True and failed["have"] is False
    assert by_md5["e" * 32]["match_type"] == "none"


def test_books_filters(env):
    def titles(**kw):
        return {b["title"] for b in bengali_books(env.cfg, env.db, **kw)["books"]}

    assert titles(have="have") == {"এপিটাফ", "মুক্তা-মালা", "গর্ভধারিণী"}
    assert titles(have="missing") == {"অপেক্ষা", "Chokher Bali"}
    assert titles(have="tracked") == {"এপিটাফ", "মুক্তা-মালা", "অপেক্ষা"}
    assert titles(tier="known") == {"এপিটাফ", "মুক্তা-মালা"}
    # AA source filter matches sources[] membership, not just primary.
    assert titles(source="lgli") == {"এপিটাফ", "অপেক্ষা"}
    assert titles(acquisition_source="local_only") == {"গর্ভধারিণী"}
    assert titles(status="failed") == {"অপেক্ষা"}
    assert titles(status="missing") == {"Chokher Bali"}
    assert titles(extension="pdf") == {"মুক্তা-মালা", "অপেক্ষা"}


def test_books_search_and_pagination(env):
    out = bengali_books(env.cfg, env.db, q="হুমায়ূন")
    assert out["total"] == 2
    out = bengali_books(env.cfg, env.db, q="cccc")
    assert out["total"] == 1 and out["books"][0]["title"] == "গর্ভধারিণী"

    page1 = bengali_books(env.cfg, env.db, limit=2, offset=0, sort="year_desc")
    page2 = bengali_books(env.cfg, env.db, limit=2, offset=2, sort="year_desc")
    assert page1["total"] == 5
    assert [b["year"] for b in page1["books"]] == [1997, 1995]
    assert len(page2["books"]) == 2
    assert {b["md5"] for b in page1["books"]}.isdisjoint(
        b["md5"] for b in page2["books"]
    )
    # limit is clamped, offset floored.
    clamped = bengali_books(env.cfg, env.db, limit=10_000, offset=-5)
    assert clamped["limit"] == 200 and clamped["offset"] == 0


def test_books_unavailable_shape(tmp_path, monkeypatch):
    monkeypatch.delenv("BENGALI_CATALOG_PATH", raising=False)
    db = tmp_path / "library.db"
    init_db(db)
    out = bengali_books(Config(), db)
    assert out["available"] is False and out["books"] == [] and out["total"] == 0


# ------------------------------------------------------------- HTTP API


def test_bengali_endpoints(env):
    app = FastAPI()
    app.state.deps = SimpleNamespace(db_path=env.db, cfg=env.cfg)
    api_mod.register(app)
    client = TestClient(app)

    summary = client.get("/api/bengali/summary")
    assert summary.status_code == 200
    assert summary.json()["total"] == 5
    assert summary.json()["have"] == 3

    books = client.get(
        "/api/bengali/books", params={"have": "missing", "tier": "translit"}
    )
    assert books.status_code == 200
    body = books.json()
    assert body["total"] == 1
    assert body["books"][0]["title"] == "Chokher Bali"
