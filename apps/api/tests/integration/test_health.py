from pathlib import Path

from django.test import override_settings
from rest_framework.test import APIClient


def test_health_returns_ok(api_client: APIClient) -> None:
    response = api_client.get("/api/v1/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@override_settings(ALLOWED_HOSTS=["app.example.com"], SECURE_SSL_REDIRECT=True)
def test_health_answers_probes_by_internal_address_over_http(api_client: APIClient) -> None:
    # A platform's probe names the container by IP over plain HTTP (design doc §18).
    response = api_client.get("/api/v1/health/", HTTP_HOST="10.0.0.5:8000")
    assert response.status_code == 200
    # Every other path still gets the host check.
    assert api_client.get("/api/v1/schema/", HTTP_HOST="10.0.0.5:8000").status_code == 400


def test_unknown_api_path_is_404_not_spa(api_client: APIClient) -> None:
    response = api_client.get("/api/v1/does-not-exist/")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
    assert response.headers["X-Request-ID"]


def test_openapi_schema_is_served(api_client: APIClient) -> None:
    response = api_client.get("/api/v1/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json")
    assert response.status_code == 200


def test_non_api_path_serves_the_app_shell_uncached(api_client: APIClient, tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text('<div id="root"></div>')
    with override_settings(WEB_DIST_DIR=tmp_path):
        response = api_client.get("/some/client/route")
    assert response.status_code == 200
    assert b'<div id="root">' in b"".join(response.streaming_content)
    # The shell names the current deploy's bundles, so it must never be served stale.
    assert response.headers["Cache-Control"] == "no-cache"


def test_non_api_path_explains_a_missing_build(api_client: APIClient, tmp_path: Path) -> None:
    with override_settings(WEB_DIST_DIR=tmp_path):
        response = api_client.get("/some/client/route")
    assert response.status_code == 404
    assert "make build" in response.json()["detail"]
