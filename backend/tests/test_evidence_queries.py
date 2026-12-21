
import sqlite3

import pytest

from backend.app.storage import evidence_queries


@pytest.fixture
def evidence_db(tmp_path, monkeypatch):
    """Create an isolated SQLite database for evidence query tests."""

    db_path = tmp_path / "test_evidence.db"

    def get_test_connection():
        connection = sqlite3.connect(db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    monkeypatch.setattr(
        evidence_queries,
        "get_connection",
        get_test_connection,
    )

    with get_test_connection() as connection:
        connection.executescript(
            """
            CREATE TABLE repositories (
                repository_id INTEGER PRIMARY KEY,
                name TEXT,
                local_path TEXT UNIQUE
            );

            CREATE TABLE commits (
                repository_id INTEGER,
                commit_sha TEXT,
                author_name TEXT,
                author_email TEXT,
                message TEXT,
                committed_at TEXT,
                parent_shas TEXT,
                PRIMARY KEY (repository_id, commit_sha)
            );

            CREATE TABLE file_changes (
                change_id INTEGER PRIMARY KEY AUTOINCREMENT,
                repository_id INTEGER,
                commit_sha TEXT,
                change_type TEXT,
                old_path TEXT,
                new_path TEXT,
                is_binary INTEGER,
                patch TEXT
            );

            CREATE TABLE github_repositories (
                github_id INTEGER PRIMARY KEY,
                full_name TEXT
            );

            CREATE TABLE github_repository_clones (
                github_id INTEGER,
                repository_id INTEGER,
                PRIMARY KEY (github_id, repository_id)
            );

            CREATE TABLE github_pull_requests (
                github_id INTEGER,
                pr_number INTEGER,
                created_at TEXT,
                title TEXT
            );

            CREATE TABLE github_issues (
                github_id INTEGER,
                issue_number INTEGER,
                created_at TEXT,
                title TEXT
            );

            CREATE TABLE github_pr_review_comments (
                github_id INTEGER,
                github_comment_id INTEGER,
                created_at TEXT,
                body TEXT
            );

            CREATE TABLE github_pr_comments (
                github_id INTEGER,
                github_comment_id INTEGER,
                created_at TEXT,
                body TEXT
            );

            CREATE TABLE github_issue_comments (
                github_id INTEGER,
                github_comment_id INTEGER,
                created_at TEXT,
                body TEXT
            );
            """
        )

        connection.execute(
            """
            INSERT INTO repositories
                (repository_id, name, local_path)
            VALUES (1, 'RepoMind', ?)
            """,
            (str((tmp_path / "RepoMind").resolve()),),
        )

        connection.execute(
            """
            INSERT INTO repositories
                (repository_id, name, local_path)
            VALUES (2, 'AnotherRepo', ?)
            """,
            (str((tmp_path / "AnotherRepo").resolve()),),
        )

        connection.executemany(
            """
            INSERT INTO commits (
                repository_id, commit_sha, author_name,
                author_email, message, committed_at, parent_shas
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (1, "sha1", "Alice", "alice@example.com",
                 "First commit", "2026-01-01", "[]"),
                (1, "sha2", "Bob", "bob@example.com",
                 "Second commit", "2026-01-02", '["sha1"]'),
            ],
        )

        connection.executemany(
            """
            INSERT INTO file_changes (
                repository_id, commit_sha, change_type,
                old_path, new_path, is_binary, patch
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (1, "sha1", "added", None, "main.py", 0, "+print('hello')"),
                (1, "sha2", "modified", "main.py", "main.py", 0, "+print('world')"),
            ],
        )

        connection.executemany(
            """
            INSERT INTO github_repositories (github_id, full_name)
            VALUES (?, ?)
            """,
            [
                (101, "alice/repomind"),
                (102, "alice/repomind-mirror"),
            ],
        )

        connection.executemany(
            """
            INSERT INTO github_repository_clones (github_id, repository_id)
            VALUES (?, ?)
            """,
            [
                (101, 1),
                (102, 1),
            ],
        )

        for table, id_column in [
            ("github_pull_requests", "pr_number"),
            ("github_issues", "issue_number"),
        ]:
            connection.executemany(
                f"""
                INSERT INTO {table}
                    (github_id, {id_column}, created_at, title)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (101, 1, "2026-01-01", "First record"),
                    (102, 2, "2026-01-02", "Second record"),
                ],
            )

        for table in [
            "github_pr_review_comments",
            "github_pr_comments",
            "github_issue_comments",
        ]:
            connection.executemany(
                f"""
                INSERT INTO {table}
                    (github_id, github_comment_id, created_at, body)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (101, 1001, "2026-01-01", "First comment"),
                    (102, 1002, "2026-01-02", "Second comment"),
                ],
            )

    return tmp_path / "RepoMind"


def test_get_git_commit_evidence(evidence_db):
    results = evidence_queries.get_git_commit_evidence(evidence_db)

    assert len(results) == 2
    assert results[0]["commit_sha"] == "sha2"
    assert results[0]["message"] == "Second commit"


def test_get_git_file_change_evidence(evidence_db):
    results = evidence_queries.get_git_file_change_evidence(evidence_db)

    assert len(results) == 2
    assert results[0]["commit_sha"] == "sha2"
    assert results[0]["new_path"] == "main.py"


def test_github_evidence_retrieval(evidence_db):
    pull_requests = evidence_queries.get_pull_request_evidence(evidence_db)
    issues = evidence_queries.get_issue_evidence(evidence_db)
    review_comments = evidence_queries.get_pr_review_comment_evidence(evidence_db)
    pr_comments = evidence_queries.get_pr_comment_evidence(evidence_db)
    issue_comments = evidence_queries.get_issue_comment_evidence(evidence_db)

    assert len(pull_requests) == 2
    assert len(issues) == 2
    assert len(review_comments) == 2
    assert len(pr_comments) == 2
    assert len(issue_comments) == 2


def test_github_evidence_includes_all_linked_repositories(evidence_db):
    results = evidence_queries.get_pull_request_evidence(evidence_db)

    github_ids = {record["github_id"] for record in results}

    assert github_ids == {101, 102}


def test_git_commit_limit(evidence_db):
    results = evidence_queries.get_git_commit_evidence(
        evidence_db,
        limit=1,
    )

    assert len(results) == 1
    assert results[0]["commit_sha"] == "sha2"


def test_github_evidence_limit(evidence_db):
    results = evidence_queries.get_pull_request_evidence(
        evidence_db,
        limit=1,
    )

    assert len(results) == 1
    assert results[0]["pr_number"] == 2


def test_unlimited_retrieval(evidence_db):
    results = evidence_queries.get_git_commit_evidence(
        evidence_db,
        limit=None,
    )

    assert len(results) == 2


def test_unlinked_repository_has_no_github_evidence(evidence_db):
    results = evidence_queries.get_pull_request_evidence(
        evidence_db.parent / "AnotherRepo"
    )

    assert results == []


@pytest.mark.parametrize("invalid_limit", [0, -1, True, "10", 1.5])
def test_invalid_limit_raises_error(evidence_db, invalid_limit):
    with pytest.raises(ValueError):
        evidence_queries.get_git_commit_evidence(
            evidence_db,
            limit=invalid_limit,
        )
