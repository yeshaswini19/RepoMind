
import json
import sqlite3

import pytest

from backend.app.storage import database


@pytest.fixture
def db_connection(tmp_path, monkeypatch):
    """Create an isolated temporary RepoMind database."""
    test_db = tmp_path / "test_repomind.db"
    monkeypatch.setattr(database, "DATABASE_PATH", test_db)

    database.initialize_database()
    connection = database.get_connection()

    yield connection

    connection.close()


def insert_github_repository(connection):
    """Insert a sample GitHub repository."""
    raw_data = {
        "id": 12345,
        "full_name": "fastapi/fastapi",
        "owner": {"login": "fastapi"},
        "name": "fastapi",
        "default_branch": "master",
    }

    connection.execute(
        """
        INSERT INTO github_repositories (
            github_id, full_name, owner, name,
            default_branch, raw_json
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            12345,
            "fastapi/fastapi",
            "fastapi",
            "fastapi",
            "master",
            json.dumps(raw_data),
        ),
    )

    return raw_data


def insert_pull_request(connection):
    """Insert a sample pull request."""
    raw_data = {
        "id": 98765,
        "number": 42,
        "title": "Improve authentication",
        "state": "closed",
    }

    connection.execute(
        """
        INSERT INTO github_pull_requests (
            github_id, pr_number, github_pr_id,
            title, state, raw_json
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            12345,
            42,
            98765,
            "Improve authentication",
            "closed",
            json.dumps(raw_data),
        ),
    )

    return raw_data


def test_github_tables_are_created(db_connection):
    rows = db_connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
          AND name LIKE 'github_%'
        """
    ).fetchall()

    table_names = {row["name"] for row in rows}

    expected_tables = {
        "github_repositories",
        "github_pull_requests",
        "github_issues",
        "github_pr_commits",
        "github_repository_clones",
    }

    assert expected_tables.issubset(table_names)


def test_raw_repository_json_is_preserved(db_connection):
    original_data = insert_github_repository(db_connection)

    row = db_connection.execute(
        """
        SELECT raw_json
        FROM github_repositories
        WHERE github_id = ?
        """,
        (12345,),
    ).fetchone()

    assert json.loads(row["raw_json"]) == original_data


def test_invalid_raw_json_is_rejected(db_connection):
    with pytest.raises(sqlite3.IntegrityError):
        db_connection.execute(
            """
            INSERT INTO github_repositories (
                github_id, full_name, owner, name, raw_json
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                12345,
                "fastapi/fastapi",
                "fastapi",
                "fastapi",
                "{invalid json}",
            ),
        )


def test_github_pull_request_requires_repository(db_connection):
    with pytest.raises(sqlite3.IntegrityError):
        db_connection.execute(
            """
            INSERT INTO github_pull_requests (
                github_id, pr_number, github_pr_id,
                title, state, raw_json
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (99999, 1, 11111, "Test PR", "open", "{}"),
        )


def test_duplicate_github_repository_is_rejected(db_connection):
    insert_github_repository(db_connection)

    with pytest.raises(sqlite3.IntegrityError):
        insert_github_repository(db_connection)


def test_pull_request_commit_relationship(db_connection):
    insert_github_repository(db_connection)
    insert_pull_request(db_connection)

    commit_data = {
        "sha": "abc123",
        "message": "Improve authentication",
    }

    db_connection.execute(
        """
        INSERT INTO github_pr_commits (
            github_id, pr_number, commit_sha,
            commit_position, association_source,
            association_confidence, raw_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            12345,
            42,
            "abc123",
            1,
            "github_api",
            1.0,
            json.dumps(commit_data),
        ),
    )

    row = db_connection.execute(
        """
        SELECT *
        FROM github_pr_commits
        WHERE github_id = ?
          AND pr_number = ?
          AND commit_sha = ?
        """,
        (12345, 42, "abc123"),
    ).fetchone()

    assert row is not None
    assert row["association_source"] == "github_api"
    assert json.loads(row["raw_json"]) == commit_data


def test_deleting_github_repository_cascades(db_connection):
    insert_github_repository(db_connection)
    insert_pull_request(db_connection)

    db_connection.execute(
        """
        DELETE FROM github_repositories
        WHERE github_id = ?
        """,
        (12345,),
    )

    repository_count = db_connection.execute(
        "SELECT COUNT(*) FROM github_repositories"
    ).fetchone()[0]

    pr_count = db_connection.execute(
        "SELECT COUNT(*) FROM github_pull_requests"
    ).fetchone()[0]

    assert repository_count == 0
    assert pr_count == 0
