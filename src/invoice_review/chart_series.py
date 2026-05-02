"""Phase 4: chart-ready tables for Tab 5 and Tab 6 (Excel charts attach in Phase 6)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from invoice_review.job_time_tabs import UNKNOWN, UNAVAILABLE
from invoice_review.parts_period_tabs import (
    NO,
    YES,
    high_impact_flag,
    categorize_part,
    merge_part_display_names,
    rollup_extreme_for_day,
)
from invoice_review.schema import IngestBatch, NormalizedInvoiceRecord

ComboBarMetric = Literal["hours", "jobs"]

_MAX_PART_LABEL_LEN = 64


def _trunc(s: str) -> str:
    s = s.strip()
    return s if len(s) <= _MAX_PART_LABEL_LEN else s[: _MAX_PART_LABEL_LEN - 1] + "…"


def chart_part_bucket_label(rec: NormalizedInvoiceRecord) -> str:
    """Stable label for high-impact frequency bar."""
    lbl = merge_part_display_names(rec)
    if lbl:
        return _trunc(lbl)
    cat = categorize_part(rec)
    if cat != "Other":
        return cat
    if rec.job_type and rec.job_type.strip():
        return _trunc(rec.job_type.strip())
    return "Other (job record)"


def split_regular_ot_hours(rec: NormalizedInvoiceRecord) -> tuple[float | None, float | None]:
    """
    Hours suitable for stacking: (regular, ot). None pair when ambiguous for chart math.
    """
    h_raw = rec.hours_on_site
    if h_raw is None:
        return None, None
    H = float(h_raw)
    ot_abs = rec.overtime_hours

    if ot_abs is not None:
        Ot = min(float(ot_abs), H)
        return max(0.0, H - Ot), Ot

    flag = rec.overtime_occurred
    if flag == NO:
        return H, 0.0
    # Yes / Unknown without numeric OT
    return None, None


@dataclass
class _DayChartAgg:
    job_count: int = 0
    jobs_with_hours: int = 0
    hours_sum: float = 0.0
    hours_any_missing_row: bool = False
    regular_sum: float = 0.0
    ot_sum: float = 0.0
    split_jobs: int = 0  # jobs with hours that produced a regular/ot pair
    split_incomplete_day: bool = False
    temp_high_best: float | None = None
    extremes: list[str | None] = None

    def __post_init__(self) -> None:
        if self.extremes is None:
            self.extremes = []


def _ingest_daily_aggs(batch: IngestBatch) -> dict[date, _DayChartAgg]:
    bucket: defaultdict[date, _DayChartAgg] = defaultdict(_DayChartAgg)
    for rec in batch.rows:
        if rec.date is None:
            continue
        d = rec.date
        agg = bucket[d]
        agg.job_count += 1

        if rec.hours_on_site is None:
            agg.hours_any_missing_row = True
        else:
            agg.jobs_with_hours += 1
            agg.hours_sum += float(rec.hours_on_site)

        reg, ot = split_regular_ot_hours(rec)
        if reg is not None and ot is not None:
            agg.regular_sum += reg
            agg.ot_sum += ot
            agg.split_jobs += 1
        else:
            if rec.hours_on_site is not None:
                agg.split_incomplete_day = True

        if rec.temperature_high_f is not None:
            v = float(rec.temperature_high_f)
            if agg.temp_high_best is None or v > agg.temp_high_best:
                agg.temp_high_best = v
        agg.extremes.append(rec.extreme_conditions_flag)

    return dict(bucket)


def _sorted_dates(day_map: dict[date, _DayChartAgg]) -> list[date]:
    return sorted(day_map.keys())


def _stack_split_complete(agg: _DayChartAgg) -> bool:
    """True when every job that day logged hours supports a numeric regular/ot split."""
    if agg.job_count == 0 or agg.jobs_with_hours == 0:
        return False
    if agg.hours_any_missing_row:
        return False
    if agg.jobs_with_hours != agg.job_count:
        return False
    if agg.split_incomplete_day:
        return False
    return agg.split_jobs == agg.jobs_with_hours


def build_tab5_high_impact_parts_bar(
    batch: IngestBatch,
) -> tuple[dict[str, str | float | int], ...]:
    """Bar-series rows: Label + Count (high-impact rows from job history)."""
    counts: defaultdict[str, int] = defaultdict(int)
    for rec in batch.rows:
        if not high_impact_flag(rec):
            continue
        counts[chart_part_bucket_label(rec)] += 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))
    return tuple({"label": k, "count": int(v)} for k, v in ranked)


def build_tab5_stacked_hours_by_day(batch: IngestBatch) -> tuple[dict[str, str | float | bool], ...]:
    """
    Daily regular vs overtime hours for stacked bar (Tab 5).
    `split_complete` False → Phase 6 should gray out stack or annotate.
    """
    day_map = _ingest_daily_aggs(batch)
    out: list[dict[str, str | float | bool]] = []
    for d in _sorted_dates(day_map):
        agg = day_map[d]
        out.append(
            {
                "date": d.isoformat(),
                "regular_hours": float(round(agg.regular_sum, 4)),
                "overtime_hours": float(round(agg.ot_sum, 4)),
                "split_complete": _stack_split_complete(agg),
                "jobs_in_split": agg.split_jobs,
            },
        )
    return tuple(out)


def _temperature_display(v: float | None) -> str:
    if v is None:
        return UNAVAILABLE
    if abs(v - round(v)) < 1e-6:
        return str(int(round(v)))
    return f"{v:.1f}".rstrip("0").rstrip(".")


def build_tab6_combo_by_day(
    batch: IngestBatch,
    *,
    bar_metric: ComboBarMetric = "hours",
) -> tuple[dict[str, str | float | bool], ...]:
    """
    Bars = jobs or onsite hours per day (owner-selectable heuristic); line = daily high temperature.
    """
    day_map = _ingest_daily_aggs(batch)
    out: list[dict[str, str | float | bool]] = []
    for d in _sorted_dates(day_map):
        agg = day_map[d]
        if bar_metric == "jobs":
            bar_val = float(agg.job_count)
        else:
            bar_val = float(round(agg.hours_sum, 4))

        incomplete_hours = agg.hours_any_missing_row if bar_metric == "hours" else False

        out.append(
            {
                "date": d.isoformat(),
                "combo_bar_metric": bar_metric,
                "bar_value": bar_val,
                "bar_metric_incomplete": incomplete_hours if bar_metric == "hours" else False,
                "temperature_high_line": _temperature_display(agg.temp_high_best),
                "temperature_high_numeric": float(agg.temp_high_best)
                if agg.temp_high_best is not None
                else None,
                "extreme_day_indicator": rollup_extreme_for_day(agg.extremes or []),
            },
        )
    return tuple(out)


def build_tab6_ripple_by_day(batch: IngestBatch) -> tuple[dict[str, str | float | bool | int], ...]:
    """
    Contiguous calendar window with workload + stacked hours + ripple highlight band.
    Event rule: Extreme = Yes OR OT sum >= 4h OR jobs >= 6 on a day; highlights that day plus next two.
    """
    day_map = _ingest_daily_aggs(batch)
    if not day_map:
        return ()

    ds = _sorted_dates(day_map)
    start, end = ds[0], ds[-1]

    rows: list[dict[str, str | float | bool | int]] = []
    cur = start
    seq = 0
    seeds: list[int] = []

    while cur <= end:
        agg = day_map.get(cur)
        if agg:
            ext_roll = rollup_extreme_for_day(agg.extremes or [])
            rows.append(
                {
                    "sequence_index": seq,
                    "date": cur.isoformat(),
                    "job_count": agg.job_count,
                    "total_hours_sum": float(round(agg.hours_sum, 4)),
                    "hours_incomplete_some_jobs": bool(agg.hours_any_missing_row),
                    "regular_hours": float(round(agg.regular_sum, 4)),
                    "overtime_hours": float(round(agg.ot_sum, 4)),
                    "stack_split_complete": _stack_split_complete(agg),
                    "temperature_high_numeric": float(agg.temp_high_best)
                    if agg.temp_high_best is not None
                    else None,
                    "temperature_high_display": _temperature_display(agg.temp_high_best),
                    "extreme_condition_day": ext_roll,
                },
            )
            ext_ok = ext_roll == YES
            ot_hot = agg.ot_sum >= 4.0
            busy = agg.job_count >= 6
            if ext_ok or ot_hot or busy:
                seeds.append(seq)
        else:
            rows.append(
                {
                    "sequence_index": seq,
                    "date": cur.isoformat(),
                    "job_count": 0,
                    "total_hours_sum": 0.0,
                    "hours_incomplete_some_jobs": False,
                    "regular_hours": 0.0,
                    "overtime_hours": 0.0,
                    "stack_split_complete": True,
                    "temperature_high_numeric": None,
                    "temperature_high_display": UNAVAILABLE,
                    "extreme_condition_day": UNKNOWN,
                },
            )
        seq += 1
        cur = cur + timedelta(days=1)

    highlight: set[int] = set()
    for s in seeds:
        for off in range(0, 3):
            j = s + off
            if j < len(rows):
                highlight.add(j)

    finalized: list[dict[str, str | float | bool | int]] = []
    for i, raw in enumerate(rows):
        finalized.append({**raw, "ripple_highlight_band": bool(i in highlight)})

    return tuple(finalized)


@dataclass(frozen=True, slots=True)
class ChartDataBundle:
    tab5_high_impact_parts_bar: tuple[dict[str, str | float | int], ...]
    tab5_stacked_hours_by_day: tuple[dict[str, str | float | bool], ...]
    tab6_combo_by_day: tuple[dict[str, str | float | bool], ...]
    tab6_ripple_by_day: tuple[dict[str, str | float | bool | int], ...]
    meta: dict[str, str | bool | int | float]


def build_chart_series(
    batch: IngestBatch,
    *,
    combo_bar_metric: ComboBarMetric = "hours",
) -> ChartDataBundle:
    omit = sum(1 for rec in batch.rows if rec.date is None)
    b5_hi = build_tab5_high_impact_parts_bar(batch)
    b5_st = build_tab5_stacked_hours_by_day(batch)
    b6 = build_tab6_combo_by_day(batch, bar_metric=combo_bar_metric)
    b7 = build_tab6_ripple_by_day(batch)
    meta = {
        "combo_bar_metric": combo_bar_metric,
        "rows_missing_chart_date": omit,
        "tab5_hi_part_buckets": len(b5_hi),
        "tab6_ripple_calendar_days": len(b7),
    }
    return ChartDataBundle(b5_hi, b5_st, b6, b7, meta)


def chart_bundle_summary(bundle: ChartDataBundle) -> dict[str, int | float | str]:
    return {
        "tab5_hp_bar_rows": len(bundle.tab5_high_impact_parts_bar),
        "tab5_stack_days": len(bundle.tab5_stacked_hours_by_day),
        "tab6_combo_days": len(bundle.tab6_combo_by_day),
        "tab6_ripple_days": len(bundle.tab6_ripple_by_day),
        **{k: v for k, v in bundle.meta.items()},
    }
