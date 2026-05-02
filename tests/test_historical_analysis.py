from __future__ import annotations

import json
from pathlib import Path

from owner_operator_leads import historical_analysis as hist


def test_canonical_url_strips_query():
    u = hist.canonical_url_for_archive(
        "https://WWW.Example.COM/path?utm_source=X&fb=1#frag",
    )
    assert u == "https://www.example.com/path"


def test_timestamp_to_iso():
    assert hist._wayback_timestamp_to_iso("20180315143022") == "2018-03-15T14:30:22+00:00"


def test_analyze_url_wayback_mocked(monkeypatch):
    def fake_fetch(url: str):
        if "/wayback/available" in url:
            return (
                {
                    "archived_snapshots": {
                        "closest": {
                            "available": True,
                            "timestamp": "20190302120000",
                            "url": "https://web.archive.org/web/20190302120000/https://ex/",
                        },
                    },
                },
                None,
            )
        if "/cdx/search/" in url:
            return (
                [["timestamp", "digest"], ["20200201120000", "d1"], ["20240201120000", "d2"]],
                None,
            )
        return None, "unknown url"

    out = hist.analyze_url_wayback(
        "https://example.invalid/site/?utm=z",
        cdx_digest_cap=50,
        fetch_json=fake_fetch,
        cache_dir=None,
        use_cache=False,
    )
    assert out["canonical_url_for_archive"] == "https://example.invalid/site"
    assert out["closest_snapshot_timestamp_iso"].startswith("2019-03-02")
    assert out["cdx_distinct_snapshots"] == 2


def test_run_historical_respects_max_sites(tmp_path):
    inp = tmp_path / "phase2_like.json"
    inp.write_text(
        json.dumps(
            {
                "meta": {},
                "places": [
                    {"website": "https://a.example", "title": "A"},
                    {"website": "https://b.example", "title": "B"},
                    {"title": "C"},
                ],
            },
        ),
        encoding="utf-8",
    )
    fetched: list[str] = []

    def fake_fetch(url: str):
        fetched.append(url)
        if "/available" in url:
            return {"archived_snapshots": {"closest": {}}}, None
        return [["timestamp"], []], None

    out_json = tmp_path / "phase3.json"
    hist.run_historical_on_file(
        inp,
        output_path=out_json,
        delay_sec=0.0,
        max_sites=1,
        cdx_cap=50,
        cache_dir=None,
        use_cache=False,
        fetch_json=fake_fetch,
    )

    payload = json.loads(out_json.read_text(encoding="utf-8"))
    assert payload["places"][1]["historical_analysis"].get("skipped") == "max_sites_cap"
    assert payload["places"][2]["historical_analysis"].get("skipped") == "no_website"
    assert sum(1 for u in fetched if "/wayback/available" in u) == 1
    assert sum(1 for u in fetched if "/cdx/search/" in u) == 1
