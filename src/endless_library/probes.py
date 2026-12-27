"""Health probes. Mostly HTTP HEAD with timing + status."""

from __future__ import annotations

import logging
import socket
import time
from dataclasses import dataclass

import httpx

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ProbeResult:
    url: str
    ok: bool
    status: int | None
    latency_ms: int | None
    error: str | None = None


def _is_cf_walled_host(url: str) -> bool:
    """True if the host needs FlareSolverr — vanilla httpx will see 403."""
    return "welib.org" in url


def probe_http(url: str, *, timeout: float = 8.0) -> ProbeResult:
    """HEAD probe with timing. Falls back to GET if the server rejects HEAD.

    Refuses to fetch URLs that resolve to private/loopback/link-local
    addresses so a malicious DB row (or a typo) can\'t turn the probe
    into an SSRF tool.
    """
    from endless_library.url_safety import UnsafeUrlError, assert_safe_url

    try:
        assert_safe_url(url)
    except UnsafeUrlError as e:
        return ProbeResult(
            url=url,
            ok=False,
            status=None,
            latency_ms=0,
            error=f"refused unsafe URL: {e}",
        )
    """HEAD probe with timing. Falls back to GET if the server rejects HEAD."""
    if _is_cf_walled_host(url):
        return _probe_via_flaresolverr(url, timeout=timeout)
    t0 = time.monotonic()
    try:
        with httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": "endless-library-probe/0.1"},
        ) as c:
            r = c.head(url)
            if r.status_code in (405, 501):
                # Server doesn't support HEAD; try a tiny GET with Range header
                r = c.get(url, headers={"Range": "bytes=0-512"})
            ms = int((time.monotonic() - t0) * 1000)
            return ProbeResult(url=url, ok=r.status_code < 400, status=r.status_code, latency_ms=ms)
    except httpx.HTTPError as e:
        ms = int((time.monotonic() - t0) * 1000)
        return ProbeResult(
            url=url, ok=False, status=None, latency_ms=ms, error=f"{type(e).__name__}: {e}"
        )
    except Exception as e:
        ms = int((time.monotonic() - t0) * 1000)
        return ProbeResult(
            url=url, ok=False, status=None, latency_ms=ms, error=f"{type(e).__name__}: {e}"
        )


def probe_tcp(host: str, port: int, *, timeout: float = 5.0) -> ProbeResult:
    """Plain TCP connect, used for SMTP and other non-HTTP ports."""
    t0 = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            ms = int((time.monotonic() - t0) * 1000)
            return ProbeResult(url=f"{host}:{port}", ok=True, status=200, latency_ms=ms)
    except Exception as e:
        ms = int((time.monotonic() - t0) * 1000)
        return ProbeResult(
            url=f"{host}:{port}",
            ok=False,
            status=None,
            latency_ms=ms,
            error=f"{type(e).__name__}: {e}",
        )


def _probe_via_flaresolverr(url: str, *, timeout: float) -> ProbeResult:
    """Probe a CF-walled mirror through FlareSolverr so we don't false-positive
    on a 403 that's just Cloudflare's anti-bot wall. If FS itself is
    unreachable, return a 0-status result with 'flaresolverr unavailable' so
    the user can fix the upstream rather than thinking welib is dead.
    """
    import os
    import time as _time

    from endless_library.flaresolverr import FlareSolverr, FlareSolverrError

    started = _time.monotonic()
    fs_url = os.environ.get("FLARESOLVERR_URL") or "http://flaresolverr:8191/v1"
    fs = FlareSolverr(fs_url, max_timeout_ms=int(timeout * 1000))
    try:
        r = fs.get(url)
    except FlareSolverrError as e:
        ms = int((_time.monotonic() - started) * 1000)
        return ProbeResult(
            url=url,
            ok=False,
            status=None,
            latency_ms=ms,
            error=f"flaresolverr unavailable: {e}",
        )
    except Exception as e:
        ms = int((_time.monotonic() - started) * 1000)
        return ProbeResult(
            url=url,
            ok=False,
            status=None,
            latency_ms=ms,
            error=f"probe-via-FS crashed: {e}",
        )
    ms = int((_time.monotonic() - started) * 1000)
    code = int(r.status_code or 0)
    return ProbeResult(url=url, ok=code < 400, status=code, latency_ms=ms)


