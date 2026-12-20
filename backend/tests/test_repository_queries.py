import sqlite3

import pytest

from backend.app.storage import database
from backend.app.storage.sqlite_store import save_commits
from backend.app.storage.repository_queries import (
    get_repository_commits,
    search_commits,
    get_file_history,
)


@pytest.fixture
def setup_repository(tmp_path, monkeypatch):
    db_path = tmp_path / "test.db"

    monkeypatch.setattr(database, "DATABASE_PATH", db_path)
    database.initialize_database()

    repository_path = tmp_path / "sample-repo"
    repository_path.mkdir()

    commits = [
        {
            "commit_sha": "abc123",
            "author_name": "Test Developer",
            "author_email": "test@example.com",
            "message": "Add authentication module",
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
        },
        {
            "commit_sha": "def456",
            "author_name": "Test Developer",
            "author_email": "test@example.com",
            "message": "Update authentication logic",
            "committed_at": "2026-12-21T10:00:00+00:00",
            "parent_shas": ["abc123"],
            "file_changes": [
                {
                    "change_type": "modified",
                    "old_path": "auth.py",
                    "new_path": "auth.py",
                    "is_binary": False,
                    "patch": "+def authenticate(user):",
                }
            ],
        },
    ]

    save_commits(repository_path, commits)

    return repository_path


def test_get_repository_commits(setup_repository):
    commits = get_repository_commits(setup_repository)

    assert len(commits) == 2
    assert commits[0]["commit_sha"] == "def456"
    assert commits[1]["commit_sha"] == "abc123"


def test_search_commits(setup_repository):
    results = search_commits(setup_repository, "authentication")

    assert len(results) == 2


def test_search_commits_case_insensitive(setup_repository):
    results = search_commits(setup_repository, "AUTHENTICATION")

    assert len(results) == 2


def test_get_file_history(setup_repository):
    history = get_file_history(setup_repository, "auth.py")

    assert len(history) == 2
    assert history[0]["change_type"] == "modified"
    assert history[1]["change_type"] == "added"


def test_search_commits_rejects_empty_keyword(setup_repository):
    with pytest.raises(ValueError):
        search_commits(setup_repository, "   ")


def test_get_file_history_rejects_empty_path(setup_repository):
    with pytest.raises(ValueError):
        get_file_history(setup_repository, " ")


def test_queries_reject_invalid_limit(setup_repository):
    with pytest.raises(ValueError):
        get_repository_commits(setup_repository, limit=0)

    with pytest.raises(ValueError):
        search_commits(setup_repository, "auth", limit=-1)

    with pytest.raises(ValueError):
        get_file_history(setup_repository, "auth.py", limit=0)