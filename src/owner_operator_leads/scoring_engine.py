"""Phase 4: resolve Phase 2 heuristics + listing data into a strict 10-point rubric tally."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# Matches scoring-rubric.md + pilot-list-template column names (order irrelevant for totals).
SIGNAL_KEYS: tuple[str, ...] = (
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
)

ENGINE_VERSION = "phase4_resolver_v1"


def _clamp01(value: Any) -> int:
    """Coerce heuristic 0/1 to int; anything else defaults to 0."""
    try:
        v = int(value)
    except (TypeError, ValueError):
        return 0
    return 1 if v == 1 else 0


def compute_rubric_scoring(
    place: dict[str, Any],
    *,
    derive_s10_from_reviews: bool = True,
) -> dict[str, Any]:
    """
    Produce final 0/1 rubric vectors and `score_total`.

    Conservative rule aligned with researcher guidance: **`None` heuristic → counts as 0**
    unless `s10` can be inferred from **`review_count`** when the heuristic was inconclusive.

    Original Phase 2 `website_analysis.signals` is left untouched for audit.
    """
    wa = place.get("website_analysis") if isinstance(place.get("website_analysis"), dict) else {}
    raw = wa.get("signals")
    s10_heuristic_missing = (
        not isinstance(raw, dict) or raw.get("s10_google_reviews_20plus") is None
    )

    signals_out: dict[str, int] = {}
    null_keys: list[str] = []

    for k in SIGNAL_KEYS:
        v = raw.get(k) if isinstance(raw, dict) else None
        if v is None:
            null_keys.append(k)
            if k == "s10_google_reviews_20plus" and derive_s10_from_reviews:
                rc = place.get("review_count")
                vv = (
                    1
                    if isinstance(rc, (int, float)) and int(rc) >= 20
                    else 0
                )
            else:
                vv = 0
        else:
            vv = _clamp01(v)
        signals_out[k] = vv

    score_total = sum(signals_out[k] for k in SIGNAL_KEYS)

    return {
        "signals": signals_out,
        "score_total": score_total,
        "engine_meta": {
            "version": ENGINE_VERSION,
            "null_signals_heuristic_unknown": sorted(null_keys),
            "used_listing_review_count_for_s10_when_null": bool(
                derive_s10_from_reviews and s10_heuristic_missing,
            ),
        },
    }


def run_score_on_file(
    input_path: Path,
    *,
    output_path: Path | None,
    derive_s10: bool = True,
) -> dict[str, Any]:
    """Annotate each place with `rubric_scoring`; write merged JSON."""
    blob = json.loads(input_path.read_text(encoding="utf-8"))
    places_in = blob.get("places") or []
    meta = blob.get("meta") or {}

    out_places: list[dict[str, Any]] = []
    for row in places_in:
        scoring = compute_rubric_scoring(row, derive_s10_from_reviews=derive_s10)
        out_places.append({**row, "rubric_scoring": scoring})

    record = {
        "meta": {
            **meta,
            "phase": 4,
            "scoring_engine": ENGINE_VERSION,
            "source_file": str(input_path.resolve()),
            "saved_at_utc": datetime.now(timezone.utc).isoformat(),
            "derive_s10_from_review_count_when_null": derive_s10,
        },
        "places": out_places,
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(record, indent=2), encoding="utf-8")

    return record
