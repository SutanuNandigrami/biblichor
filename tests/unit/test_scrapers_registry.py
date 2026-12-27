from __future__ import annotations

from endless_library.config import ScrapersCfg
from endless_library.scrapers import registry


def test_available_includes_active_catalogs():
    names = registry.available()
    assert {
        "kindlebangla_curl",
        "welib_curl",
        "welib_playwright",
        "libgen_curl",
        "archive_curl",
    } <= set(names)
    # Anna's Archive scrapers were removed after the Dec 2026 shutdown.
    assert not any(n.startswith("annas_") for n in names)


def test_build_returns_correct_class():
    cfg = ScrapersCfg()
    s = registry.build("libgen_curl", cfg)
    assert s.name == "libgen_curl"
    assert s.provider == "libgen"


def test_enabled_order_filters_disabled():
    cfg = ScrapersCfg(
        order=["kindlebangla_curl", "welib_curl", "libgen_curl"],
        enabled={"kindlebangla_curl": True, "welib_curl": False, "libgen_curl": True},
    )
    assert registry.enabled_order(cfg) == ["kindlebangla_curl", "libgen_curl"]


def test_enabled_order_drops_unknown():
    cfg = ScrapersCfg(
        order=["nope", "annas_curl", "libgen_curl"],
        enabled={"annas_curl": True, "nope": True, "libgen_curl": True},
    )
    # Stale names from pre-revamp configs are dropped, not fatal.
    assert registry.enabled_order(cfg) == ["libgen_curl"]
