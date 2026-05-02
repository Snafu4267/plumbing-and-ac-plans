"""Phase 5: Tab 7 — Patterns Observed (descriptive only, no prescriptions)."""

from __future__ import annotations

import json
from dataclasses import dataclass, fields, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Mapping

from invoice_review.chart_series import ChartDataBundle, ComboBarMetric, build_chart_series
from invoice_review.job_time_tabs import UNKNOWN, resolved_time_band_for_tab2
from invoice_review.parts_period_tabs import YES, high_impact_flag, rollup_extreme_for_day
from invoice_review.schema import IngestBatch, NormalizedInvoiceRecord

TAB7_COLUMNS: tuple[str, ...] = ("Observation",)

_EVENING_LATE = frozenset({"Evening", "After Hours"})


@dataclass(frozen=True, slots=True)
class PatternThresholds:
    """
    Tune pattern detection without code edits; load partial JSON via ``load_pattern_thresholds_json``.

    Defaults mirror the original shipped heuristics (conservative / owner-safe).
    """

    # Sparse Tab7 line when no other pattern lines fired and dated rows are below this count.
    sparse_dated_jobs_lt: int = 3

    # Extreme-day → next-day workload (combo hours, days without incomplete hours bar only).
    extreme_follow_min_day_rows: int = 4
    extreme_follow_median_ratio: float = 1.2
    extreme_follow_spike_ratio: float = 1.45
    extreme_follow_min_next_day_samples: int = 2
    extreme_follow_strong_count_floor: int = 2

    # Late-day (evening / after hours) share of jobs with overtime logged.
    late_ot_min_overtime_jobs: int = 3
    late_ot_share_threshold: float = 0.34
    late_ot_small_n_max_total: int = 6
    late_ot_small_n_min_late: int = 2
    late_ot_small_n_min_fraction: float = 0.5

    # High-impact job dates clustering.
    hip_cluster_tight_span_days: int = 5
    hip_cluster_wide_min_jobs: int = 3
    hip_cluster_wide_span_days: int = 10
    hip_cluster_max_gap_days: int = 2

    # Distinct calendar days with HIP + extreme flag Yes.
    hip_extreme_min_distinct_days: int = 2

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> PatternThresholds:
        """Merge over defaults; keys not on the dataclass are ignored (typos stay silent)."""
        allowed = {f.name for f in fields(cls)}
        patch = {k: data[k] for k in data if k in allowed}
        base = PatternThresholds()
        return replace(base, **patch) if patch else base


def load_pattern_thresholds_json(path: Path | str) -> PatternThresholds:
    """Load thresholds from a JSON object (may be partial — unspecified fields keep defaults)."""
    p = Path(path)
    raw = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("pattern thresholds file must be a JSON object")
    return PatternThresholds.from_mapping(raw)


def _median(nums: list[float]) -> float:
    if not nums:
        return 0.0
    s = sorted(nums)
    n = len(s)
    mid = n // 2
    if n % 2:
        return float(s[mid])
    return (float(s[mid - 1]) + float(s[mid])) / 2.0


def _has_overtime_logged(rec: NormalizedInvoiceRecord) -> bool:
    raw = getattr(rec, "overtime_occurred", None)
    if raw == YES:
        return True
    oh = getattr(rec, "overtime_hours", None)
    return oh is not None and float(oh) > 1e-9


def _pattern_ripple(bundle: ChartDataBundle) -> str | None:
    rip = bundle.tab6_ripple_by_day
    if not rip:
        return None
    if any(bool(r.get("ripple_highlight_band")) for r in rip):
        return "Periods of strain tended to ripple into neighboring days."
    return None


def _pattern_extreme_then_busier(bundle: ChartDataBundle, th: PatternThresholds) -> str | None:
    """Workload (hours bars) tended higher the day after an extreme-flag day — conservative."""
    rows = bundle.tab6_combo_by_day
    if not rows or rows[0].get("combo_bar_metric") != "hours":
        return None

    by_d: dict[date, dict[str, Any]] = {}
    for r in rows:
        d_s = str(r["date"])
        by_d[date.fromisoformat(d_s)] = r

    day_hours = [
        float(r["bar_value"])
        for r in rows
        if r.get("combo_bar_metric") == "hours" and not r.get("bar_metric_incomplete")
    ]
    if len(day_hours) < th.extreme_follow_min_day_rows:
        return None

    med = _median(day_hours)
    if med <= 0:
        return None

    follows: list[float] = []
    for r in rows:
        if str(r.get("extreme_day_indicator")) != YES:
            continue
        d = date.fromisoformat(str(r["date"]))
        nxt_key = d + timedelta(days=1)
        nxt = by_d.get(nxt_key)
        if nxt is None or nxt.get("bar_metric_incomplete"):
            continue
        if str(nxt.get("combo_bar_metric")) != "hours":
            continue
        follows.append(float(nxt["bar_value"]))

    if len(follows) < th.extreme_follow_min_next_day_samples:
        return None

    strong = sum(1 for h in follows if h > med * th.extreme_follow_median_ratio)
    need = max(th.extreme_follow_strong_count_floor, len(follows) // 2 + 1)
    if strong >= need:
        return "Workload and overtime increased following extreme temperature days."

    high_all = sorted(follows)[-1]
    if high_all >= med * th.extreme_follow_spike_ratio and len(follows) >= th.extreme_follow_min_next_day_samples:
        return "Workload and overtime increased following extreme temperature days."

    return None


def _pattern_late_day_overtime(batch: IngestBatch, th: PatternThresholds) -> str | None:
    late = 0
    total = 0
    for rec in batch.rows:
        if rec.date is None:
            continue
        if not _has_overtime_logged(rec):
            continue
        total += 1
        band = resolved_time_band_for_tab2(rec)
        if band in _EVENING_LATE:
            late += 1

    if total < th.late_ot_min_overtime_jobs:
        return None
    if late / total >= th.late_ot_share_threshold or (
        late >= th.late_ot_small_n_min_late
        and total <= th.late_ot_small_n_max_total
        and late >= total * th.late_ot_small_n_min_fraction
    ):
        return "Late-day jobs accounted for a larger share of overtime."
    return None


def _pattern_hip_cluster_dates(batch: IngestBatch, th: PatternThresholds) -> str | None:
    hips = sorted({r.date for r in batch.rows if r.date is not None and high_impact_flag(r)})
    if len(hips) < 2:
        return None
    span_days = (hips[-1] - hips[0]).days
    tight_window = span_days <= th.hip_cluster_tight_span_days and len(hips) >= 2
    short_gap_near = False
    for prev, curr in zip(hips, hips[1:]):
        if (curr - prev).days <= th.hip_cluster_max_gap_days:
            short_gap_near = True
            break
    wide = len(hips) >= th.hip_cluster_wide_min_jobs and span_days <= th.hip_cluster_wide_span_days
    if tight_window or wide or short_gap_near:
        return "High-impact parts clustered under similar calendar stretches."
    return None


def _pattern_hip_with_extreme_weather(batch: IngestBatch, th: PatternThresholds) -> str | None:
    flagged = []
    for rec in batch.rows:
        if rec.date is None or not high_impact_flag(rec):
            continue
        ex = rollup_extreme_for_day([rec.extreme_conditions_flag])
        if str(ex) == YES:
            flagged.append(rec.date)
    if len(set(flagged)) >= th.hip_extreme_min_distinct_days:
        return "High-impact parts clustered under flagged extreme-condition days."
    return None


def _pattern_sparse_context(batch: IngestBatch, got_any: bool, th: PatternThresholds) -> str | None:
    dated = sum(1 for r in batch.rows if r.date is not None)
    if got_any:
        return None
    if dated < th.sparse_dated_jobs_lt:
        return "Not enough dated jobs in this slice to read reliable patterns from yet."
    return None


def _dedupe_ordered(lines: list[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    out: list[str] = []
    for line in lines:
        if line in seen:
            continue
        seen.add(line)
        out.append(line)
    return tuple(out)


@dataclass(frozen=True, slots=True)
class PatternsTabBundle:
    tab7_rows: tuple[dict[str, str], ...]
    meta: dict[str, str | bool | int | float]


def build_patterns_observed(
    batch: IngestBatch,
    *,
    chart_bundle: ChartDataBundle | None = None,
    combo_bar_metric: ComboBarMetric = "hours",
    pattern_thresholds: PatternThresholds | None = None,
) -> PatternsTabBundle:
    """
    Short, workbook-ready observation lines (`Plumbing Plan.txt` Tab 7).
    Charts are consulted for ripple/combo cues; heuristic gates stay conservative.
    """
    th = pattern_thresholds or PatternThresholds()
    bundle = chart_bundle or build_chart_series(batch, combo_bar_metric=combo_bar_metric)

    lines: list[str | None] = [
        _pattern_extreme_then_busier(bundle, th),
        _pattern_late_day_overtime(batch, th),
        _pattern_hip_cluster_dates(batch, th),
        _pattern_hip_with_extreme_weather(batch, th),
        _pattern_ripple(bundle),
    ]
    condensed = [x for x in lines if x]
    sparse = _pattern_sparse_context(batch, bool(condensed), th)

    merged = _dedupe_ordered([*([sparse] if sparse else []), *condensed])

    meta = {
        "tab7_signals_extreme_follow": lines[0] is not None,
        "tab7_signals_late_ot": lines[1] is not None,
        "tab7_signals_hip_cluster": lines[2] is not None,
        "tab7_signals_hip_extreme": lines[3] is not None,
        "tab7_signals_ripple": lines[4] is not None,
        "combo_bar_metric": combo_bar_metric,
        "ripple_calendar_days": len(bundle.tab6_ripple_by_day),
    }
    rows = tuple({"Observation": t} for t in merged)
    return PatternsTabBundle(tab7_rows=rows, meta=meta)


def patterns_tab_summary(bundle: PatternsTabBundle) -> dict[str, str | bool | int | float]:
    return {"tab7_observation_rows": len(bundle.tab7_rows), **bundle.meta}
