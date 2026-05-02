from __future__ import annotations

from pathlib import Path

import pytest

from invoice_review.ingest import (
    batch_row_count,
    build_header_plan,
    canonical_field_for_header,
    ingest_summary,
    load_invoice_csv,
)
from invoice_review.schema import NormalizedInvoiceRecord
from invoice_review import source_profiles as _source_profiles_pkg
from invoice_review.source_profiles import (
    SourceHeaderProfile,
    get_source_profile,
    label_map_for_profile,
    normalize_header_label,
    register_source_profile,
)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "invoice_sample_phase1.csv"


def test_fixture_loads_four_rows_preserves_unknown_columns():
    batch = load_invoice_csv(FIXTURE, trade="ac", mode="test")
    assert len(batch.rows) == 4
    assert batch.trade == "ac"
    assert batch.mode == "test"
    r0 = batch.rows[0]
    assert r0.date and r0.date.isoformat() == "2026-06-01"
    assert r0.invoice_job_id == "INV-1001"
    assert r0.address_location == "123 Oak St"
    assert r0.job_type == "AC tune-up"
    assert r0.hours_on_site == 8.0
    assert r0.overtime_occurred == "Yes"
    assert r0.job_outcome == "Resolved"
    assert "Odd Column X" in r0.extra_columns
    assert r0.extra_columns["Odd Column X"] == "keeper"


def test_placeholder_row_kept_with_minimal_cells():
    batch = load_invoice_csv(FIXTURE)
    r2 = batch.rows[2]
    assert isinstance(r2, NormalizedInvoiceRecord)
    assert r2.date is None
    assert r2.invoice_job_id is None
    assert r2.address_location == "MINIMAL ROW"
    assert batch_row_count(batch) == 4


def test_bad_numeric_and_dates_become_none_with_parse_notes():
    batch = load_invoice_csv(FIXTURE)
    r1 = batch.rows[1]
    assert r1.date.month == 6 and r1.date.day == 2
    assert r1.hours_on_site is None
    assert any("non_numeric_float" in n for n in r1.parse_notes)
    bad = batch.rows[2]
    assert bad.date is None
    assert any("unparsed_date" in n for n in bad.parse_notes)


def test_header_aliases_resolve():
    assert canonical_field_for_header("JOB DATE") == "date"
    assert canonical_field_for_header("hours onsite") == "hours_on_site"
    assert canonical_field_for_header("unexpected") is None


def test_build_header_plan_marks_duplicate_normalized_headers():
    plan, warns = build_header_plan(["DATE", "date", "Hours"])
    assert "duplicate_header_column" in " ".join(warns)


def test_missing_csv_raises():
    with pytest.raises(FileNotFoundError):
        load_invoice_csv(Path("nonexistent_empty_test_path"))


def test_truly_empty_file(tmp_path):
    p = tmp_path / "empty.csv"
    p.write_text("", encoding="utf-8")
    batch = load_invoice_csv(p)
    assert batch.rows == []
    assert "empty_file" in batch.warnings


def test_ingest_summary_shape():
    batch = load_invoice_csv(FIXTURE)
    s = ingest_summary(batch)
    assert s["row_count"] == 4
    assert "warnings" in s


def test_source_profile_adds_header_spellings_without_dropping_defaults():
    acme = SourceHeaderProfile.merge_only("acme_fixture", {"date": ("SERVICE DT",)})
    m = label_map_for_profile(acme)
    assert m[normalize_header_label("JOB DATE")] == "date"
    assert m[normalize_header_label("SERVICE DT")] == "date"


def test_load_invoice_csv_with_profile_maps_custom_column(tmp_path):
    acme = SourceHeaderProfile.merge_only("acme_row", {"date": ("SERVICE DT",)})
    p = tmp_path / "vendor.csv"
    p.write_text("SERVICE DT,Hours on site\n2026-01-03,5", encoding="utf-8")
    batch = load_invoice_csv(p, source_profile=acme)
    assert batch.source_profile == "acme_row"
    assert batch.rows[0].date and batch.rows[0].date.isoformat() == "2026-01-03"
    assert batch.rows[0].hours_on_site == 5.0


def test_ingest_summary_includes_source_profile_name():
    acme = SourceHeaderProfile.merge_only("named_only", {})
    batch = load_invoice_csv(FIXTURE, source_profile=acme)
    summ = ingest_summary(batch)
    assert summ["source_profile"] == "named_only"


def test_cli_style_profile_lookup_via_registry(tmp_path):
    backup = dict(_source_profiles_pkg.SOURCE_PROFILE_REGISTRY)
    _source_profiles_pkg.SOURCE_PROFILE_REGISTRY.clear()
    try:
        reg = SourceHeaderProfile.merge_only("registry_demo", {"date": ("JOB WHEN",)})
        register_source_profile(reg)
        p = tmp_path / "reg.csv"
        p.write_text("JOB WHEN,HRS\n2026-02-02,3", encoding="utf-8")
        batch = load_invoice_csv(p, source_profile=get_source_profile("registry_demo"))
        assert batch.rows[0].date and batch.rows[0].date.month == 2
        assert batch.rows[0].hours_on_site == 3.0
    finally:
        _source_profiles_pkg.SOURCE_PROFILE_REGISTRY.clear()
        _source_profiles_pkg.SOURCE_PROFILE_REGISTRY.update(backup)
