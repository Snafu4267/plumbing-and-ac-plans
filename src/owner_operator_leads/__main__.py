"""CLI: discovery, enrichment, rubric scoring, and spreadsheet export."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from owner_operator_leads.discovery import (
    DEFAULT_MAX_PAGES,
    DEFAULT_MAX_RESULTS,
    DiscoveryError,
    search_google_maps_paginated,
)
from owner_operator_leads.historical_analysis import run_historical_on_file
from owner_operator_leads.regions import MONTGOMERY_COUNTY_TEXAS, ll_param
from owner_operator_leads.scoring_engine import run_score_on_file
from owner_operator_leads.spreadsheet_export import (
    OPENPYXL_EXTRA_HINT,
    build_export_digest,
    load_json,
    write_export_summary_json,
    write_pilot_csv,
    write_pilot_xlsx,
)
from owner_operator_leads.website_analysis import run_analyze_file

_DEFAULT_CACHE_DIR = Path("data/raw/serpapi_cache")
_DEFAULT_OUT_DIR = Path("data/raw/discovery")
_DEFAULT_HTML_CACHE = Path("data/raw/website_cache")
_DEFAULT_ANALYZE_OUT_DIR = Path("data/raw/website_analysis")
_DEFAULT_EXPORT_DIR = Path("data/raw/exports")
_DEFAULT_HIST_DIR = Path("data/raw/historical")
_DEFAULT_WAYBACK_CACHE_DIR = Path("data/raw/wayback_cache")
_DEFAULT_SCORED_DIR = Path("data/raw/scored")


def _slug_query(q: str, max_len: int = 48) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", q.strip())[:max_len].strip("_").lower()
    return s or "query"


def cmd_discover(argv: list[str]) -> int:
    p = argparse.ArgumentParser(
        prog="python -m owner_operator_leads discover",
        description=(
            "Google Maps business discovery via SerpAPI. "
            "Defaults: one API search per run and on-disk cache."
        ),
    )
    p.add_argument("--query", "-q", required=True)
    p.add_argument("--town", choices=sorted(MONTGOMERY_COUNTY_TEXAS.keys()))
    p.add_argument("--zoom", type=int, default=14)
    p.add_argument("--max-results", type=int, default=DEFAULT_MAX_RESULTS)
    p.add_argument("--max-pages", type=int, default=DEFAULT_MAX_PAGES)
    p.add_argument("--cache-dir", type=Path, default=_DEFAULT_CACHE_DIR)
    p.add_argument("--no-cache", action="store_true")
    p.add_argument("-o", "--output", type=Path, default=None)
    p.add_argument("--no-save", action="store_true")
    p.add_argument("--print-json", action="store_true")
    args = p.parse_args(argv)

    ll: str | None = None
    if args.town:
        lat, lon = MONTGOMERY_COUNTY_TEXAS[args.town]
        ll = ll_param(lat, lon, zoom=args.zoom)

    usage: dict[str, int] = {}
    use_cache = not args.no_cache
    cache_dir = None if args.no_cache else args.cache_dir

    try:
        places = search_google_maps_paginated(
            args.query,
            ll=ll,
            max_results=args.max_results,
            max_pages=args.max_pages,
            cache_dir=cache_dir,
            use_cache=use_cache,
            usage=usage,
        )
    except DiscoveryError as e:
        print(str(e), file=sys.stderr)
        return 2

    record = {
        "meta": {
            "query": args.query,
            "town": args.town,
            "ll": ll,
            "zoom": args.zoom if args.town else None,
            "max_results": args.max_results,
            "max_pages": args.max_pages,
            "serpapi_searches": int(usage.get("serpapi_searches", 0)),
            "cache_hits": int(usage.get("cache_hits", 0)),
            "saved_at_utc": datetime.now(timezone.utc).isoformat(),
        },
        "places": [p.to_serializable_dict() for p in places],
    }

    out_path: Path | None = None
    if not args.no_save:
        out_path = args.output
        if out_path is None:
            _DEFAULT_OUT_DIR.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            out_path = _DEFAULT_OUT_DIR / f"run_{stamp}_{_slug_query(args.query)}.json"
        else:
            out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(record, indent=2), encoding="utf-8")

    if out_path is not None:
        print(f"Saved: {out_path.resolve()}", file=sys.stderr)
    print(
        f"SerpAPI: {record['meta']['serpapi_searches']} billable search(es) | "
        f"{record['meta']['cache_hits']} cache hit(s) | {len(places)} place(s)",
        file=sys.stderr,
    )

    if args.print_json:
        json.dump(record["places"], sys.stdout, indent=2)
        sys.stdout.write("\n")

    return 0


def cmd_analyze(argv: list[str]) -> int:
    p = argparse.ArgumentParser(
        prog="python -m owner_operator_leads analyze",
        description=(
            "Phase 2: fetch each company's website from a Phase 1 discovery JSON "
            "and infer rubric-oriented signals from visible HTML text."
        ),
    )
    p.add_argument(
        "--input",
        "-i",
        type=Path,
        required=True,
        help="Path to discovery JSON (meta + places) from Phase 1.",
    )
    p.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help=f"Save enriched JSON here (default: {_DEFAULT_ANALYZE_OUT_DIR}/run_<timestamp>.json).",
    )
    p.add_argument(
        "--delay",
        type=float,
        default=1.5,
        help="Seconds between website fetches (default 1.5; use 0 to disable).",
    )
    p.add_argument(
        "--max-sites",
        type=int,
        default=0,
        help="Limit how many URLs to fetch (0 = all rows with websites).",
    )
    p.add_argument(
        "--html-cache-dir",
        type=Path,
        default=_DEFAULT_HTML_CACHE,
        help=f"Disk cache for raw HTML (default {_DEFAULT_HTML_CACHE}).",
    )
    p.add_argument(
        "--no-html-cache",
        action="store_true",
        help="Never read/write HTML cache.",
    )
    p.add_argument("--print-json", action="store_true")
    args = p.parse_args(argv)

    if not args.input.is_file():
        print(f"Input not found: {args.input}", file=sys.stderr)
        return 2

    out_path = args.output
    if out_path is None:
        _DEFAULT_ANALYZE_OUT_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        out_path = _DEFAULT_ANALYZE_OUT_DIR / f"run_{stamp}_phase2.json"

    try:
        record = run_analyze_file(
            args.input.resolve(),
            output_path=out_path,
            delay_sec=max(0.0, args.delay),
            max_sites=max(0, int(args.max_sites)),
            html_cache_dir=None if args.no_html_cache else args.html_cache_dir,
            use_html_cache=not args.no_html_cache,
        )
    except (OSError, json.JSONDecodeError) as e:
        print(str(e), file=sys.stderr)
        return 2

    print(f"Saved: {out_path.resolve()}", file=sys.stderr)
    m = record.get("meta") or {}
    print(
        f"Website fetch: {m.get('html_fetches', 0)} HTTP GET(s) | "
        f"{m.get('html_cache_hits', 0)} HTML cache hit(s) | "
        f"{len(record.get('places', []))} place row(s)",
        file=sys.stderr,
    )

    if args.print_json:
        json.dump(record, sys.stdout, indent=2)
        sys.stdout.write("\n")

    return 0


def cmd_score(argv: list[str]) -> int:
    p = argparse.ArgumentParser(
        prog="python -m owner_operator_leads score",
        description=(
            "Phase 4: write final 10-point rubric signals (0/1) plus score_total onto each "
            "place using Phase 2 heuristics plus optional listing review-count fill for null s10."
        ),
    )
    p.add_argument(
        "--input",
        "-i",
        type=Path,
        required=True,
        help="Phase 2 JSON (or any JSON with places[].website_analysis).",
    )
    p.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help=f"Saves scored JSON here (default: {_DEFAULT_SCORED_DIR}/run_<timestamp>_phase4.json).",
    )
    p.add_argument(
        "--no-listing-s10",
        action="store_true",
        help="Do not infer s10 from listing review_count when Phase 2 left s10 as null.",
    )
    args = p.parse_args(argv)

    if not args.input.is_file():
        print(f"Input not found: {args.input}", file=sys.stderr)
        return 2

    out_path = args.output
    if out_path is None:
        _DEFAULT_SCORED_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        out_path = _DEFAULT_SCORED_DIR / f"run_{stamp}_phase4.json"

    try:
        record = run_score_on_file(
            args.input.resolve(),
            output_path=out_path,
            derive_s10=not args.no_listing_s10,
        )
    except (OSError, json.JSONDecodeError) as e:
        print(str(e), file=sys.stderr)
        return 2

    print(f"Saved: {out_path.resolve()}", file=sys.stderr)
    meta = record.get("meta") or {}
    print(
        f"Scoring engine: {meta.get('scoring_engine')} | "
        f"{len(record.get('places') or [])} place row(s)",
        file=sys.stderr,
    )
    return 0


def cmd_export(argv: list[str]) -> int:
    p = argparse.ArgumentParser(
        prog="python -m owner_operator_leads export",
        description=(
            "Phase 5: export a pipeline JSON file to CSV (UTF-8 BOM) or native Excel "
            "workbook, matching pilot-list-template columns plus optional helpers and "
            "(for .xlsx) a run Summary sheet. Optional --summary writes a JSON digest file."
        ),
    )
    p.add_argument(
        "--input",
        "-i",
        type=Path,
        required=True,
        help="Path to discovery or phase2 (or scored / historical) enriched JSON.",
    )
    p.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help=(
            "Output path. Default under "
            f"{_DEFAULT_EXPORT_DIR}/ … _sheet.csv or _sheet.xlsx from --format."
        ),
    )
    p.add_argument(
        "--format",
        choices=["csv", "xlsx"],
        default="csv",
        help="csv (default) or xlsx (openpyxl is installed with the package).",
    )
    p.add_argument(
        "--summary",
        type=Path,
        default=None,
        metavar="PATH",
        help="Also write a structured JSON digest of this export (counts, score spread, meta).",
    )
    p.add_argument(
        "--no-summary-sheet",
        action="store_true",
        help="With --format xlsx only: omit the second worksheet (Leads-only workbook).",
    )
    p.add_argument(
        "--no-extra-columns",
        action="store_true",
        help="Pilot columns only: omit rating/address/fetch/helpers and Wayback columns.",
    )
    args = p.parse_args(argv)

    if not args.input.is_file():
        print(f"Input not found: {args.input}", file=sys.stderr)
        return 2

    ext = ".csv" if args.format == "csv" else ".xlsx"
    out = args.output
    if out is None:
        _DEFAULT_EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        stem = args.input.stem
        out = _DEFAULT_EXPORT_DIR / f"{stem}_sheet{ext}"
    elif args.output is not None:
        if args.format == "csv" and out.suffix.lower() == ".xlsx":
            print(
                "Refusing --format csv with an output path ending in .xlsx "
                '(use "--format xlsx" or choose a .csv path).',
                file=sys.stderr,
            )
            return 2
        if args.format == "xlsx" and out.suffix.lower() == ".csv":
            print(
                'Refusing --format xlsx with an output path ending in .csv '
                '(use a .xlsx path or omit -o for the default name).',
                file=sys.stderr,
            )
            return 2

    try:
        record = load_json(args.input.resolve())
    except (OSError, json.JSONDecodeError) as e:
        print(str(e), file=sys.stderr)
        return 2

    digest = build_export_digest(record)
    if args.summary is not None:
        try:
            write_export_summary_json(digest, args.summary.resolve())
        except OSError as e:
            print(str(e), file=sys.stderr)
            return 2
        print(f"Summary JSON: {args.summary.resolve()}", file=sys.stderr)

    try:
        if args.format == "csv":
            write_pilot_csv(record, out, include_extra=not args.no_extra_columns)
        else:
            try:
                write_pilot_xlsx(
                    record,
                    out,
                    include_extra=not args.no_extra_columns,
                    include_summary_sheet=not args.no_summary_sheet,
                )
            except ImportError:
                print(OPENPYXL_EXTRA_HINT, file=sys.stderr)
                return 2
    except OSError as e:
        print(str(e), file=sys.stderr)
        return 2

    kind = "Spreadsheet CSV" if args.format == "csv" else "Excel workbook"
    print(f"{kind}: {out.resolve()}", file=sys.stderr)
    print(f"Rows: {len(record.get('places') or [])}", file=sys.stderr)
    return 0


def cmd_historical(argv: list[str]) -> int:
    p = argparse.ArgumentParser(
        prog="python -m owner_operator_leads historical",
        description=(
            "Phase 3: query the Internet Archive (Wayback availability + capped CDX digest) "
            "for each listing that has a website. Be respectful: moderate --delay defaults."
        ),
    )
    p.add_argument(
        "--input",
        "-i",
        type=Path,
        required=True,
        help="Phase 2 JSON (or Phase 1+2 merge) containing places[].website.",
    )
    p.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help=f"Enriched JSON (default: {_DEFAULT_HIST_DIR}/run_<timestamp>_phase3.json).",
    )
    p.add_argument(
        "--delay",
        type=float,
        default=2.5,
        help="Seconds between sites (Archive is a nonprofit; default 2.5). Use 0 in tests.",
    )
    p.add_argument(
        "--max-sites",
        type=int,
        default=0,
        help="Cap Wayback lookups (0 = all rows with websites).",
    )
    p.add_argument(
        "--cdx-cap",
        type=int,
        default=365,
        help="Maximum CDX rows per URL after digest collapse (default 365).",
    )
    p.add_argument(
        "--cache-dir",
        type=Path,
        default=_DEFAULT_WAYBACK_CACHE_DIR,
        help=f"Cache Wayback JSON under this directory ({_DEFAULT_WAYBACK_CACHE_DIR}).",
    )
    p.add_argument(
        "--no-cache",
        action="store_true",
        help="Do not read or write Wayback response cache.",
    )
    p.add_argument("--print-json", action="store_true")
    args = p.parse_args(argv)

    if not args.input.is_file():
        print(f"Input not found: {args.input}", file=sys.stderr)
        return 2

    out = args.output
    if out is None:
        _DEFAULT_HIST_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        out = _DEFAULT_HIST_DIR / f"run_{stamp}_phase3.json"

    try:
        record = run_historical_on_file(
            args.input.resolve(),
            output_path=out,
            delay_sec=max(0.0, float(args.delay)),
            max_sites=max(0, int(args.max_sites)),
            cdx_cap=max(1, int(args.cdx_cap)),
            cache_dir=None if args.no_cache else args.cache_dir,
            use_cache=not args.no_cache,
        )
    except (OSError, json.JSONDecodeError) as e:
        print(str(e), file=sys.stderr)
        return 2

    print(f"Saved: {out.resolve()}", file=sys.stderr)
    m = record.get("meta") or {}
    aq = m.get("archive_queries") or {}
    print(
        f"Wayback: availability lookups={aq.get('wayback_availability_requests', 0)} "
        f"| CDX calls={aq.get('cdx_requests', 0)} "
        f"| cache hits={aq.get('wayback_cache_hits', 0)} "
        f"| {len(record.get('places') or [])} place row(s)",
        file=sys.stderr,
    )

    if args.print_json:
        json.dump(record, sys.stdout, indent=2)
        sys.stdout.write("\n")

    return 0


def cmd_pipeline(argv: list[str]) -> int:
    """Phase 6: end-to-end pipeline discovery → analyze → historical → score → export."""
    p = argparse.ArgumentParser(
        prog="python -m owner_operator_leads pipeline",
        description=(
            "End-to-end pipeline: discovery → website analysis → historical → "
            "scoring → CSV/Excel export. Chains all 5 phases with sensible defaults."
        ),
    )
    p.add_argument("--county", help="County name (e.g., 'Montgomery County')")
    p.add_argument("--city", help="City name (e.g., 'Conroe')")
    p.add_argument("--parish", help="Parish name (LA only, e.g., 'East Baton Rouge')")
    p.add_argument("--state", required=True, help="State abbreviation (TX, LA, etc.)")
    p.add_argument(
        "--max-results",
        type=int,
        default=DEFAULT_MAX_RESULTS,
        help=f"Max results per discovery search (default {DEFAULT_MAX_RESULTS})",
    )
    p.add_argument(
        "--format",
        choices=["csv", "xlsx"],
        default="csv",
        help="Output format: csv (default) or xlsx",
    )
    p.add_argument(
        "--output-dir",
        type=Path,
        default=_DEFAULT_EXPORT_DIR,
        help=f"Final export directory (default {_DEFAULT_EXPORT_DIR})",
    )
    p.add_argument(
        "--delay-website",
        type=float,
        default=1.0,
        help="Seconds between website fetches (default 1.0)",
    )
    p.add_argument(
        "--delay-wayback",
        type=float,
        default=1.5,
        help="Seconds between Wayback queries (default 1.5, Archive is nonprofit)",
    )
    args = p.parse_args(argv)

    # Validate region input
    region_count = sum([bool(args.county), bool(args.city), bool(args.parish)])
    if region_count != 1:
        print("Error: specify exactly one of --county, --city, or --parish", file=sys.stderr)
        return 2

    # Build discovery query
    region_name = args.county or args.city or args.parish
    if args.county:
        query = f"plumbing HVAC {region_name} {args.state}"
        region_type = "county"
    elif args.city:
        query = f"plumbing HVAC {region_name} {args.state}"
        region_type = "city"
    else:
        query = f"plumbing HVAC {region_name} {args.state}"
        region_type = "parish"

    print(f"\n{'='*60}", file=sys.stderr)
    print(f"PIPELINE: {region_type.upper()} = {region_name}, {args.state}", file=sys.stderr)
    print(f"{'='*60}\n", file=sys.stderr)

    # Phase 1: Discovery
    print("[1/5] Discovery (SerpAPI)...", file=sys.stderr)
    _DEFAULT_OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    discovery_out = _DEFAULT_OUT_DIR / f"pipe_{stamp}_p1_discovery.json"

    try:
        usage = {}
        places = search_google_maps_paginated(
            query,
            max_results=args.max_results,
            max_pages=1,
            cache_dir=_DEFAULT_CACHE_DIR,
            use_cache=True,
            usage=usage,
        )
        discovery_record = {
            "meta": {
                "query": query,
                "region": region_name,
                "region_type": region_type,
                "state": args.state,
                "serpapi_searches": int(usage.get("serpapi_searches", 0)),
                "cache_hits": int(usage.get("cache_hits", 0)),
                "saved_at_utc": datetime.now(timezone.utc).isoformat(),
            },
            "places": [p.to_serializable_dict() for p in places],
        }
        discovery_out.parent.mkdir(parents=True, exist_ok=True)
        discovery_out.write_text(json.dumps(discovery_record, indent=2), encoding="utf-8")
        print(f"  ✓ {len(places)} companies found", file=sys.stderr)
    except DiscoveryError as e:
        print(f"  ✗ Discovery failed: {e}", file=sys.stderr)
        return 2

    # Phase 2: Website Analysis
    print("[2/5] Website Analysis...", file=sys.stderr)
    _DEFAULT_ANALYZE_OUT_DIR.mkdir(parents=True, exist_ok=True)
    analysis_out = _DEFAULT_ANALYZE_OUT_DIR / f"pipe_{stamp}_p2_analysis.json"

    try:
        analysis_record = run_analyze_file(
            discovery_out.resolve(),
            output_path=analysis_out,
            delay_sec=max(0.0, args.delay_website),
            max_sites=0,
            html_cache_dir=_DEFAULT_HTML_CACHE,
            use_html_cache=True,
        )
        print(f"  ✓ Website analysis complete", file=sys.stderr)
    except (OSError, json.JSONDecodeError) as e:
        print(f"  ✗ Analysis failed: {e}", file=sys.stderr)
        return 2

    # Phase 3: Historical Analysis
    print("[3/5] Historical Analysis (Wayback)...", file=sys.stderr)
    _DEFAULT_HIST_DIR.mkdir(parents=True, exist_ok=True)
    history_out = _DEFAULT_HIST_DIR / f"pipe_{stamp}_p3_history.json"

    try:
        history_record = run_historical_on_file(
            analysis_out.resolve(),
            output_path=history_out,
            delay_sec=max(0.0, args.delay_wayback),
            max_sites=0,
            cdx_cap=365,
            cache_dir=_DEFAULT_WAYBACK_CACHE_DIR,
            use_cache=True,
        )
        print(f"  ✓ Historical analysis complete", file=sys.stderr)
    except (OSError, json.JSONDecodeError) as e:
        print(f"  ✗ History failed: {e}", file=sys.stderr)
        return 2

    # Phase 4: Scoring
    print("[4/5] Scoring Engine (10-point rubric)...", file=sys.stderr)
    _DEFAULT_SCORED_DIR.mkdir(parents=True, exist_ok=True)
    scored_out = _DEFAULT_SCORED_DIR / f"pipe_{stamp}_p4_scored.json"

    try:
        scored_record = run_score_on_file(
            history_out.resolve(),
            output_path=scored_out,
            derive_s10=True,
        )
        print(f"  ✓ Scoring complete", file=sys.stderr)
    except (OSError, json.JSONDecodeError) as e:
        print(f"  ✗ Scoring failed: {e}", file=sys.stderr)
        return 2

    # Phase 5: Export
    print("[5/5] Export (CSV/Excel)...", file=sys.stderr)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    ext = ".csv" if args.format == "csv" else ".xlsx"
    export_out = args.output_dir / f"pipe_{stamp}_final{ext}"

    try:
        export_record = load_json(scored_out.resolve())

        if args.format == "csv":
            write_pilot_csv(export_record, export_out, include_extra=True)
        else:
            write_pilot_xlsx(
                export_record,
                export_out,
                include_extra=True,
                include_summary_sheet=True,
            )

        places = export_record.get("places", [])
        print(f"  ✓ Export complete: {len(places)} rows", file=sys.stderr)
    except (OSError, json.JSONDecodeError, ImportError) as e:
        print(f"  ✗ Export failed: {e}", file=sys.stderr)
        return 2

    # Summary
    print(f"\n{'='*60}", file=sys.stderr)
    print(f"PIPELINE COMPLETE", file=sys.stderr)
    print(f"{'='*60}", file=sys.stderr)
    print(f"Output: {export_out.resolve()}", file=sys.stderr)

    scores = {}
    for place in places:
        s = place.get("score_total", 0)
        scores[s] = scores.get(s, 0) + 1
    print(f"\nScore distribution:", file=sys.stderr)
    for score in sorted(scores.keys(), reverse=True):
        print(f"  {score}: {scores[score]} company/companies", file=sys.stderr)

    priority = sum(1 for p in places if p.get("score_total", 0) >= 7)
    print(f"\nPriority leads (score ≥7): {priority}/{len(places)}", file=sys.stderr)

    return 0


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if not argv or argv[0].startswith("-"):
        return cmd_discover(argv)
    if argv[0] == "pipeline":
        return cmd_pipeline(argv[1:])
    if argv[0] == "discover":
        return cmd_discover(argv[1:])
    if argv[0] == "analyze":
        return cmd_analyze(argv[1:])
    if argv[0] == "export":
        return cmd_export(argv[1:])
    if argv[0] == "historical":
        return cmd_historical(argv[1:])
    if argv[0] == "score":
        return cmd_score(argv[1:])
    print(
        f'Unknown command {argv[0]!r}. Examples:\n'
        f'  python -m owner_operator_leads pipeline --county "Montgomery County" --state TX\n'
        f'  python -m owner_operator_leads discover -q "plumber Conroe TX" --town conroe\n'
        f'  python -m owner_operator_leads analyze -i data/raw/discovery/run_*.json\n'
        f'  python -m owner_operator_leads historical -i data/raw/website_analysis/run_*.json\n'
        f'  python -m owner_operator_leads score -i data/raw/website_analysis/run_*.json\n'
        f'  python -m owner_operator_leads export -i data/raw/scored/run_*.json\n',
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
