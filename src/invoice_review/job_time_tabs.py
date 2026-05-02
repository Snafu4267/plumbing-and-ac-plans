"""Phase 2: workbook rows for Tab 1 (What Happened) and Tab 2 (When It Happened).

Column titles follow `Plumbing Plan.txt`. Missing numeric/text fields surface as calm placeholders.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, time

from invoice_review.schema import (
    IngestBatch,
    NormalizedInvoiceRecord,
    parse_clock_loose,
)

# --- Display tokens (matches owner-facing workbook spec)

NOT_RECORDED = "Not recorded"
NONE_RECORDED = "None recorded"
UNKNOWN = "Unknown"
UNAVAILABLE = "Unavailable"

_WS = re.compile(r"\s+")

# Stable column keys for Phase 6 openpyxl writer (titles match Plumbing Plan headings).
TAB1_COLUMNS: tuple[str, ...] = (
    "Date",
    "Invoice / Job ID",
    "Address / Location",
    "Job Type",
    "High-Impact Part Used",
    "Hours on Site",
    "Overtime Occurred",
    "Job Outcome",
)

TAB2_COLUMNS: tuple[str, ...] = (
    "Date",
    "Day of Week",
    "Time-of-Day Band",
    "Temperature High",
    "Temperature Low",
    "Extreme Conditions Flag",
)


_BAND_LOOKUP: dict[str, str] = {
    "early morning": "Early Morning",
    "morning rush": "Morning Rush",
    "mid-day": "Mid-Day",
    "mid day": "Mid-Day",
    "midday": "Mid-Day",
    "afternoon": "Afternoon",
    "evening": "Evening",
    "after hours": "After Hours",
    "afterhours": "After Hours",
}


@dataclass(frozen=True, slots=True)
class JobTimeTabBundle:
    """Phase 2 output: aligned Tab 1 + Tab 2 rows (same row order as ingestion)."""

    tab1_rows: tuple[dict[str, str], ...]
    tab2_rows: tuple[dict[str, str], ...]


def _fmt_date_cell(d: date | None) -> str:
    return d.isoformat() if d else NOT_RECORDED


def _fmt_text_cell(value: str | None, fallback: str = NOT_RECORDED) -> str:
    if value is None:
        return fallback
    s = str(value).strip()
    return s if s else fallback


def _high_impact_cell(rec: NormalizedInvoiceRecord) -> str:
    for attr in ("high_impact_part_used", "part_name"):
        v = getattr(rec, attr)
        if v and str(v).strip():
            return str(v).strip()
    return NONE_RECORDED


def _hours_cell(rec: NormalizedInvoiceRecord) -> str:
    h = rec.hours_on_site
    if h is None:
        return NOT_RECORDED
    if abs(h - int(h)) < 1e-9:
        return str(int(h))
    s = f"{h:.3f}".rstrip("0").rstrip(".")
    return s if s else NOT_RECORDED


def _temperature_cell(val: float | None) -> str:
    if val is None:
        return UNAVAILABLE
    if abs(val - int(val)) < 1e-6:
        return str(int(round(val)))
    return f"{val:.1f}".rstrip("0").rstrip(".")


def _coerce_known_time_band(raw: str | None) -> str | None:
    """Returns canonical workbook label if CSV already names a recognized band."""
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    low = _WS.sub(" ", s.lower().replace("-", " "))
    if low in {"unknown", "unk", "?"}:
        return UNKNOWN
    mapped = _BAND_LOOKUP.get(low)
    if mapped:
        return mapped
    for label in sorted(set(_BAND_LOOKUP.values()), key=len, reverse=True):
        if label.lower() == low:
            return label
    return None


def infer_time_band_from_clock(t: time | None) -> str:
    """
    Dispatcher-friendly bands for charting (see Plumbing Plan wording).

    Bands (local wall clock): After Hours wraps late night before 06:00 and from 21:00 onward.
    """
    if t is None:
        return UNKNOWN
    m = t.hour * 60 + t.minute
    if m < 6 * 60:
        return "After Hours"
    if m < 9 * 60:
        return "Early Morning"
    if m < 12 * 60:
        return "Morning Rush"
    if m < 15 * 60:
        return "Mid-Day"
    if m < 18 * 60:
        return "Afternoon"
    if m < 21 * 60:
        return "Evening"
    return "After Hours"


def resolved_time_band_for_tab2(rec: NormalizedInvoiceRecord) -> str:
    manual = _coerce_known_time_band(rec.time_of_day_band)
    if manual == UNKNOWN:
        return UNKNOWN
    if manual is not None:
        return manual
    clk, _ = parse_clock_loose(rec.job_start_local)
    return infer_time_band_from_clock(clk)


def _day_of_week_cell(d: date | None) -> str:
    if d is None:
        return UNKNOWN
    return d.strftime("%A")


def build_tab1_row(rec: NormalizedInvoiceRecord) -> dict[str, str]:
    overtime = rec.overtime_occurred or UNKNOWN
    outcome = rec.job_outcome or UNKNOWN
    return {
        "Date": _fmt_date_cell(rec.date),
        "Invoice / Job ID": _fmt_text_cell(rec.invoice_job_id),
        "Address / Location": _fmt_text_cell(rec.address_location),
        "Job Type": _fmt_text_cell(rec.job_type),
        "High-Impact Part Used": _high_impact_cell(rec),
        "Hours on Site": _hours_cell(rec),
        "Overtime Occurred": overtime,
        "Job Outcome": outcome,
    }


def build_tab2_row(rec: NormalizedInvoiceRecord) -> dict[str, str]:
    extreme = rec.extreme_conditions_flag or UNKNOWN
    return {
        "Date": _fmt_date_cell(rec.date),
        "Day of Week": _day_of_week_cell(rec.date),
        "Time-of-Day Band": resolved_time_band_for_tab2(rec),
        "Temperature High": _temperature_cell(rec.temperature_high_f),
        "Temperature Low": _temperature_cell(rec.temperature_low_f),
        "Extreme Conditions Flag": extreme,
    }


def build_job_time_tabs(batch: IngestBatch) -> JobTimeTabBundle:
    t1 = tuple(build_tab1_row(r) for r in batch.rows)
    t2 = tuple(build_tab2_row(r) for r in batch.rows)
    return JobTimeTabBundle(tab1_rows=t1, tab2_rows=t2)


def job_time_tabs_summary(bundle: JobTimeTabBundle) -> dict[str, int]:
    return {
        "tab1_row_count": len(bundle.tab1_rows),
        "tab2_row_count": len(bundle.tab2_rows),
    }
