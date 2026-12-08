from rest_framework.test import APIClient


def test_health_returns_ok(api_client: APIClient) -> None:
    response = api_client.get("/api/v1/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["X-Request-ID"]


def test_unknown_api_path_is_404_not_spa(api_client: APIClient) -> None:
    response = api_client.get("/api/v1/does-not-exist/")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_openapi_schema_is_served(api_client: APIClient) -> None:
    response = api_client.get("/api/v1/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json")
    assert response.status_code == 200


def test_non_api_path_serves_spa_or_build_hint(api_client: APIClient) -> None:
    response = api_client.get("/some/client/route")
    assert response.status_code in {200, 404}
    if response.status_code == 200:
        assert b'<div id="root">' in b"".join(response.streaming_content)
