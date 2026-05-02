"""Phase 6: assemble the 7-tab invoice review workbook (openpyxl)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Mapping, Sequence

from invoice_review.chart_series import ChartDataBundle, ComboBarMetric, build_chart_series
from invoice_review.job_time_tabs import (
    TAB1_COLUMNS,
    TAB2_COLUMNS,
    build_job_time_tabs,
)
from invoice_review.parts_period_tabs import TAB3_COLUMNS, TAB4_COLUMNS, build_parts_period_tabs
from invoice_review.patterns_tab import (
    PatternThresholds,
    TAB7_COLUMNS,
    build_patterns_observed,
)
from invoice_review.schema import IngestBatch

_XLSX_ILLEGAL_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

# Row-1 banner per Plumbing Plan (full wording). Worksheet tab names are shortened for Excel’s 31-char limit.
SHEET_BANNERS: tuple[str, ...] = (
    "What Happened (Jobs & Cost)",
    "When It Happened (Time & Conditions)",
    "Parts Impact (High-Cost Focus)",
    "Period Snapshot",
    "Charts – What Hit Us",
    "Charts – Conditions & Ripple",
    "Patterns Observed",
)

# Worksheet `.title` values (unique, Excel-safe, ≤31 chars).
SHEET_TABS: tuple[str, ...] = (
    "What Happened (Jobs & Cost)",
    "When It Happened (T&C)",
    "Parts Impact (Hi-Cost)",
    "Period Snapshot",
    "Charts - What Hit Us",
    "Charts - Cond & Ripple",
    "Patterns Observed",
)


def _scalar_xlsx(value: Any) -> Any:
    if isinstance(value, str):
        return _XLSX_ILLEGAL_CTRL.sub("", value)
    if isinstance(value, bool):
        return value
    if value is None:
        return ""
    return value


def _write_title_row(ws: Any, title: str, *, col_span: int = 8) -> int:
    """Merge first row for banner; return next usable 1-based row index."""
    from openpyxl.styles import Font

    top = ws.cell(row=1, column=1, value=_scalar_xlsx(title))
    top.font = Font(bold=True)
    if col_span > 1:
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=col_span)
    return 3


def _write_table(
    ws: Any,
    start_row: int,
    headers: Sequence[str],
    rows: Sequence[Mapping[str, Any]],
) -> int:
    """Write header + body; return next empty row index after the table."""
    r = start_row
    for c, h in enumerate(headers, start=1):
        ws.cell(row=r, column=c, value=_scalar_xlsx(h))
    r += 1
    for row in rows:
        for c, h in enumerate(headers, start=1):
            ws.cell(row=r, column=c, value=_scalar_xlsx(row.get(h)))
        r += 1
    return r


def _tab5_bar_excel(chart: ChartDataBundle) -> tuple[tuple[str, ...], list[dict[str, Any]]]:
    headers = ("Part label", "Count of high-impact jobs")
    out = [
        {"Part label": str(r["label"]), "Count of high-impact jobs": int(r["count"])}
        for r in chart.tab5_high_impact_parts_bar
    ]
    return headers, out


def _tab5_stack_excel(chart: ChartDataBundle) -> tuple[tuple[str, ...], list[dict[str, Any]]]:
    headers = (
        "Date",
        "Regular hours",
        "Overtime hours",
        "Split complete",
        "Jobs in split",
    )
    out: list[dict[str, Any]] = []
    for r in chart.tab5_stacked_hours_by_day:
        out.append(
            {
                "Date": str(r["date"]),
                "Regular hours": float(r["regular_hours"]),
                "Overtime hours": float(r["overtime_hours"]),
                "Split complete": bool(r["split_complete"]),
                "Jobs in split": int(r["jobs_in_split"]),
            }
        )
    return headers, out


def _tab6_combo_excel(chart: ChartDataBundle) -> tuple[tuple[str, ...], list[dict[str, Any]]]:
    headers = (
        "Date",
        "Bar metric",
        "Bar value",
        "Hours metric incomplete",
        "Temperature high (display)",
        "Temperature high (number)",
        "Extreme day roll-up",
    )
    out: list[dict[str, Any]] = []
    for r in chart.tab6_combo_by_day:
        out.append(
            {
                "Date": str(r["date"]),
                "Bar metric": str(r["combo_bar_metric"]),
                "Bar value": float(r["bar_value"]),
                "Hours metric incomplete": bool(r["bar_metric_incomplete"]),
                "Temperature high (display)": str(r["temperature_high_line"]),
                "Temperature high (number)": r["temperature_high_numeric"],
                "Extreme day roll-up": str(r["extreme_day_indicator"]),
            }
        )
    return headers, out


def _tab6_ripple_excel(chart: ChartDataBundle) -> tuple[tuple[str, ...], list[dict[str, Any]]]:
    headers = (
        "Sequence",
        "Date",
        "Job count",
        "Total hours",
        "Hours incomplete (some jobs)",
        "Regular hours",
        "Overtime hours",
        "Stack split complete",
        "Temp high (number)",
        "Temp high (display)",
        "Extreme condition day",
        "Ripple highlight band",
    )
    out: list[dict[str, Any]] = []
    for r in chart.tab6_ripple_by_day:
        out.append(
            {
                "Sequence": int(r["sequence_index"]),
                "Date": str(r["date"]),
                "Job count": int(r["job_count"]),
                "Total hours": float(r["total_hours_sum"]),
                "Hours incomplete (some jobs)": bool(r["hours_incomplete_some_jobs"]),
                "Regular hours": float(r["regular_hours"]),
                "Overtime hours": float(r["overtime_hours"]),
                "Stack split complete": bool(r["stack_split_complete"]),
                "Temp high (number)": r["temperature_high_numeric"],
                "Temp high (display)": str(r["temperature_high_display"]),
                "Extreme condition day": str(r["extreme_condition_day"]),
                "Ripple highlight band": bool(r["ripple_highlight_band"]),
            }
        )
    return headers, out


def build_invoice_workbook(
    batch: IngestBatch,
    *,
    combo_bar_metric: ComboBarMetric = "hours",
    pattern_thresholds: PatternThresholds | None = None,
) -> Any:
    """
    Build an openpyxl ``Workbook`` with all seven tabs (data tables; chart objects optional later).
    Caller saves with ``wb.save(path)``.
    """
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font
    except ImportError as e:  # pragma: no cover
        raise RuntimeError(
            "openpyxl is required for invoice workbook export; install the project with pip."
        ) from e

    job_bundle = build_job_time_tabs(batch)
    parts_bundle = build_parts_period_tabs(batch)
    chart_bundle = build_chart_series(batch, combo_bar_metric=combo_bar_metric)
    patterns_bundle = build_patterns_observed(
        batch,
        chart_bundle=chart_bundle,
        combo_bar_metric=combo_bar_metric,
        pattern_thresholds=pattern_thresholds,
    )

    wb = Workbook()
    wb.active.title = SHEET_TABS[0]

    def prep_sheet(idx: int) -> tuple[Any, int]:
        if idx == 0:
            ws_title = wb.active
        else:
            ws_title = wb.create_sheet(title=SHEET_TABS[idx])
        start = _write_title_row(ws_title, SHEET_BANNERS[idx])
        return ws_title, start

    # Tab 1 & 2
    ws1, r1 = prep_sheet(0)
    _write_table(ws1, r1, TAB1_COLUMNS, job_bundle.tab1_rows)

    ws2, r2 = prep_sheet(1)
    _write_table(ws2, r2, TAB2_COLUMNS, job_bundle.tab2_rows)

    ws3, r3 = prep_sheet(2)
    _write_table(ws3, r3, TAB3_COLUMNS, parts_bundle.tab3_rows)

    ws4, r4 = prep_sheet(3)
    _write_table(ws4, r4, TAB4_COLUMNS, parts_bundle.tab4_rows)

    ws5, r5 = prep_sheet(4)
    h5a, rows5a = _tab5_bar_excel(chart_bundle)
    cur = _write_table(ws5, r5, h5a, rows5a)
    ws5.cell(row=cur + 1, column=1, value="Stacked hours by day").font = Font(bold=True)
    h5b, rows5b = _tab5_stack_excel(chart_bundle)
    _write_table(ws5, cur + 2, h5b, rows5b)

    ws6, r6 = prep_sheet(5)
    h6a, rows6a = _tab6_combo_excel(chart_bundle)
    cur6 = _write_table(ws6, r6, h6a, rows6a)
    ws6.cell(row=cur6 + 1, column=1, value="Rolling / ripple (calendar fill)").font = Font(bold=True)
    h6b, rows6b = _tab6_ripple_excel(chart_bundle)
    _write_table(ws6, cur6 + 2, h6b, rows6b)

    ws7, r7 = prep_sheet(6)
    _write_table(ws7, r7, TAB7_COLUMNS, patterns_bundle.tab7_rows)

    return wb


def write_invoice_review_workbook(
    path: Path | str,
    batch: IngestBatch,
    *,
    combo_bar_metric: ComboBarMetric = "hours",
    pattern_thresholds: PatternThresholds | None = None,
) -> Path:
    """Build workbook and save to ``path``; returns resolved path."""
    p = Path(path).resolve()
    p.parent.mkdir(parents=True, exist_ok=True)
    wb = build_invoice_workbook(
        batch,
        combo_bar_metric=combo_bar_metric,
        pattern_thresholds=pattern_thresholds,
    )
    wb.save(str(p))
    return p
