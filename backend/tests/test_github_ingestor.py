
import pytest
from unittest.mock import MagicMock, patch, call

from backend.app.ingestion.github_ingestor import (
    ingest_github_repository,
)


@pytest.fixture
def mock_client():
    with patch(
        "backend.app.ingestion.github_ingestor.GitHubClient"
    ) as client_class:
        client = MagicMock()
        client_class.return_value.__enter__.return_value = client
        yield client


@pytest.fixture
def mock_savers(monkeypatch):
    """Mock every GitHub storage function."""

    from backend.app.ingestion import github_ingestor

    savers = {
        "repository": MagicMock(return_value=12345),
        "pull_requests": MagicMock(return_value=1),
        "issues": MagicMock(return_value=1),
        "pr_commits": MagicMock(return_value=2),
        "review_comments": MagicMock(return_value=1),
        "pr_comments": MagicMock(return_value=1),
        "issue_comments": MagicMock(return_value=1),
        "link_repository": MagicMock(return_value=True),
    }

    functions = {
        "save_github_repository": savers["repository"],
        "save_pull_requests": savers["pull_requests"],
        "save_issues": savers["issues"],
        "save_pr_commits": savers["pr_commits"],
        "save_pr_review_comments": savers["review_comments"],
        "save_pr_comments": savers["pr_comments"],
        "save_issue_comments": savers["issue_comments"],
        "link_repository_clone": savers["link_repository"],
    }

    for name, mock_function in functions.items():
        monkeypatch.setattr(
            github_ingestor,
            name,
            mock_function,
        )

    return savers


def test_successful_ingestion(mock_client, mock_savers):
    mock_client.get_repository.return_value = {
        "id": 12345,
    }

    mock_client.list_pull_requests.return_value = [
        {"number": 42},
    ]

    mock_client.list_issues.return_value = [
        {"number": 50},
    ]

    def get_endpoint_data(endpoint, max_pages=None):
        if endpoint.endswith("/pulls/42/commits"):
            return [
                {"sha": "abc123"},
                {"sha": "def456"},
            ]

        if endpoint.endswith("/pulls/42/comments"):
            return [
                {"id": 1001},
            ]

        if endpoint.endswith("/issues/42/comments"):
            return [
                {"id": 1002},
            ]

        if endpoint.endswith("/issues/50/comments"):
            return [
                {"id": 1003},
            ]

        return []

    mock_client.get_paginated.side_effect = get_endpoint_data

    result = ingest_github_repository("fastapi", "fastapi")

    assert result["repository_saved"] is True
    assert result["repository_linked"] is False
    assert result["pull_requests_saved"] == 1
    assert result["issues_saved"] == 1
    assert result["pr_commits_saved"] == 2

    assert result["pr_review_comments_saved"] == 1
    assert result["pr_comments_saved"] == 1
    assert result["issue_comments_saved"] == 1

    assert result["errors"] == []
    assert result["failed_prs"] == []
    assert result["failed_issues"] == []

    assert mock_savers["review_comments"].called
    assert mock_savers["pr_comments"].called
    assert mock_savers["issue_comments"].called

    mock_client.list_pull_requests.assert_called_once_with(
        "fastapi",
        "fastapi",
        max_pages=1,
    )
    mock_client.list_issues.assert_called_once_with(
        "fastapi",
        "fastapi",
        max_pages=1,
    )

    for call in mock_client.get_paginated.call_args_list:
        assert call.kwargs["max_pages"] == 1


def test_repository_failure_stops_ingestion(mock_client, mock_savers):
    mock_client.get_repository.side_effect = Exception(
        "GitHub API unavailable"
    )

    result = ingest_github_repository("fastapi", "fastapi")

    assert result["repository_saved"] is False
    assert result["errors"][0]["stage"] == "repository"

    mock_client.list_pull_requests.assert_not_called()
    mock_client.list_issues.assert_not_called()
    mock_client.get_paginated.assert_not_called()


def test_pull_request_failure_does_not_stop_issues(
    mock_client,
    mock_savers,
):
    mock_client.get_repository.return_value = {"id": 12345}

    mock_client.list_pull_requests.side_effect = Exception(
        "PR API failed"
    )

    mock_client.list_issues.return_value = [
        {"number": 50},
    ]

    mock_client.get_paginated.return_value = [
        {"id": 1003},
    ]

    result = ingest_github_repository("fastapi", "fastapi")

    assert result["repository_saved"] is True
    assert result["errors"][0]["stage"] == "pull_requests"
    assert result["issues_saved"] == 1

    mock_savers["issue_comments"].assert_called_once()


def test_issue_failure_does_not_stop_pr_ingestion(
    mock_client,
    mock_savers,
):
    mock_client.get_repository.return_value = {"id": 12345}

    mock_client.list_pull_requests.return_value = [
        {"number": 42},
    ]

    mock_client.list_issues.side_effect = Exception(
        "Issue API failed"
    )

    def get_endpoint_data(endpoint, max_pages=None):
        if endpoint.endswith("/pulls/42/commits"):
            return [{"sha": "abc123"}]

        return []

    mock_client.get_paginated.side_effect = get_endpoint_data

    result = ingest_github_repository("fastapi", "fastapi")

    assert result["errors"][0]["stage"] == "issues"
    assert result["pr_commits_saved"] == 2

    mock_savers["pr_commits"].assert_called_once()


def test_individual_pr_failure_does_not_stop_other_prs(
    mock_client,
    mock_savers,
):
    mock_client.get_repository.return_value = {"id": 12345}

    mock_client.list_pull_requests.return_value = [
        {"number": 42},
        {"number": 43},
    ]

    mock_client.list_issues.return_value = []

    def get_endpoint_data(endpoint, max_pages=None):
        if endpoint.endswith("/pulls/42/commits"):
            raise Exception("First PR failed")

        if endpoint.endswith("/pulls/43/commits"):
            return [{"sha": "def456"}]

        return []

    mock_client.get_paginated.side_effect = get_endpoint_data

    result = ingest_github_repository("fastapi", "fastapi")

    assert len(result["failed_prs"]) == 1
    assert result["failed_prs"][0]["pr_number"] == 42
    assert result["failed_prs"][0]["stage"] == "commits"

    assert result["pr_commits_saved"] == 2

    # The second PR must still be processed.
    assert any(
        "/pulls/43/commits" in call.args[0]
        for call in mock_client.get_paginated.call_args_list
    )


def test_empty_repository_data(mock_client, mock_savers):
    mock_client.get_repository.return_value = {"id": 12345}

    mock_client.list_pull_requests.return_value = []
    mock_client.list_issues.return_value = []

    mock_savers["pull_requests"].return_value = 0
    mock_savers["issues"].return_value = 0

    result = ingest_github_repository("fastapi", "fastapi")

    assert result["repository_saved"] is True
    assert result["pull_requests_saved"] == 0
    assert result["issues_saved"] == 0

    assert result["pr_commits_saved"] == 0
    assert result["pr_review_comments_saved"] == 0
    assert result["pr_comments_saved"] == 0
    assert result["issue_comments_saved"] == 0

    assert result["failed_prs"] == []
    assert result["failed_issues"] == []

    mock_client.get_paginated.assert_not_called()


def test_zero_limits_skip_respective_categories(
    mock_client,
    mock_savers,
):
    mock_client.get_repository.return_value = {"id": 12345}

    result = ingest_github_repository(
        "fastapi",
        "fastapi",
        max_prs=0,
        max_issues=0,
    )

    assert result["repository_saved"] is True

    mock_client.list_pull_requests.assert_not_called()
    mock_client.list_issues.assert_not_called()
    mock_client.get_paginated.assert_not_called()


def test_automatic_local_repository_linking(
    mock_client,
    mock_savers,
    monkeypatch,
):
    from backend.app.ingestion import github_ingestor

    mock_client.get_repository.return_value = {"id": 12345}
    mock_client.list_pull_requests.return_value = []
    mock_client.list_issues.return_value = []

    monkeypatch.setattr(
        github_ingestor,
        "_get_local_repository_id",
        lambda path: 7,
    )

    result = ingest_github_repository(
        "yeshaswini19",
        "RepoMind",
        repository_path="C:/projects/RepoMind",
    )

    assert result["repository_saved"] is True
    assert result["repository_linked"] is True

    mock_savers["link_repository"].assert_called_once_with(
        7,
        12345,
    )


def test_repository_linking_preserves_repository_isolation(
    mock_client,
    mock_savers,
    monkeypatch,
):
    from backend.app.ingestion import github_ingestor

    mock_client.get_repository.return_value = {"id": 12345}
    mock_client.list_pull_requests.return_value = []
    mock_client.list_issues.return_value = []

    repository_ids = {
        "C:/projects/RepoMind": 7,
        "C:/projects/AirPen": 12,
    }

    monkeypatch.setattr(
        github_ingestor,
        "_get_local_repository_id",
        lambda path: repository_ids[str(path)],
    )

    first_result = ingest_github_repository(
        "yeshaswini19",
        "RepoMind",
        repository_path="C:/projects/RepoMind",
    )

    second_result = ingest_github_repository(
        "yeshaswini19",
        "RepoMind",
        repository_path="C:/projects/AirPen",
    )

    assert first_result["repository_linked"] is True
    assert second_result["repository_linked"] is True

    assert mock_savers["link_repository"].call_args_list == [
    call(7, 12345),
    call(12, 12345),
]


def test_linking_failure_does_not_stop_github_ingestion(
    mock_client,
    mock_savers,
    monkeypatch,
):
    from backend.app.ingestion import github_ingestor

    mock_client.get_repository.return_value = {"id": 12345}
    mock_client.list_pull_requests.return_value = []
    mock_client.list_issues.return_value = []

    monkeypatch.setattr(
        github_ingestor,
        "_get_local_repository_id",
        lambda path: 7,
    )

    mock_savers["link_repository"].side_effect = Exception(
        "Database linking failed"
    )

    result = ingest_github_repository(
        "yeshaswini19",
        "RepoMind",
        repository_path="C:/projects/RepoMind",
    )

    assert result["repository_saved"] is True
    assert result["repository_linked"] is False

    assert result["errors"][0]["stage"] == "repository_link"

    # Other ingestion stages should still run.
    mock_client.list_pull_requests.assert_called_once()
    mock_client.list_issues.assert_called_once()


@pytest.mark.parametrize(
    ("argument", "value"),
    [
        ("max_prs", -1),
        ("max_prs", True),
        ("max_issues", -1),
        ("max_issues", True),
        ("max_detail_pages", 0),
        ("max_detail_pages", -1),
        ("max_detail_pages", True),
    ],
)
def test_invalid_limits_are_rejected(
    mock_client,
    mock_savers,
    argument,
    value,
):
    with pytest.raises(ValueError):
        ingest_github_repository(
            "fastapi",
            "fastapi",
            **{argument: value},
        )

    mock_client.get_repository.assert_not_called()
