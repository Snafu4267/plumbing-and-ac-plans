from __future__ import annotations

from datetime import date

from invoice_review.chart_series import (
    build_chart_series,
    build_tab5_high_impact_parts_bar,
    build_tab6_ripple_by_day,
    split_regular_ot_hours,
)
from invoice_review.schema import IngestBatch, NormalizedInvoiceRecord


def _b(*rows: NormalizedInvoiceRecord) -> IngestBatch:
    return IngestBatch(rows=list(rows), warnings=[], trade="ac", mode="test")


def test_high_impact_bar_counts_distinct_buckets():
    b = _b(
        NormalizedInvoiceRecord(
            row_index=1,
            date=date(2026, 7, 1),
            part_name="Compressor rebuild",
            hours_on_site=2,
            overtime_occurred="No",
        ),
        NormalizedInvoiceRecord(
            row_index=2,
            date=date(2026, 7, 2),
            part_name="compressor cartridge",
            hours_on_site=1,
            overtime_occurred="No",
        ),
    )
    bars = build_tab5_high_impact_parts_bar(b)
    assert len(bars) == 2
    assert sum(int(row["count"]) for row in bars) == 2


def test_split_regular_ot_explicit_and_no_flag():
    r1 = NormalizedInvoiceRecord(
        row_index=1,
        hours_on_site=8,
        overtime_hours=2,
    )
    assert split_regular_ot_hours(r1) == (6.0, 2.0)

    r2 = NormalizedInvoiceRecord(
        row_index=2,
        hours_on_site=4,
        overtime_occurred="No",
    )
    assert split_regular_ot_hours(r2) == (4.0, 0.0)

    r3 = NormalizedInvoiceRecord(
        row_index=3,
        hours_on_site=4,
        overtime_occurred="Yes",
        overtime_hours=None,
    )
    assert split_regular_ot_hours(r3) == (None, None)


def test_ripple_bridge_fills_calendar_gap():
    b = _b(
        NormalizedInvoiceRecord(
            row_index=1,
            date=date(2026, 7, 1),
            hours_on_site=2,
            overtime_occurred="No",
            overtime_hours=0,
            extreme_conditions_flag="Yes",
        ),
        NormalizedInvoiceRecord(
            row_index=2,
            date=date(2026, 7, 3),
            hours_on_site=1,
            overtime_occurred="No",
            overtime_hours=0,
        ),
    )
    rip = build_tab6_ripple_by_day(b)
    assert len(rip) == 3
    mids = rip[1]
    assert mids["date"] == "2026-07-02"
    assert mids["job_count"] == 0
    assert rip[0]["ripple_highlight_band"] is True


def test_build_chart_series_combo_metric_jobs():
    b = _b(
        NormalizedInvoiceRecord(
            row_index=1,
            date=date(2026, 8, 1),
            hours_on_site=3,
            overtime_occurred="No",
            overtime_hours=0,
            temperature_high_f=98,
        ),
    )
    bundle = build_chart_series(b, combo_bar_metric="jobs")
    assert bundle.meta["combo_bar_metric"] == "jobs"
    assert bundle.tab6_combo_by_day[0]["bar_value"] == 1.0
    assert bundle.tab6_combo_by_day[0]["temperature_high_numeric"] == 98.0


def test_stack_complete_when_every_job_hours_splittable():
    day = date(2026, 8, 10)
    b = _b(
        NormalizedInvoiceRecord(
            row_index=1,
            date=day,
            hours_on_site=5,
            overtime_occurred="No",
            overtime_hours=0,
        ),
        NormalizedInvoiceRecord(
            row_index=2,
            date=day,
            hours_on_site=3,
            overtime_occurred="No",
            overtime_hours=0,
        ),
    )
    bundle = build_chart_series(b)
    stacked = bundle.tab5_stacked_hours_by_day[0]
    assert stacked["split_complete"] is True
    assert stacked["regular_hours"] == 8.0
