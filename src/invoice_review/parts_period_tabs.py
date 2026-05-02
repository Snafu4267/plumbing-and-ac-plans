"""Phase 3: Tab 3 (Parts Impact) and Tab 4 (Period Snapshot) row builders."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable

from invoice_review.job_time_tabs import NOT_RECORDED, UNKNOWN
from invoice_review.schema import IngestBatch, NormalizedInvoiceRecord

PARTIAL_DATA = "Partial data"
YES = "Yes"
NO = "No"

_WS = re.compile(r"\s+")

TAB3_COLUMNS: tuple[str, ...] = (
    "Date",
    "Job ID",
    "Part Category",
    "Part Name",
    "Quantity",
    "High-Impact Part Flag",
    "Job Duration (Hours)",
    "Overtime Occurred",
)

TAB4_COLUMNS: tuple[str, ...] = (
    "Date",
    "Number of Jobs",
    "Total Hours",
    "Total OT Hours",
    "High-Impact Part Jobs",
    "Extreme Condition Indicator",
)

# Loose consumable cues — rows matching these *without* a major-system cue are omitted from Tab 3.
_MINOR_PART_HINTS = (
    "teflon",
    "tape",
    "pipe dope",
    "pvc cement",
    "primer",
    "glue",
    "nipple",
    "fitting",
    "gasket kit",
    "o-ring",
    "o ring",
    "washers",
)

_MAJOR_PART_HINTS = (
    "compressor",
    "condenser",
    "control board",
    "circuit board",
    "motor",
    "fan motor",
    "evaporator",
    "coil",
    "heat exchanger",
    "txv",
    "expansion valve",
    "blower",
    "heat pump",
)


@dataclass(frozen=True, slots=True)
class PartsPeriodTabBundle:
    tab3_rows: tuple[dict[str, str], ...]
    tab4_rows: tuple[dict[str, str], ...]


@dataclass
class _DayAgg:
    job_count: int = 0
    hours_known: float = 0.0
    hours_gap: bool = False
    ot_hours_known: float = 0.0
    ot_gap: bool = False
    high_impact_jobs: int = 0
    extremes: list[str | None] = field(default_factory=list)


def _blob(rec: NormalizedInvoiceRecord) -> str:
    parts = (
        rec.part_name or "",
        rec.part_category or "",
        rec.high_impact_part_used or "",
        rec.job_type or "",
    )
    return _WS.sub(" ", " ".join(parts).lower())


def _has_major_cue(blob: str) -> bool:
    return any(tok in blob for tok in _MAJOR_PART_HINTS)


def _is_minor_consumable_row(rec: NormalizedInvoiceRecord) -> bool:
    """True when CSV line looks like a small fitting line only → exclude from Parts Impact."""
    if rec.high_impact_part_used and str(rec.high_impact_part_used).strip():
        return False
    if high_impact_flag(rec):
        return False
    blob = _blob(rec)
    if not blob.strip():
        return False
    if _has_major_cue(blob):
        return False
    return any(tok in blob for tok in _MINOR_PART_HINTS)


def categorize_part(rec: NormalizedInvoiceRecord) -> str:
    """Normalize to Compressor | Control Board | Coil | Other per workbook spec."""
    blob = _blob(rec)
    raw_cat = (rec.part_category or "").strip()
    merged = blob + " " + raw_cat.lower()

    if any(k in merged for k in ("compressor", "condenser", "mini split head")):
        return "Compressor"
    if any(
        k in merged
        for k in ("control board", "circuit board", "motherboard", "ignition board")
    ):
        return "Control Board"
    if any(k in merged for k in ("coil", "evaporator coil", "condenser coil")):
        return "Coil"
    if raw_cat:
        rc = raw_cat.lower()
        for label in ("compressor", "control board", "coil"):
            if label.replace(" ", "-") in rc or label in rc:
                return label.title() if label != "compressor" else "Compressor"
    return "Other"


def high_impact_flag(rec: NormalizedInvoiceRecord) -> bool:
    if rec.high_impact_part_used and str(rec.high_impact_part_used).strip():
        return True
    label = categorize_part(rec)
    if label in {"Compressor", "Control Board", "Coil"}:
        return True
    return _has_major_cue(_blob(rec))


def _quantity_cell(rec: NormalizedInvoiceRecord) -> str:
    q = rec.quantity
    if q is None:
        return NOT_RECORDED
    if abs(q - int(q)) < 1e-9:
        return str(int(q))
    text = f"{q:.4f}".rstrip("0").rstrip(".")
    return text if text else NOT_RECORDED


def _hours_duration_cell(rec: NormalizedInvoiceRecord) -> str:
    h = rec.hours_on_site
    if h is None:
        return NOT_RECORDED
    if abs(h - int(h)) < 1e-9:
        return str(int(h))
    return f"{h:.3f}".rstrip("0").rstrip(".")


def _job_id_cell(rec: NormalizedInvoiceRecord) -> str:
    return (
        rec.invoice_job_id.strip()
        if rec.invoice_job_id and str(rec.invoice_job_id).strip()
        else NOT_RECORDED
    )


def _date_cell(d: date | None) -> str:
    return d.isoformat() if d else NOT_RECORDED


def _part_name_cell(rec: NormalizedInvoiceRecord) -> str:
    parts = merge_part_display_names(rec)
    return parts if parts else NOT_RECORDED


def merge_part_display_names(rec: NormalizedInvoiceRecord) -> str:
    seen: list[str] = []
    for attr in ("part_name", "high_impact_part_used"):
        v = getattr(rec, attr)
        if v and str(v).strip():
            t = str(v).strip()
            if t.lower() not in {s.lower() for s in seen}:
                seen.append(t)
    return " · ".join(seen) if seen else ""


def include_in_tab3(rec: NormalizedInvoiceRecord) -> bool:
    if _is_minor_consumable_row(rec):
        return False
    return True


def build_tab3_row(rec: NormalizedInvoiceRecord) -> dict[str, str]:
    hi = YES if high_impact_flag(rec) else NO
    ot = rec.overtime_occurred or UNKNOWN
    return {
        "Date": _date_cell(rec.date),
        "Job ID": _job_id_cell(rec),
        "Part Category": categorize_part(rec),
        "Part Name": _part_name_cell(rec),
        "Quantity": _quantity_cell(rec),
        "High-Impact Part Flag": hi,
        "Job Duration (Hours)": _hours_duration_cell(rec),
        "Overtime Occurred": ot,
    }


def build_tab3_rows(batch: IngestBatch) -> tuple[dict[str, str], ...]:
    rows: list[dict[str, str]] = []
    for rec in batch.rows:
        if not include_in_tab3(rec):
            continue
        rows.append(build_tab3_row(rec))
    return tuple(rows)


def rollup_extreme_for_day(flags: Iterable[str | None]) -> str:
    values = [UNKNOWN if f is None or not str(f).strip() else str(f).strip() for f in flags]
    canon = []
    for v in values:
        low = v.lower()
        if low in {"yes", "y"}:
            canon.append(YES)
        elif low in {"no", "n"}:
            canon.append(NO)
        else:
            canon.append(UNKNOWN)
    if YES in canon:
        return YES
    if UNKNOWN in canon:
        return UNKNOWN
    return NO if canon else UNKNOWN


def _accumulate_daily(rec: NormalizedInvoiceRecord, bucket: dict[str | date, _DayAgg]) -> None:
    key: str | date = rec.date if rec.date is not None else NOT_RECORDED
    agg = bucket[key]
    agg.job_count += 1

    if rec.hours_on_site is None:
        agg.hours_gap = True
    else:
        agg.hours_known += float(rec.hours_on_site)

    ot_h = rec.overtime_hours
    ot_flag = rec.overtime_occurred
    if ot_h is not None:
        agg.ot_hours_known += float(ot_h)
    elif ot_flag == YES or ot_flag == UNKNOWN:
        # Missing numeric OT when flag is Yes/Unknown makes day-level OT totals incomplete.
        agg.ot_gap = True

    if high_impact_flag(rec):
        agg.high_impact_jobs += 1
    agg.extremes.append(rec.extreme_conditions_flag)


def _format_hour_total(sum_known: float, gap: bool) -> str:
    if gap:
        return PARTIAL_DATA
    if abs(sum_known - int(sum_known)) < 1e-6:
        return str(int(round(sum_known)))
    return f"{sum_known:.3f}".rstrip("0").rstrip(".")


def build_tab4_rows(batch: IngestBatch) -> tuple[dict[str, str], ...]:
    bucket: dict[str | date, _DayAgg] = defaultdict(_DayAgg)
    for rec in batch.rows:
        _accumulate_daily(rec, bucket)

    def sort_key(k: str | date) -> tuple[int, str]:
        if isinstance(k, date):
            return (0, k.isoformat())
        return (1, str(k))

    out: list[dict[str, str]] = []
    for key in sorted(bucket.keys(), key=sort_key):
        agg = bucket[key]
        dt_cell = key.isoformat() if isinstance(key, date) else str(key)

        totals_h = _format_hour_total(agg.hours_known, agg.hours_gap)
        totals_ot = _format_hour_total(agg.ot_hours_known, agg.ot_gap)
        extreme = rollup_extreme_for_day(agg.extremes)

        out.append(
            {
                "Date": dt_cell,
                "Number of Jobs": str(agg.job_count),
                "Total Hours": totals_h,
                "Total OT Hours": totals_ot,
                "High-Impact Part Jobs": str(agg.high_impact_jobs),
                "Extreme Condition Indicator": extreme,
            },
        )

    return tuple(out)


def build_parts_period_tabs(batch: IngestBatch) -> PartsPeriodTabBundle:
    return PartsPeriodTabBundle(
        tab3_rows=build_tab3_rows(batch),
        tab4_rows=build_tab4_rows(batch),
    )


def parts_period_summary(bundle: PartsPeriodTabBundle) -> dict[str, int]:
    return {
        "tab3_row_count": len(bundle.tab3_rows),
        "tab4_row_count": len(bundle.tab4_rows),
    }
