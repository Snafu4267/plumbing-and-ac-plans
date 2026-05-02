"""Unit tests for SerpAPI Google Maps discovery (mocked HTTP)."""

from __future__ import annotations

import pytest

import os

import owner_operator_leads.discovery as discovery_mod

from owner_operator_leads.discovery import (
    DiscoveredPlace,
    DiscoveryError,
    _parse_local_results,
    search_google_maps,
    search_google_maps_paginated,
)


def test_serpapi_key_from_dotenv_text():
    text = '# comment\nSERPAPI_API_KEY="abc123xyz"\n'
    assert discovery_mod._serpapi_key_from_dotenv_text(text) == "abc123xyz"


def test_maybe_load_dotenv_sets_env(tmp_path, monkeypatch):
    monkeypatch.delenv("SERPAPI_API_KEY", raising=False)
    discovery_mod._DOTENV_LOAD_ATTEMPTED = False
    (tmp_path / ".env").write_text("SERPAPI_API_KEY=myfilekey\n")
    discovery_mod._maybe_load_dotenv(project_root=tmp_path)
    assert os.environ.get("SERPAPI_API_KEY") == "myfilekey"


def _sample_payload() -> dict:
    return {
        "search_metadata": {"status": "Success"},
        "local_results": [
            {
                "title": "Test Plumbing",
                "place_id": "ChIJ123",
                "address": "1 Main St, Conroe, TX",
                "phone": "(936) 555-0100",
                "website": "https://example.com",
                "gps_coordinates": {"latitude": 30.31, "longitude": -95.45},
                "reviews": 42,
                "rating": 4.8,
                "types": ["Plumber", "HVAC contractor"],
            }
        ],
    }


def test_parse_local_results_maps_fields():
    rows = _parse_local_results(_sample_payload())
    assert len(rows) == 1
    p = rows[0]
    assert p.title == "Test Plumbing"
    assert p.place_id == "ChIJ123"
    assert p.phone == "(936) 555-0100"
    assert p.website == "https://example.com"
    assert p.review_count == 42
    assert p.rating == 4.8
    assert p.business_types == ("Plumber", "HVAC contractor")
    assert p.google_maps_url and "query_place_id=ChIJ123" in p.google_maps_url


def test_parse_empty_local_results():
    assert _parse_local_results({"local_results": None}) == []
    assert _parse_local_results({}) == []


def test_search_raises_on_error_field():
    def fetch(_url: str) -> dict:
        return {"error": "Invalid API key"}

    with pytest.raises(DiscoveryError, match="Invalid API key"):
        search_google_maps("plumber TX", api_key="k", fetch_json=fetch)


def test_search_raises_on_bad_status():
    def fetch(_url: str) -> dict:
        return {"search_metadata": {"status": "Error", "error": "Blocked"}}

    with pytest.raises(DiscoveryError, match="SerpAPI"):
        search_google_maps("q", api_key="k", fetch_json=fetch)


def test_search_success_uses_fetch():
    calls: list[str] = []

    def fetch(url: str) -> dict:
        calls.append(url)
        return _sample_payload()

    rows = search_google_maps("plumber Conroe TX", api_key="secret", fetch_json=fetch)
    assert len(rows) == 1
    assert len(calls) == 1
    assert "api_key=secret" in calls[0]
    assert "engine=google_maps" in calls[0]


def test_pagination_merges_and_dedupes():
    # Pagination only continues when the prior page had 20 rows (Maps behavior).
    page1 = {
        "search_metadata": {"status": "Success"},
        "local_results": [
            {"title": f"Biz{n}", "place_id": f"P{n}", "types": []} for n in range(1, 21)
        ],
    }
    page2 = {
        "search_metadata": {"status": "Success"},
        "local_results": [
            {"title": "Biz1 again", "place_id": "P1", "types": []},
            {"title": "Biz21", "place_id": "P21", "types": []},
        ],
    }
    responses = [page1, page2]
    idx = {"i": 0}
    urls: list[str] = []

    def fetch(url: str) -> dict:
        urls.append(url)
        i = idx["i"]
        idx["i"] += 1
        return responses[i]

    out = search_google_maps_paginated(
        "q",
        api_key="k",
        max_results=50,
        max_pages=2,
        fetch_json=fetch,
    )
    assert len(urls) == 2
    assert "start=20" in urls[1]
    assert len(out) == 21
    assert {p.place_id for p in out} == {f"P{n}" for n in range(1, 22)}


def test_pagination_short_page_stops():
    single = {
        "search_metadata": {"status": "Success"},
        "local_results": [
            {"title": "Only", "place_id": "X", "types": []},
        ],
    }

    calls = []

    def fetch(url: str) -> dict:
        calls.append(url)
        return single

    out = search_google_maps_paginated(
        "q",
        api_key="k",
        max_results=60,
        max_pages=5,
        fetch_json=fetch,
    )
    assert len(out) == 1
    assert len(calls) == 1


def test_max_pages_stops_at_one_when_configured():
    pages = [{"search_metadata": {"status": "Success"}, "local_results": [{"title": f"B{n}", "place_id": str(n), "types": []} for n in range(20)]}]

    calls: list[int] = []

    def fetch(_url: str) -> dict:
        calls.append(1)
        return pages[0]

    out = search_google_maps_paginated(
        "q",
        api_key="k",
        max_results=100,
        max_pages=1,
        fetch_json=fetch,
    )
    assert len(calls) == 1
    assert len(out) == 20


def test_disk_cache_second_call_skips_fetch(tmp_path):
    calls: list[int] = []

    def fetch(_url: str) -> dict:
        calls.append(1)
        return _sample_payload()

    cache = tmp_path / "c"
    u1: dict[str, int] = {}
    r1 = search_google_maps(
        "plumber TX",
        api_key="k",
        fetch_json=fetch,
        cache_dir=cache,
        usage=u1,
    )
    assert u1["serpapi_searches"] == 1
    assert len(calls) == 1

    def boom(_url: str) -> dict:
        raise AssertionError("network should not run when cache hits")

    u2: dict[str, int] = {}
    r2 = search_google_maps(
        "plumber TX",
        api_key="k",
        fetch_json=boom,
        cache_dir=cache,
        usage=u2,
    )
    assert u2.get("cache_hits") == 1
    assert len(calls) == 1
    assert r1[0].title == r2[0].title


def test_discovered_place_serialization_roundtrip_dataclass_ok():
    p = DiscoveredPlace(
        title="T",
        place_id=None,
        address=None,
        phone=None,
        website=None,
        gps_lat=None,
        gps_lon=None,
        review_count=None,
        rating=None,
        business_types=(),
        google_maps_url=None,
    )
    d = p.to_serializable_dict()
    assert d["title"] == "T"
    assert d["place_id"] is None
