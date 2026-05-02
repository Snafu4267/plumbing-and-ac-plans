"""Phase 2 website analysis tests (offline; no outbound HTTP)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from owner_operator_leads import website_analysis as wa

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def test_assert_fetchable_rejects_localhost():
    with pytest.raises(wa.WebsiteAnalysisError):
        wa.assert_fetchable_url("http://localhost/foo")


def test_assert_fetchable_rejects_file_scheme():
    with pytest.raises(wa.WebsiteAnalysisError):
        wa.assert_fetchable_url("file:///etc/passwd")


def test_html_to_text_skips_script():
    html = b"<html><body><script>bad()</script><p>Hello world</p></body></html>"
    assert "bad" not in wa.html_to_text(html)
    assert "Hello world" in wa.html_to_text(html)


def test_analyze_fixture_owner_signals():
    page = (FIXTURES / "sample_owner_site.html").read_bytes()
    text = wa.html_to_text(page)
    sig = wa.analyze_visible_text(
        text,
        listing_phone=None,
        review_count=42,
        min_words_for_soft_signals=20,
    )
    assert sig.s1_owner_visible is True
    assert sig.s4_emergency_after_hours is True
    assert sig.s5_residential is True
    assert sig.s9_no_franchise is True
    assert sig.s8_no_enterprise_software_lang is True
    assert sig.s10_google_reviews_20plus is True
    assert sig.as_csv_dict()["s10_google_reviews_20plus"] == 1


def test_analyze_fixture_franchise_and_tool_negative():
    page = (FIXTURES / "sample_franchise_servicetitan.html").read_bytes()
    text = wa.html_to_text(page)
    sig = wa.analyze_visible_text(text, min_words_for_soft_signals=15)
    assert sig.s9_no_franchise is False
    assert sig.s8_no_enterprise_software_lang is False
    assert sig.s7_direct_phone is False


def test_fetch_visible_text_uses_disk_cache(tmp_path, monkeypatch):
    url = "https://example.invalid/plumber/"
    monkeypatch.setattr(wa, "assert_fetchable_url", lambda _u: url)

    def fetch(_u: str):
        return b"<html><body><p>Hola emergency residential</p></body></html>", None

    cdir = tmp_path / "wc"
    u: dict[str, int] = {}
    t1, _, e1 = wa.fetch_visible_text(url, fetch=fetch, cache_dir=cdir, usage=u)
    assert e1 is None
    assert u["html_fetches"] == 1

    def boom(_u: str):
        raise AssertionError("should use cache")

    u2: dict[str, int] = {}
    t2, _, e2 = wa.fetch_visible_text(url, fetch=boom, cache_dir=cdir, usage=u2)
    assert t1 == t2 and e2 is None
    assert u2.get("html_cache_hits") == 1


def test_run_analyze_file_respects_max_sites(tmp_path):
    inp = tmp_path / "disc.json"
    inp.write_text(
        json.dumps(
            {
                "meta": {},
                "places": [
                    {"title": "A", "website": "https://a.invalid", "phone": "", "review_count": 5},
                    {"title": "B", "website": "https://b.invalid", "phone": "", "review_count": 5},
                    {"title": "C", "website": "", "phone": "", "review_count": 5},
                ],
            }
        ),
        encoding="utf-8",
    )
    fetched: list[str] = []

    def fake_fetch(url: str):
        fetched.append(url)
        return (FIXTURES / "sample_owner_site.html").read_bytes(), None

    out_path = tmp_path / "out.json"
    wa.run_analyze_file(
        inp,
        output_path=out_path,
        delay_sec=0.0,
        max_sites=1,
        html_cache_dir=None,
        use_html_cache=False,
        fetch=fake_fetch,
    )
    assert len(fetched) == 1
    out_data = json.loads(out_path.read_text(encoding="utf-8"))
    assert out_data["places"][1]["website_analysis"].get("skipped") == "max_sites_cap"
    assert out_data["places"][2]["website_analysis"]["fetch_error"] == "no_website"
