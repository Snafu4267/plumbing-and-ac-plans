"""Default word-count threshold behaves on sufficiently long fixture HTML."""

from __future__ import annotations

from pathlib import Path

from owner_operator_leads.website_analysis import analyze_visible_text, html_to_text

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def test_long_fixture_meets_default_soft_threshold():
    page = (FIXTURES / "sample_owner_site.html").read_bytes()
    text = html_to_text(page)
    sig = analyze_visible_text(text, review_count=None)  # default min_words 120
    assert sig.s1_owner_visible is True
    assert sig.s5_residential is True
