import sqlite3

import pytest

from backend.app.storage import database
from backend.app.storage.sqlite_store import save_commits


@pytest.fixture
def test_database(tmp_path, monkeypatch):
    db_path = tmp_path / "test.db"

    monkeypatch.setattr(database, "DATABASE_PATH", db_path)
    database.initialize_database()

    return db_path


@pytest.fixture
def sample_commits():
    return [
        {
            "commit_sha": "abc123",
            "author_name": "Test Developer",
            "author_email": "test@example.com",
            "message": "Add authentication",
            "committed_at": "2026-12-20T10:00:00+00:00",
            "parent_shas": [],
            "file_changes": [
                {
                    "change_type": "added",
                    "old_path": None,
                    "new_path": "auth.py",
                    "is_binary": False,
                    "patch": "+def authenticate():",
                }
            ],
        }
    ]


def test_save_commits(test_database, tmp_path, sample_commits):
    save_commits(tmp_path, sample_commits)

    connection = sqlite3.connect(test_database)

    assert connection.execute(
        "SELECT COUNT(*) FROM repositories"
    ).fetchone()[0] == 1

    assert connection.execute(
        "SELECT COUNT(*) FROM commits"
    ).fetchone()[0] == 1

    assert connection.execute(
        "SELECT COUNT(*) FROM file_changes"
    ).fetchone()[0] == 1

    connection.close()


def test_duplicate_ingestion_is_idempotent(
    test_database, tmp_path, sample_commits
):
    save_commits(tmp_path, sample_commits)
    save_commits(tmp_path, sample_commits)

    connection = sqlite3.connect(test_database)

    assert connection.execute(
        "SELECT COUNT(*) FROM commits"
    ).fetchone()[0] == 1

    assert connection.execute(
        "SELECT COUNT(*) FROM file_changes"
    ).fetchone()[0] == 1

    connection.close()


def test_reingestion_updates_commit_data(
    test_database, tmp_path, sample_commits
):
    save_commits(tmp_path, sample_commits)

    updated_commits = [
        {
            **sample_commits[0],
            "message": "Add improved authentication",
        }
    ]

    save_commits(tmp_path, updated_commits)

    connection = sqlite3.connect(test_database)

    message = connection.execute(
        "SELECT message FROM commits WHERE commit_sha = ?",
        ("abc123",),
    ).fetchone()[0]

    assert message == "Add improved authentication"

    connection.close()