"""Export discovery / Phase 2+ JSON to pilot-template CSV or Excel workbook."""

from __future__ import annotations

import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

OPENPYXL_EXTRA_HINT = (
    "openpyxl is required for .xlsx export and is listed in project dependencies; "
    "reinstall with: python -m pip install -e ."
)

from owner_operator_leads.regions import MONTGOMERY_COUNTY_TEXAS

ENGINE_VERSION_NOTE = "phase4_resolver_v1"

# Same rule as openpyxl: XML spreadsheets cannot contain these ASCII controls.
_XLSX_ILLEGAL_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _scalar_for_xlsx(value: Any) -> Any:
    if isinstance(value, str):
        return _XLSX_ILLEGAL_CTRL.sub("", value)
    return value

# Matches docs/lead-research/pilot-list-template.csv
PILOT_HEADERS = [
    "region",
    "town",
    "business_name",
    "owner_name",
    "phone",
    "website_url",
    "google_maps_url",
    "review_count",
    "s1_owner_visible",
    "s2_crew_small",
    "s3_local_service_area",
    "s4_emergency_after_hours",
    "s5_residential",
    "s6_personal_tone",
    "s7_direct_phone",
    "s8_no_enterprise_software_lang",
    "s9_no_franchise",
    "s10_google_reviews_20plus",
    "score_total",
    "notes",
    "date_researched",
]

# Extra columns so rows without full analysis are still understandable in Excel.
EXTRA_HEADERS = [
    "rating",
    "address",
    "fetch_status",
    "fetched_word_count",
]

PHASE3_HEADERS = [
    "wayback_canonical_url",
    "closest_wayback_snapshot_iso",
    "cdx_distinct_snapshots",
    "cdx_first_snapshot_iso",
    "cdx_last_snapshot_iso",
    "historical_notes",
]

SIGNAL_KEYS = [
    "s1_owner_visible",
    "s2_crew_small",
    "s3_local_service_area",
    "s4_emergency_after_hours",
    "s5_residential",
    "s6_personal_tone",
    "s7_direct_phone",
    "s8_no_enterprise_software_lang",
    "s9_no_franchise",
    "s10_google_reviews_20plus",
]


def _region_from_meta(meta: dict[str, Any]) -> str:
    t = (meta.get("town") or "").lower()
    if t in MONTGOMERY_COUNTY_TEXAS:
        return "Montgomery County TX"
    return (meta.get("query") or "").strip()


def _town_display(meta: dict[str, Any]) -> str:
    t = (meta.get("town") or "").strip()
    return t[:1].upper() + t[1:].lower() if t else ""


def _date_researched(meta: dict[str, Any]) -> str:
    raw = meta.get("saved_at_utc")
    if not raw:
        return datetime.now(timezone.utc).date().isoformat()
    try:
        return str(raw).split("T", 1)[0]
    except Exception:
        return datetime.now(timezone.utc).date().isoformat()


def pilot_table_headers(*, include_extra: bool = True) -> list[str]:
    headers = list(PILOT_HEADERS)
    if include_extra:
        headers = headers + EXTRA_HEADERS + PHASE3_HEADERS
    return headers


def _fetch_status(wa: dict[str, Any]) -> str:
    if wa.get("skipped"):
        return f"skipped:{wa['skipped']}"
    err = wa.get("fetch_error")
    if err:
        return str(err)
    if wa.get("signals") is not None:
        return "analyzed"
    return ""


def _flatten_place(place: dict[str, Any], meta: dict[str, Any]) -> dict[str, Any]:
    wa = place.get("website_analysis") or {}
    sig = wa.get("signals")

    notes_bits: list[str] = []
    if wa.get("hints"):
        notes_bits.append("hints: " + "; ".join(str(h) for h in wa["hints"]))
    fetch_err = wa.get("fetch_error")
    if fetch_err and fetch_err != "no_website":
        notes_bits.append(str(fetch_err))
    if wa.get("skipped"):
        notes_bits.append(f"skipped={wa['skipped']}")
    ex = wa.get("text_excerpt")
    if ex:
        notes_bits.append("excerpt: " + " ".join(str(ex).split())[:320])

    row: dict[str, Any] = {
        "region": _region_from_meta(meta),
        "town": _town_display(meta),
        "business_name": place.get("title") or "",
        "owner_name": "",
        "phone": place.get("phone") or "",
        "website_url": place.get("website") or "",
        "google_maps_url": place.get("google_maps_url") or "",
        "review_count": place.get("review_count") if place.get("review_count") is not None else "",
    }

    rs = place.get("rubric_scoring") if isinstance(place.get("rubric_scoring"), dict) else {}
    engine_sig = rs.get("signals") if isinstance(rs.get("signals"), dict) else {}
    if rs and all(k in engine_sig for k in SIGNAL_KEYS):
        for k in SIGNAL_KEYS:
            row[k] = int(engine_sig[k])
        row["score_total"] = int(
            rs.get("score_total") or sum(int(engine_sig[k]) for k in SIGNAL_KEYS),
        )
        em = rs.get("engine_meta") or {}
        nul = em.get("null_signals_heuristic_unknown") or []
        if nul:
            notes_bits.insert(
                0,
                f"phase4_resolver: {len(nul)} heuristic null(s)→0 ({ENGINE_VERSION_NOTE})",
            )
    elif sig:
        for k in SIGNAL_KEYS:
            v = sig.get(k)
            row[k] = "" if v is None else int(v)
        parts = [sig.get(k) for k in SIGNAL_KEYS]
        answered = [p for p in parts if p is not None]
        if answered and len(answered) < len(SIGNAL_KEYS):
            notes_bits.insert(
                0,
                f"partial_score_sum({len(answered)}/10 signals filled)",
            )
        if len(answered) == len(SIGNAL_KEYS):
            row["score_total"] = sum(int(p) for p in answered)
        elif answered:
            row["score_total"] = sum(int(p) for p in answered)
        else:
            row["score_total"] = ""
    else:
        for k in SIGNAL_KEYS:
            row[k] = ""
        row["score_total"] = ""

    row["notes"] = " | ".join(notes_bits)
    row["date_researched"] = _date_researched(meta)

    row["rating"] = place.get("rating") if place.get("rating") is not None else ""
    row["address"] = place.get("address") or ""
    row["fetch_status"] = _fetch_status(wa)
    wc = wa.get("text_word_count")
    row["fetched_word_count"] = wc if isinstance(wc, int) else ""

    ha = place.get("historical_analysis")
    hn: list[str] = []
    if isinstance(ha, dict):
        row["wayback_canonical_url"] = str(ha.get("canonical_url_for_archive") or "")
        row["closest_wayback_snapshot_iso"] = str(
            ha.get("closest_snapshot_timestamp_iso") or "",
        )
        ds = ha.get("cdx_distinct_snapshots")
        row["cdx_distinct_snapshots"] = ds if isinstance(ds, int) else ""
        row["cdx_first_snapshot_iso"] = str(ha.get("cdx_first_snapshot_iso") or "")
        row["cdx_last_snapshot_iso"] = str(ha.get("cdx_last_snapshot_iso") or "")
        br = ha.get("wayback_blocked_reason")
        if br:
            hn.append(str(br))
        ae = ha.get("availability_error")
        if ae:
            hn.append(f"avail:{ae}")
        ce = ha.get("cdx_error")
        if ce:
            hn.append(f"cdx:{ce}")
        sk = ha.get("skipped")
        if sk:
            hn.append(f"skipped:{sk}")
    else:
        row["wayback_canonical_url"] = ""
        row["closest_wayback_snapshot_iso"] = ""
        row["cdx_distinct_snapshots"] = ""
        row["cdx_first_snapshot_iso"] = ""
        row["cdx_last_snapshot_iso"] = ""
    row["historical_notes"] = " | ".join(hn)

    return row


def json_to_csv_rows(record: dict[str, Any]) -> list[dict[str, Any]]:
    meta = record.get("meta") or {}
    return [_flatten_place(p, meta) for p in (record.get("places") or [])]


def _score_histogram(values: list[int]) -> dict[str, int]:
    dist: dict[str, int] = {}
    for t in values:
        k = str(t)
        dist[k] = dist.get(k, 0) + 1
    return dict(sorted(dist.items(), key=lambda kv: int(kv[0])))


def build_export_digest(record: dict[str, Any]) -> dict[str, Any]:
    """Structured run summary for JSON sidecar reports or Excel 'Summary' sheet.

    Primary **score_total** stats match the **export CSV/Excel** column (Phase 4 rubric,
    or Phase 2 partial/full sums when rubric is absent). A separate breakdown counts
    only rows with **places[].rubric_scoring.score_total** for audit.
    """
    meta = record.get("meta") or {}
    places = list(record.get("places") or [])
    now = datetime.now(timezone.utc).isoformat()

    with_website = sum(1 for p in places if (p.get("website") or "").strip())
    wa_present = sum(1 for p in places if isinstance(p.get("website_analysis"), dict))
    signals_present = 0
    rubric_present = 0
    hist_present = 0
    rubric_strict_scores: list[int] = []

    for p in places:
        wa = p.get("website_analysis")
        if isinstance(wa, dict) and isinstance(wa.get("signals"), dict):
            signals_present += 1
        rs = p.get("rubric_scoring")
        if isinstance(rs, dict):
            rubric_present += 1
            st = rs.get("score_total")
            if isinstance(st, (int, float)):
                rubric_strict_scores.append(int(st))
        ha = p.get("historical_analysis")
        if isinstance(ha, dict) and ha:
            hist_present += 1

    flat_rows = json_to_csv_rows(record)
    export_scores: list[int] = []
    for fr in flat_rows:
        st = fr.get("score_total")
        if isinstance(st, int):
            export_scores.append(int(st))

    dist_export = _score_histogram(export_scores)
    mean_export = round(sum(export_scores) / len(export_scores), 3) if export_scores else None

    dist_rubric = _score_histogram(rubric_strict_scores)
    mean_rubric = (
        round(sum(rubric_strict_scores) / len(rubric_strict_scores), 3)
        if rubric_strict_scores
        else None
    )

    source_meta = {
        k: meta.get(k)
        for k in (
            "query",
            "town",
            "phase",
            "scoring_engine",
            "saved_at_utc",
            "source_file",
        )
        if meta.get(k) is not None
    }

    return {
        "digest_version": "phase5_export_v2",
        "generated_at_utc": now,
        "source_meta": source_meta,
        "counts": {
            "places": len(places),
            "with_website_url_nonblank": with_website,
            "website_analysis_block_present": wa_present,
            "phase2_signals_dict_present": signals_present,
            "phase4_rubric_scoring_present": rubric_present,
            "historical_analysis_block_present": hist_present,
            "phase4_rows_with_numeric_score_total": len(rubric_strict_scores),
            "export_rows_with_numeric_score_total": len(export_scores),
            "export_rows_without_numeric_score_total": len(flat_rows) - len(export_scores),
        },
        "score_total_distribution": dist_export,
        "mean_score_total": mean_export,
        "score_total_distribution_phase4_rubric_only": dist_rubric,
        "mean_score_total_phase4_rubric_only": mean_rubric,
    }


def write_export_summary_json(digest: dict[str, Any], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(digest, indent=2), encoding="utf-8")
    return output_path


def write_pilot_csv(
    record: dict[str, Any],
    output_path: Path,
    *,
    include_extra: bool = True,
) -> Path:
    """Write UTF-8 with BOM for Microsoft Excel on Windows."""
    rows = json_to_csv_rows(record)
    headers = pilot_table_headers(include_extra=include_extra)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=headers, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in headers})
    return output_path


def write_pilot_xlsx(
    record: dict[str, Any],
    output_path: Path,
    *,
    include_extra: bool = True,
    include_summary_sheet: bool = True,
) -> Path:
    """
    Write a workbook with a 'Leads' sheet (+ optional 'Summary').
    Uses **openpyxl** (declared in project dependencies).
    """
    try:
        from openpyxl import Workbook
    except ImportError as e:
        raise ImportError(f"{OPENPYXL_EXTRA_HINT}") from e

    rows = json_to_csv_rows(record)
    headers = pilot_table_headers(include_extra=include_extra)
    digest = build_export_digest(record) if include_summary_sheet else None

    wb = Workbook()
    ws = wb.active
    ws.title = "Leads"
    ws.append([_scalar_for_xlsx(h) for h in headers])
    for flat in rows:
        ws.append([_scalar_for_xlsx(flat.get(h, "")) for h in headers])

    if digest is not None:
        ws2 = wb.create_sheet("Summary")
        ws2.append([_scalar_for_xlsx("Field"), _scalar_for_xlsx("Value")])
        ws2.append([_scalar_for_xlsx("digest_version"), _scalar_for_xlsx(digest["digest_version"])])
        ws2.append(
            [_scalar_for_xlsx("generated_at_utc"), _scalar_for_xlsx(digest["generated_at_utc"])],
        )
        for k, v in digest["source_meta"].items():
            cell = json.dumps(v) if isinstance(v, (dict, list)) else v
            ws2.append([_scalar_for_xlsx(f"meta.{k}"), _scalar_for_xlsx(cell)])
        for ck, cv in digest["counts"].items():
            ws2.append([_scalar_for_xlsx(f"counts.{ck}"), _scalar_for_xlsx(cv)])
        ws2.append([_scalar_for_xlsx("mean_score_total"), _scalar_for_xlsx(digest["mean_score_total"])])
        ws2.append(
            [
                _scalar_for_xlsx("score_total_distribution_json"),
                _scalar_for_xlsx(json.dumps(digest["score_total_distribution"])),
            ],
        )
        ws2.append(
            [
                _scalar_for_xlsx("mean_score_total_phase4_rubric_only"),
                _scalar_for_xlsx(digest["mean_score_total_phase4_rubric_only"]),
            ],
        )
        ws2.append(
            [
                _scalar_for_xlsx("score_total_distribution_phase4_rubric_only_json"),
                _scalar_for_xlsx(json.dumps(digest["score_total_distribution_phase4_rubric_only"])),
            ],
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    return output_path


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))
