from __future__ import annotations

from datetime import date, time

import pytest

from invoice_review.job_time_tabs import (
    NOT_RECORDED,
    TAB1_COLUMNS,
    TAB2_COLUMNS,
    UNKNOWN,
    UNAVAILABLE,
    build_job_time_tabs,
    build_tab1_row,
    build_tab2_row,
    infer_time_band_from_clock,
    resolved_time_band_for_tab2,
)
from invoice_review.schema import NormalizedInvoiceRecord


def test_tab1_columns_stable_order():
    r = NormalizedInvoiceRecord(row_index=1)
    row = build_tab1_row(r)
    assert tuple(row.keys()) == TAB1_COLUMNS


def test_tab1_placeholders_and_high_impact_fallback():
    r = NormalizedInvoiceRecord(
        row_index=1,
        date=date(2026, 7, 4),
        invoice_job_id=None,
        high_impact_part_used=None,
        part_name="  Contactor ",
        hours_on_site=None,
        overtime_occurred=None,
        job_outcome=None,
    )
    row = build_tab1_row(r)
    assert row["Date"] == "2026-07-04"
    assert row["Invoice / Job ID"] == NOT_RECORDED
    assert row["High-Impact Part Used"] == "Contactor"
    assert row["Hours on Site"] == NOT_RECORDED
    assert row["Overtime Occurred"] == UNKNOWN
    assert row["Job Outcome"] == UNKNOWN


def test_tab2_tab_columns_and_temperature_unavailable():
    r = NormalizedInvoiceRecord(row_index=2, date=date(2026, 8, 1))
    row = build_tab2_row(r)
    assert tuple(row.keys()) == TAB2_COLUMNS
    assert row["Day of Week"] == "Saturday"
    assert row["Temperature High"] == UNAVAILABLE
    assert row["Time-of-Day Band"] == UNKNOWN


def test_infer_band_from_clock():
    assert infer_time_band_from_clock(time(4, 0)) == "After Hours"
    assert infer_time_band_from_clock(time(7, 30)) == "Early Morning"
    assert infer_time_band_from_clock(time(11, 0)) == "Morning Rush"
    assert infer_time_band_from_clock(time(14, 59)) == "Mid-Day"
    assert infer_time_band_from_clock(time(16, 0)) == "Afternoon"
    assert infer_time_band_from_clock(time(19, 0)) == "Evening"
    assert infer_time_band_from_clock(time(22, 0)) == "After Hours"


def test_time_band_manual_csv_wins_unknown_blocks_infer():
    r = NormalizedInvoiceRecord(row_index=1, time_of_day_band="Unknown", job_start_local="11:30")
    assert resolved_time_band_for_tab2(r) == UNKNOWN


def test_job_start_infer_morning_rush():
    r = NormalizedInvoiceRecord(row_index=1, job_start_local="10:15")
    assert resolved_time_band_for_tab2(r) == "Morning Rush"


@pytest.mark.parametrize(
    ("label", "want"),
    [
        ("morning rush", "Morning Rush"),
        ("Morning Rush", "Morning Rush"),
        ("MID-DAY", "Mid-Day"),
    ],
)
def test_coerced_labels(label: str, want: str):
    r = NormalizedInvoiceRecord(row_index=1, time_of_day_band=label, job_start_local="23:00")
    assert resolved_time_band_for_tab2(r) == want


def test_build_job_time_tabs_aligns_lengths():
    from pathlib import Path

    from invoice_review.ingest import load_invoice_csv

    p = Path(__file__).parent / "fixtures" / "invoice_sample_phase1.csv"
    batch = load_invoice_csv(p)
    bundle = build_job_time_tabs(batch)
    assert len(bundle.tab1_rows) == len(bundle.tab2_rows) == len(batch.rows)
