import pytest

from backend.app.storage import database
from backend.app.storage.database import get_connection
from backend.app.storage.sqlite_store import save_commits
from backend.app.storage.repository_queries import search_commits_fts


@pytest.fixture
def setup_fts_database(tmp_path, monkeypatch):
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
            "file_changes": [],
        },
        {
            "commit_sha": "def456",
            "author_name": "Another Developer",
            "author_email": "another@example.com",
            "message": "Improve database performance",
            "committed_at": "2026-12-21T10:00:00+00:00",
            "parent_shas": ["abc123"],
            "file_changes": [],
        },
    ]

    save_commits(repository_path, commits)

    return repository_path


def test_fts_search_returns_matching_commit(setup_fts_database):
    results = search_commits_fts(
        setup_fts_database,
        "authentication",
    )

    assert len(results) == 1
    assert results[0]["commit_sha"] == "abc123"


def test_fts_search_is_case_insensitive(setup_fts_database):
    results = search_commits_fts(
        setup_fts_database,
        "AUTHENTICATION",
    )

    assert len(results) == 1


def test_fts_search_returns_relevance_score(setup_fts_database):
    results = search_commits_fts(
        setup_fts_database,
        "database",
    )

    assert len(results) == 1
    assert results[0]["relevance_score"] is not None


def test_fts_index_updates_when_commit_changes(
    setup_fts_database,
):
    updated_commit = {
        "commit_sha": "abc123",
        "author_name": "Test Developer",
        "author_email": "test@example.com",
        "message": "Implement secure login system",
        "committed_at": "2026-12-20T10:00:00+00:00",
        "parent_shas": [],
        "file_changes": [],
    }

    save_commits(setup_fts_database, [updated_commit])

    old_results = search_commits_fts(
        setup_fts_database,
        "authentication",
    )

    new_results = search_commits_fts(
        setup_fts_database,
        "secure",
    )

    assert len(old_results) == 0
    assert len(new_results) == 1


def test_fts_index_updates_when_commit_is_deleted(
    setup_fts_database,
):
    with get_connection() as connection:
        connection.execute(
            "DELETE FROM commits WHERE commit_sha = ?",
            ("abc123",),
        )

    results = search_commits_fts(
        setup_fts_database,
        "authentication",
    )

    assert len(results) == 0


def test_fts_search_rejects_empty_query(setup_fts_database):
    with pytest.raises(ValueError):
        search_commits_fts(setup_fts_database, "   ")


def test_fts_search_rejects_invalid_limit(setup_fts_database):
    with pytest.raises(ValueError):
        search_commits_fts(
            setup_fts_database,
            "database",
            limit=0,
        )