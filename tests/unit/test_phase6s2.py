"""LibGen mirror ladder tests (formerly Phase 6s.2; the IPFS/Wayback/
Anna's parts were removed with the Anna's Archive chain)."""

from __future__ import annotations


def test_libgen_mirror_ladder_li_is_first():
    """Most-stable May 2026 is .li; it must be the primary attempt."""
    from endless_library.scrapers.libgen_curl import LIBGEN_MIRRORS

    assert "libgen.li" in LIBGEN_MIRRORS[0]


def test_libgen_mirror_ladder_has_2026_promoted_mirrors():
    from endless_library.scrapers.libgen_curl import LIBGEN_MIRRORS

    joined = " ".join(LIBGEN_MIRRORS)
    for current in ("libgen.la", "libgen.gl", "libgen.bz", "libgen.vg"):
        assert current in joined, f"{current} should be a primary 2026 mirror"


def test_libgen_mirror_ladder_does_not_include_seized_st():
    from endless_library.scrapers.libgen_curl import LIBGEN_MIRRORS

    joined = " ".join(LIBGEN_MIRRORS)
    assert "libgen.st" not in joined, "libgen.st was seized 2024-12; remove"
