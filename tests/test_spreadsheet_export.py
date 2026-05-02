from __future__ import annotations

import csv
import json
from pathlib import Path

from owner_operator_leads.scoring_engine import compute_rubric_scoring
from owner_operator_leads.spreadsheet_export import (
    EXTRA_HEADERS,
    PHASE3_HEADERS,
    PILOT_HEADERS,
    SIGNAL_KEYS,
    build_export_digest,
    json_to_csv_rows,
    pilot_table_headers,
    write_export_summary_json,
    write_pilot_csv,
    write_pilot_xlsx,
)


def test_flatten_prefers_rubric_scoring():
    raw_sig = {
        "s1_owner_visible": None,
        "s2_crew_small": 1,
        "s3_local_service_area": None,
        "s4_emergency_after_hours": 0,
        "s5_residential": None,
        "s6_personal_tone": 0,
        "s7_direct_phone": 1,
        "s8_no_enterprise_software_lang": 1,
        "s9_no_franchise": 1,
        "s10_google_reviews_20plus": None,
    }
    place = {
        "title": "R Co",
        "review_count": 30,
        "website_analysis": {
            "signals": raw_sig,
            "hints": ["x"],
            "text_word_count": 10,
        },
    }
    scoring = compute_rubric_scoring(place, derive_s10_from_reviews=True)
    rec = {"meta": {"town": "conroe", "query": "p"}, "places": [{**place, "rubric_scoring": scoring}]}
    rows = json_to_csv_rows(rec)
    r = rows[0]
    assert r["s1_owner_visible"] == 0  # resolved, not Excel blank from null
    assert r["score_total"] == scoring["score_total"]
    assert "partial_score_sum" not in r["notes"]
    assert "phase4_resolver" in r["notes"]


def test_flatten_maps_signals_and_scores():
    rec = {
        "meta": {"town": "conroe", "query": "plumber", "saved_at_utc": "2026-05-01T12:00:00+00:00"},
        "places": [
            {
                "title": "ABC Plumbing",
                "phone": "555",
                "website": "https://abc.example",
                "google_maps_url": "https://maps.example",
                "review_count": 25,
                "rating": 4.5,
                "address": "1 Main St",
                "website_analysis": {
                    "signals": {
                        "s1_owner_visible": 1,
                        "s2_crew_small": 0,
                        "s3_local_service_area": 1,
                        "s4_emergency_after_hours": None,
                        "s5_residential": 1,
                        "s6_personal_tone": None,
                        "s7_direct_phone": 1,
                        "s8_no_enterprise_software_lang": 1,
                        "s9_no_franchise": 1,
                        "s10_google_reviews_20plus": 1,
                    },
                    "hints": ["thin_page"],
                    "text_word_count": 99,
                    "fetch_error": None,
                },
            },
        ],
    }
    rows = json_to_csv_rows(rec)
    assert len(rows) == 1
    r = rows[0]
    assert r["business_name"] == "ABC Plumbing"
    assert r["region"] == "Montgomery County TX"
    assert r["town"] == "Conroe"
    assert r["s1_owner_visible"] == 1
    assert r["s4_emergency_after_hours"] == ""
    assert isinstance(r["score_total"], int)
    assert r["score_total"] == 7
    assert "partial_score_sum" in r["notes"]
    assert r["fetch_status"] == "analyzed"


def test_flatten_phase3_columns():
    rec = {"meta": {}, "places": [{"title": "T", "historical_analysis": {"skipped": "no_website"}}]}
    rows = json_to_csv_rows(rec)
    assert rows[0]["historical_notes"] == "skipped:no_website"


def test_pilot_table_headers_match_full_csv_layout():
    assert pilot_table_headers(include_extra=False) == PILOT_HEADERS
    assert pilot_table_headers(include_extra=True) == PILOT_HEADERS + EXTRA_HEADERS + PHASE3_HEADERS


def test_build_export_digest_scores_and_counts():
    # Flatten/export only trust rubric scoring when ten 0/1 signals are present.
    sigs = dict.fromkeys(SIGNAL_KEYS, 0)
    for k in SIGNAL_KEYS[:8]:
        sigs[k] = 1
    rubric = {"signals": sigs, "score_total": 8, "engine_meta": {}}
    p1 = {"title": "A", "rubric_scoring": rubric}
    p2 = {"title": "B", "website": " https://x.com ", "rubric_scoring": rubric}
    digest = build_export_digest({"meta": {"query": "q", "phase": 4}, "places": [p1, p2]})
    assert digest["digest_version"] == "phase5_export_v2"
    assert digest["counts"]["places"] == 2
    assert digest["counts"]["with_website_url_nonblank"] == 1
    assert digest["counts"]["phase4_rubric_scoring_present"] == 2
    assert digest["counts"]["phase4_rows_with_numeric_score_total"] == 2
    assert digest["counts"]["export_rows_with_numeric_score_total"] == 2
    assert digest["counts"]["export_rows_without_numeric_score_total"] == 0
    assert digest["score_total_distribution"] == {"8": 2}
    assert digest["mean_score_total"] == 8
    assert digest["score_total_distribution_phase4_rubric_only"] == {"8": 2}
    assert digest["mean_score_total_phase4_rubric_only"] == 8


def test_build_export_digest_includes_phase2_partial_scores_without_phase4():
    sig = {k: None for k in SIGNAL_KEYS}
    sig["s1_owner_visible"] = 1
    sig["s2_crew_small"] = 1
    row = {"title": "Phase2Only", "website_analysis": {"signals": sig}}
    digest = build_export_digest({"meta": {}, "places": [row]})
    assert digest["counts"]["phase4_rubric_scoring_present"] == 0
    assert digest["counts"]["phase4_rows_with_numeric_score_total"] == 0
    assert digest["score_total_distribution_phase4_rubric_only"] == {}
    assert digest["mean_score_total_phase4_rubric_only"] is None
    assert digest["score_total_distribution"] == {"2": 1}
    assert digest["mean_score_total"] == 2


def test_write_export_summary_roundtrip(tmp_path: Path):
    d = {"digest_version": "t", "x": 1}
    p = tmp_path / "d.json"
    write_export_summary_json(d, p)
    assert json.loads(p.read_text(encoding="utf-8")) == d


def test_write_xlsx_strips_ascii_controls_in_notes(tmp_path: Path):
    from openpyxl import load_workbook

    rec = {
        "meta": {},
        "places": [
            {
                "title": "BadExcerpt",
                "website_analysis": {"text_excerpt": "foo\x08bar\x0b", "fetch_error": None},
            },
        ],
    }
    outp = tmp_path / "ctrl.xlsx"
    write_pilot_xlsx(rec, outp)
    wb = load_workbook(outp)
    notes_col = wb["Leads"]["T2"].value  # notes is column 20 (pilot headers)
    assert notes_col is not None
    assert "\x08" not in str(notes_col)


def test_write_xlsx_has_leads_and_summary(tmp_path: Path):
    from openpyxl import load_workbook

    rec = {
        "meta": {"saved_at_utc": "2026-01-01"},
        "places": [{"title": "Biz", "review_count": 1}],
    }
    outp = tmp_path / "wb.xlsx"
    write_pilot_xlsx(rec, outp)
    wb = load_workbook(outp)
    assert wb.sheetnames[0] == "Leads"
    assert "Summary" in wb.sheetnames

    outp2 = tmp_path / "plain.xlsx"
    write_pilot_xlsx(rec, outp2, include_summary_sheet=False)
    assert load_workbook(outp2).sheetnames == ["Leads"]


def test_write_csv_includes_utf8_sig(tmp_path: Path):
    rec = {"meta": {"saved_at_utc": "2026-01-01T00:00:00"}, "places": []}
    p = tmp_path / "out.csv"
    write_pilot_csv(rec, p)
    raw = p.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    txt = raw.decode("utf-8-sig")
    hdr = PILOT_HEADERS + EXTRA_HEADERS + PHASE3_HEADERS
    assert txt.startswith(",".join(hdr))


def test_no_website_fetch_status(tmp_path: Path):
    rec = {"meta": {}, "places": [{"title": "X", "website_analysis": {"fetch_error": "no_website"}}]}
    p = tmp_path / "z.csv"
    write_pilot_csv(rec, p)
    with p.open(encoding="utf-8-sig", newline="") as f:
        rdr = csv.DictReader(f)
        row = next(iter(rdr))
    assert row["fetch_status"] == "no_website"
