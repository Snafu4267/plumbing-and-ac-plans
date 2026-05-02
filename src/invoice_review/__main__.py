"""CLI entry (phase 6 will add full `pipeline`; phase 1: `ingest`)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from invoice_review.ingest import ingest_summary, load_invoice_csv
from invoice_review.job_time_tabs import build_job_time_tabs, job_time_tabs_summary
from invoice_review.parts_period_tabs import build_parts_period_tabs, parts_period_summary
from invoice_review.chart_series import build_chart_series, chart_bundle_summary
from invoice_review.patterns_tab import (
    build_patterns_observed,
    load_pattern_thresholds_json,
    patterns_tab_summary,
)
from invoice_review.source_profiles import get_source_profile
from invoice_review.workbook_export import write_invoice_review_workbook


def _add_source_profile_arg(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--source-profile",
        metavar="NAME",
        default=None,
        help=(
            "Vendor/export CSV layout: merges extra header spellings registered in code "
            "(invoice_review.source_profiles). Omit for universal defaults."
        ),
    )


def _source_profile_opt(args: argparse.Namespace):
    raw = getattr(args, "source_profile", None)
    if raw is None or not str(raw).strip():
        return None
    return get_source_profile(str(raw).strip())


def _add_pattern_thresholds_arg(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--pattern-thresholds",
        type=Path,
        default=None,
        metavar="FILE",
        help=(
            "Optional JSON object with PatternThresholds field overrides "
            "(merged over defaults)."
        ),
    )


def _pattern_threshold_opt(args: argparse.Namespace):
    path = getattr(args, "pattern_thresholds", None)
    if path is None:
        return None
    return load_pattern_thresholds_json(path)


def _cmd_ingest(argv: list[str]) -> int:
    p = argparse.ArgumentParser(
        prog="python -m invoice_review ingest",
        description="Phase 1: load invoices.csv with flexible headers; never drop incomplete rows.",
    )
    p.add_argument("--input", "-i", type=Path, required=True, help="Path to CSV (UTF-8 BOM ok).")
    p.add_argument(
        "--trade",
        choices=("plumbing", "ac", "both"),
        default="ac",
        help="Stored on batch metadata for downstream phases (ingest does not filter).",
    )
    p.add_argument(
        "--mode",
        choices=("test", "full"),
        default="test",
        help="Stored on batch metadata only.",
    )
    p.add_argument(
        "--summary-json",
        action="store_true",
        help="Print ingest summary JSON to stdout.",
    )
    _add_source_profile_arg(p)
    args = p.parse_args(argv)

    prof = _source_profile_opt(args)
    batch = load_invoice_csv(
        args.input, trade=args.trade, mode=args.mode, source_profile=prof
    )
    summ = ingest_summary(batch)
    if args.summary_json:
        print(json.dumps(summ, indent=2))
        sys.stdout.write("\n")
    print(
        f"Ingest rows: {summ['row_count']} | warnings: {summ['warning_count']} "
        f"| trade={summ['trade']} mode={summ['mode']}",
        file=sys.stderr,
    )
    print(f"Source: {summ['source']}", file=sys.stderr)
    return 0


def _cmd_tabs(argv: list[str]) -> int:
    """Phase 2: build Tab 1 + Tab 2 row payloads (dry-run diagnostics)."""
    p = argparse.ArgumentParser(
        prog="python -m invoice_review tabs",
        description=(
            "Phase 2: after ingest, derive What Happened + When It Happened tab-ready rows "
            "(JSON preview only; workbook assembly is phase 6)."
        ),
    )
    p.add_argument("--input", "-i", type=Path, required=True)
    p.add_argument(
        "--trade",
        choices=("plumbing", "ac", "both"),
        default="ac",
        help="Passes through ingest metadata (reserved for downstream).",
    )
    p.add_argument(
        "--mode",
        choices=("test", "full"),
        default="test",
        help="Passes through ingest metadata (reserved for downstream).",
    )
    p.add_argument(
        "--preview-rows",
        type=int,
        default=2,
        help="Include first N tab rows in stdout JSON preview.",
    )
    _add_source_profile_arg(p)
    args = p.parse_args(argv)

    prof = _source_profile_opt(args)
    batch = load_invoice_csv(
        args.input, trade=args.trade, mode=args.mode, source_profile=prof
    )
    bundle = build_job_time_tabs(batch)
    n = max(0, int(args.preview_rows))
    outline = {
        "ingest": ingest_summary(batch),
        "tabs": job_time_tabs_summary(bundle),
        "preview": {
            "tab1_rows": list(bundle.tab1_rows[:n]),
            "tab2_rows": list(bundle.tab2_rows[:n]),
        },
    }
    print(json.dumps(outline, indent=2))
    sys.stdout.write("\n")
    print(
        f"Tab rows: tab1={len(bundle.tab1_rows)} tab2={len(bundle.tab2_rows)} | "
        f"ingest warnings={len(batch.warnings)}",
        file=sys.stderr,
    )
    return 0


def _cmd_parts(argv: list[str]) -> int:
    """Phase 3: Parts Impact + Period Snapshot tab rows (JSON preview)."""
    p = argparse.ArgumentParser(
        prog="python -m invoice_review parts",
        description="Phase 3: derive Tab 3 (parts) and Tab 4 (daily rollup) row payloads.",
    )
    p.add_argument("--input", "-i", type=Path, required=True)
    p.add_argument("--trade", choices=("plumbing", "ac", "both"), default="ac")
    p.add_argument("--mode", choices=("test", "full"), default="test")
    p.add_argument("--preview-rows", type=int, default=2)
    _add_source_profile_arg(p)
    args = p.parse_args(argv)

    prof = _source_profile_opt(args)
    batch = load_invoice_csv(
        args.input, trade=args.trade, mode=args.mode, source_profile=prof
    )
    bundle = build_parts_period_tabs(batch)
    n = max(0, int(args.preview_rows))
    outline = {
        "ingest": ingest_summary(batch),
        "tabs": parts_period_summary(bundle),
        "preview": {
            "tab3_rows": list(bundle.tab3_rows[:n]),
            "tab4_rows": list(bundle.tab4_rows[:n]),
        },
    }
    print(json.dumps(outline, indent=2))
    sys.stdout.write("\n")
    print(
        f"Parts/period: tab3={len(bundle.tab3_rows)} tab4={len(bundle.tab4_rows)} "
        f"| ingest warnings={len(batch.warnings)}",
        file=sys.stderr,
    )
    return 0


def _cmd_charts(argv: list[str]) -> int:
    """Phase 4: chart datasets for Tab 5 + Tab 6 (JSON preview; charts drawn in Phase 6)."""
    p = argparse.ArgumentParser(
        prog="python -m invoice_review charts",
        description=(
            "Build bar/stack/combo/ripple datasets from ingested jobs (excel chart wiring later)."
        ),
    )
    p.add_argument("--input", "-i", type=Path, required=True)
    p.add_argument("--trade", choices=("plumbing", "ac", "both"), default="ac")
    p.add_argument("--mode", choices=("test", "full"), default="test")
    p.add_argument(
        "--combo-bar",
        choices=("hours", "jobs"),
        default="hours",
        help="Tab 6 combo: bar height sums onsite hours vs job counts.",
    )
    p.add_argument("--preview-rows", type=int, default=3)
    _add_source_profile_arg(p)
    args = p.parse_args(argv)

    prof = _source_profile_opt(args)
    batch = load_invoice_csv(
        args.input, trade=args.trade, mode=args.mode, source_profile=prof
    )
    bundle = build_chart_series(batch, combo_bar_metric=args.combo_bar)
    n = max(0, int(args.preview_rows))
    outline = {
        "ingest": ingest_summary(batch),
        "charts": chart_bundle_summary(bundle),
        "preview": {
            "tab5_high_impact_parts_bar": list(bundle.tab5_high_impact_parts_bar[:n]),
            "tab5_stacked_hours_by_day": list(bundle.tab5_stacked_hours_by_day[:n]),
            "tab6_combo_by_day": list(bundle.tab6_combo_by_day[:n]),
            "tab6_ripple_by_day": list(bundle.tab6_ripple_by_day[:n]),
        },
    }
    print(json.dumps(outline, indent=2, default=str))
    sys.stdout.write("\n")
    print(
        f"Charts: HiP buckets={bundle.meta['tab5_hi_part_buckets']} stack_days="
        f"{len(bundle.tab5_stacked_hours_by_day)} ripple_days="
        f"{bundle.meta['tab6_ripple_calendar_days']} | ingest warnings="
        f"{len(batch.warnings)}",
        file=sys.stderr,
    )
    return 0


def _cmd_patterns(argv: list[str]) -> int:
    """Phase 5: Tab 7 descriptive pattern lines (JSON preview)."""
    p = argparse.ArgumentParser(
        prog="python -m invoice_review patterns",
        description="Build workbook Tab 7 observations from history (no advice, no scoring).",
    )
    p.add_argument("--input", "-i", type=Path, required=True)
    p.add_argument("--trade", choices=("plumbing", "ac", "both"), default="ac")
    p.add_argument("--mode", choices=("test", "full"), default="test")
    p.add_argument(
        "--combo-bar",
        choices=("hours", "jobs"),
        default="hours",
        help="Same metric as Tab 6 combo when synthesizing chart-linked signals.",
    )
    p.add_argument("--preview-rows", type=int, default=20)
    _add_source_profile_arg(p)
    _add_pattern_thresholds_arg(p)
    args = p.parse_args(argv)

    prof = _source_profile_opt(args)
    pth = _pattern_threshold_opt(args)
    batch = load_invoice_csv(
        args.input, trade=args.trade, mode=args.mode, source_profile=prof
    )
    bundle = build_patterns_observed(
        batch,
        combo_bar_metric=args.combo_bar,
        pattern_thresholds=pth,
    )
    n = max(0, int(args.preview_rows))
    outline = {
        "ingest": ingest_summary(batch),
        "patterns": patterns_tab_summary(bundle),
        "preview": {"tab7_observations": list(bundle.tab7_rows[:n])},
    }
    print(json.dumps(outline, indent=2))
    sys.stdout.write("\n")
    print(
        f"Patterns: observations={len(bundle.tab7_rows)} | ripple_days="
        f"{bundle.meta['ripple_calendar_days']} | ingest warnings={len(batch.warnings)}",
        file=sys.stderr,
    )
    return 0


def _cmd_pipeline(argv: list[str]) -> int:
    """Phase 6: ingest → Excel workbook (.xlsx) covering all seven tabs."""
    p = argparse.ArgumentParser(
        prog="python -m invoice_review pipeline",
        description=(
            "Build the full Invoice Review workbook: Tabs 1–4 job tables, Tabs 5–6 chart "
            "datasets (tables—chart drawing optional), Tab 7 pattern notes."
        ),
    )
    p.add_argument("--input", "-i", type=Path, required=True, help="Source invoices CSV (UTF-8 BOM ok).")
    p.add_argument(
        "--output",
        "-o",
        type=Path,
        required=True,
        help="Destination workbook path (must end with .xlsx).",
    )
    p.add_argument("--trade", choices=("plumbing", "ac", "both"), default="ac")
    p.add_argument("--mode", choices=("test", "full"), default="test")
    p.add_argument(
        "--combo-bar",
        choices=("hours", "jobs"),
        default="hours",
        help="Combo + pattern signals keyed to this bar metric where relevant.",
    )
    _add_source_profile_arg(p)
    _add_pattern_thresholds_arg(p)
    args = p.parse_args(argv)

    if args.output.suffix.lower() != ".xlsx":
        print(
            "Choose an output filename ending with .xlsx (Excel workbook format).",
            file=sys.stderr,
        )
        return 2

    prof = _source_profile_opt(args)
    pth = _pattern_threshold_opt(args)
    batch = load_invoice_csv(
        args.input, trade=args.trade, mode=args.mode, source_profile=prof
    )
    dest = write_invoice_review_workbook(
        args.output,
        batch,
        combo_bar_metric=args.combo_bar,
        pattern_thresholds=pth,
    )

    outline = {
        "ingest": ingest_summary(batch),
        "written": str(dest),
        "combo_bar_metric": args.combo_bar,
        "pattern_thresholds_file": str(args.pattern_thresholds)
        if args.pattern_thresholds
        else None,
    }
    print(json.dumps(outline, indent=2))
    sys.stdout.write("\n")
    print(
        f"Saved workbook: {dest} | ingest rows={outline['ingest']['row_count']} "
        f"| warnings={outline['ingest']['warning_count']}",
        file=sys.stderr,
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if not argv:
        print(
            "Usage: python -m invoice_review ingest|tabs|parts|charts|patterns|pipeline -i … [-o …]",
            file=sys.stderr,
        )
        return 2
    if argv[0] == "ingest":
        return _cmd_ingest(argv[1:])
    if argv[0] == "tabs":
        return _cmd_tabs(argv[1:])
    if argv[0] == "parts":
        return _cmd_parts(argv[1:])
    if argv[0] == "charts":
        return _cmd_charts(argv[1:])
    if argv[0] == "patterns":
        return _cmd_patterns(argv[1:])
    if argv[0] == "pipeline":
        return _cmd_pipeline(argv[1:])
    print(
        f"Unknown command {argv[0]!r}. Try: ingest | tabs | parts | charts | patterns | pipeline",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
