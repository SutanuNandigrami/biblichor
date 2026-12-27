Brainstorm Welib scraping methodology for biblichor (self-hosted book app on Oracle ARM server, Docker, FlareSolverr + Patchright available, home-IP exit node via phone available but intermittent).

Verified facts 27 Dec 2026:
- welib.org 403, welib.st 403, welib.gl homepage 200 but /search, /md5/<md5>, /slow_download all 302 to /verify_captcha (133KB captcha page). FlareSolverr does NOT solve it (lands on captcha page, status ok).
- Reddit r/DataHoarder: welib.gl "worked fine" for a human browser; another user says site not updated since just after 2024, millions of books missing vs Anna's Archive.
- Existing scraper: FlareSolverr search on welib.org, then IPFS gateway URLs / slow_download polling / CDN URLs (welib-premium.org, welib-public.org) from md5 page; optional auth cookie fast-download.
- We have local Anna's Archive metadata index (63.6M records, MD5s) so search could be local; only download resolution needs Welib.
- Anna's Archive dead Dec 2026. LibGen sites timeout. KindleBangla + Archive.org scrapers work.

Use ONLY file reading if needed (src/endless_library/scrapers/welib_curl.py). No shell. No edits. Return response text:
1. Ranked methodologies to get past /verify_captcha sustainably (persistent browser profile + human-solved cookie reuse, Patchright stealth, cf-bypass, session cookie farming, captcha solver services, residential egress, etc.) with pros/cons/failure modes
2. Invent: novel approaches (local-index-first MD5 resolution, IPFS CID derivation, CDN URL pattern prediction, mirror/domain rotation discovery, ATor torrent fallback by MD5)
3. Recommended architecture for biblichor + fallback ladder
4. What to test first, cheapest experiment order
Be concrete, no generic advice.
