
import pytest
from unittest.mock import MagicMock, patch

from backend.app.ingestion.github_ingestor import ingest_github_repository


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
    from backend.app.ingestion import github_ingestor

    savers = {
        "save_github_repository": MagicMock(return_value=12345),
        "save_pull_requests": MagicMock(return_value=1),
        "save_issues": MagicMock(return_value=1),
        "save_pr_commits": MagicMock(return_value=1),
        "save_pr_review_comments": MagicMock(return_value=1),
        "save_pr_comments": MagicMock(return_value=1),
        "save_issue_comments": MagicMock(return_value=1),
    }

    for name, mock in savers.items():
        monkeypatch.setattr(github_ingestor, name, mock)

    return savers


def configure_repository(client, pull_requests=None, issues=None):
    client.get_repository.return_value = {
        "id": 12345,
        "full_name": "owner/repo",
    }

    client.list_pull_requests.return_value = pull_requests or []
    client.list_issues.return_value = issues or []


def test_review_comment_failure_does_not_stop_other_pr_stages(
    mock_client,
    mock_savers,
):
    configure_repository(
        mock_client,
        pull_requests=[{"number": 42}],
    )

    def endpoint_response(endpoint, max_pages=None):
        if endpoint.endswith("/pulls/42/comments"):
            raise RuntimeError("Review comments endpoint unavailable")

        if endpoint.endswith("/pulls/42/commits"):
            return [{"sha": "commit-123"}]

        if endpoint.endswith("/issues/42/comments"):
            return [{"id": 101, "body": "PR discussion"}]

        return []

    mock_client.get_paginated.side_effect = endpoint_response

    result = ingest_github_repository("owner", "repo")

    assert result["pr_commits_saved"] == 1
    assert result["pr_comments_saved"] == 1
    assert result["pr_review_comments_saved"] == 0

    assert len(result["failed_prs"]) == 1
    assert result["failed_prs"][0]["pr_number"] == 42
    assert result["failed_prs"][0]["stage"] == "review_comments"

    mock_savers["save_pr_commits"].assert_called_once()
    mock_savers["save_pr_comments"].assert_called_once()
    mock_savers["save_pr_review_comments"].assert_not_called()

    for call in mock_client.get_paginated.call_args_list:
        assert call.kwargs["max_pages"] == 1


def test_pr_comment_failure_does_not_stop_issue_comment_ingestion(
    mock_client,
    mock_savers,
):
    configure_repository(
        mock_client,
        pull_requests=[{"number": 42}],
        issues=[{"number": 50}],
    )

    def endpoint_response(endpoint, max_pages=None):
        if endpoint.endswith("/issues/42/comments"):
            raise RuntimeError("PR conversation comments unavailable")

        if endpoint.endswith("/issues/50/comments"):
            return [{"id": 201, "body": "Issue discussion"}]

        return []

    mock_client.get_paginated.side_effect = endpoint_response

    result = ingest_github_repository("owner", "repo")

    assert result["pr_comments_saved"] == 0
    assert result["issue_comments_saved"] == 1

    assert len(result["failed_prs"]) == 1
    assert result["failed_prs"][0]["pr_number"] == 42
    assert result["failed_prs"][0]["stage"] == "pr_comments"

    mock_savers["save_pr_comments"].assert_not_called()
    mock_savers["save_issue_comments"].assert_called_once_with(
        12345,
        50,
        [{"id": 201, "body": "Issue discussion"}],
    )


def test_issue_comment_failure_does_not_stop_other_issues(
    mock_client,
    mock_savers,
):
    configure_repository(
        mock_client,
        issues=[
            {"number": 50},
            {"number": 51},
        ],
    )

    def endpoint_response(endpoint, max_pages=None):
        if endpoint.endswith("/issues/50/comments"):
            raise RuntimeError("Issue 50 comments unavailable")

        if endpoint.endswith("/issues/51/comments"):
            return [{"id": 301, "body": "Issue 51 discussion"}]

        return []

    mock_client.get_paginated.side_effect = endpoint_response

    result = ingest_github_repository("owner", "repo")

    assert result["issue_comments_saved"] == 1

    assert len(result["failed_issues"]) == 1
    assert result["failed_issues"][0]["issue_number"] == 50

    mock_savers["save_issue_comments"].assert_called_once_with(
        12345,
        51,
        [{"id": 301, "body": "Issue 51 discussion"}],
    )
