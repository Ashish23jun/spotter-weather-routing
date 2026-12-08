"""Service area: the contiguous United States (design doc D-11)."""

from __future__ import annotations

from modules.shared.geo import LatLon

STATE_ABBREVIATIONS = {
    "Alabama": "AL", "Arizona": "AZ", "Arkansas": "AR", "California": "CA", "Colorado": "CO",
    "Connecticut": "CT", "Delaware": "DE", "District of Columbia": "DC", "Florida": "FL",
    "Georgia": "GA", "Idaho": "ID", "Illinois": "IL", "Indiana": "IN", "Iowa": "IA",
    "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME", "Maryland": "MD",
    "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS",
    "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH",
    "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY", "North Carolina": "NC",
    "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA",
    "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN",
    "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA",
    "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
}  # fmt: skip
"""The 48 contiguous states plus DC. Alaska and Hawaii are deliberately absent."""

_ABBREVIATION_TO_STATE = {abbr: name for name, abbr in STATE_ABBREVIATIONS.items()}

# Bounding box of the contiguous US (Point Roberts WA to West Quoddy Head ME, Key West to Lake
# of the Woods). It includes slivers of Canada and Mexico; text geocoding additionally requires
# a contiguous US state, so this box only guards raw coordinates.
CONUS_BOUNDS = {"min_lat": 24.3, "max_lat": 49.5, "min_lon": -125.0, "max_lon": -66.8}


def in_conus_bounds(point: LatLon) -> bool:
    b = CONUS_BOUNDS
    return b["min_lat"] <= point.lat <= b["max_lat"] and b["min_lon"] <= point.lon <= b["max_lon"]


def is_contiguous_state(state: str | None) -> bool:
    return state in STATE_ABBREVIATIONS


def state_abbreviation(state: str | None) -> str | None:
    return STATE_ABBREVIATIONS.get(state or "")


def state_from_token(token: str) -> str | None:
    """'IL', 'il' or 'Illinois' → 'Illinois'."""
    token = token.strip()
    if token.upper() in _ABBREVIATION_TO_STATE:
        return _ABBREVIATION_TO_STATE[token.upper()]
    for name in STATE_ABBREVIATIONS:
        if name.lower() == token.lower():
            return name
    return None
