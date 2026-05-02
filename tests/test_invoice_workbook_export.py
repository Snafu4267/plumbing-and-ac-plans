from __future__ import annotations

from datetime import date
from pathlib import Path

from openpyxl import load_workbook

from invoice_review.ingest import load_invoice_csv
from invoice_review.schema import IngestBatch, NormalizedInvoiceRecord
from invoice_review.workbook_export import SHEET_TABS, build_invoice_workbook, write_invoice_review_workbook


def test_write_workbook_seven_sheets_and_tab7_observation_header(tmp_path):
    rows = [
        NormalizedInvoiceRecord(
            row_index=1,
            date=date(2026, 7, 1),
            part_name="compressor cartridge",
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
    ]
    batch = IngestBatch(rows=rows, warnings=[], trade="ac", mode="test")
    outp = tmp_path / "inv.xlsx"
    write_invoice_review_workbook(outp, batch)
    wb = load_workbook(outp)
    assert wb.sheetnames == list(SHEET_TABS)

    ws7 = wb[SHEET_TABS[6]]
    assert ws7.cell(row=3, column=1).value == "Observation"


def test_workbook_survives_fixture_csv(tmp_path):
    fixture = Path(__file__).resolve().parent / "fixtures" / "invoice_sample_phase1.csv"
    batch = load_invoice_csv(fixture)
    outp = tmp_path / "fixture.xlsx"
    write_invoice_review_workbook(outp, batch)
    wb = load_workbook(outp)
    assert len(wb.sheetnames) == 7
    ws1 = wb[SHEET_TABS[0]]
    assert ws1.cell(row=3, column=1).value == "Date"


def test_build_workbook_returns_workbook_without_save(tmp_path):
    batch = IngestBatch(rows=[], warnings=[], trade="ac", mode="test")
    wb = build_invoice_workbook(batch)
    _ = wb
    outp = tmp_path / "saved.xlsx"
    wb.save(str(outp))
    assert outp.is_file()
