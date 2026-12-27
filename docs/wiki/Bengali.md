# Bangla dashboard

The **Bangla** page (`/bengali`) shows how much of the Bengali book
universe — a catalogue derived from an Anna's Archive dump — you
already hold, and what is still missing. It joins the catalogue
against biblichor's `books` table live on every request, so coverage
moves as the pipeline acquires books.

## The catalogue file (operator data, not in the repo)

The raw catalogue is ~13 MB of JSON and is one operator's derived
index, so it is deliberately **not committed**. The backend reads it
at runtime from, in order:

1. `BENGALI_CATALOG_PATH` (environment), else
2. `bengali.catalog_path` in `config.yaml`, else
3. `<db_dir>/bengali_books.json.gz`, then `<db_dir>/bengali_books.json`
   (in the compose deployment the DB is `/data/library.db`, so the
   catalogue lives on the persistent `data/` volume next to it), then
4. `./data/bengali_books.json[.gz]` for native installs.

Both plain `.json` and gzipped `.json.gz` are accepted. Build the
compact deployable form (~2.6 MB gzipped; `local_file` reduced to a
bare filename so no host paths reach the API) with:

```bash
python3 scripts/build_bengali_catalog.py bengali_books.json \
    -o data/bengali_books.json.gz
```

The parsed catalogue is cached in-process keyed by path + mtime +
size: replacing the file is picked up on the next request, no restart
needed. If no catalogue file exists, the API answers
`available: false` with the expected paths and the page renders a
setup card — installs without a Bengali catalogue are unaffected.

### Catalogue record shape

A JSON list of records:

```json
{
  "md5": "0c3ea0c3af872159130cbbb4e9dbc77b",
  "title": "যাকাত সাওম ই'তেকাফ",
  "author": "আব্দুস শহীদ নাসিম",
  "publisher": null,
  "year": 2017,
  "source": "zlib",
  "sources": ["lgli", "zlib"],
  "content_type": "book_nonfiction",
  "extension": "pdf",
  "filesize": 2224895,
  "tier": "known",
  "local_file": "optional — a copy in the local collection"
}
```

`tier` records how the record was identified as Bengali:
`known` (AA language metadata), `script` (Bengali script in the
title), `author` (known Bengali author, blank language), `translit`
(transliterated title/author). `source` is the primary Anna's Archive
source (`lgrs`, `zlib`, `lgli`, `ia`, `hathi`, …); `sources` lists
every AA source carrying the record.

## How "have" is decided

Each catalogue record is joined to the `books` table by exact `md5`
first, then by normalized title (NFKC, case-folded, Bengali digits
folded to ASCII, punctuation removed — vowel signs and virama are
kept, so distinct titles never collapse onto each other).

A record counts as **have** when any of these holds:

- the catalogue carries a `local_file` for it (a copy in the local
  collection, possibly outside biblichor's DB), or
- the matched DB row has a `file_path`, or
- the matched DB row is `sent` / `kindled` (delivered, even if the
  local file was later pruned).

**Tracked** means a DB row matched at all (queued/failed included).
**Missing** is everything not have. Title joins are per catalogue
*record*: several AA editions of one title all count as have when you
hold one copy. The summary therefore also reports
`db_matched_books` — the distinct DB-row count — next to
`db_matched_records`.

## API

- `GET /api/bengali/summary` — totals, coverage %, breakdowns by
  tier / AA source (primary, plus an overlapping all-sources count) /
  acquisition source (`kindlebangla`, `manual`, …, `local_only`) /
  DB status / extension / content type, recent additions, and the
  filter vocabularies for the table.
- `GET /api/bengali/books` — paginated records joined with the DB.
  Filters: `q` (title/author/publisher/md5), `tier`, `source`
  (AA source, matches `sources[]` membership), `acquisition_source`,
  `status` (DB status, `local_only`, or `missing`), `have`
  (`have` | `missing` | `tracked` | `untracked`), `extension`;
  `sort` (`have_first` | `title` | `author` | `year_desc` |
  `year_asc` | `size_desc`); `limit` (≤200) / `offset`.
  Each book carries `have`, `tracked`, `match_type`
  (`md5` | `title` | `local_file` | `none`), `acquisition_source`,
  and the matched DB row's id/source/status when there is one.
