"""Phase 3: lightweight Internet Archive (Wayback) snapshot summary per business URL."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse, urlunparse
from urllib.request import Request, urlopen

from owner_operator_leads.website_analysis import (
    USER_AGENT as BASE_UA,
    WebsiteAnalysisError,
    assert_fetchable_url,
)


WAYBACK_AVAILABLE = "https://archive.org/wayback/available"
WAYBACK_CDX = "https://web.archive.org/cdx/search/cdx"
FETCH_TIMEOUT_SEC = 40
WAYBACK_USER_AGENT = f"{BASE_UA}; WaybackPhase3"


JSONGetter = Callable[[str], tuple[Any | None, str | None]]


def canonical_url_for_archive(raw: str) -> str:
    """Strip tracking querystrings; normalize path (no stray trailing slash)."""
    u = raw.strip()
    p = urlparse(u)
    path = (p.path if p.path else "/").rstrip("/") or "/"
    return urlunparse((p.scheme.lower(), p.netloc.lower(), path, "", "", ""))


def _wayback_timestamp_to_iso(ts: str | None) -> str | None:
    if not ts:
        return None
    digits = "".join(c for c in str(ts) if c.isdigit())
    if len(digits) < 8:
        return None
    s = digits[:14].ljust(14, "0")
    try:
        dt = datetime.strptime(s, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
        return dt.isoformat()
    except ValueError:
        return None


def default_json_fetch(url: str) -> tuple[Any | None, str | None]:
    req = Request(
        url,
        headers={"User-Agent": WAYBACK_USER_AGENT, "Accept": "application/json"},
        method="GET",
    )
    try:
        with urlopen(req, timeout=FETCH_TIMEOUT_SEC) as resp:
            body = resp.read(4_000_000).decode("utf-8", errors="replace")
    except HTTPError as e:
        return None, f"HTTP {e.code}"
    except URLError as e:
        return None, str(e.reason or e)
    except OSError as e:
        return None, str(e)
    try:
        return json.loads(body), None
    except json.JSONDecodeError:
        return None, "invalid JSON from Archive"


def _cache_path(cache_dir: Path, key: str) -> Path:
    h = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return cache_dir / f"{h}.json"


def _bump(usage: dict | None, field: str) -> None:
    if usage is not None:
        usage[field] = int(usage.get(field, 0)) + 1


def fetch_wayback_available(
    url: str,
    *,
    fetch_json: JSONGetter | None = None,
    cache_dir: Path | None = None,
    use_cache: bool = True,
    usage: dict | None = None,
) -> dict[str, Any]:
    fetch = fetch_json or default_json_fetch
    clean = canonical_url_for_archive(url)
    cache_key = f"avail::{clean}"

    if cache_dir is not None and use_cache:
        cp = _cache_path(cache_dir, cache_key)
        if cp.is_file():
            _bump(usage, "wayback_cache_hits")
            try:
                cached = json.loads(cp.read_text(encoding="utf-8"))
                assert isinstance(cached, dict)
                return cached
            except (json.JSONDecodeError, OSError, AssertionError):
                pass

    api = f"{WAYBACK_AVAILABLE}?url={quote(clean, safe='')}"
    payload, err = fetch(api)
    out: dict[str, Any]
    if err:
        out = {"closest_snapshot_url": None, "closest_timestamp_raw": None, "error": err}
    elif not isinstance(payload, dict):
        out = {"closest_snapshot_url": None, "closest_timestamp_raw": None, "error": "unexpected payload"}
    else:
        snaps = (payload.get("archived_snapshots") or {}).get("closest") or {}
        ts = snaps.get("timestamp") if snaps.get("available") else None
        snap_url = snaps.get("url") if snaps else None
        out = {
            "closest_snapshot_url": snap_url,
            "closest_timestamp_raw": str(ts) if ts else None,
            "error": None,
        }

    if cache_dir is not None and use_cache:
        cache_dir.mkdir(parents=True, exist_ok=True)
        _cache_path(cache_dir, cache_key).write_text(json.dumps(out), encoding="utf-8")
    _bump(usage, "wayback_availability_requests")

    return out


def fetch_cdx_digest_summary(
    url: str,
    *,
    cap: int,
    fetch_json: JSONGetter | None = None,
    cache_dir: Path | None = None,
    use_cache: bool = True,
    usage: dict | None = None,
) -> dict[str, Any]:
    """CDX collapsed by digest (~distinct archived captures within cap)."""
    fetch = fetch_json or default_json_fetch
    clean = canonical_url_for_archive(url)
    cache_key = f"cdx::{cap}::{clean}"

    if cache_dir is not None and use_cache:
        cp = _cache_path(cache_dir, cache_key)
        if cp.is_file():
            _bump(usage, "wayback_cache_hits")
            try:
                cached = json.loads(cp.read_text(encoding="utf-8"))
                assert isinstance(cached, dict)
                return cached
            except (json.JSONDecodeError, OSError, AssertionError):
                pass

    # collapse=digest dedupes identical bodies; limits load on Archive servers.
    q = (
        f"{WAYBACK_CDX}?url={quote(clean, safe='')}"
        f"&output=json&collapse=digest"
        f"&filter=statuscode:200"
        f"&limit={max(1, min(int(cap), 5000))}"
        f"&fl=timestamp,digest"
    )
    payload, err = fetch(q)
    if err:
        out = {"error": err, "distinct_snapshots": None, "first_ts_iso": None, "last_ts_iso": None}
    elif not isinstance(payload, list) or len(payload) < 1:
        out = {"error": None, "distinct_snapshots": 0, "first_ts_iso": None, "last_ts_iso": None}
    else:
        rows = payload[1:]
        tss = [row[0] for row in rows if row and isinstance(row[0], str)]
        iso_list = [_wayback_timestamp_to_iso(t) for t in tss if t]
        iso_list.sort()
        last_iso = iso_list[-1] if iso_list else None
        first_iso = iso_list[0] if iso_list else None
        requested = max(1, min(int(cap), 5000))
        out = {
            "error": None,
            "distinct_snapshots": len(rows),
            "first_snapshot_timestamp_iso": first_iso,
            "last_snapshot_timestamp_iso": last_iso,
            "digest_cap_requested": cap,
            "cdx_maybe_truncated": len(rows) >= requested,
        }

    if cache_dir is not None and use_cache:
        cache_dir.mkdir(parents=True, exist_ok=True)
        _cache_path(cache_dir, cache_key).write_text(json.dumps(out), encoding="utf-8")

    _bump(usage, "cdx_requests")
    return out


def analyze_url_wayback(
    url: str,
    *,
    cdx_digest_cap: int = 365,
    fetch_json: JSONGetter | None = None,
    cache_dir: Path | None = None,
    use_cache: bool = True,
    usage: dict | None = None,
) -> dict[str, Any]:
    """Combined availability closest hit + capped CDX digest row count."""
    try:
        validated = assert_fetchable_url(url)
    except WebsiteAnalysisError as e:
        return {
            "canonical_url_for_archive": "",
            "wayback_blocked_reason": str(e),
        }

    clean = canonical_url_for_archive(validated)
    avail = fetch_wayback_available(
        validated,
        fetch_json=fetch_json,
        cache_dir=cache_dir,
        use_cache=use_cache,
        usage=usage,
    )
    cdx = fetch_cdx_digest_summary(
        validated,
        cap=cdx_digest_cap,
        fetch_json=fetch_json,
        cache_dir=cache_dir,
        use_cache=use_cache,
        usage=usage,
    )
    closest_iso = _wayback_timestamp_to_iso(avail.get("closest_timestamp_raw"))

    return {
        "canonical_url_for_archive": clean,
        "wayback_blocked_reason": None,
        "closest_snapshot_url": avail.get("closest_snapshot_url"),
        "closest_snapshot_timestamp_iso": closest_iso,
        "availability_error": avail.get("error"),
        "cdx_distinct_snapshots": cdx.get("distinct_snapshots"),
        "cdx_first_snapshot_iso": cdx.get("first_snapshot_timestamp_iso"),
        "cdx_last_snapshot_iso": cdx.get("last_snapshot_timestamp_iso"),
        "cdx_error": cdx.get("error"),
        "digest_cap_requested": cdx_digest_cap,
    }


def run_historical_on_file(
    input_path: Path,
    *,
    output_path: Path | None,
    delay_sec: float,
    max_sites: int,
    cdx_cap: int,
    cache_dir: Path | None,
    use_cache: bool = True,
    fetch_json: JSONGetter | None = None,
) -> dict[str, Any]:
    raw = json.loads(input_path.read_text(encoding="utf-8"))
    places_in = raw.get("places") or []
    meta = raw.get("meta") or {}
    usage: dict[str, int] = {}
    out_places: list[dict[str, Any]] = []
    n_hits = 0

    for row in places_in:
        url = row.get("website")
        if not url or not str(url).strip():
            out_places.append(
                {**row, "historical_analysis": {"skipped": "no_website"}},
            )
            continue

        if max_sites and n_hits >= max_sites:
            out_places.append(
                {**row, "historical_analysis": {"skipped": "max_sites_cap"}},
            )
            continue

        hist = analyze_url_wayback(
            str(url).strip(),
            cdx_digest_cap=cdx_cap,
            fetch_json=fetch_json,
            cache_dir=cache_dir,
            use_cache=use_cache,
            usage=usage,
        )
        out_places.append({**row, "historical_analysis": hist})
        n_hits += 1
        if delay_sec > 0:
            time.sleep(delay_sec)

    record = {
        "meta": {
            **meta,
            "phase": 3,
            "source_phase_file": str(input_path.resolve()),
            "saved_at_utc": datetime.now(timezone.utc).isoformat(),
            "archive_queries": usage,
            "delay_sec": delay_sec,
            "max_sites": max_sites or None,
            "cdx_digest_cap": cdx_cap,
        },
        "places": out_places,
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(record, indent=2), encoding="utf-8")

    return record
