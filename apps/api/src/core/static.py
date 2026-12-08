"""Cache headers for the built web app, served by WhiteNoise (design doc §7.1)."""

from __future__ import annotations

from collections.abc import MutableMapping

# The HTML shell names the hashed bundles of the current deploy, so it is revalidated on every
# load: a cached copy would point at bundles the next deploy has removed.
SHELL_CACHE_CONTROL = "no-cache"


def add_headers(headers: MutableMapping[str, str], _path: str, url: str) -> None:
    """WhiteNoise hook: revalidate HTML; hashed assets keep their immutable caching."""
    if url.endswith((".html", "/")):
        headers["Cache-Control"] = SHELL_CACHE_CONTROL
