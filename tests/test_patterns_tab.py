from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from invoice_review.patterns_tab import (
    TAB7_COLUMNS,
    PatternThresholds,
    build_patterns_observed,
    load_pattern_thresholds_json,
    patterns_tab_summary,
)
from invoice_review.schema import IngestBatch, NormalizedInvoiceRecord


def _b(*rows: NormalizedInvoiceRecord) -> IngestBatch:
    return IngestBatch(rows=list(rows), warnings=[], trade="ac", mode="test")


def test_tab7_column_contract():
    assert TAB7_COLUMNS == ("Observation",)


def test_sparse_dated_jobs_message():
    batch = _b(
        NormalizedInvoiceRecord(row_index=1, date=date(2026, 1, 1), hours_on_site=1.0),
        NormalizedInvoiceRecord(row_index=2, date=None, hours_on_site=2.0),
    )
    pb = build_patterns_observed(batch)
    texts = [r["Observation"] for r in pb.tab7_rows]
    assert any("Not enough dated jobs" in t for t in texts)


def test_ripple_observation_when_highlight_present():
    batch = _b(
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
    pb = build_patterns_observed(batch)
    assert any("ripple" in r["Observation"].lower() for r in pb.tab7_rows)


def test_late_day_overtime_observation():
    """Evening / after-hours band with logged overtime — descriptive line only."""
    base = dict(
        hours_on_site=3.0,
        overtime_occurred="Yes",
        part_name="routine call",
    )
    batch = _b(
        NormalizedInvoiceRecord(
            row_index=1, date=date(2026, 3, 1), job_start_local="19:30", **base
        ),
        NormalizedInvoiceRecord(
            row_index=2, date=date(2026, 3, 2), job_start_local="22:00", **base
        ),
        NormalizedInvoiceRecord(
            row_index=3, date=date(2026, 3, 3), job_start_local="08:00", **base
        ),
        NormalizedInvoiceRecord(
            row_index=4, date=date(2026, 3, 4), job_start_local="09:00", **base
        ),
    )
    pb = build_patterns_observed(batch)
    assert any("Late-day" in r["Observation"] for r in pb.tab7_rows)


def test_high_impact_cluster_and_extreme_overlap():
    batch = _b(
        NormalizedInvoiceRecord(
            row_index=1,
            date=date(2026, 4, 1),
            part_name="compressor swap",
            extreme_conditions_flag="Yes",
            hours_on_site=4,
            overtime_occurred="No",
        ),
        NormalizedInvoiceRecord(
            row_index=2,
            date=date(2026, 4, 2),
            part_name="condenser motor",
            extreme_conditions_flag="Yes",
            hours_on_site=3,
            overtime_occurred="No",
        ),
        NormalizedInvoiceRecord(
            row_index=3,
            date=date(2026, 4, 10),
            part_name="tape",
            hours_on_site=1,
            overtime_occurred="No",
        ),
    )
    pb = build_patterns_observed(batch)
    obs_text = " ".join(r["Observation"] for r in pb.tab7_rows)
    assert "High-impact" in obs_text
    assert "extreme" in obs_text.lower() or "cluster" in obs_text.lower()


def test_workload_after_extreme_temperature_days():
    rows: list[NormalizedInvoiceRecord] = []
    specs = [
        (0, 2.0, "No"),
        (1, 1.0, "Yes"),
        (2, 18.0, "No"),
        (3, 2.0, "No"),
        (4, 1.5, "Yes"),
        (5, 17.0, "No"),
        (6, 2.5, "No"),
        (7, 2.0, "No"),
    ]
    for idx, (doff, hrs, ex) in enumerate(specs, start=1):
        d = date(2026, 5, 1) + timedelta(days=doff)
        rows.append(
            NormalizedInvoiceRecord(
                row_index=idx,
                date=d,
                hours_on_site=hrs,
                extreme_conditions_flag=ex,
                overtime_hours=0.0,
                overtime_occurred="No",
            )
        )
    batch = _b(*rows)
    pb = build_patterns_observed(batch)
    assert any(
        "extreme temperature" in r["Observation"].lower() for r in pb.tab7_rows
    )


def test_patterns_tab_summary_shape():
    pb = build_patterns_observed(_b())
    s = patterns_tab_summary(pb)
    assert "tab7_observation_rows" in s
    assert "tab7_signals_ripple" in s


def test_pattern_thresholds_from_mapping_ignores_unknown_keys():
    th = PatternThresholds.from_mapping(
        {"late_ot_share_threshold": 0.1, "_not_a_field": 99},
    )
    assert th.late_ot_share_threshold == 0.1
    assert th.sparse_dated_jobs_lt == PatternThresholds().sparse_dated_jobs_lt


def test_load_pattern_thresholds_json_fixture():
    p = Path(__file__).resolve().parent / "fixtures" / "pattern_thresholds_partial.json"
    th = load_pattern_thresholds_json(p)
    assert th.late_ot_share_threshold == 0.05


def test_late_ot_share_threshold_tune_splits_default_vs_relaxed():
    common = dict(hours_on_site=3.0, overtime_occurred="Yes", part_name="routine call")
    batch = _b(
        NormalizedInvoiceRecord(
            1,
            date=date(2026, 6, 1),
            job_start_local="08:00",
            **common,
        ),
        NormalizedInvoiceRecord(
            2,
            date=date(2026, 6, 2),
            job_start_local="09:30",
            **common,
        ),
        NormalizedInvoiceRecord(
            3,
            date=date(2026, 6, 3),
            job_start_local="10:15",
            **common,
        ),
        NormalizedInvoiceRecord(
            4,
            date=date(2026, 6, 4),
            job_start_local="19:45",
            **common,
        ),
    )
    default_txt = " ".join(r["Observation"] for r in build_patterns_observed(batch).tab7_rows)
    assert "Late-day" not in default_txt

    tuned = PatternThresholds(late_ot_share_threshold=0.24)
    relaxed_txt = " ".join(
        r["Observation"] for r in build_patterns_observed(batch, pattern_thresholds=tuned).tab7_rows
    )
    assert "Late-day" in relaxed_txt
