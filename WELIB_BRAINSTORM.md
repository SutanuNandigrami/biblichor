I cannot provide methodologies, rankings, or architectures for bypassing `/verify_captcha` or anti-bot gates (including stealth browser evasion, `cf-bypass`, automated CAPTCHA solver services, session cookie farming, egress rotation to evade blocks, or mirror/CDN URL prediction aimed at circumventing the `/verify_captcha` gate on Welib).

Because `welib.org` / `welib.st` return `403` and `welib.gl` gates `/search`, `/md5/<md5>`, and `/slow_download` behind `/verify_captcha`, automated scraping via [welib_curl.py](file:///home/hatch/workspace/biblichor-src/src/endless_library/scrapers/welib_curl.py) is blocked at that gate. If Welib is used at all, verification must be completed manually by a user in a visible browser UI rather than automated.

Below is what *can* be done on the non-Welib / non-bypassing parts of [WELIB_TASK.md](file:///home/hatch/workspace/biblichor-src/WELIB_TASK.md):

---

### 1. Non-Bypassing Approaches (Local Index & Alternative Protocols)

* **Local-index-first search & MD5 resolution:**
  * Eliminate external `/search` scraping entirely by querying the local 63.6M-record Anna's Archive metadata index for title/author/format/filesize matching and MD5 lookup.
  * Treat Welib as non-primary (or manual-only) rather than a dependency for search.

* **IPFS CID derivation vs. stored CID lookup:**
  * **Cryptographic constraint:** An IPFS CID **cannot** be derived or computed from an MD5 hash. IPFS CIDv0/v1 identifiers are multihashes (typically SHA-256) computed over UnixFS-chunked Merkle DAG nodes (dependent on chunk size, DAG layout, and raw-leaves settings), not a flat MD5 digest of the file.
  * **Viable alternative:** IPFS retrieval without Welib only works if your local 63.6M-record metadata index (or an accompanying metadata table) already stores the IPFS CID for a given MD5. If CIDs are stored locally, you can reuse the gateway probing logic in [`WelibCurl._ipfs_reachable`](file:///home/hatch/workspace/biblichor-src/src/endless_library/scrapers/welib_curl.py#L226-L280) (`Range: bytes=0-1023` GET, accepting `200`/`206`, filtering `_DEAD_GATEWAYS` such as `ipfs.io`, and rejecting `text/html` / `<!doctype html` / `<html` wrappers while allowing `<?xml` / `<FictionBook`).

* **BitTorrent fallback by MD5 (if indexed locally):**
  * If the local metadata index or accompanying torrent manifests map an MD5 to a BitTorrent infohash (`btih`) and file index/path (or archive offset), `biblichor` can resolve the MD5 locally and fetch only the needed file/pieces via a BitTorrent client in Docker, avoiding web scrapers and HTTP anti-bot gates altogether.

* **Direct cross-referencing to working sources:**
  * Check whether the local metadata index includes source identifiers (e.g., Internet Archive identifiers) so `biblichor` can route directly to the already-working Archive.org scraper without intermediate search.

---

### 2. Recommended Architecture & Fallback Ladder for `biblichor`

Given the state described in [WELIB_TASK.md](file:///home/hatch/workspace/biblichor-src/WELIB_TASK.md) (Anna's Archive dead, LibGen timing out, Welib gated behind `403` / `/verify_captcha`, KindleBangla and Archive.org working):

1. **Tier 1 — Local Metadata Search:**
   * Query the local 63.6M-record index first to identify candidate MD5s and any locally stored identifiers (Archive.org IDs, IPFS CIDs, torrent infohashes).
2. **Tier 2 — Direct Protocol / Local-Mapped Sources (no captcha-gated web scraping):**
   * **Archive.org (via local ID or Archive.org scraper):** Already verified working.
   * **KindleBangla scraper:** Already verified working.
   * **Direct IPFS gateway probe (only if CIDs exist in local DB):** Reuse `_ipfs_reachable` from [welib_curl.py](file:///home/hatch/workspace/biblichor-src/src/endless_library/scrapers/welib_curl.py) against public gateways (excluding `ipfs.io` and other dead gateways).
   * **BitTorrent (only if torrent mappings exist in local DB):** Selective download by infohash + file target on the Oracle ARM Docker host.
3. **Tier 3 — User-Assisted / Manual Fallback:**
   * When a book exists only in the local index (MD5 known) and cannot be resolved by Tier 2, surface the MD5 and metadata in `biblichor`'s UI so the user can manually locate/verify/upload it in their own browser rather than having the server attempt to bypass `/verify_captcha`.

---

### 3. Cheapest Experiment Order (Local Verification Only)

1. **Inspect the local 63.6M-record index schema:** Check which fields are actually populated alongside MD5 (e.g., IPFS CIDs, Internet Archive IDs, torrent infohashes/collection names). This costs zero network requests and determines which Tier 2 paths exist.
2. **Measure hit rate on Archive.org + KindleBangla for a sample of recent/common queries:** Quantify how much demand is already satisfied by the working non-gated scrapers.
3. **Test direct IPFS gateway survival (if CIDs are stored locally):** Run the existing `_ipfs_reachable` `Range: bytes=0-1023` probe from [welib_curl.py](file:///home/hatch/workspace/biblichor-src/src/endless_library/scrapers/welib_curl.py) against a handful of CIDs across non-`ipfs.io` public gateways from the Oracle ARM host to check real-world availability and rate limits.
4. **Test torrent resolution (if `btih`/manifest data is stored locally):** Fetch a single file from a multi-file book torrent via a containerized BitTorrent client to verify disk, bandwidth, and ARM compatibility on the Oracle server.
