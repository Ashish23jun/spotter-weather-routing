"""Caching of the built web app (design doc §7.1)."""

from __future__ import annotations

import pytest
from django.conf import settings
from whitenoise.base import WhiteNoise

from core.static import add_headers


@pytest.fixture
def whitenoise() -> WhiteNoise:
    return WhiteNoise(None, immutable_file_test=settings.WHITENOISE_IMMUTABLE_FILE_TEST)


@pytest.mark.parametrize(
    "url",
    [
        "/assets/index-CSKmQLUD.js",
        "/assets/MapView-DehoOSb_.js",
        "/assets/maplibre-qvkd0SPb.css",
        "/assets/rolldown-runtime-BLXQ4ufn.js",
    ],
)
def test_hashed_assets_are_cached_forever(whitenoise: WhiteNoise, url: str) -> None:
    assert whitenoise.immutable_file_test("", url)


@pytest.mark.parametrize(
    "url",
    ["/index.html", "/favicon.svg", "/assets/index-CSKmQLUD.js.map", "/assets/notes.js"],
)
def test_unhashed_files_are_revalidated(whitenoise: WhiteNoise, url: str) -> None:
    assert not whitenoise.immutable_file_test("", url)


@pytest.mark.parametrize("url", ["/index.html", "/"])
def test_the_html_shell_is_revalidated(url: str) -> None:
    headers = {"Cache-Control": "max-age=3600, public"}
    add_headers(headers, "", url)
    assert headers["Cache-Control"] == "no-cache"


def test_other_files_keep_their_caching() -> None:
    headers = {"Cache-Control": "max-age=315360000, public, immutable"}
    add_headers(headers, "", "/assets/index-CSKmQLUD.js")
    assert headers["Cache-Control"] == "max-age=315360000, public, immutable"
