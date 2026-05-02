from __future__ import annotations

import json
from pathlib import Path

from owner_operator_leads.scoring_engine import (
    ENGINE_VERSION,
    SIGNAL_KEYS,
    compute_rubric_scoring,
    run_score_on_file,
)


def _all_signals(**overrides):
    base = {
        "s1_owner_visible": 0,
        "s2_crew_small": 0,
        "s3_local_service_area": 0,
        "s4_emergency_after_hours": 0,
        "s5_residential": 0,
        "s6_personal_tone": 0,
        "s7_direct_phone": 0,
        "s8_no_enterprise_software_lang": 0,
        "s9_no_franchise": 0,
        "s10_google_reviews_20plus": 0,
    }
    base.update(overrides)
    return base


def test_compute_null_heuristics_become_zero_and_no_listing_s10():
    raw = _all_signals(s1_owner_visible=None, s2_crew_small=1)
    place = {"website_analysis": {"signals": raw}, "review_count": 99}
    # s10 heuristic present as 0, not listing-driven
    r = compute_rubric_scoring(place, derive_s10_from_reviews=False)
    assert r["signals"]["s1_owner_visible"] == 0
    assert r["signals"]["s2_crew_small"] == 1
    assert r["score_total"] == 1
    assert "s1_owner_visible" in r["engine_meta"]["null_signals_heuristic_unknown"]
    assert not r["engine_meta"]["used_listing_review_count_for_s10_when_null"]


def test_s10_from_review_count_when_heuristic_null():
    raw = _all_signals(s10_google_reviews_20plus=None)
    place_hi = {"website_analysis": {"signals": raw}, "review_count": 25}
    r_hi = compute_rubric_scoring(place_hi, derive_s10_from_reviews=True)
    assert r_hi["signals"]["s10_google_reviews_20plus"] == 1
    assert r_hi["engine_meta"]["used_listing_review_count_for_s10_when_null"]

    place_lo = {"website_analysis": {"signals": raw.copy()}, "review_count": 19}
    r_lo = compute_rubric_scoring(place_lo, derive_s10_from_reviews=True)
    assert r_lo["signals"]["s10_google_reviews_20plus"] == 0

    place_no_derive = {"website_analysis": {"signals": raw.copy()}, "review_count": 999}
    r_nd = compute_rubric_scoring(place_no_derive, derive_s10_from_reviews=False)
    assert r_nd["signals"]["s10_google_reviews_20plus"] == 0


def test_compute_clamps_nonbinary_to_zero_coerces_truthy_strings():
    place = {"website_analysis": {"signals": {"s1_owner_visible": 2, "s2_crew_small": "1"}}}
    r = compute_rubric_scoring(place, derive_s10_from_reviews=False)
    for k in SIGNAL_KEYS:
        assert r["signals"][k] in (0, 1)
    assert r["signals"]["s1_owner_visible"] == 0
    assert r["signals"]["s2_crew_small"] == 1


def test_run_score_on_file_writes_phase4_meta(tmp_path: Path):
    inp = tmp_path / "in.json"
    inp.write_text(
        json.dumps(
            {
                "meta": {"query": "q"},
                "places": [{"title": "A", "website_analysis": {"signals": _all_signals()}}, {"title": "B"}],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    out = tmp_path / "phase4.json"
    rec = run_score_on_file(inp, output_path=out, derive_s10=True)

    blob = json.loads(out.read_text(encoding="utf-8"))
    assert blob["meta"]["phase"] == 4
    assert blob["meta"]["scoring_engine"] == ENGINE_VERSION
    assert blob["places"][0]["rubric_scoring"]["score_total"] == 0

    assert rec["meta"]["phase"] == 4
    assert len(rec["places"]) == 2
    assert "rubric_scoring" in rec["places"][1]
