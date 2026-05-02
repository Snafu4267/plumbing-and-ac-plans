"""Map-center presets for geographic Google Maps searches (SerpAPI `ll`)."""

from __future__ import annotations

# Approximate town centers — Montgomery County, TX pilot (`docs/lead-research`).
MONTGOMERY_COUNTY_TEXAS: dict[str, tuple[float, float]] = {
    "conroe": (30.3119, -95.4560),
    "magnolia": (30.2105, -95.7508),
    "montgomery": (30.3883, -95.6924),
}


def ll_param(latitude: float, longitude: float, zoom: int = 14) -> str:
    """SerpAPI `ll` format: @lat,lon,zoomz."""
    return f"@{latitude},{longitude},{zoom}z"
