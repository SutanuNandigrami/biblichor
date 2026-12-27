#!/usr/bin/env python3
"""Build the compact Bengali catalogue file the /bengali dashboard reads.

The raw Anna's Archive-derived list (~13 MB JSON) is operator data and
is not committed to the repo.  This script turns it into the deployable
form: same records, only the fields the dashboard uses, ``local_file``
reduced to a bare filename (no host paths), gzipped (~2.6 MB).

Usage:
    python3 scripts/build_bengali_catalog.py bengali_books.json \
        -o data/bengali_books.json.gz

In the compose deployment ``data/`` on the host is ``/data`` in the
container, next to library.db — exactly where the backend looks by
default.  See docs/wiki/Bengali.md.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from collections import Counter
from pathlib import Path

KEEP = (
    "md5",
    "title",
    "author",
    "publisher",
    "year",
    "source",
    "sources",
    "content_type",
    "extension",
    "filesize",
    "tier",
)


def compact(records: list[dict]) -> list[dict]:
    out = []
    for raw in records:
        record = {key: raw.get(key) for key in KEEP}
        local = raw.get("local_file") or raw.get("local_file_name")
        if local:
            record["local_file"] = Path(str(local)).name
        out.append(record)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="raw bengali_books.json")
    parser.add_argument(
        "-o",
        "--output",
        default="data/bengali_books.json.gz",
        help="output path (.json.gz for gzipped, .json for plain)",
    )
    args = parser.parse_args(argv)

    raw = json.loads(Path(args.input).read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        raw = raw.get("books") or raw.get("records") or []
    if not isinstance(raw, list) or not raw:
        print(f"error: {args.input} does not contain a non-empty record list", file=sys.stderr)
        return 1

    records = compact(raw)
    payload = json.dumps(records, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.suffix == ".gz":
        # mtime=0: byte-identical output for identical input.
        output.write_bytes(gzip.compress(payload, compresslevel=9, mtime=0))
    else:
        output.write_bytes(payload)

    tiers = Counter(r.get("tier") for r in records)
    local = sum(1 for r in records if r.get("local_file"))
    print(
        f"wrote {output}: {len(records)} records, {output.stat().st_size} bytes, "
        f"local_file={local}, tiers={dict(tiers)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
