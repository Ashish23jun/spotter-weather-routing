from rest_framework import status
from rest_framework.exceptions import Throttled, ValidationError

from core.exceptions import ApiError, api_exception_handler


def test_api_error_uses_envelope_and_status() -> None:
    exc = ApiError("NO_ROUTE", "No drivable route.", field="destination")
    response = api_exception_handler(exc, {})
    assert response is not None
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
    assert response.data == {
        "error": {"code": "NO_ROUTE", "message": "No drivable route.", "field": "destination"}
    }


def test_validation_error_reports_first_field_and_all_fields() -> None:
    exc = ValidationError({"load_lb": ["Must be ≤ 80000."], "interval_mi": ["Invalid choice."]})
    response = api_exception_handler(exc, {})
    assert response is not None
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    error = response.data["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["field"] == "load_lb"
    assert error["message"] == "Must be ≤ 80000."
    assert set(error["fields"]) == {"load_lb", "interval_mi"}


def test_throttled_maps_to_rate_limited() -> None:
    response = api_exception_handler(Throttled(wait=12), {})
    assert response is not None
    assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert response.data["error"]["code"] == "RATE_LIMITED"
    assert "12 s" in response.data["error"]["message"]
