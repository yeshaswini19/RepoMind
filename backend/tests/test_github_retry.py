
import httpx
import pytest
from unittest.mock import MagicMock, patch

from backend.app.ingestion.github_client import GitHubClient


def create_request(client):
    return client.client.build_request(
        "GET",
        "/repos/fastapi/fastapi",
    )


def create_response(status_code, request, headers=None):
    return httpx.Response(
        status_code=status_code,
        request=request,
        headers=headers,
    )


def test_retries_after_503_and_succeeds():
    with GitHubClient() as client:
        request = create_request(client)

        client.client.send = MagicMock(
            side_effect=[
                create_response(503, request),
                create_response(200, request),
            ]
        )

        with patch(
            "backend.app.ingestion.github_client.time.sleep"
        ) as mock_sleep:
            response = client._send_with_retry(request)

        assert response.status_code == 200
        assert client.client.send.call_count == 2
        mock_sleep.assert_called_once_with(1)


def test_retries_after_429_and_succeeds():
    with GitHubClient() as client:
        request = create_request(client)

        client.client.send = MagicMock(
            side_effect=[
                create_response(
                    429,
                    request,
                    headers={"Retry-After": "2"},
                ),
                create_response(200, request),
            ]
        )

        with patch(
            "backend.app.ingestion.github_client.time.sleep"
        ) as mock_sleep:
            response = client._send_with_retry(request)

        assert response.status_code == 200
        assert client.client.send.call_count == 2
        mock_sleep.assert_called_once_with(2)


def test_retries_after_timeout_and_succeeds():
    with GitHubClient() as client:
        request = create_request(client)

        client.client.send = MagicMock(
            side_effect=[
                httpx.ReadTimeout("Request timed out", request=request),
                create_response(200, request),
            ]
        )

        with patch(
            "backend.app.ingestion.github_client.time.sleep"
        ) as mock_sleep:
            response = client._send_with_retry(request)

        assert response.status_code == 200
        assert client.client.send.call_count == 2
        mock_sleep.assert_called_once_with(1)


def test_does_not_retry_401():
    with GitHubClient() as client:
        request = create_request(client)

        client.client.send = MagicMock(
            return_value=create_response(401, request)
        )

        with patch(
            "backend.app.ingestion.github_client.time.sleep"
        ) as mock_sleep:
            with pytest.raises(httpx.HTTPStatusError):
                client._send_with_retry(request)

        assert client.client.send.call_count == 1
        mock_sleep.assert_not_called()


def test_stops_after_maximum_retries():
    with GitHubClient() as client:
        request = create_request(client)

        client.client.send = MagicMock(
            side_effect=[
                create_response(503, request),
                create_response(503, request),
                create_response(503, request),
                create_response(503, request),
            ]
        )

        with patch(
            "backend.app.ingestion.github_client.time.sleep"
        ) as mock_sleep:
            with pytest.raises(httpx.HTTPStatusError):
                client._send_with_retry(request)

        # 1 initial attempt + 3 retries
        assert client.client.send.call_count == 4
        assert mock_sleep.call_count == 3


def test_retries_after_github_primary_rate_limit():
    with GitHubClient() as client:
        request = create_request(client)

        client.client.send = MagicMock(
            side_effect=[
                create_response(
                    403,
                    request,
                    headers={
                        "X-RateLimit-Remaining": "0",
                        "X-RateLimit-Reset": "1005",
                    },
                ),
                create_response(200, request),
            ]
        )

        with (
            patch(
                "backend.app.ingestion.github_client.time.time",
                return_value=1000,
            ),
            patch(
                "backend.app.ingestion.github_client.time.sleep"
            ) as mock_sleep,
        ):
            response = client._send_with_retry(request)

        assert response.status_code == 200
        assert client.client.send.call_count == 2
        mock_sleep.assert_called_once_with(5)
