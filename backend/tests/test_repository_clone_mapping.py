
import sqlite3

import pytest

from backend.app.storage import github_store


@pytest.fixture
def test_database(tmp_path, monkeypatch):
    """Create an isolated database for mapping tests."""

    database_path = tmp_path / "test_repomind.db"

    def get_test_connection():
        connection = sqlite3.connect(database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    monkeypatch.setattr(
        github_store,
        "get_connection",
        get_test_connection,
    )

    with get_test_connection() as connection:
        connection.executescript(
            """
            CREATE TABLE repositories (
                repository_id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                local_path TEXT NOT NULL UNIQUE
            );

            CREATE TABLE github_repositories (
                github_id INTEGER PRIMARY KEY,
                full_name TEXT NOT NULL UNIQUE,
                owner TEXT NOT NULL,
                name TEXT NOT NULL,
                description TEXT,
                default_branch TEXT,
                html_url TEXT
            );

            CREATE TABLE github_repository_clones (
                github_id INTEGER NOT NULL,
                repository_id INTEGER NOT NULL,

                PRIMARY KEY (github_id, repository_id),

                FOREIGN KEY (github_id)
                    REFERENCES github_repositories(github_id)
                    ON DELETE CASCADE,

                FOREIGN KEY (repository_id)
                    REFERENCES repositories(repository_id)
                    ON DELETE CASCADE
            );

            INSERT INTO repositories
                (repository_id, name, local_path)
            VALUES
                (1, 'RepoMind', 'C:/projects/RepoMind'),
                (2, 'AnotherProject', 'C:/projects/AnotherProject');

            INSERT INTO github_repositories (
                github_id, full_name, owner, name,
                description, default_branch, html_url
            )
            VALUES
                (101, 'yeshaswini19/RepoMind',
                 'yeshaswini19', 'RepoMind',
                 'Repository intelligence platform',
                 'main', 'https://github.com/yeshaswini19/RepoMind'),

                (102, 'yeshaswini19/RepoMind-Mirror',
                 'yeshaswini19', 'RepoMind-Mirror',
                 'Mirror repository',
                 'main', 'https://github.com/yeshaswini19/RepoMind-Mirror'),

                (103, 'example/AnotherProject',
                 'example', 'AnotherProject',
                 'Another project',
                 'main', 'https://github.com/example/AnotherProject');
            """
        )

    yield database_path


def test_link_repository_clone_creates_mapping(test_database):
    result = github_store.link_repository_clone(
        repository_id=1,
        github_id=101,
    )

    assert result is True

    linked = github_store.get_linked_github_repositories(1)

    assert len(linked) == 1
    assert linked[0]["github_id"] == 101
    assert linked[0]["full_name"] == "yeshaswini19/RepoMind"


def test_duplicate_mapping_is_idempotent(test_database):
    first_result = github_store.link_repository_clone(
        repository_id=1,
        github_id=101,
    )

    second_result = github_store.link_repository_clone(
        repository_id=1,
        github_id=101,
    )

    assert first_result is True
    assert second_result is False

    linked = github_store.get_linked_github_repositories(1)

    assert len(linked) == 1


def test_local_repository_can_link_multiple_github_repositories(
    test_database,
):
    github_store.link_repository_clone(1, 101)
    github_store.link_repository_clone(1, 102)

    linked = github_store.get_linked_github_repositories(1)

    assert len(linked) == 2

    full_names = {item["full_name"] for item in linked}

    assert full_names == {
        "yeshaswini19/RepoMind",
        "yeshaswini19/RepoMind-Mirror",
    }


def test_mapping_is_specific_to_local_repository(test_database):
    github_store.link_repository_clone(1, 101)
    github_store.link_repository_clone(2, 103)

    linked = github_store.get_linked_github_repositories(1)

    assert len(linked) == 1
    assert linked[0]["github_id"] == 101


def test_nonexistent_repository_mapping_raises_error(test_database):
    with pytest.raises(sqlite3.IntegrityError):
        github_store.link_repository_clone(
            repository_id=999,
            github_id=101,
        )
