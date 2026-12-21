
import httpx
import pytest

from backend.app.ingestion.github_client import GitHubClient


def create_mock_client(handler):
    """Create a GitHub client with a mocked HTTP transport."""
    client = GitHubClient()
    client.client.close()

    client.client = httpx.Client(
        base_url=client.BASE_URL,
        transport=httpx.MockTransport(handler),
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "RepoMind",
        },
    )

    return client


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
                        "pull_request": {
                            "url": "https://api.github.com/example"
                        },
                    },
                ],
            )

        return httpx.Response(404, json={"message": "Not Found"})

    client = create_mock_client(handler)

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


def test_empty_pull_requests():
    def handler(request):
        return httpx.Response(200, json=[])

    client = create_mock_client(handler)

    try:
        assert client.list_pull_requests(
            "fastapi", "fastapi"
        ) == []
    finally:
        client.close()


def test_pagination_respects_one_page_limit():
    requested_pages = []

    def handler(request):
        page = int(request.url.params.get("page", "1"))
        requested_pages.append(page)

        return httpx.Response(
            200,
            json=[{"number": page}],
            headers={
                "Link": (
                    '<https://api.github.com/repos/fastapi/fastapi/pulls?page=2>; rel="next"'
                    if page == 1
                    else ""
                )
            },
        )

    client = create_mock_client(handler)

    try:
        results = client.get_paginated(
            "/repos/fastapi/fastapi/pulls",
            max_pages=1,
        )

        assert results == [{"number": 1}]
        assert requested_pages == [1]
    finally:
        client.close()


def test_pagination_respects_two_page_limit():
    requested_pages = []

    def handler(request):
        page = int(request.url.params.get("page", "1"))
        requested_pages.append(page)

        next_page = page + 1

        return httpx.Response(
            200,
            json=[{"number": page}],
            headers={
                "Link": (
                    f'<https://api.github.com/repos/fastapi/fastapi/pulls?page={next_page}>; rel="next"'
                    if page < 3
                    else ""
                )
            },
        )

    client = create_mock_client(handler)

    try:
        results = client.get_paginated(
            "/repos/fastapi/fastapi/pulls",
            max_pages=2,
        )

        assert results == [
            {"number": 1},
            {"number": 2},
        ]
        assert requested_pages == [1, 2]
    finally:
        client.close()


def test_pagination_fetches_all_pages_when_limit_is_none():
    requested_pages = []

    def handler(request):
        page = int(request.url.params.get("page", "1"))
        requested_pages.append(page)

        return httpx.Response(
            200,
            json=[{"number": page}],
            headers={
                "Link": (
                    f'<https://api.github.com/repos/fastapi/fastapi/pulls?page={page + 1}>; rel="next"'
                    if page < 3
                    else ""
                )
            },
        )

    client = create_mock_client(handler)

    try:
        results = client.get_paginated(
            "/repos/fastapi/fastapi/pulls",
            max_pages=None,
        )

        assert results == [
            {"number": 1},
            {"number": 2},
            {"number": 3},
        ]
        assert requested_pages == [1, 2, 3]
    finally:
        client.close()


def test_pagination_rejects_zero_page_limit(github_client):
    with pytest.raises(ValueError, match="max_pages must be at least 1"):
        github_client.get_paginated(
            "/repos/fastapi/fastapi/pulls",
            max_pages=0,
        )


def test_list_issues_supports_page_limit():
    def handler(request):
        return httpx.Response(
            200,
            json=[
                {"number": 10, "title": "Bug report"},
                {
                    "number": 11,
                    "title": "Pull request",
                    "pull_request": {
                        "url": "https://api.github.com/example"
                    },
                },
            ],
            headers={
                "Link": (
                    '<https://api.github.com/repos/fastapi/fastapi/issues?page=2>; rel="next"'
                )
            },
        )

    client = create_mock_client(handler)

    try:
        issues = client.list_issues(
            "fastapi",
            "fastapi",
            max_pages=1,
        )

        assert len(issues) == 1
        assert issues[0]["number"] == 10
        assert "pull_request" not in issues[0]
    finally:
        client.close()
