"""Text exceptions raised by the Forecast.Solar API client."""

import json
from unittest.mock import patch

import pytest
from aiohttp import ClientResponse
from aresponses import ResponsesMockServer

from forecast_solar import (
    ForecastSolar,
    ForecastSolarAuthenticationError,
    ForecastSolarConfigError,
    ForecastSolarConnectionError,
    ForecastSolarPVGISUnavailableError,
    ForecastSolarRatelimitError,
    ForecastSolarRequestError,
)

from . import load_fixtures


async def test_status_400(
    aresponses: ResponsesMockServer,
    forecast_client: ForecastSolar,
) -> None:
    """Test response status 400."""
    aresponses.add(
        "api.forecast.solar",
        "/test",
        "GET",
        aresponses.Response(
            status=400,
            headers={
                "Content-Type": "application/json",
                "X-Ratelimit-Limit": "10",
                "X-Ratelimit-Period": "1",
            },
            text=load_fixtures("forecast.json"),
        ),
    )
    with pytest.raises(ForecastSolarRequestError):
        assert await forecast_client._request("test")


async def test_status_401(
    aresponses: ResponsesMockServer,
    forecast_client: ForecastSolar,
) -> None:
    """Test response status 401 or 403."""
    aresponses.add(
        "api.forecast.solar",
        "/test",
        "GET",
        aresponses.Response(
            status=401,
            headers={
                "Content-Type": "application/json",
                "X-Ratelimit-Limit": "10",
                "X-Ratelimit-Period": "1",
            },
            text=load_fixtures("forecast.json"),
        ),
    )
    with pytest.raises(ForecastSolarAuthenticationError):
        assert await forecast_client._request("test")


@pytest.mark.parametrize(
    ("code", "expected_error"),
    [
        (601, ForecastSolarPVGISUnavailableError),
        ("601", ForecastSolarPVGISUnavailableError),
        (422, ForecastSolarConfigError),
        (None, ForecastSolarConfigError),
    ],
)
async def test_status_422(
    aresponses: ResponsesMockServer,
    forecast_client: ForecastSolar,
    code: int | str | None,
    expected_error: type[ForecastSolarConfigError],
) -> None:
    """Distinguish PVGIS failures by API code, independently of the text."""
    message: dict[str, int | str] = {"text": "No PVGIS database available"}
    if code is not None:
        message["code"] = code
    aresponses.add(
        "api.forecast.solar",
        "/test",
        "GET",
        aresponses.Response(
            status=422,
            headers={"Content-Type": "application/json"},
            text=json.dumps({"message": message}),
        ),
    )
    with pytest.raises(ForecastSolarConfigError) as exc_info:
        await forecast_client._request("test")

    assert exc_info.type is expected_error
    assert str(exc_info.value) == "No PVGIS database available (error 422)"


async def test_status_429(
    aresponses: ResponsesMockServer,
    forecast_client: ForecastSolar,
) -> None:
    """Test response status 429."""
    aresponses.add(
        "api.forecast.solar",
        "/test",
        "GET",
        aresponses.Response(
            status=429,
            headers={
                "Content-Type": "application/json",
                "X-Ratelimit-Limit": "10",
                "X-Ratelimit-Period": "1",
            },
            text=load_fixtures("ratelimit.json"),
        ),
    )
    with pytest.raises(ForecastSolarRatelimitError):
        assert await forecast_client._request("test")


async def test_status_429_without_retry_at(
    aresponses: ResponsesMockServer,
    forecast_client: ForecastSolar,
) -> None:
    """Test response status 429 when ratelimit has no retry-at key."""
    aresponses.add(
        "api.forecast.solar",
        "/test",
        "GET",
        aresponses.Response(
            status=429,
            headers={
                "Content-Type": "application/json",
                "X-Ratelimit-Limit": "10",
                "X-Ratelimit-Period": "1",
            },
            text=json.dumps(
                {
                    "message": {
                        "code": 429,
                        "text": "Rate limit for API calls reached.",
                        "ratelimit": {
                            "zone": "YOUR IP ADDRESS",
                            "period": 3600,
                            "limit": 12,
                        },
                    }
                }
            ),
        ),
    )
    with pytest.raises(ForecastSolarRatelimitError) as exc_info:
        assert await forecast_client._request("test")
    assert exc_info.value.reset_at is None


def test_ratelimit_error_without_ratelimit_key() -> None:
    """Test rate limit error without a ratelimit object at all."""
    err = ForecastSolarRatelimitError(
        {"code": 429, "text": "Rate limit for API calls reached."}
    )
    assert err.reset_at is None


@pytest.mark.parametrize(
    ("content_type", "body"),
    [
        ("application/json", load_fixtures("forecast.json")),
        ("text/html", "<html><body><h1>Bad Gateway</h1></body></html>"),
    ],
    ids=["json", "html"],
)
@pytest.mark.parametrize("status", [500, 502, 503, 504])
async def test_status_5xx(
    aresponses: ResponsesMockServer,
    forecast_key_client: ForecastSolar,
    status: int,
    content_type: str,
    body: str,
) -> None:
    """Test server errors raise a connection error without sensitive details."""
    aresponses.add(
        "api.forecast.solar",
        "/myapikey/estimate/52.16/4.47/20/10/2.16",
        "GET",
        aresponses.Response(
            status=status,
            headers={"Content-Type": content_type},
            text=body,
        ),
    )
    with (
        patch.object(
            ClientResponse, "release", autospec=True, side_effect=ClientResponse.release
        ) as release,
        pytest.raises(ForecastSolarConnectionError) as err,
    ):
        await forecast_key_client.estimate()
    release.assert_called_once()
    message = str(err.value)
    assert str(status) in message
    for secret in ("myapikey", "52.16", "4.47"):
        assert secret not in message


async def test_status_404(
    aresponses: ResponsesMockServer,
    forecast_client: ForecastSolar,
) -> None:
    """Test response status 404."""
    aresponses.add(
        "api.forecast.solar",
        "/test",
        "GET",
        aresponses.Response(
            status=404,
            headers={
                "Content-Type": "application/json",
            },
            text='{"message": {"code": 404, "text": "Not Found"}}',
        ),
    )
    with pytest.raises(ForecastSolarRequestError):
        assert await forecast_client._request("test")
