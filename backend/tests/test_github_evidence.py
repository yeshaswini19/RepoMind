
import pytest

from backend.app.processing.evidence import EvidenceRecord
from backend.app.processing.github_evidence import (
    pull_request_to_evidence,
    issue_to_evidence,
    pr_review_comment_to_evidence,
    pr_comment_to_evidence,
    issue_comment_to_evidence,
)


REPOSITORY = "octocat/Hello-World"


def test_pull_request_to_evidence():
    pr = {
        "pr_number": 12,
        "github_pr_id": 10012,
        "title": "Add authentication",
        "body": "Introduces token-based authentication.",
        "state": "closed",
        "author_login": "developer",
        "created_at": "2026-01-10T10:00:00Z",
        "merged_at": "2026-01-11T10:00:00Z",
        "closed_at": "2026-01-11T10:00:00Z",
        "html_url": "https://github.com/octocat/Hello-World/pull/12",
    }

    evidence = pull_request_to_evidence(REPOSITORY, pr)

    assert isinstance(evidence, EvidenceRecord)
    assert evidence.source_type == "github_pull_request"
    assert evidence.source_id == "pr:12"
    assert evidence.content == (
        "Add authentication\n\n"
        "Introduces token-based authentication."
    )
    assert evidence.metadata["author_login"] == "developer"
    assert evidence.metadata["merged_at"] == "2026-01-11T10:00:00Z"


def test_pull_request_without_body():
    pr = {
        "pr_number": 13,
        "title": "Fix login bug",
        "body": None,
        "created_at": None,
    }

    evidence = pull_request_to_evidence(REPOSITORY, pr)

    assert evidence.content == "Fix login bug"


def test_pull_request_requires_valid_number():
    pr = {
        "pr_number": "12",
        "title": "Add authentication",
    }

    with pytest.raises(ValueError):
        pull_request_to_evidence(REPOSITORY, pr)


def test_issue_to_evidence():
    issue = {
        "issue_number": 25,
        "github_issue_id": 20025,
        "title": "Login fails intermittently",
        "body": "Users report intermittent login failures.",
        "state": "open",
        "author_login": "reporter",
        "created_at": "2026-02-01T10:00:00Z",
        "closed_at": None,
        "html_url": "https://github.com/octocat/Hello-World/issues/25",
    }

    evidence = issue_to_evidence(REPOSITORY, issue)

    assert evidence.source_type == "github_issue"
    assert evidence.source_id == "issue:25"
    assert "intermittent login failures" in evidence.content
    assert evidence.metadata["state"] == "open"


def test_issue_requires_valid_number():
    issue = {
        "issue_number": None,
        "title": "Login fails",
    }

    with pytest.raises(ValueError):
        issue_to_evidence(REPOSITORY, issue)


def test_pr_review_comment_to_evidence():
    comment = {
        "github_comment_id": 501,
        "pr_number": 12,
        "author_login": "reviewer",
        "body": "Please validate the token before using it.",
        "path": "backend/auth.py",
        "diff_hunk": "@@ -10,2 +10,3 @@",
        "line": 12,
        "original_line": 11,
        "commit_id": "abc123",
        "in_reply_to_id": None,
        "created_at": "2026-01-10T12:00:00Z",
        "html_url": "https://github.com/example/review/501",
    }

    evidence = pr_review_comment_to_evidence(REPOSITORY, comment)

    assert evidence.source_type == "github_pr_review_comment"
    assert evidence.source_id == "review_comment:501"
    assert evidence.content == "Please validate the token before using it."
    assert evidence.metadata["path"] == "backend/auth.py"
    assert evidence.metadata["line"] == 12


def test_pr_comment_to_evidence():
    comment = {
        "github_comment_id": 601,
        "pr_number": 12,
        "author_login": "developer",
        "body": "I have updated the implementation.",
        "created_at": "2026-01-10T13:00:00Z",
        "html_url": "https://github.com/example/comment/601",
    }

    evidence = pr_comment_to_evidence(REPOSITORY, comment)

    assert evidence.source_type == "github_pr_comment"
    assert evidence.source_id == "pr_comment:601"
    assert evidence.content == "I have updated the implementation."
    assert evidence.metadata["pr_number"] == 12


def test_issue_comment_to_evidence():
    comment = {
        "github_comment_id": 701,
        "issue_number": 25,
        "author_login": "maintainer",
        "body": "We are investigating this issue.",
        "created_at": "2026-02-01T12:00:00Z",
        "html_url": "https://github.com/example/issue-comment/701",
    }

    evidence = issue_comment_to_evidence(REPOSITORY, comment)

    assert evidence.source_type == "github_issue_comment"
    assert evidence.source_id == "issue_comment:701"
    assert evidence.content == "We are investigating this issue."
    assert evidence.metadata["issue_number"] == 25


@pytest.mark.parametrize(
    "converter, record",
    [
        (
            pr_review_comment_to_evidence,
            {"github_comment_id": 1, "body": ""},
        ),
        (
            pr_comment_to_evidence,
            {"github_comment_id": 2, "body": "   "},
        ),
        (
            issue_comment_to_evidence,
            {"github_comment_id": 3, "body": None},
        ),
    ],
)
def test_comment_converters_reject_empty_bodies(converter, record):
    with pytest.raises(ValueError):
        converter(REPOSITORY, record)


def test_pull_request_rejects_missing_title():
    pr = {
        "pr_number": 15,
        "title": " ",
    }

    with pytest.raises(ValueError):
        pull_request_to_evidence(REPOSITORY, pr)


def test_issue_rejects_missing_title():
    issue = {
        "issue_number": 30,
        "title": "",
    }

    with pytest.raises(ValueError):
        issue_to_evidence(REPOSITORY, issue)


def test_evidence_ids_are_deterministic():
    comment = {
        "github_comment_id": 801,
        "pr_number": 12,
        "body": "Test comment",
    }

    first = pr_comment_to_evidence(REPOSITORY, comment)
    second = pr_comment_to_evidence(REPOSITORY, comment)

    assert first.evidence_id == second.evidence_id
