# D-19: Geocoding falls back to Geoapify, then Open-Meteo, with circuit breakers

**Status:** Accepted, revised · **Design doc:** §7.2 Reliability, §9 External providers, §10.1

## Context

Photon, the primary geocoder, was unreachable for stretches during development, and again just
before shipping. With autocomplete, every keystroke would wait for its timeout. The first fallback,
Open-Meteo geocoding, knows only cities and towns, so during an outage a street such as "MG Road"
returned nothing, and the input said "No matches" as if the place did not exist.

## Decision

Search the geocoders in order until one finds something: **Photon**, then **Geoapify** (the same
OpenStreetMap streets and places, as autocomplete) when the optional free `GEOAPIFY_API_KEY` is
set, then **Open-Meteo** for cities and towns. A failing provider is skipped for 5 minutes (circuit
breaker); the last one never trips. Once one street search has answered, even with nothing, the
next is skipped. When no street search could answer, the response says `limited: true`, and the
input says street search is down and suggests the city or the map.

## Consequences

- A dead provider costs one short timeout per 5 minutes instead of one per keystroke.
- With a key, streets and addresses survive a Photon outage. Geoapify's free plan allows 3,000
  requests a day; it is only asked while Photon is failing, and answers are cached for 24 hours.
- Without a key the app still needs none, and an outage is explained instead of looking like a
  missing place.
- The key is sent as a query parameter, which the HTTP client never logs, and it stays on the
  server: the browser only talks to this API.
