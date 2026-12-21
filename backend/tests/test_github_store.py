
import json
import sqlite3

import pytest

from backend.app.storage import database
from backend.app.storage.github_store import (
    save_github_repository,
    save_pull_requests,
    save_issues,
    save_pr_commits,
)


@pytest.fixture
def test_db(tmp_path, monkeypatch):
    """Create an isolated database for each test."""
    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        tmp_path / "test_repomind.db",
    )
    database.initialize_database()


def sample_repository():
    return {
        "id": 12345,
        "full_name": "fastapi/fastapi",
        "owner": {"login": "fastapi"},
        "name": "fastapi",
        "description": "FastAPI framework",
        "default_branch": "master",
        "html_url": "https://github.com/fastapi/fastapi",
        "updated_at": "2026-12-20T10:00:00Z",
    }


def sample_pr():
    return {
        "id": 98765,
        "number": 42,
        "title": "Improve authentication",
        "body": "Improve authentication handling.",
        "state": "closed",
        "user": {"login": "developer"},
        "html_url": "https://github.com/fastapi/fastapi/pull/42",
        "created_at": "2026-12-01T10:00:00Z",
        "updated_at": "2026-12-02T10:00:00Z",
        "closed_at": "2026-12-02T10:00:00Z",
        "merged_at": "2026-12-02T10:00:00Z",
    }


def sample_issue():
    return {
        "id": 55555,
        "number": 50,
        "title": "Fix documentation",
        "body": "Documentation needs an update.",
        "state": "open",
        "user": {"login": "contributor"},
        "html_url": "https://github.com/fastapi/fastapi/issues/50",
        "created_at": "2026-12-01T10:00:00Z",
        "updated_at": "2026-12-02T10:00:00Z",
        "closed_at": None,
    }


def fetch_one(query, params=()):
    with database.get_connection() as connection:
        return connection.execute(query, params).fetchone()


def test_save_github_repository(test_db):
    repository = sample_repository()

    result = save_github_repository(repository)

    row = fetch_one(
        "SELECT * FROM github_repositories WHERE github_id = ?",
        (12345,),
    )

    assert result == 12345
    assert row["full_name"] == "fastapi/fastapi"
    assert json.loads(row["raw_json"]) == repository


def test_repository_upsert_updates_existing_record(test_db):
    repository = sample_repository()
    save_github_repository(repository)

    repository["description"] = "Updated description"
    save_github_repository(repository)

    row = fetch_one(
        "SELECT * FROM github_repositories WHERE github_id = ?",
        (12345,),
    )

    assert row["description"] == "Updated description"

    count = fetch_one(
        "SELECT COUNT(*) AS total FROM github_repositories"
    )

    assert count["total"] == 1


def test_save_pull_requests(test_db):
    save_github_repository(sample_repository())

    result = save_pull_requests(12345, [sample_pr()])

    row = fetch_one(
        """
        SELECT *
        FROM github_pull_requests
        WHERE github_id = ? AND pr_number = ?
        """,
        (12345, 42),
    )

    assert result == 1
    assert row["title"] == "Improve authentication"
    assert row["author_login"] == "developer"
    assert json.loads(row["raw_json"]) == sample_pr()


def test_save_issues(test_db):
    save_github_repository(sample_repository())

    result = save_issues(12345, [sample_issue()])

    row = fetch_one(
        """
        SELECT *
        FROM github_issues
        WHERE github_id = ? AND issue_number = ?
        """,
        (12345, 50),
    )

    assert result == 1
    assert row["title"] == "Fix documentation"
    assert json.loads(row["raw_json"]) == sample_issue()


def test_save_issues_excludes_pull_requests(test_db):
    save_github_repository(sample_repository())

    result = save_issues(
        12345,
        [
            sample_issue(),
            {
                **sample_pr(),
                "pull_request": {"url": "example"},
            },
        ],
    )

    count = fetch_one(
        "SELECT COUNT(*) AS total FROM github_issues"
    )

    assert result == 1
    assert count["total"] == 1


def test_save_pr_commits(test_db):
    save_github_repository(sample_repository())
    save_pull_requests(12345, [sample_pr()])

    commits = [
        {
            "sha": "abc123",
            "commit": {"message": "Improve authentication"},
        },
        {
            "sha": "def456",
            "commit": {"message": "Add tests"},
        },
    ]

    result = save_pr_commits(12345, 42, commits)

    rows = fetch_one(
        """
        SELECT COUNT(*) AS total
        FROM github_pr_commits
        WHERE github_id = ? AND pr_number = ?
        """,
        (12345, 42),
    )

    first_commit = fetch_one(
        """
        SELECT *
        FROM github_pr_commits
        WHERE github_id = ? AND pr_number = ?
          AND commit_sha = ?
        """,
        (12345, 42, "abc123"),
    )

    assert result == 2
    assert rows["total"] == 2
    assert first_commit["association_source"] == "github_api"
    assert first_commit["association_confidence"] is None
    assert json.loads(first_commit["raw_json"]) == commits[0]


def test_pr_commits_require_existing_pull_request(test_db):
    save_github_repository(sample_repository())

    with pytest.raises(sqlite3.IntegrityError):
        save_pr_commits(
            12345,
            999,
            [{"sha": "abc123"}],
        )
