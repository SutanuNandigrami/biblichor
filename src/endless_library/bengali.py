"""Bengali catalogue dashboard: Anna's Archive universe vs. what we hold.

Data design
-----------
The Bengali catalogue (35,724 records derived from an Anna's Archive
dump) is *data*, not code: the raw JSON is ~13 MB and it is one
operator's derived index, so it is deliberately NOT committed to the
repo.  Instead the backend reads a catalogue file at runtime:

* ``BENGALI_CATALOG_PATH`` env var, else ``bengali.catalog_path`` in
  config.yaml, else the first existing of
  ``<db_dir>/bengali_books.json.gz`` / ``<db_dir>/bengali_books.json``
  (in the compose deployment the DB lives in ``/data``, so the
  catalogue sits next to it on the persistent volume), then
  ``./data/bengali_books.json[.gz]`` for native installs.
* Both plain ``.json`` and gzipped ``.json.gz`` are accepted.  The
  gzipped compact form is ~2.6 MB; ``scripts/build_bengali_catalog.py``
  produces it from the raw list (and reduces ``local_file`` to a bare
  filename so no host paths leak into the API).
* The parsed catalogue is cached in-process keyed by
  ``(path, mtime_ns, size)`` — replacing the file on disk is picked up
  on the next request, no restart needed.
* If no catalogue file exists the API still answers 200 with
  ``available: false`` and the expected path, so the SPA can render a
  setup card instead of an error.  Other biblichor installs without a
  Bengali catalogue are unaffected.

Join semantics
--------------
Each catalogue record is joined against the ``books`` table by, in
order: exact ``md5``, then normalized title (NFKC, case-folded,
Bengali digits folded to ASCII, punctuation/zero-width marks removed).
A record counts as **have** when any of these holds:

* the catalogue itself carries a ``local_file`` (a copy in the local
  collection that may predate / sit outside biblichor's DB), or
* the matched DB row has a ``file_path``, or
* the matched DB row's status is ``sent`` / ``kindled`` (delivered,
  even if the local file was later pruned).

**tracked** = matched a DB row at all (including queued/failed).
**missing** = not have.  Note title joins are per catalogue *record*:
several AA editions of the same title all count as have when we hold
one copy — ``db_matched_books`` in the summary reports the distinct
DB-row count alongside so both numbers are visible.
"""

from __future__ import annotations

import gzip
import json
import logging
import os
import threading
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from endless_library.db.schema import connect

log = logging.getLogger(__name__)

DELIVERED_STATUSES = ("sent", "kindled")
CATALOG_FILENAMES = ("bengali_books.json.gz", "bengali_books.json")

_BENGALI_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍﻿"), None)


def normalize_title(title: str | None) -> str:
    """Canonical form for title joins and search.

    NFKC + NFC (so য়/ড় composed and decomposed spellings collide),
    case-fold, Bengali digits folded to ASCII, zero-width joiners
    dropped, every punctuation run collapsed to one space.
    """
    if not title:
        return ""
    text = unicodedata.normalize("NFC", unicodedata.normalize("NFKC", title))
    text = text.translate(_ZERO_WIDTH).translate(_BENGALI_DIGITS).casefold()
    # Keep letters/marks/numbers only.  A regex \\w would strip Bengali
    # vowel signs and virama (Unicode category M), collapsing distinct
    # titles onto each other; punctuation/symbols become spaces.
    kept = "".join(
        ch if unicodedata.category(ch)[0] in "LMN" else " " for ch in text
    )
    return " ".join(kept.split())


def _clean_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _clean_int(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class CatalogRecord:
    md5: str
    title: str
    author: str | None
    publisher: str | None
    year: int | None
    source: str | None  # primary AA source (lgrs/zlib/lgli/...)
    sources: tuple[str, ...]  # every AA source carrying this record
    content_type: str | None
    extension: str | None
    filesize: int | None
    tier: str | None  # known | script | author | translit
    local_file_name: str | None  # basename only, never a host path
    norm_title: str = field(compare=False)
    search_blob: str = field(compare=False)

    @property
    def has_local_file(self) -> bool:
        return self.local_file_name is not None


def _parse_record(raw: dict[str, Any]) -> CatalogRecord | None:
    md5 = (_clean_str(raw.get("md5")) or "").lower()
    title = _clean_str(raw.get("title")) or ""
    if not md5 and not title:
        return None
    author = _clean_str(raw.get("author"))
    publisher = _clean_str(raw.get("publisher"))
    local = _clean_str(raw.get("local_file")) or _clean_str(raw.get("local_file_name"))
    if raw.get("has_local_file") and not local:
        local = "(local copy)"
    sources_raw = raw.get("sources") or []
    sources = tuple(
        dict.fromkeys(s for s in (_clean_str(x) for x in sources_raw) if s)
    )
    return CatalogRecord(
        md5=md5,
        title=title,
        author=author,
        publisher=publisher,
        year=_clean_int(raw.get("year")),
        source=_clean_str(raw.get("source")),
        sources=sources,
        content_type=_clean_str(raw.get("content_type")),
        extension=(_clean_str(raw.get("extension")) or "").lower() or None,
        filesize=_clean_int(raw.get("filesize")),
        tier=_clean_str(raw.get("tier")),
        local_file_name=Path(local).name if local else None,
        norm_title=normalize_title(title),
        search_blob=normalize_title(f"{title} {author or ''} {publisher or ''}"),
    )


@dataclass(frozen=True)
class Catalog:
    path: Path
    records: tuple[CatalogRecord, ...]
    mtime: float
    size_bytes: int


_cache_lock = threading.Lock()
_cache: dict[tuple[str, int, int], Catalog] = {}


def catalog_candidates(configured: str | None, db_path: Path | str) -> list[Path]:
    """Ordered candidate paths for the catalogue file."""
    if configured:
        return [Path(configured).expanduser()]
    db_dir = Path(db_path).expanduser().parent
    candidates = [db_dir / name for name in CATALOG_FILENAMES]
    candidates += [Path("data") / name for name in CATALOG_FILENAMES]
    # De-dup while preserving order (db_dir may literally be ./data).
    seen: set[str] = set()
    out: list[Path] = []
    for cand in candidates:
        key = str(cand)
        if key not in seen:
            seen.add(key)
            out.append(cand)
    return out


def resolve_catalog_path(configured: str | None, db_path: Path | str) -> Path:
    """First existing candidate, else the preferred (gz) default."""
    candidates = catalog_candidates(configured, db_path)
    for cand in candidates:
        if cand.is_file():
            return cand
    return candidates[0]


def load_catalog(path: Path) -> Catalog | None:
    """Parse (and cache) the catalogue at ``path``; None if absent/bad.

    A malformed file logs a warning and behaves as unavailable rather
    than 500-ing the dashboard.
    """
    try:
        stat = path.stat()
    except OSError:
        return None
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    with _cache_lock:
        cached = _cache.get(key)
    if cached is not None:
        return cached
    try:
        if path.suffix == ".gz":
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                raw = json.load(fh)
        else:
            raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        log.warning("bengali: cannot read catalogue %s: %s", path, exc)
        return None
    if isinstance(raw, dict):  # tolerate {"books": [...]} wrappers
        raw = raw.get("books") or raw.get("records") or []
    if not isinstance(raw, list):
        log.warning("bengali: catalogue %s is not a JSON list", path)
        return None
    records = tuple(r for r in (_parse_record(x) for x in raw if isinstance(x, dict)) if r)
    catalog = Catalog(path=path, records=records, mtime=stat.st_mtime, size_bytes=stat.st_size)
    with _cache_lock:
        _cache.clear()  # only ever keep the current catalogue
        _cache[key] = catalog
    log.info("bengali: loaded %d catalogue records from %s", len(records), path)
    return catalog


def configured_catalog_path(cfg: Any) -> str | None:
    """Env wins over config.yaml (env is also folded into cfg at load,
    but re-checking here keeps tests / late env changes honest)."""
    env = (os.environ.get("BENGALI_CATALOG_PATH") or "").strip()
    if env:
        return env
    bengali_cfg = getattr(cfg, "bengali", None)
    value = getattr(bengali_cfg, "catalog_path", None)
    return value.strip() if isinstance(value, str) and value.strip() else None


# ---------------------------------------------------------------- join


@dataclass(frozen=True)
class DbBook:
    id: int
    title: str
    author: str | None
    source: str
    status: str
    format: str | None
    has_file: bool
    md5: str | None
    created_at: str | None
    updated_at: str | None
    downloaded_at: str | None
    sent_at: str | None

    @property
    def delivered(self) -> bool:
        return self.status in DELIVERED_STATUSES

    @property
    def held(self) -> bool:
        return self.has_file or self.delivered

    @property
    def acquired_at(self) -> str | None:
        return self.downloaded_at or self.sent_at or self.created_at


def _db_rank(book: DbBook) -> tuple[int, int, str, int]:
    """Best-match ordering when several DB rows share a title/md5:
    held copies first, then delivered, then most recently updated."""
    return (int(book.held), int(book.delivered), book.updated_at or "", book.id)


def load_db_books(db_path: Path | str) -> list[DbBook]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT id, title, author, source, status, format, file_path, md5,"
            " created_at, updated_at, downloaded_at, sent_at FROM books"
        ).fetchall()
    return [
        DbBook(
            id=int(r["id"]),
            title=r["title"] or "",
            author=r["author"],
            source=r["source"] or "unknown",
            status=r["status"] or "unknown",
            format=r["format"],
            has_file=bool(r["file_path"]),
            md5=(r["md5"] or "").lower() or None,
            created_at=r["created_at"],
            updated_at=r["updated_at"],
            downloaded_at=r["downloaded_at"],
            sent_at=r["sent_at"],
        )
        for r in rows
    ]


@dataclass(frozen=True)
class JoinedRecord:
    record: CatalogRecord
    db: DbBook | None
    match_type: str  # md5 | title | local_file | none

    @property
    def have(self) -> bool:
        return self.record.has_local_file or (self.db is not None and self.db.held)

    @property
    def tracked(self) -> bool:
        return self.db is not None

    @property
    def acquisition_source(self) -> str | None:
        if self.db is not None:
            return self.db.source
        return "local_only" if self.record.has_local_file else None


def join_catalog(records: tuple[CatalogRecord, ...], db_books: list[DbBook]) -> list[JoinedRecord]:
    by_md5: dict[str, DbBook] = {}
    by_title: dict[str, DbBook] = {}
    for book in db_books:
        if book.md5:
            current = by_md5.get(book.md5)
            if current is None or _db_rank(book) > _db_rank(current):
                by_md5[book.md5] = book
        norm = normalize_title(book.title)
        if norm:
            current = by_title.get(norm)
            if current is None or _db_rank(book) > _db_rank(current):
                by_title[norm] = book

    joined: list[JoinedRecord] = []
    for record in records:
        db = by_md5.get(record.md5) if record.md5 else None
        match_type = "md5" if db is not None else "none"
        if db is None and record.norm_title:
            db = by_title.get(record.norm_title)
            if db is not None:
                match_type = "title"
        if db is None and record.has_local_file:
            match_type = "local_file"
        joined.append(JoinedRecord(record=record, db=db, match_type=match_type))
    return joined


# ---------------------------------------------------------------- views


def _breakdown(joined: list[JoinedRecord], key_fn) -> list[dict[str, Any]]:
    totals: Counter[str] = Counter()
    haves: Counter[str] = Counter()
    for item in joined:
        key = key_fn(item)
        if key is None:
            continue
        totals[key] += 1
        if item.have:
            haves[key] += 1
    return [
        {
            "key": key,
            "total": total,
            "have": haves[key],
            "missing": total - haves[key],
            "coverage_pct": round(100.0 * haves[key] / total, 2) if total else 0.0,
        }
        for key, total in totals.most_common()
    ]


def _multi_breakdown(joined: list[JoinedRecord]) -> list[dict[str, Any]]:
    """Breakdown over sources[] — overlaps, so rows multi-count a
    record carried by several AA sources.  Labelled as such in the UI."""
    totals: Counter[str] = Counter()
    haves: Counter[str] = Counter()
    for item in joined:
        for src in item.record.sources or ((item.record.source,) if item.record.source else ()):
            totals[src] += 1
            if item.have:
                haves[src] += 1
    return [
        {
            "key": key,
            "total": total,
            "have": haves[key],
            "missing": total - haves[key],
            "coverage_pct": round(100.0 * haves[key] / total, 2) if total else 0.0,
        }
        for key, total in totals.most_common()
    ]


def _counts(counter: Counter[str]) -> list[dict[str, Any]]:
    return [{"key": key, "count": count} for key, count in counter.most_common()]


def _recent_additions(joined: list[JoinedRecord], limit: int = 12) -> list[dict[str, Any]]:
    """Distinct DB books matched to the catalogue, newest acquisition
    first.  Local-file-only records carry no date, so they cannot
    appear here."""
    best: dict[int, JoinedRecord] = {}
    for item in joined:
        if item.db is None or not item.db.held:
            continue
        current = best.get(item.db.id)
        # Prefer the md5-exact catalogue record as the representative.
        if current is None or (item.match_type == "md5" and current.match_type != "md5"):
            best[item.db.id] = item
    ordered = sorted(
        best.values(),
        key=lambda i: (i.db.acquired_at or "", i.db.id) if i.db else ("", 0),
        reverse=True,
    )
    return [
        {
            "book_id": item.db.id if item.db else None,
            "title": item.record.title or (item.db.title if item.db else ""),
            "author": item.record.author or (item.db.author if item.db else None),
            "tier": item.record.tier,
            "aa_source": item.record.source,
            "acquisition_source": item.db.source if item.db else None,
            "status": item.db.status if item.db else None,
            "match_type": item.match_type,
            "acquired_at": item.db.acquired_at if item.db else None,
        }
        for item in ordered[:limit]
    ]


def _unavailable(candidates: list[Path]) -> dict[str, Any]:
    return {
        "available": False,
        "catalogue": None,
        "expected_paths": [str(p) for p in candidates],
        "hint": (
            "Place the Bengali catalogue at one of expected_paths "
            "(bengali_books.json.gz preferred; see docs/wiki/Bengali.md), "
            "or set BENGALI_CATALOG_PATH / bengali.catalog_path."
        ),
        "total": 0,
        "have": 0,
        "missing": 0,
        "tracked": 0,
        "coverage_pct": 0.0,
        "local_file_count": 0,
        "db_matched_records": 0,
        "db_matched_books": 0,
        "by_tier": [],
        "by_aa_source": [],
        "by_aa_source_all": [],
        "by_acquisition_source": [],
        "by_status": [],
        "by_extension": [],
        "by_content_type": [],
        "recent_additions": [],
        "filters": {
            "tiers": [],
            "aa_sources": [],
            "acquisition_sources": [],
            "statuses": [],
            "extensions": [],
        },
    }


def _load_joined(cfg: Any, db_path: Path | str) -> tuple[Catalog | None, list[JoinedRecord], list[Path]]:
    candidates = catalog_candidates(configured_catalog_path(cfg), db_path)
    path = resolve_catalog_path(configured_catalog_path(cfg), db_path)
    catalog = load_catalog(path)
    if catalog is None:
        return None, [], candidates
    return catalog, join_catalog(catalog.records, load_db_books(db_path)), candidates


def bengali_summary(cfg: Any, db_path: Path | str) -> dict[str, Any]:
    catalog, joined, candidates = _load_joined(cfg, db_path)
    if catalog is None:
        return _unavailable(candidates)

    total = len(joined)
    have = sum(1 for item in joined if item.have)
    tracked = sum(1 for item in joined if item.tracked)
    acquisition: Counter[str] = Counter()
    statuses: Counter[str] = Counter()
    for item in joined:
        if item.have and item.acquisition_source:
            acquisition[item.acquisition_source] += 1
        if item.db is not None:
            statuses[item.db.status] += 1
        elif item.record.has_local_file:
            statuses["local_only"] += 1

    by_aa_source_all = _multi_breakdown(joined)

    return {
        "available": True,
        "catalogue": {
            "path": str(catalog.path),
            "records": total,
            "size_bytes": catalog.size_bytes,
            "modified_at": datetime.fromtimestamp(catalog.mtime, tz=UTC).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            ),
        },
        "total": total,
        "have": have,
        "missing": total - have,
        "tracked": tracked,
        "coverage_pct": round(100.0 * have / total, 2) if total else 0.0,
        "local_file_count": sum(1 for item in joined if item.record.has_local_file),
        "db_matched_records": tracked,
        "db_matched_books": len({item.db.id for item in joined if item.db is not None}),
        "by_tier": _breakdown(joined, lambda i: i.record.tier or "unknown"),
        "by_aa_source": _breakdown(joined, lambda i: i.record.source or "unknown"),
        "by_aa_source_all": by_aa_source_all,
        "by_acquisition_source": _counts(acquisition),
        "by_status": _counts(statuses),
        "by_extension": _breakdown(joined, lambda i: i.record.extension or "unknown"),
        "by_content_type": _breakdown(joined, lambda i: i.record.content_type or "unknown"),
        "recent_additions": _recent_additions(joined),
        "filters": {
            "tiers": sorted({i.record.tier for i in joined if i.record.tier}),
            "aa_sources": sorted(
                {s for i in joined for s in i.record.sources}
                | {i.record.source for i in joined if i.record.source}
            ),
            "acquisition_sources": sorted(acquisition),
            "statuses": sorted(statuses),
            "extensions": sorted({i.record.extension for i in joined if i.record.extension}),
        },
    }


def _book_view(item: JoinedRecord) -> dict[str, Any]:
    record, db = item.record, item.db
    return {
        "md5": record.md5,
        "title": record.title,
        "author": record.author,
        "publisher": record.publisher,
        "year": record.year,
        "aa_source": record.source,
        "aa_sources": list(record.sources),
        "content_type": record.content_type,
        "extension": record.extension,
        "filesize": record.filesize,
        "tier": record.tier,
        "has_local_file": record.has_local_file,
        "local_file_name": record.local_file_name,
        "have": item.have,
        "tracked": item.tracked,
        "match_type": item.match_type,
        "acquisition_source": item.acquisition_source,
        "db": (
            {
                "id": db.id,
                "title": db.title,
                "source": db.source,
                "status": db.status,
                "format": db.format,
                "has_file": db.has_file,
                "acquired_at": db.acquired_at,
                "updated_at": db.updated_at,
            }
            if db is not None
            else None
        ),
    }


def bengali_books(
    cfg: Any,
    db_path: Path | str,
    *,
    q: str | None = None,
    tier: str | None = None,
    source: str | None = None,
    acquisition_source: str | None = None,
    status: str | None = None,
    have: str | None = None,
    extension: str | None = None,
    sort: str = "title",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Paginated, filtered catalogue list.

    ``source`` filters the AA source (primary or any of sources[]);
    ``have`` is one of have|missing|tracked|untracked.
    """
    catalog, joined, candidates = _load_joined(cfg, db_path)
    limit = max(1, min(int(limit), 200))
    offset = max(0, int(offset))
    if catalog is None:
        return {
            "available": False,
            "expected_paths": [str(p) for p in candidates],
            "books": [],
            "total": 0,
            "limit": limit,
            "offset": offset,
        }

    needle = normalize_title(q) if q else ""
    raw_q = (q or "").strip().lower()

    def keep(item: JoinedRecord) -> bool:
        record = item.record
        if tier and (record.tier or "unknown") != tier:
            return False
        if source and source != record.source and source not in record.sources:
            return False
        if extension and (record.extension or "unknown") != extension:
            return False
        if acquisition_source and item.acquisition_source != acquisition_source:
            return False
        if status:
            item_status = item.db.status if item.db else (
                "local_only" if record.has_local_file else "missing"
            )
            if item_status != status:
                return False
        if have == "have" and not item.have:
            return False
        if have == "missing" and item.have:
            return False
        if have == "tracked" and not item.tracked:
            return False
        if have == "untracked" and item.tracked:
            return False
        if needle or raw_q:
            if needle and needle in record.search_blob:
                return True
            return bool(raw_q) and raw_q in record.md5
        return True

    filtered = [item for item in joined if keep(item)]

    if sort == "author":
        filtered.sort(key=lambda i: (i.record.author or "￿", i.record.norm_title))
    elif sort == "year_desc":
        filtered.sort(key=lambda i: (-(i.record.year or 0), i.record.norm_title))
    elif sort == "year_asc":
        filtered.sort(key=lambda i: (i.record.year is None, i.record.year or 0, i.record.norm_title))
    elif sort == "size_desc":
        filtered.sort(key=lambda i: (-(i.record.filesize or 0), i.record.norm_title))
    elif sort == "have_first":
        filtered.sort(key=lambda i: (not i.have, i.record.norm_title))
    else:  # title (and any unknown sort value)
        filtered.sort(key=lambda i: (i.record.norm_title, i.record.md5))

    page = filtered[offset : offset + limit]
    return {
        "available": True,
        "books": [_book_view(item) for item in page],
        "total": len(filtered),
        "limit": limit,
        "offset": offset,
    }
