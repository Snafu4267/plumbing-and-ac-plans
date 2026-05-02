"""Configurable CSV header aliases: defaults + additive per-source extensions.

Downstream processors only see `NormalizedInvoiceRecord`; this layer is where
invoice export variants accumulate new column spellings without forking parsers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Mapping

_WS = re.compile(r"\s+")


def normalize_header_label(s: str) -> str:
    t = s.strip().lower()
    t = t.replace("_", " ").replace("-", " ")
    t = _WS.sub(" ", t)
    return t


# canonical_field -> recognized header spellings (raw text; normalization at map build time).
DEFAULT_HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "date": ("date", "job date", "service date", "invoice date", "completed date"),
    "invoice_job_id": (
        "invoice / job id",
        "invoice job id",
        "invoice_id",
        "invoice id",
        "job id",
        "jobid",
        "invoice #",
        "invoice number",
        "work order",
        "wo",
    ),
    "address_location": (
        "address / location",
        "address",
        "location",
        "site",
        "customer address",
    ),
    "job_type": ("job type", "type", "service type", "work type", "trade"),
    "high_impact_part_used": (
        "high-impact part used",
        "high impact part used",
        "high impact part",
        "primary part",
        "critical part",
    ),
    "hours_on_site": (
        "hours on site",
        "hours onsite",
        "hours",
        "labor hours",
        "billable hours",
        "duration hours",
        "duration (hours)",
        "hours worked",
        "hrs",
    ),
    "overtime_occurred": (
        "overtime occurred",
        "overtime?",
        "ot?",
        "ot",
        "had overtime",
    ),
    "job_outcome": ("job outcome", "outcome", "status", "resolution"),
    "part_category": ("part category", "category"),
    "part_name": ("part name", "part description", "item", "sku description"),
    "quantity": ("quantity", "qty", "amount"),
    "overtime_hours": (
        "overtime hours",
        "ot hours",
        "overtime (hours)",
    ),
    "temperature_high_f": (
        "temperature high",
        "temp high",
        "high temp",
        "daily high",
        "high f",
    ),
    "temperature_low_f": (
        "temperature low",
        "temp low",
        "low temp",
        "daily low",
        "low f",
    ),
    "time_of_day_band": (
        "time-of-day band",
        "time of day band",
        "time band",
        "shift",
    ),
    "extreme_conditions_flag": (
        "extreme conditions flag",
        "extreme conditions",
        "extreme weather",
        "heat emergency",
    ),
    "job_notes": ("job notes", "notes", "comments", "memo"),
    "job_start_local": (
        "arrival time",
        "time arrived",
        "appointment time",
        "service start",
        "started at",
        "dispatch time",
        "time started",
        "start time",
        "window start",
    ),
}


@dataclass(frozen=True, slots=True)
class SourceHeaderProfile:
    """
    Vendor- or tooling-specific spelling extensions.

    Extra labels merge into defaults for each canonical field (additive only).
    If two canon fields claim the same normalized header, the later one in iteration wins.
    """

    name: str
    extra_aliases: tuple[tuple[str, tuple[str, ...]], ...] = ()

    @classmethod
    def merge_only(cls, name: str, extra: Mapping[str, Iterable[str]]) -> SourceHeaderProfile:
        items = tuple(sorted((field, tuple(labels)) for field, labels in extra.items()))
        return cls(name=name, extra_aliases=items)


def merge_header_alias_tables(
    base: Mapping[str, tuple[str, ...]],
    extra: Iterable[tuple[str, tuple[str, ...]]],
) -> dict[str, tuple[str, ...]]:
    out: dict[str, tuple[str, ...]] = {name: tpl for name, tpl in base.items()}
    for canon, labs in extra:
        merged = (*(out.get(canon, ())), *labs)
        uniq: tuple[str, ...] = tuple(dict.fromkeys(merged))
        out[canon] = uniq
    return out


def build_normalized_label_map(aliases: Mapping[str, tuple[str, ...]]) -> dict[str, str]:
    m: dict[str, str] = {}
    for canon, labels in aliases.items():
        for lab in labels:
            key = normalize_header_label(lab)
            m[key] = canon
    return m


SOURCE_PROFILE_REGISTRY: dict[str, SourceHeaderProfile] = {}


def register_source_profile(profile: SourceHeaderProfile) -> None:
    SOURCE_PROFILE_REGISTRY[profile.name] = profile


def get_source_profile(name: str) -> SourceHeaderProfile:
    try:
        return SOURCE_PROFILE_REGISTRY[name]
    except KeyError as e:
        avail = sorted(SOURCE_PROFILE_REGISTRY)
        hint = ", ".join(avail) if avail else "(no profiles registered yet)"
        msg = f"unknown source_profile {name!r}; registered: {hint}"
        raise KeyError(msg) from e


_DEFAULT_ALIAS_ROWS = merge_header_alias_tables(DEFAULT_HEADER_ALIASES, ())
_DEFAULT_LABEL_MAP = build_normalized_label_map(_DEFAULT_ALIAS_ROWS)


def merged_alias_rows_for(profile: SourceHeaderProfile | None) -> dict[str, tuple[str, ...]]:
    if profile is None or not profile.extra_aliases:
        return _DEFAULT_ALIAS_ROWS
    return merge_header_alias_tables(DEFAULT_HEADER_ALIASES, profile.extra_aliases)


def label_map_for_profile(profile: SourceHeaderProfile | None) -> dict[str, str]:
    if profile is None or not profile.extra_aliases:
        return _DEFAULT_LABEL_MAP
    rows = merged_alias_rows_for(profile)
    return build_normalized_label_map(rows)
