"""Phase 1: Google Maps business discovery via SerpAPI."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


JSONFetcher = Callable[[str], dict]

_SERP_DEFAULT = "https://serpapi.com/search"

# Defaults tuned for SerpAPI Free (250 searches/month): one page ≈ one billable search.
DEFAULT_MAX_RESULTS = 20
DEFAULT_MAX_PAGES = 1

_DOTENV_LOAD_ATTEMPTED = False


class DiscoveryError(Exception):
    """SerpAPI request failed or returned an unusable payload."""


@dataclass(frozen=True, slots=True)
class DiscoveredPlace:
    """One local result from SerpAPI `google_maps` search."""

    title: str
    place_id: str | None
    address: str | None
    phone: str | None
    website: str | None
    gps_lat: float | None
    gps_lon: float | None
    review_count: int | None
    rating: float | None
    business_types: tuple[str, ...]
    google_maps_url: str | None

    def to_serializable_dict(self) -> dict:
        return {
            "title": self.title,
            "place_id": self.place_id,
            "address": self.address,
            "phone": self.phone,
            "website": self.website,
            "gps_latitude": self.gps_lat,
            "gps_longitude": self.gps_lon,
            "review_count": self.review_count,
            "rating": self.rating,
            "business_types": list(self.business_types),
            "google_maps_url": self.google_maps_url,
        }


def _google_maps_place_url(place_id: str | None) -> str | None:
    if not place_id:
        return None
    return f"https://www.google.com/maps/search/?api=1&query_place_id={place_id}"


def _parse_local_results(payload: dict) -> list[DiscoveredPlace]:
    raw_list = payload.get("local_results")
    if not raw_list:
        return []
    out: list[DiscoveredPlace] = []
    for row in raw_list:
        if not isinstance(row, dict):
            continue
        title = (row.get("title") or "").strip()
        if not title:
            continue
        place_id = row.get("place_id")
        if place_id is not None:
            place_id = str(place_id)
        coords = row.get("gps_coordinates") or {}
        lat = coords.get("latitude")
        lon = coords.get("longitude")
        types = row.get("types")
        if isinstance(types, list):
            btypes = tuple(str(t) for t in types if t)
        else:
            btypes = ()
        reviews = row.get("reviews")
        review_count = int(reviews) if isinstance(reviews, (int, float)) else None
        rating = row.get("rating")
        rating_f = float(rating) if isinstance(rating, (int, float)) else None
        out.append(
            DiscoveredPlace(
                title=title,
                place_id=place_id,
                address=row.get("address"),
                phone=row.get("phone"),
                website=row.get("website"),
                gps_lat=float(lat) if isinstance(lat, (int, float)) else None,
                gps_lon=float(lon) if isinstance(lon, (int, float)) else None,
                review_count=review_count,
                rating=rating_f,
                business_types=btypes,
                google_maps_url=_google_maps_place_url(place_id),
            )
        )
    return out


def _check_payload(payload: dict) -> None:
    if "error" in payload:
        raise DiscoveryError(str(payload["error"]))
    meta = payload.get("search_metadata") or {}
    status = meta.get("status")
    if status and status != "Success":
        msg = meta.get("error") or status
        raise DiscoveryError(f"SerpAPI status: {msg}")


def _cache_signature(
    *,
    query: str,
    ll: str | None,
    start: int,
    hl: str,
    gl: str,
    google_domain: str,
    engine: str,
) -> str:
    blob = json.dumps(
        {
            "engine": engine,
            "type": "search",
            "q": query,
            "ll": ll,
            "start": start,
            "hl": hl,
            "gl": gl,
            "google_domain": google_domain,
        },
        sort_keys=True,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _bump_usage(usage: dict | None, key: str) -> None:
    if usage is not None:
        usage[key] = int(usage.get(key, 0)) + 1


def default_json_fetch(url: str) -> dict:
    """GET JSON from a URL (SerpAPI)."""
    req = Request(
        url,
        headers={"User-Agent": "owner-operator-leads/0.1 (+discovery)"},
        method="GET",
    )
    try:
        with urlopen(req, timeout=90) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except HTTPError as e:
        raise DiscoveryError(f"HTTP {e.code}: {e.reason}") from e
    except URLError as e:
        raise DiscoveryError(str(e.reason or e)) from e
    try:
        return json.loads(body)
    except json.JSONDecodeError as e:
        raise DiscoveryError("Invalid JSON from SerpAPI") from e


def search_google_maps(
    query: str,
    *,
    api_key: str | None = None,
    ll: str | None = None,
    start: int = 0,
    hl: str = "en",
    gl: str = "us",
    google_domain: str = "google.com",
    engine: str = "google_maps",
    base_url: str = _SERP_DEFAULT,
    fetch_json: JSONFetcher | None = None,
    cache_dir: Path | str | None = None,
    use_cache: bool = True,
    usage: dict | None = None,
) -> list[DiscoveredPlace]:
    """
    One SerpAPI Google Maps search page (~20 results). See SerpAPI `start` pagination.

    `query`: include city/state in text when refining geography (recommended by SerpAPI).
    `ll`: optional `@lat,lon,Zz` string (see `regions.ll_param`).
    `cache_dir`: if set and `use_cache`, read/write raw JSON per query page to avoid repeat API calls.
    `usage`: optional dict; increments `serpapi_searches` or `cache_hits` keys.
    """
    key = api_key or _env_api_key()
    fetch = fetch_json or default_json_fetch
    start_i = int(start)
    cdir = Path(cache_dir) if cache_dir is not None else None

    if cdir is not None and use_cache:
        sig = _cache_signature(
            query=query,
            ll=ll,
            start=start_i,
            hl=hl,
            gl=gl,
            google_domain=google_domain,
            engine=engine,
        )
        cfile = cdir / f"{sig}.json"
        if cfile.is_file():
            _bump_usage(usage, "cache_hits")
            try:
                payload = json.loads(cfile.read_text(encoding="utf-8"))
            except json.JSONDecodeError as e:
                raise DiscoveryError(f"Corrupt cache file: {cfile}") from e
            _check_payload(payload)
            return _parse_local_results(payload)

    params: dict[str, str | int] = {
        "engine": engine,
        "type": "search",
        "q": query,
        "hl": hl,
        "gl": gl,
        "google_domain": google_domain,
        "api_key": key,
        "start": start_i,
    }
    if ll:
        params["ll"] = ll
    url = f"{base_url}?{urlencode(params)}"
    payload = fetch(url)
    _check_payload(payload)
    _bump_usage(usage, "serpapi_searches")
    if cdir is not None and use_cache:
        cdir.mkdir(parents=True, exist_ok=True)
        sig = _cache_signature(
            query=query,
            ll=ll,
            start=start_i,
            hl=hl,
            gl=gl,
            google_domain=google_domain,
            engine=engine,
        )
        cfile = cdir / f"{sig}.json"
        cfile.write_text(json.dumps(payload), encoding="utf-8")
    return _parse_local_results(payload)


def search_google_maps_paginated(
    query: str,
    *,
    api_key: str | None = None,
    ll: str | None = None,
    max_results: int = DEFAULT_MAX_RESULTS,
    max_pages: int = DEFAULT_MAX_PAGES,
    fetch_json: JSONFetcher | None = None,
    cache_dir: Path | str | None = None,
    use_cache: bool = True,
    usage: dict | None = None,
) -> list[DiscoveredPlace]:
    """
    Walk SerpAPI pages (step +20 on `start`) until `max_results`, `max_pages`,
    or an empty/short page. Each page is one billable SerpAPI search unless served from cache.

    Defaults (`max_results=20`, `max_pages=1`): **one** Maps page per run — conserves free-tier quota.
    """
    cap = max(0, int(max_results))
    page_limit = max(1, int(max_pages))
    seen: set[str] = set()
    merged: list[DiscoveredPlace] = []
    start = 0
    pages_done = 0
    while len(merged) < cap and pages_done < page_limit:
        batch = search_google_maps(
            query,
            api_key=api_key,
            ll=ll,
            start=start,
            fetch_json=fetch_json,
            cache_dir=cache_dir,
            use_cache=use_cache,
            usage=usage,
        )
        pages_done += 1
        if not batch:
            break
        for p in batch:
            pid = p.place_id or f"__noid::{p.title}::{p.address}"
            if pid in seen:
                continue
            seen.add(pid)
            merged.append(p)
            if len(merged) >= cap:
                return merged[:cap]
        if len(batch) < 20:
            break
        start += 20
    return merged[:cap]


def _serpapi_key_from_dotenv_text(text: str) -> str | None:
    """Parse SERPAPI_API_KEY from `.env`-style contents (first non-empty assignment wins)."""
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        key, _, rest = s.partition("=")
        if key.strip() != "SERPAPI_API_KEY":
            continue
        val = rest.strip().strip('"').strip("'")
        return val if val else None
    return None


def _maybe_load_dotenv(project_root: Path | None = None) -> None:
    """Load `SERPAPI_API_KEY` from `<repo>/.env` if not already in the environment."""
    global _DOTENV_LOAD_ATTEMPTED
    if _DOTENV_LOAD_ATTEMPTED:
        return
    _DOTENV_LOAD_ATTEMPTED = True

    import os

    if (os.environ.get("SERPAPI_API_KEY") or "").strip():
        return

    root = project_root
    if root is None:
        # discovery.py -> owner_operator_leads -> src -> repository root
        root = Path(__file__).resolve().parents[2]
    path = root / ".env"
    if not path.is_file():
        return
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return
    extracted = _serpapi_key_from_dotenv_text(raw)
    if extracted:
        os.environ["SERPAPI_API_KEY"] = extracted


def _env_api_key() -> str:
    import os

    _maybe_load_dotenv()
    key = (os.environ.get("SERPAPI_API_KEY") or "").strip()
    if not key:
        raise DiscoveryError(
            "Missing SERPAPI_API_KEY (set shell env or put it in a .env file next to README). "
            "See .env.example.",
        )
    return key
