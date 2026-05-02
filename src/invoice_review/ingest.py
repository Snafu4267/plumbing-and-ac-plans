"""Phase 1: CSV ingestion + column normalization (no rows dropped for missing data)."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from invoice_review.schema import (
    IngestBatch,
    NormalizedInvoiceRecord,
    RunModeChoice,
    TradeChoice,
    merge_first_text,
    merge_yes_no_unknown,
    parse_date_loose,
    parse_float_loose,
)
from invoice_review.source_profiles import (
    SourceHeaderProfile,
    label_map_for_profile,
    normalize_header_label,
)

_DEFAULT_LABEL_MAP = label_map_for_profile(None)


def canonical_field_for_header(
    header: str,
    *,
    normalized_to_canonical: dict[str, str] | None = None,
) -> str | None:
    """Map a CSV header to a canonical field, or None if unknown."""
    mapper = normalized_to_canonical if normalized_to_canonical is not None else _DEFAULT_LABEL_MAP
    if not header or not str(header).strip():
        return None
    key = normalize_header_label(str(header))
    return mapper.get(key)


def build_header_plan(
    fieldnames: list[str] | None,
    *,
    normalized_to_canonical: dict[str, str] | None = None,
) -> tuple[dict[str, list[int]], list[str]]:
    """
    Returns:
        canonical -> list of column indices (merge first non-empty when building rows)
        warnings (e.g. duplicate mappings)
    """
    mapper = normalized_to_canonical if normalized_to_canonical is not None else _DEFAULT_LABEL_MAP
    warnings: list[str] = []
    if not fieldnames:
        return {}, ["csv_has_no_headers"]
    plan: dict[str, list[int]] = {}
    seen_raw: dict[str, int] = {}
    for idx, raw in enumerate(fieldnames):
        if raw is None:
            continue
        r = str(raw).strip()
        if not r:
            continue
        dup_key = normalize_header_label(r)
        if dup_key in seen_raw:
            warnings.append(f"duplicate_header_column:{r!r}")
        seen_raw[dup_key] = idx
        canon = canonical_field_for_header(r, normalized_to_canonical=mapper)
        if canon is None:
            canon = f"__extra__::{r}"
        plan.setdefault(canon, []).append(idx)
    return plan, warnings


def _cell(row: list[str], idx: int) -> str | None:
    if idx < 0 or idx >= len(row):
        return None
    v = row[idx]
    if v is None:
        return None
    s = str(v).strip()
    return s if s else None


def _row_to_record(
    row: list[str],
    row_index: int,
    plan: dict[str, list[int]],
) -> NormalizedInvoiceRecord:
    extra: dict[str, str] = {}
    collect: dict[str, list[str | None]] = {}

    for canon, indices in plan.items():
        if canon.startswith("__extra__::"):
            orig = canon.split("::", 1)[1]
            parts = [_cell(row, i) for i in indices]
            v = merge_first_text(parts)
            if v is not None:
                extra[orig] = v
            continue
        collect[canon] = [_cell(row, i) for i in indices]

    pnotes: list[str] = []

    def texts(key: str) -> list[str | None]:
        return collect.get(key, [])

    d, derr = parse_date_loose(merge_first_text(texts("date")))
    if derr:
        pnotes.append(derr)

    hrs, herr = parse_float_loose(merge_first_text(texts("hours_on_site")))
    if herr:
        pnotes.append(herr)

    qty, qerr = parse_float_loose(merge_first_text(texts("quantity")))
    if qerr:
        pnotes.append(qerr)

    oth, oerr = parse_float_loose(merge_first_text(texts("overtime_hours")))
    if oerr:
        pnotes.append(oerr)

    thi, thie = parse_float_loose(merge_first_text(texts("temperature_high_f")))
    if thie:
        pnotes.append(thie)

    tlo, tloe = parse_float_loose(merge_first_text(texts("temperature_low_f")))
    if tloe:
        pnotes.append(tloe)

    ot_flag = merge_yes_no_unknown(texts("overtime_occurred"))
    outcome = merge_first_text(texts("job_outcome"))
    if outcome:
        olow = outcome.lower()
        if olow in ("resolved", "complete", "completed", "done", "closed"):
            outcome = "Resolved"
        elif olow in ("follow-up", "follow up", "callback", "return", "revisit"):
            outcome = "Follow-up"
        elif olow in ("unknown", "unk", "tbd", "?"):
            outcome = "Unknown"

    return NormalizedInvoiceRecord(
        row_index=row_index,
        date=d,
        invoice_job_id=merge_first_text(texts("invoice_job_id")),
        address_location=merge_first_text(texts("address_location")),
        job_type=merge_first_text(texts("job_type")),
        high_impact_part_used=merge_first_text(texts("high_impact_part_used")),
        hours_on_site=hrs,
        overtime_occurred=ot_flag,
        job_outcome=outcome,
        part_category=merge_first_text(texts("part_category")),
        part_name=merge_first_text(texts("part_name")),
        quantity=qty,
        overtime_hours=oth,
        temperature_high_f=thi,
        temperature_low_f=tlo,
        time_of_day_band=merge_first_text(texts("time_of_day_band")),
        extreme_conditions_flag=merge_yes_no_unknown(texts("extreme_conditions_flag")),
        job_notes=merge_first_text(texts("job_notes")),
        job_start_local=merge_first_text(texts("job_start_local")),
        extra_columns=extra,
        parse_notes=tuple(pnotes),
    )


def load_invoice_csv(
    path: Path | str,
    *,
    trade: TradeChoice = "ac",
    mode: RunModeChoice = "test",
    encoding: str = "utf-8-sig",
    source_profile: SourceHeaderProfile | None = None,
) -> IngestBatch:
    """
    Read CSV; normalize headers; coerce types; never skip rows for missing/invalid cells.

    Invalid numbers/dates become None with `parse_notes` on the record; batch-level warnings
    cover structural issues (duplicate headers, empty file).

    Pass `source_profile` to add vendor-specific header spellings on top of defaults.
    """
    p = Path(path)
    warnings: list[str] = []
    rows_out: list[NormalizedInvoiceRecord] = []
    label_map = label_map_for_profile(source_profile)

    if not p.is_file():
        raise FileNotFoundError(str(p.resolve()))

    with p.open(encoding=encoding, newline="") as f:
        reader = csv.reader(f)
        try:
            header_row = next(reader)
        except StopIteration:
            return IngestBatch(
                rows=[],
                warnings=warnings + ["empty_file"],
                source_path=str(p.resolve()),
                trade=trade,
                mode=mode,
                source_profile=source_profile.name if source_profile else None,
            )

        plan, hwarn = build_header_plan(
            [h.strip() for h in header_row],
            normalized_to_canonical=label_map,
        )
        warnings.extend(hwarn)

        if not plan:
            warnings.append("no_columns_detected_after_header_parse")

        for i, cells in enumerate(reader, start=1):
            normalized = list(cells)
            rows_out.append(
                _row_to_record(normalized, row_index=i, plan=plan),
            )
            if normalized and rows_out[-1].parse_notes:
                for note in rows_out[-1].parse_notes:
                    warnings.append(f"row{i}:{note}")

    return IngestBatch(
        rows=rows_out,
        warnings=sorted(set(warnings)),
        source_path=str(p.resolve()),
        trade=trade,
        mode=mode,
        source_profile=source_profile.name if source_profile else None,
    )


def batch_row_count(batch: IngestBatch) -> int:
    return len(batch.rows)


def ingest_summary(batch: IngestBatch) -> dict[str, Any]:
    d: dict[str, Any] = {
        "source": batch.source_path,
        "trade": batch.trade,
        "mode": batch.mode,
        "row_count": len(batch.rows),
        "warning_count": len(batch.warnings),
        "warnings": list(batch.warnings),
    }
    if batch.source_profile is not None:
        d["source_profile"] = batch.source_profile
    return d
