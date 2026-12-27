# Bengali book acquisition plan (27 Dec 2026)

Target list: 35,724 Bengali records (AA Feb-2026 index + script/author/
transliteration tiers), 507.8 GB total. Have: 1,381 (3.87%).
Missing: 34,343. KindleBangla exhausted: 1,241/1,242 on disk
(1 upstream-deleted). All new downloads land on Google Drive
(`BanglaBooks/` via rclone mount, biblichor `general.download_dir=
/drive-books`, BookOrbit reads `/books-bangla`). Drive free: 3.9 TiB —
the whole 507.8 GB list fits ~7x over; storage is not the constraint,
source access and rate limits are.

## Source buckets (exclusive, phase order; sums to 35,724)

| Bucket | Records | Size | Route |
|---|---|---|---|
| IA-first | 488 | 5.7 GB | archive.org direct |
| Zlib-next | 21,420 | 255.7 GB | Z-Library mirror, account limits |
| LibGen-only | 12,867 | 242.6 GB | no web route today → torrent last |
| Other (hathi/upload/etc.) | 949 | 3.8 GB | mixed, mostly rights-restricted |

Exploded (overlap) counts for reference: lgli 31,371 · zlib 21,472 ·
lgrs 20,242 · nexusstc 10,686 · ia 488 · hathi 476 · upload 569.
Have-by-source today: zlib 916 · lgrs 458 · ia 3 (overlap, sums >1,381
with kindlebangla/local/manual acquisition).

## Phases

### Phase 1 — Internet Archive (488, 5.7 GB) — start now
Direct download by IA identifier from the index; no account, polite
rate (2 concurrent, checkpointed manifest MD5→status). ~485 new
(3 already have). At even 5 MB/s this is <1 day. Script:
deterministic, resumable, writes to Drive mount, registers in
Biblichor DB + /bengali coverage updates automatically.

### Phase 2 — Z-Library mirror (21,420 gross, 255.7 GB)
Mirror `fuckfbi.ru` reachable via botcheck route; bulk needs an
account and respects its daily download limit (free tier ~10/day is
useless — 21k books = 6 years; premium limits are the real lever,
decision needed). Realistic: prioritise by tier (known 31,190 first),
fiction/nonfiction mix, smallest-first to maximise count early.
Checkpointed queue, jittered pace, stop-on-warning. Even at
100/day this phase is ~7 months — treat as background drip, not a
sprint. Welib (captcha-blocked, frozen 2024 snapshot) and LibGen
(site down from server + home IP) are re-checked monthly; if either
returns, it slots in here ahead of torrent.

### Phase 3 — Torrent, LAST (LibGen-only 12,867, 242.6 GB + any Zlib remainder)
Per Sutanu's ruling torrent is the last option. Route: Swarmholler
(on claude-1, 11.86M-record index) piece-downloads single books from
AA/LibGen collection torrents with hash verification; thelastshelf
as alternative. Test one Bengali book end-to-end before committing.
Swarm health varies (ATor: many AA torrents dead/critical) — expect
partial yield, prioritise healthy swarms. Downloads land on Drive
mount like everything else; seeding, if any, from local disk only.

### Phase 4 — Other (949, 3.8 GB)
HathiTrust 476 is rights-restricted (no lawful bulk route); upload/
nexusstc-only remainder picked up opportunistically via Phase 3
torrents where the same MD5 exists.

## Mechanics (all phases)
- One deterministic checkpointed script per phase: manifest
  (MD5, source, status, bytes, path), resumable, idempotent,
  rate-limited; no agent in the loop.
- Every landed file: MD5 verify vs index, register in Biblichor,
  visible in BookOrbit via /books-bangla, counted on /bengali.
- Monitor: daily summary (landed/failed/remaining per phase);
  failures classified (gone / rate-limited / corrupt), retries
  capped, dead MD5s marked permanent after 3 attempts.
- Coverage math stays honest: denominator 35,724 until the list
  itself is revised (score 5–10 translit "maybe" tier ~5,200 not
  yet added — Sutanu's call).
