"""Normalized invoice/job record model for workbook pipeline (phase 1+)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Literal

TradeChoice = Literal["plumbing", "ac", "both"]
RunModeChoice = Literal["test", "full"]

# Surface strings only when emitting tabs; ingestion keeps semantics as None/str/bool/coerced types.
_YES = frozenset({"yes", "y", "true", "1"})
_NO = frozenset({"no", "n", "false", "0"})


@dataclass(slots=True)
class NormalizedInvoiceRecord:
    """
    One logical row after ingestion. All business fields optional; extras never dropped.

    Rows are preserved even when every canonical field parses empty — `row_index` stays stable.
    """

    row_index: int

    date: date | None = None
    invoice_job_id: str | None = None
    address_location: str | None = None
    job_type: str | None = None

    high_impact_part_used: str | None = None
    hours_on_site: float | None = None
    overtime_occurred: str | None = None  # Yes / No / Unknown (normalized casing)
    job_outcome: str | None = None  # Resolved / Follow-up / Unknown / passthrough text

    part_category: str | None = None
    part_name: str | None = None
    quantity: float | None = None
    overtime_hours: float | None = None

    temperature_high_f: float | None = None
    temperature_low_f: float | None = None
    time_of_day_band: str | None = None
    extreme_conditions_flag: str | None = None

    job_notes: str | None = None
    """Verbatim arrival / start clock from CSV when present (infer time-of-day band if band missing)."""
    job_start_local: str | None = None

    extra_columns: dict[str, str] = field(default_factory=dict)
    parse_notes: tuple[str, ...] = ()


@dataclass(slots=True)
class IngestBatch:
    """Phase 1 output container."""

    rows: list[NormalizedInvoiceRecord]
    warnings: list[str]
    source_path: str | None = None
    trade: TradeChoice = "ac"
    mode: RunModeChoice = "test"
    source_profile: str | None = None  # ingest header-alias profile name when set


def merge_yes_no_unknown(values: list[str | None]) -> str | None:
    """First non-empty cell wins; normalizes to Yes/No/Unknown."""
    for raw in values:
        if raw is None:
            continue
        s = str(raw).strip()
        if not s:
            continue
        low = s.lower()
        if low in _YES:
            return "Yes"
        if low in _NO:
            return "No"
        return "Unknown"
    return None


def merge_first_text(values: list[str | None]) -> str | None:
    for raw in values:
        if raw is None:
            continue
        s = str(raw).strip()
        if s:
            return s
    return None


def parse_float_loose(raw: str | None) -> tuple[float | None, str | None]:
    if raw is None:
        return None, None
    s = str(raw).strip()
    if not s:
        return None, None
    cleaned = s.replace(",", "")
    try:
        return float(cleaned), None
    except ValueError:
        return None, f"non_numeric_float:{s[:24]}"


def parse_date_loose(raw: str | None) -> tuple[date | None, str | None]:
    """Accept ISO dates, common US layouts, Excel-like date-only strings."""
    if raw is None:
        return None, None
    s = str(raw).strip()
    if not s:
        return None, None
    for fmt in (
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%m/%d/%y",
        "%Y/%m/%d",
        "%d-%b-%Y",
        "%m-%d-%Y",
        "%m-%d-%y",
    ):
        try:
            return datetime.strptime(s, fmt).date(), None
        except ValueError:
            continue
    if "T" in s and len(s) >= 10:
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).date(), None
        except ValueError:
            pass
    return None, f"unparsed_date:{s[:32]}"


def parse_clock_loose(raw: str | None) -> tuple[time | None, str | None]:
    """Parse HH:MM, H:MM AM/PM, optional seconds, or compact HHMM."""
    if raw is None:
        return None, None
    s = str(raw).strip()
    if not s:
        return None, None
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(s, fmt).time(), None
        except ValueError:
            pass
    su = s.upper().replace("AM", " AM").replace("PM", " PM")
    su = " ".join(su.split())
    for fmt in ("%I:%M %p", "%I:%M:%S %p"):
        try:
            return datetime.strptime(su, fmt).time(), None
        except ValueError:
            pass
    if s.isdigit() and len(s) in (3, 4):
        padded = s.zfill(4)
        try:
            h, m = int(padded[:2]), int(padded[2:])
            if 0 <= h <= 23 and 0 <= m <= 59:
                return time(hour=h, minute=m), None
        except ValueError:
            pass
    return None, f"unparsed_time:{s[:24]}"
