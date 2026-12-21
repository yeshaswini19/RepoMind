
import json
import sqlite3

import pytest

from backend.app.storage.database import (
    get_connection,
    initialize_database,
)

from backend.app.storage.github_store import (
    save_github_repository,
    save_pull_requests,
    save_issues,
    save_pr_review_comments,
    save_pr_comments,
    save_issue_comments,
)


@pytest.fixture
def setup_database(tmp_path, monkeypatch):
    """Create an isolated temporary database for each test."""

    from backend.app.storage import database

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "test_repomind.db",
    )

    initialize_database()

    repository = {
        "id": 1001,
        "full_name": "test-owner/test-repo",
        "owner": {"login": "test-owner"},
        "name": "test-repo",
        "description": "Test repository",
        "default_branch": "main",
        "html_url": "https://github.com/test-owner/test-repo",
        "updated_at": "2026-12-20T10:00:00Z",
    }

    save_github_repository(repository)

    pull_request = {
        "number": 10,
        "id": 2001,
        "title": "Improve authentication",
        "body": "Authentication improvements",
        "state": "open",
        "user": {"login": "developer"},
        "html_url": "https://github.com/test-owner/test-repo/pull/10",
        "created_at": "2026-12-19T10:00:00Z",
        "updated_at": "2026-12-20T10:00:00Z",
        "closed_at": None,
        "merged_at": None,
    }

    save_pull_requests(1001, [pull_request])

    issue = {
        "number": 20,
        "id": 3001,
        "title": "Authentication bug",
        "body": "Login fails for certain users",
        "state": "open",
        "user": {"login": "reporter"},
        "html_url": "https://github.com/test-owner/test-repo/issues/20",
        "created_at": "2026-12-18T10:00:00Z",
        "updated_at": "2026-12-20T10:00:00Z",
        "closed_at": None,
    }

    save_issues(1001, [issue])

    return {
        "github_id": 1001,
        "pr_number": 10,
        "issue_number": 20,
    }


def test_save_pr_review_comments(setup_database):
    comment = {
        "id": 4001,
        "pull_request_review_id": 5001,
        "in_reply_to_id": None,
        "user": {"login": "reviewer"},
        "body": "Please validate the authentication token.",
        "commit_id": "abc123",
        "original_commit_id": "abc123",
        "path": "backend/auth.py",
        "diff_hunk": "@@ -10,2 +10,3 @@",
        "position": 12,
        "original_position": 12,
        "line": 11,
        "original_line": 11,
        "side": "RIGHT",
        "start_line": None,
        "original_start_line": None,
        "start_side": None,
        "created_at": "2026-12-20T10:00:00Z",
        "updated_at": "2026-12-20T10:00:00Z",
        "html_url": "https://github.com/test-owner/test-repo/pull/10#discussion",
    }

    count = save_pr_review_comments(1001, 10, [comment])

    assert count == 1

    with get_connection() as connection:
        saved = connection.execute(
            """
            SELECT *
            FROM github_pr_review_comments
            WHERE github_comment_id = ?
            """,
            (4001,),
        ).fetchone()

    assert saved["body"] == comment["body"]
    assert saved["author_login"] == "reviewer"
    assert saved["path"] == "backend/auth.py"
    assert json.loads(saved["raw_json"])["id"] == 4001


def test_save_pr_comments(setup_database):
    comment = {
        "id": 4002,
        "user": {"login": "developer"},
        "body": "We should use token expiration validation.",
        "created_at": "2026-12-20T11:00:00Z",
        "updated_at": "2026-12-20T11:00:00Z",
        "html_url": "https://github.com/test-owner/test-repo/pull/10#issuecomment",
    }

    count = save_pr_comments(1001, 10, [comment])

    assert count == 1

    with get_connection() as connection:
        saved = connection.execute(
            """
            SELECT *
            FROM github_pr_comments
            WHERE github_comment_id = ?
            """,
            (4002,),
        ).fetchone()

    assert saved["body"] == comment["body"]
    assert saved["author_login"] == "developer"
    assert json.loads(saved["raw_json"])["id"] == 4002


def test_save_issue_comments(setup_database):
    comment = {
        "id": 4003,
        "user": {"login": "maintainer"},
        "body": "The issue is caused by an expired token.",
        "created_at": "2026-12-20T12:00:00Z",
        "updated_at": "2026-12-20T12:00:00Z",
        "html_url": "https://github.com/test-owner/test-repo/issues/20#issuecomment",
    }

    count = save_issue_comments(1001, 20, [comment])

    assert count == 1

    with get_connection() as connection:
        saved = connection.execute(
            """
            SELECT *
            FROM github_issue_comments
            WHERE github_comment_id = ?
            """,
            (4003,),
        ).fetchone()

    assert saved["body"] == comment["body"]
    assert saved["author_login"] == "maintainer"
    assert json.loads(saved["raw_json"])["id"] == 4003


def test_duplicate_pr_comment_updates_existing_record(setup_database):
    first_comment = {
        "id": 4004,
        "user": {"login": "developer"},
        "body": "Initial comment",
    }

    updated_comment = {
        "id": 4004,
        "user": {"login": "developer"},
        "body": "Updated comment",
    }

    save_pr_comments(1001, 10, [first_comment])
    save_pr_comments(1001, 10, [updated_comment])

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT *
            FROM github_pr_comments
            WHERE github_comment_id = ?
            """,
            (4004,),
        ).fetchall()

    assert len(rows) == 1
    assert rows[0]["body"] == "Updated comment"


def test_empty_comment_lists(setup_database):
    assert save_pr_review_comments(1001, 10, []) == 0
    assert save_pr_comments(1001, 10, []) == 0
    assert save_issue_comments(1001, 20, []) == 0


def test_invalid_pr_relationship_is_rejected(setup_database):
    comment = {
        "id": 4005,
        "user": {"login": "developer"},
        "body": "Invalid parent PR",
    }

    with pytest.raises(sqlite3.IntegrityError):
        save_pr_comments(1001, 999, [comment])


def test_invalid_issue_relationship_is_rejected(setup_database):
    comment = {
        "id": 4006,
        "user": {"login": "developer"},
        "body": "Invalid parent issue",
    }

    with pytest.raises(sqlite3.IntegrityError):
        save_issue_comments(1001, 999, [comment])
