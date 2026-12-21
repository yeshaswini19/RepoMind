
import pytest
from unittest.mock import MagicMock, patch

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


@patch(
    "backend.app.ingestion.github_ingestor.save_github_repository",
    return_value=12345,
)
@patch(
    "backend.app.ingestion.github_ingestor.save_pull_requests",
    return_value=1,
)
@patch(
    "backend.app.ingestion.github_ingestor.save_issues",
    return_value=1,
)
@patch(
    "backend.app.ingestion.github_ingestor.save_pr_commits",
    return_value=2,
)
def test_successful_ingestion(
    mock_save_commits,
    mock_save_issues,
    mock_save_prs,
    mock_save_repository,
    mock_client,
):
    mock_client.get_repository.return_value = {
        "id": 12345,
    }

    mock_client.list_pull_requests.return_value = [
        {"number": 42},
    ]

    mock_client.list_issues.return_value = [
        {"number": 50},
    ]

    mock_client.get_paginated.return_value = [
        {"sha": "abc123"},
        {"sha": "def456"},
    ]

    result = ingest_github_repository("fastapi", "fastapi")

    assert result["repository_saved"] is True
    assert result["pull_requests_saved"] == 1
    assert result["issues_saved"] == 1
    assert result["pr_commits_saved"] == 2
    assert result["errors"] == []
    assert result["failed_prs"] == []


def test_repository_failure_stops_ingestion(mock_client):
    mock_client.get_repository.side_effect = Exception(
        "GitHub API unavailable"
    )

    result = ingest_github_repository("fastapi", "fastapi")

    assert result["repository_saved"] is False
    assert result["errors"][0]["stage"] == "repository"
    mock_client.list_pull_requests.assert_not_called()


@patch(
    "backend.app.ingestion.github_ingestor.save_github_repository",
    return_value=12345,
)
@patch(
    "backend.app.ingestion.github_ingestor.save_pull_requests",
    return_value=0,
)
@patch(
    "backend.app.ingestion.github_ingestor.save_issues",
    return_value=1,
)
def test_pull_request_failure_does_not_stop_issues(
    mock_save_issues,
    mock_save_prs,
    mock_save_repository,
    mock_client,
):
    mock_client.get_repository.return_value = {"id": 12345}
    mock_client.list_pull_requests.side_effect = Exception(
        "PR API failed"
    )
    mock_client.list_issues.return_value = [{"number": 50}]

    result = ingest_github_repository("fastapi", "fastapi")

    assert result["repository_saved"] is True
    assert result["errors"][0]["stage"] == "pull_requests"
    assert result["issues_saved"] == 1


@patch(
    "backend.app.ingestion.github_ingestor.save_github_repository",
    return_value=12345,
)
@patch(
    "backend.app.ingestion.github_ingestor.save_pull_requests",
    return_value=1,
)
@patch(
    "backend.app.ingestion.github_ingestor.save_issues",
    return_value=0,
)
@patch(
    "backend.app.ingestion.github_ingestor.save_pr_commits",
    return_value=1,
)
def test_issue_failure_does_not_stop_pr_commits(
    mock_save_commits,
    mock_save_issues,
    mock_save_prs,
    mock_save_repository,
    mock_client,
):
    mock_client.get_repository.return_value = {"id": 12345}
    mock_client.list_pull_requests.return_value = [{"number": 42}]
    mock_client.list_issues.side_effect = Exception(
        "Issue API failed"
    )
    mock_client.get_paginated.return_value = [{"sha": "abc123"}]

    result = ingest_github_repository("fastapi", "fastapi")

    assert result["errors"][0]["stage"] == "issues"
    assert result["pr_commits_saved"] == 1


@patch(
    "backend.app.ingestion.github_ingestor.save_github_repository",
    return_value=12345,
)
@patch(
    "backend.app.ingestion.github_ingestor.save_pull_requests",
    return_value=2,
)
@patch(
    "backend.app.ingestion.github_ingestor.save_issues",
    return_value=0,
)
@patch(
    "backend.app.ingestion.github_ingestor.save_pr_commits",
    return_value=1,
)
def test_individual_pr_failure_does_not_stop_other_prs(
    mock_save_commits,
    mock_save_issues,
    mock_save_prs,
    mock_save_repository,
    mock_client,
):
    mock_client.get_repository.return_value = {"id": 12345}
    mock_client.list_pull_requests.return_value = [
        {"number": 42},
        {"number": 43},
    ]
    mock_client.list_issues.return_value = []

    mock_client.get_paginated.side_effect = [
        Exception("First PR failed"),
        [{"sha": "def456"}],
    ]

    result = ingest_github_repository("fastapi", "fastapi")

    assert len(result["failed_prs"]) == 1
    assert result["failed_prs"][0]["pr_number"] == 42
    assert result["pr_commits_saved"] == 1


@patch(
    "backend.app.ingestion.github_ingestor.save_github_repository",
    return_value=12345,
)
@patch(
    "backend.app.ingestion.github_ingestor.save_pull_requests",
    return_value=0,
)
@patch(
    "backend.app.ingestion.github_ingestor.save_issues",
    return_value=0,
)
def test_empty_repository_data(
    mock_save_issues,
    mock_save_prs,
    mock_save_repository,
    mock_client,
):
    mock_client.get_repository.return_value = {"id": 12345}
    mock_client.list_pull_requests.return_value = []
    mock_client.list_issues.return_value = []

    result = ingest_github_repository("fastapi", "fastapi")

    assert result["repository_saved"] is True
    assert result["pull_requests_saved"] == 0
    assert result["issues_saved"] == 0
    assert result["pr_commits_saved"] == 0
    mock_client.get_paginated.assert_not_called()
