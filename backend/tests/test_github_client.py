
import httpx
import pytest

from backend.app.ingestion.github_client import GitHubClient


@pytest.fixture
def github_client():
    """Create a GitHub client with a mocked HTTP transport."""
    def handler(request):
        if request.url.path == "/repos/fastapi/fastapi":
            return httpx.Response(
                200,
                json={
                    "full_name": "fastapi/fastapi",
                    "stargazers_count": 100,
                    "default_branch": "master",
                },
            )

        if request.url.path == "/repos/fastapi/fastapi/pulls":
            return httpx.Response(
                200,
                json=[
                    {"number": 1, "title": "Add feature"}
                ],
            )

        if request.url.path == "/repos/fastapi/fastapi/issues":
            return httpx.Response(
                200,
                json=[
                    {"number": 10, "title": "Bug report"},
                    {
                        "number": 11,
                        "title": "Pull request",
                        "pull_request": {"url": "https://api.github.com/example"},
                    },
                ],
            )

        return httpx.Response(404, json={"message": "Not Found"})

    transport = httpx.MockTransport(handler)

    client = GitHubClient()
    client.client.close()
    client.client = httpx.Client(
        base_url=client.BASE_URL,
        transport=transport,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "RepoMind",
        },
    )

    yield client
    client.close()


def test_get_repository(github_client):
    repository = github_client.get_repository("fastapi", "fastapi")

    assert repository["full_name"] == "fastapi/fastapi"
    assert repository["default_branch"] == "master"


def test_list_pull_requests(github_client):
    pull_requests = github_client.list_pull_requests(
        "fastapi", "fastapi"
    )

    assert len(pull_requests) == 1
    assert pull_requests[0]["title"] == "Add feature"


def test_list_issues_excludes_pull_requests(github_client):
    issues = github_client.list_issues("fastapi", "fastapi")

    assert len(issues) == 1
    assert issues[0]["number"] == 10
    assert "pull_request" not in issues[0]


def test_http_error(github_client):
    with pytest.raises(httpx.HTTPStatusError):
        github_client.get_repository("unknown", "unknown")


def test_empty_pull_requests(github_client):
    def handler(request):
        return httpx.Response(200, json=[])

    github_client.client.close()
    github_client.client = httpx.Client(
        base_url=github_client.BASE_URL,
        transport=httpx.MockTransport(handler),
    )

    assert github_client.list_pull_requests(
        "fastapi", "fastapi"
    ) == []

def test_pagination_fetches_multiple_pages():
    """Verify that the client follows GitHub's next-page URL."""
    requests = []

    def handler(request):
        requests.append(str(request.url))

        if "page=2" in str(request.url):
            return httpx.Response(
                200,
                json=[{"number": 2, "title": "Second PR"}],
            )

        return httpx.Response(
            200,
            json=[{"number": 1, "title": "First PR"}],
            headers={
                "Link": (
                    '<https://api.github.com/repos/fastapi/fastapi/'
                    'pulls?page=2>; rel="next"'
                )
            },
        )

    client = GitHubClient()
    client.client.close()
    client.client = httpx.Client(
        base_url=client.BASE_URL,
        transport=httpx.MockTransport(handler),
    )

    try:
        results = client.get_paginated(
            "/repos/fastapi/fastapi/pulls"
        )

        assert len(results) == 2
        assert results[0]["number"] == 1
        assert results[1]["number"] == 2
        assert len(requests) == 2

    finally:
        client.close()


def test_pagination_rejects_invalid_response():
    """Reject an unexpected non-list API response."""
    def handler(request):
        return httpx.Response(
            200,
            json={"message": "Unexpected response"},
        )

    client = GitHubClient()
    client.client.close()
    client.client = httpx.Client(
        base_url=client.BASE_URL,
        transport=httpx.MockTransport(handler),
    )

    try:
        with pytest.raises(ValueError):
            client.get_paginated("/repos/fastapi/fastapi/pulls")
    finally:
        client.close()


def test_pagination_detects_repeated_next_url():
    """Prevent an infinite loop if GitHub repeats a next URL."""
    def handler(request):
        return httpx.Response(
            200,
            json=[{"number": 1}],
            headers={
                "Link": (
                    '<https://api.github.com/repos/fastapi/fastapi/'
                    'pulls?page=2>; rel="next"'
                )
            },
        )

    client = GitHubClient()
    client.client.close()
    client.client = httpx.Client(
        base_url=client.BASE_URL,
        transport=httpx.MockTransport(handler),
    )

    try:
        with pytest.raises(RuntimeError, match="Pagination loop"):
            client.get_paginated(
                "/repos/fastapi/fastapi/pulls?page=2"
            )
    finally:
        client.close()
