from __future__ import annotations

from datetime import date

from invoice_review.parts_period_tabs import (
    PARTIAL_DATA,
    TAB3_COLUMNS,
    TAB4_COLUMNS,
    YES,
    NO,
    UNKNOWN,
    NOT_RECORDED,
    build_parts_period_tabs,
    build_tab4_rows,
    include_in_tab3,
    high_impact_flag,
)
from invoice_review.schema import IngestBatch, NormalizedInvoiceRecord


def _batch(*rows: NormalizedInvoiceRecord) -> IngestBatch:
    return IngestBatch(rows=list(rows), warnings=[], source_path=None, trade="ac", mode="test")


def test_tab3_columns_and_high_impact_compressor():
    r = NormalizedInvoiceRecord(
        row_index=1,
        date=date(2026, 7, 1),
        invoice_job_id="J-1",
        part_name="Compressor R410A",
        quantity=1,
        hours_on_site=4,
        overtime_occurred=NO,
    )
    bundle = build_parts_period_tabs(_batch(r))
    assert len(bundle.tab3_rows) == 1
    row = bundle.tab3_rows[0]
    assert tuple(row.keys()) == TAB3_COLUMNS
    assert row["Part Category"] == "Compressor"
    assert row["High-Impact Part Flag"] == YES


def test_tab3_skips_pure_consumable_row():
    minor = NormalizedInvoiceRecord(
        row_index=1,
        date=date(2026, 7, 1),
        invoice_job_id="J-2",
        part_name='1/2" PVC nipple',
        quantity=2,
    )
    major = NormalizedInvoiceRecord(
        row_index=2,
        date=date(2026, 7, 1),
        part_name="nipple",
        high_impact_part_used="TXV kit",
    )
    assert include_in_tab3(minor) is False
    assert include_in_tab3(major) is True


def test_tab4_partial_hours_when_mixed_missing():
    r1 = NormalizedInvoiceRecord(
        row_index=1,
        date=date(2026, 7, 2),
        hours_on_site=3.0,
        overtime_occurred=NO,
    )
    r2 = NormalizedInvoiceRecord(
        row_index=2,
        date=date(2026, 7, 2),
        hours_on_site=None,
        overtime_occurred=NO,
    )
    rows = build_tab4_rows(_batch(r1, r2))
    assert len(rows) == 1
    assert tuple(rows[0].keys()) == TAB4_COLUMNS
    assert rows[0]["Total Hours"] == PARTIAL_DATA
    assert rows[0]["Number of Jobs"] == "2"


def test_tab4_ot_partial_when_flag_yes_without_hours():
    r1 = NormalizedInvoiceRecord(
        row_index=1,
        date=date(2026, 7, 3),
        overtime_occurred=YES,
        overtime_hours=None,
    )
    rows = build_tab4_rows(_batch(r1))
    assert rows[0]["Total OT Hours"] == PARTIAL_DATA


def test_tab4_extreme_rollup_yes_wins():
    r1 = NormalizedInvoiceRecord(row_index=1, date=date(2026, 7, 4), extreme_conditions_flag=NO)
    r2 = NormalizedInvoiceRecord(row_index=2, date=date(2026, 7, 4), extreme_conditions_flag=YES)
    rows = build_tab4_rows(_batch(r1, r2))
    assert rows[0]["Extreme Condition Indicator"] == YES


def test_tab4_sorts_not_recorded_bucket_last():
    r0 = NormalizedInvoiceRecord(row_index=1, date=None)
    r1 = NormalizedInvoiceRecord(row_index=2, date=date(2026, 7, 1))
    rows = build_tab4_rows(_batch(r0, r1))
    assert rows[0]["Date"] == "2026-07-01"
    assert rows[-1]["Date"] == NOT_RECORDED


def test_high_impact_from_coil_keyword():
    r = NormalizedInvoiceRecord(row_index=1, part_name="evaporator coil replacement")
    assert high_impact_flag(r) is True
