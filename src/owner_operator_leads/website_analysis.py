"""Phase 2: fetch business websites and infer rubric-aligned signals from visible text."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen


MAX_HTML_BYTES = 900_000
FETCH_TIMEOUT_SEC = 25
USER_AGENT = "Mozilla/5.0 (compatible; OwnerOperatorLeads/2.0; +local-research)"


class WebsiteAnalysisError(Exception):
    """Invalid input or unsafe URL."""


def _host_blocked(host: str) -> bool:
    h = host.lower().removeprefix("www.")
    if h in {"localhost", "0.0.0.0"}:
        return True
    try:
        ip = ipaddress.ip_address(h)
        return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
    except ValueError:
        pass
    suffixes = (
        ".localhost",
        ".local",
        ".internal",
    )
    return any(h.endswith(s) for s in suffixes)


def assert_fetchable_url(raw: str) -> str:
    """Return normalized https? URL or raise."""
    u = (raw or "").strip()
    if not u:
        raise WebsiteAnalysisError("Empty URL.")
    parsed = urlparse(u)
    if parsed.scheme not in ("http", "https"):
        raise WebsiteAnalysisError("Only http/https URLs are allowed.")
    if not parsed.netloc:
        raise WebsiteAnalysisError("Missing host in URL.")
    if _host_blocked(parsed.hostname or ""):
        raise WebsiteAnalysisError("Host is not allowed.")
    return u


def default_fetch(url: str) -> tuple[bytes | None, str | None]:
    """GET url; return (body, error_message)."""
    try:
        req = Request(
            url,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,*/*;q=0.8"},
            method="GET",
        )
        with urlopen(req, timeout=FETCH_TIMEOUT_SEC) as resp:
            data = resp.read(MAX_HTML_BYTES + 1)
    except HTTPError as e:
        return None, f"HTTP {e.code}"
    except URLError as e:
        return None, str(e.reason or e)
    except OSError as e:
        return None, str(e)
    if len(data) > MAX_HTML_BYTES:
        return None, "response too large"
    return data, None


class _VisibleTextParser(HTMLParser):
    _SKIP = frozenset({"script", "style", "noscript", "template", "svg"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._depth = 0
        self._chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in self._SKIP:
            self._depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in self._SKIP and self._depth > 0:
            self._depth -= 1

    def handle_data(self, data: str) -> None:
        if self._depth == 0 and data:
            self._chunks.append(data)

    def text(self) -> str:
        return re.sub(r"\s+", " ", " ".join(self._chunks)).strip()


def html_to_text(html: bytes) -> str:
    try:
        s = html.decode("utf-8", errors="replace")
    except Exception:
        s = str(html)
    p = _VisibleTextParser()
    try:
        p.feed(s)
        p.close()
    except Exception:
        return ""
    return p.text()


def _wc(t: str) -> int:
    return len(t.split())


# Rubric §8 / §9 negatives (lowercased)
_FRANCHISE_MARKERS = (
    "mr. rooter",
    "mr rooter",
    "roto-rooter",
    "benjamin franklin plumbing",
    "one hour heating",
    "one hour air",
    "rescuerooter",
    "rescue rooter",
    "independently owned and operated",
    "franchise location",
    "franchisee of",
    "authorized franchise",
    "angi leads",
)
_ENTERPRISE_TOOLS = (
    "servicetitan",
    "service titan",
    "field service lightning",
    "housecall pro",
    "house call pro",
    "jobber",
    "fieldedge",
    "service fusion",
    "workiz",
    "servicem8",
    "payzer",
    "kickserv",
)
_CORPORATE_CLICHES = (
    "market leader",
    "enterprise-grade",
    "world-class",
    "leverage ",
    " synergy",
    " synergies",
    "solution provider",
    "optimize your",
    "cutting-edge scheduling",
    "advanced fleet management",
)
_PERSONAL_POS = (
    "i've been",
    "i've served",
    "i started",
    "my family",
    "my son",
    "my daughter",
    "wife and i",
    "husband and i",
    "locally owned",
    "neighbor",
    "raised in",
)
_EMERGENCY_POS = (
    "24/7",
    "24-7",
    "emergency",
    "after hours",
    "after-hours",
    "on-call",
    "on call",
    "weekend service",
    "nights and weekends",
)
_COMMERCIAL_NEG = (
    "commercial only",
    "industrial only",
    "commercial and industrial only",
)
_RESIDENTIAL_POS = (
    "residential",
    "homeowner",
    "your home",
    "house calls",
    "for your home",
)
_MULTI_LOC_NEG = (
    "nationwide",
    "coast to coast",
    "locations in ",
    "locations across",
    "multi-state",
    "multiple states",
    "50 states",
    "throughout the u.s",
    "throughout the us",
)


def _has_toll_free_digits(text: str) -> bool:
    tl = text.lower()
    if "1-800-" in tl or "1 800 " in tl or "toll-free" in tl or "toll free" in tl:
        return True
    return bool(
        re.search(
            r"\b1?[-.\s]?(8(00|33|44|55|66|77|88))[-.\s]?\d{3}[-.\s]?\d{4}\b",
            text,
        )
    )


def _has_local_phone_shape(text: str) -> bool:
    return bool(re.search(r"\(?[2-9]\d{2}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b", text))


_OWNER_PATTERNS = (
    re.compile(r"(?:owner|founder)\s*:\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", re.I),
    re.compile(r"\b(?:meet)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", re.I),
)


def _crew_positive(t: str) -> bool:
    if re.search(r"(?:family[\s-]*run|family owned|small team|tight[\s-]*knit)", t):
        return True
    m = re.search(
        r"\bour\s+(\d{1,2})\s*(?:person|people|tech|technicians?|members?|crew)\b",
        t,
    )
    return bool(m and 1 <= int(m.group(1)) <= 10)


def _crew_negative(t: str) -> bool:
    if re.search(
        r"(?:team|employ|professional|technician|crew|people)\s+of\s+(\d{2,})\b", t
    ):
        return True
    if re.search(
        r"\b(?:our|over)\s+\d{2,}\+?\s*(?:employees|professionals|technicians)\b", t
    ):
        return True
    if re.search(r"\b100\+\s*(?:technicians|employees|professionals)\b", t):
        return True
    if re.search(r"\b(?:branch|location)s?\s+across\b", t):
        return True
    return False


@dataclass(slots=True)
class SignalResult:
    """0/1 rubric value; None = website text did not justify a call (conservative)."""

    s1_owner_visible: bool | None
    s2_crew_small: bool | None
    s3_local_service_area: bool | None
    s4_emergency_after_hours: bool | None
    s5_residential: bool | None
    s6_personal_tone: bool | None
    s7_direct_phone: bool | None
    s8_no_enterprise_software_lang: bool | None
    s9_no_franchise: bool | None
    s10_google_reviews_20plus: bool | None
    hints: tuple[str, ...]

    def as_csv_dict(self) -> dict[str, int | None]:
        def b(x: bool | None) -> int | None:
            if x is None:
                return None
            return 1 if x else 0

        return {
            "s1_owner_visible": b(self.s1_owner_visible),
            "s2_crew_small": b(self.s2_crew_small),
            "s3_local_service_area": b(self.s3_local_service_area),
            "s4_emergency_after_hours": b(self.s4_emergency_after_hours),
            "s5_residential": b(self.s5_residential),
            "s6_personal_tone": b(self.s6_personal_tone),
            "s7_direct_phone": b(self.s7_direct_phone),
            "s8_no_enterprise_software_lang": b(self.s8_no_enterprise_software_lang),
            "s9_no_franchise": b(self.s9_no_franchise),
            "s10_google_reviews_20plus": b(self.s10_google_reviews_20plus),
        }


def analyze_visible_text(
    text: str,
    *,
    listing_phone: str | None = None,
    review_count: int | None = None,
    min_words_for_soft_signals: int = 120,
) -> SignalResult:
    """
    Heuristic rubric guesses from visible page text. Negative franchise/tool hits
    can fire on short pages; positive soft signals need enough text or stay None.
    """
    t_low = text.lower()
    hints: list[str] = []

    # Hard negatives (still apply on thin pages)
    s9: bool | None = True
    for m in _FRANCHISE_MARKERS:
        if m in t_low:
            s9 = False
            hints.append(f"franchise_marker:{m}")
            break

    s8: bool | None = True
    for m in _ENTERPRISE_TOOLS:
        if m in t_low:
            s8 = False
            hints.append(f"enterprise_tool:{m}")
            break

    thin = _wc(text) < min_words_for_soft_signals
    if thin and not hints:
        hints.append("thin_page")

    def soft(x: bool | None) -> bool | None:
        if thin and x is True:
            return None
        return x

    # s1 owner
    s1: bool | None = None
    for pat in _OWNER_PATTERNS:
        if pat.search(text):
            s1 = True
            hints.append("owner_pattern_match")
            break

    # s2 crew
    s2: bool | None = None
    if _crew_negative(t_low):
        s2 = False
        hints.append("crew_large_or_multi_branch")
    elif _crew_positive(t_low):
        s2 = True

    # s3 local
    s3: bool | None = None
    if any(k in t_low for k in _MULTI_LOC_NEG):
        s3 = False
        hints.append("multi_region_language")
    elif re.search(
        r"serv(?:e|ing)\s+.{3,60}(?:county|surrounding|metro|area)",
        t_low,
    ) or "locally" in t_low:
        s3 = True

    # s4 emergency
    s4: bool | None = None
    if any(k in t_low for k in _EMERGENCY_POS):
        s4 = True
    elif "business hours only" in t_low or "no after" in t_low:
        s4 = False

    # s5 residential
    s5: bool | None = None
    if any(k in t_low for k in _COMMERCIAL_NEG):
        s5 = False
        hints.append("commercial_focus")
    elif any(k in t_low for k in _RESIDENTIAL_POS):
        s5 = True

    # s6 tone
    s6: bool | None = None
    if any(k in t_low for k in _CORPORATE_CLICHES):
        s6 = False
        hints.append("corporate_cliche")
    elif any(k in t_low for k in _PERSONAL_POS):
        s6 = True

    # s7 phone (page + optional listing phone)
    s7: bool | None = None
    combined_phone = f"{text}\n{listing_phone or ''}"
    if _has_toll_free_digits(combined_phone):
        s7 = False
        hints.append("toll_free_number")
    elif "press 1" in t_low or "call center" in t_low:
        s7 = False
        hints.append("ivr_or_call_center_language")
    elif _has_local_phone_shape(combined_phone):
        s7 = True
    elif listing_phone and listing_phone.strip():
        if not _has_toll_free_digits(listing_phone):
            s7 = True
            hints.append("phone_from_listing_only")

    s7_out: bool | None = s7
    if thin and s7_out is True:
        s7_out = None

    # s10 from discovery
    s10: bool | None
    if isinstance(review_count, (int, float)):
        s10 = int(review_count) >= 20
    else:
        s10 = None

    sr = SignalResult(
        s1_owner_visible=soft(s1),
        s2_crew_small=soft(s2),
        s3_local_service_area=soft(s3),
        s4_emergency_after_hours=soft(s4),
        s5_residential=soft(s5),
        s6_personal_tone=soft(s6),
        s7_direct_phone=s7_out,
        s8_no_enterprise_software_lang=s8,
        s9_no_franchise=s9,
        s10_google_reviews_20plus=s10,
        hints=tuple(hints),
    )
    return sr


def _cache_path(cache_dir: Path, url: str) -> Path:
    h = hashlib.sha256(url.encode("utf-8")).hexdigest()
    return cache_dir / f"{h}.html"


def fetch_visible_text(
    url: str,
    *,
    fetch: Callable[[str], tuple[bytes | None, str | None]] = default_fetch,
    cache_dir: Path | None = None,
    use_cache: bool = True,
    usage: dict | None = None,
) -> tuple[str | None, str | None, str | None]:
    """
    Returns (visible_text, resolved_url_or_input, error).

    `usage` optional keys: html_cache_hits, html_fetches.
    """
    clean = assert_fetchable_url(url)

    if cache_dir is not None and use_cache:
        cp = _cache_path(cache_dir, clean)
        if cp.is_file():
            _bump(usage, "html_cache_hits")
            raw = cp.read_bytes()
            return html_to_text(raw), clean, None

    raw, err = fetch(clean)
    if err or raw is None:
        return None, clean, err or "empty body"

    _bump(usage, "html_fetches")
    text = html_to_text(raw)
    if cache_dir is not None and use_cache:
        cache_dir.mkdir(parents=True, exist_ok=True)
        _cache_path(cache_dir, clean).write_bytes(raw[:MAX_HTML_BYTES])

    return text, clean, None


def _bump(usage: dict | None, key: str) -> None:
    if usage is None:
        return
    usage[key] = int(usage.get(key, 0)) + 1


def analyze_url(
    url: str,
    *,
    listing_phone: str | None = None,
    review_count: int | None = None,
    fetch: Callable[[str], tuple[bytes | None, str | None]] = default_fetch,
    cache_dir: Path | None = None,
    use_cache: bool = True,
    usage: dict | None = None,
) -> dict:
    """One business website -> analysis dict (JSON-serializable)."""
    try:
        clean = assert_fetchable_url(url)
    except WebsiteAnalysisError as e:
        return {
            "fetched_url": None,
            "fetch_error": str(e),
            "text_word_count": 0,
            "signals": None,
            "hints": [],
        }

    text, resolved, err = fetch_visible_text(
        clean,
        fetch=fetch,
        cache_dir=cache_dir,
        use_cache=use_cache,
        usage=usage,
    )
    if err or not text:
        return {
            "fetched_url": resolved,
            "fetch_error": err or "no_text",
            "text_word_count": 0,
            "signals": None,
            "hints": [],
        }

    sig = analyze_visible_text(
        text,
        listing_phone=listing_phone,
        review_count=review_count,
    )
    d = sig.as_csv_dict()
    return {
        "fetched_url": resolved,
        "fetch_error": None,
        "text_word_count": _wc(text),
        "signals": d,
        "hints": list(sig.hints),
        "text_excerpt": text[:800] + ("…" if len(text) > 800 else ""),
    }


def run_analyze_file(
    discovery_path: Path,
    *,
    output_path: Path | None,
    delay_sec: float,
    max_sites: int,
    html_cache_dir: Path | None,
    use_html_cache: bool = True,
    fetch: Callable[[str], tuple[bytes | None, str | None]] = default_fetch,
) -> dict:
    """Load Phase 1 discovery JSON, analyze each place with a website, return record."""
    raw = json.loads(discovery_path.read_text(encoding="utf-8"))
    places = raw.get("places") or []
    meta = raw.get("meta") or {}
    usage: dict[str, int] = {}
    out_places: list[dict] = []
    n_fetched = 0
    for row in places:
        url = row.get("website")
        if not url or not str(url).strip():
            out_places.append(
                {
                    **row,
                    "website_analysis": {
                        "fetch_error": "no_website",
                        "signals": None,
                        "hints": [],
                    },
                }
            )
            continue
        if max_sites and n_fetched >= max_sites:
            out_places.append(
                {**row, "website_analysis": {"skipped": "max_sites_cap"}},
            )
            continue
        wa = analyze_url(
            str(url).strip(),
            listing_phone=row.get("phone"),
            review_count=row.get("review_count"),
            fetch=fetch,
            cache_dir=html_cache_dir,
            use_cache=use_html_cache,
            usage=usage,
        )
        out_places.append({**row, "website_analysis": wa})
        n_fetched += 1
        if delay_sec > 0:
            time.sleep(delay_sec)

    record = {
        "meta": {
            **meta,
            "phase": 2,
            "source_discovery_file": str(discovery_path.resolve()),
            "saved_at_utc": datetime.now(timezone.utc).isoformat(),
            "html_fetches": usage.get("html_fetches", 0),
            "html_cache_hits": usage.get("html_cache_hits", 0),
            "delay_sec": delay_sec,
            "max_sites": max_sites or None,
        },
        "places": out_places,
    }

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(record, indent=2), encoding="utf-8")

    return record
