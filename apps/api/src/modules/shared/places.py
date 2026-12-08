"""Place labels, worldwide. US places read the American way ("Springfield, IL"); elsewhere the
region and country are spelled out ("Pune, Maharashtra, India")."""

from __future__ import annotations

US_STATES = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA",
    "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE", "District of Columbia": "DC",
    "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL",
    "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA",
    "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI", "Minnesota": "MN",
    "Mississippi": "MS", "Missouri": "MO", "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
    "New Hampshire": "NH", "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY",
    "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR",
    "Pennsylvania": "PA", "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD",
    "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA",
    "Washington": "WA", "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
}  # fmt: skip

_ABBREVIATION_TO_STATE = {abbr: name for name, abbr in US_STATES.items()}


def state_from_token(token: str) -> str | None:
    """'IL', 'il' or 'Illinois' → 'Illinois'; anything else → None."""
    token = token.strip()
    if token.upper() in _ABBREVIATION_TO_STATE:
        return _ABBREVIATION_TO_STATE[token.upper()]
    for name in US_STATES:
        if name.casefold() == token.casefold():
            return name
    return None


def place_label(
    first: str | None,
    *,
    city: str | None = None,
    region: str | None = None,
    country_code: str | None = None,
    country: str | None = None,
) -> str:
    """Join the parts that add something, without repeating one (a city named like its region)."""
    is_us = (country_code or "").upper() == "US"
    parts: list[str] = []
    for part in (
        first,
        city,
        (US_STATES.get(region or "") or region) if is_us else region,
        None if is_us else country,
    ):
        if part and part not in parts:
            parts.append(part)
    return ", ".join(parts)


def matches_qualifier(
    qualifier: str, *, region: str | None, country: str | None, country_code: str | None
) -> bool:
    """Does "IL", "Illinois", "India" or "IN"… name this result's region or country?"""
    q = qualifier.strip().casefold()
    if not q:
        return False
    if (country_code or "").upper() == "US":
        state = state_from_token(qualifier)
        if state:
            return state == region
    return any(c and c.casefold() == q for c in (region, country, country_code))
