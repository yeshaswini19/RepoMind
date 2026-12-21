
import pytest

from backend.app.processing.evidence import EvidenceRecord
from backend.app.retrieval import keyword_index
from backend.app.storage import database
from backend.app.storage.database import get_connection
from backend.app.storage.sqlite_store import save_commits


@pytest.fixture
def setup_keyword_database(tmp_path, monkeypatch):
    db_path = tmp_path / "test.db"
    monkeypatch.setattr(database, "DATABASE_PATH", db_path)
    database.initialize_database()

    repository_path = tmp_path / "sample-repo"
    repository_path.mkdir()

    save_commits(
        repository_path,
        [
            {
                "commit_sha": "abc123",
                "author_name": "Test Developer",
                "author_email": "test@example.com",
                "message": "Add authentication module",
                "committed_at": "2026-12-20T10:00:00+00:00",
                "parent_shas": [],
                "file_changes": [],
            }
        ],
    )

    return repository_path


def make_evidence(
    source_type="git_commit",
    source_id="abc123",
    content="Add authentication module",
    metadata=None,
):
    return EvidenceRecord(
        evidence_id=f"ev_{source_id}",
        repository="sample-repo",
        source_type=source_type,
        source_id=source_id,
        content=content,
        metadata=metadata or {},
    )


def test_initialize_keyword_index_creates_table(
    setup_keyword_database,
):
    keyword_index.initialize_keyword_index()

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'evidence_fts'
            """
        ).fetchone()

    assert row is not None


def test_initialize_keyword_index_is_idempotent(
    setup_keyword_database,
):
    keyword_index.initialize_keyword_index()
    keyword_index.initialize_keyword_index()

    with get_connection() as connection:
        count = connection.execute(
            """
            SELECT COUNT(*)
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'evidence_fts'
            """
        ).fetchone()[0]

    assert count == 1


def test_rebuild_keyword_index_indexes_evidence(
    setup_keyword_database,
    monkeypatch,
):
    repository_path = setup_keyword_database

    evidence = [
        make_evidence(
            content="Add authentication module",
            metadata={"author_name": "Test Developer"},
        ),
        make_evidence(
            source_type="github_issue",
            source_id="issue-10",
            content="Fix authentication failure",
            metadata={"issue_number": 10},
        ),
    ]

    monkeypatch.setattr(
        keyword_index,
        "collect_repository_evidence",
        lambda **kwargs: evidence,
    )

    count = keyword_index.rebuild_keyword_index(
        repository_path
    )

    assert count == 2

    results = keyword_index.search_keyword_index(
        repository_path,
        "authentication",
    )

    assert len(results) == 2


def test_search_returns_evidence_provenance(
    setup_keyword_database,
    monkeypatch,
):
    repository_path = setup_keyword_database

    evidence = make_evidence(
        source_type="github_issue",
        source_id="issue-25",
        content="Authentication token expires unexpectedly",
        metadata={"issue_number": 25},
    )

    monkeypatch.setattr(
        keyword_index,
        "collect_repository_evidence",
        lambda **kwargs: [evidence],
    )

    keyword_index.rebuild_keyword_index(repository_path)

    results = keyword_index.search_keyword_index(
        repository_path,
        "authentication",
    )

    assert len(results) == 1
    assert results[0]["evidence_id"] == "ev_issue-25"
    assert results[0]["source_type"] == "github_issue"
    assert results[0]["source_id"] == "issue-25"
    assert results[0]["content"] == (
        "Authentication token expires unexpectedly"
    )


def test_search_indexes_metadata_as_context(
    setup_keyword_database,
    monkeypatch,
):
    repository_path = setup_keyword_database

    evidence = make_evidence(
        content="Update module",
        metadata={
            "author_name": "Alice Developer",
            "path": "backend/authentication.py",
        },
    )

    monkeypatch.setattr(
        keyword_index,
        "collect_repository_evidence",
        lambda **kwargs: [evidence],
    )

    keyword_index.rebuild_keyword_index(repository_path)

    results = keyword_index.search_keyword_index(
        repository_path,
        "authentication",
    )

    assert len(results) == 1
    assert "backend/authentication.py" in (
        results[0]["search_context"]
    )


def test_rebuild_removes_stale_evidence(
    setup_keyword_database,
    monkeypatch,
):
    repository_path = setup_keyword_database

    evidence = [
        make_evidence(
            source_id="old-commit",
            content="Implement legacy authentication",
        )
    ]

    monkeypatch.setattr(
        keyword_index,
        "collect_repository_evidence",
        lambda **kwargs: evidence,
    )

    keyword_index.rebuild_keyword_index(repository_path)

    evidence.clear()

    keyword_index.rebuild_keyword_index(repository_path)

    results = keyword_index.search_keyword_index(
        repository_path,
        "legacy",
    )

    assert results == []


def test_keyword_index_isolates_repositories(
    setup_keyword_database,
    tmp_path,
    monkeypatch,
):
    first_repository = setup_keyword_database

    second_repository = tmp_path / "second-repo"
    second_repository.mkdir()

    save_commits(
        second_repository,
        [
            {
                "commit_sha": "xyz789",
                "author_name": "Another Developer",
                "author_email": "another@example.com",
                "message": "Add payment processing",
                "committed_at": "2026-12-21T10:00:00+00:00",
                "parent_shas": [],
                "file_changes": [],
            }
        ],
    )

    evidence_by_path = {
        first_repository: [
            make_evidence(
                content="Implement authentication",
            )
        ],
        second_repository: [
            EvidenceRecord(
                evidence_id="ev_payment",
                repository="second-repo",
                source_type="git_commit",
                source_id="xyz789",
                content="Implement payment processing",
            )
        ],
    }

    monkeypatch.setattr(
        keyword_index,
        "collect_repository_evidence",
        lambda repository_path, **kwargs: evidence_by_path[
            repository_path
        ],
    )

    keyword_index.rebuild_keyword_index(first_repository)
    keyword_index.rebuild_keyword_index(second_repository)

    first_results = keyword_index.search_keyword_index(
        first_repository,
        "authentication",
    )

    second_results = keyword_index.search_keyword_index(
        second_repository,
        "authentication",
    )

    assert len(first_results) == 1
    assert second_results == []


def test_search_rejects_empty_query(setup_keyword_database):
    with pytest.raises(ValueError):
        keyword_index.search_keyword_index(
            setup_keyword_database,
            "   ",
        )


@pytest.mark.parametrize("limit", [0, -1, True, 1.5, "10"])
def test_search_rejects_invalid_limit(
    setup_keyword_database,
    limit,
):
    with pytest.raises(ValueError):
        keyword_index.search_keyword_index(
            setup_keyword_database,
            "authentication",
            limit=limit,
        )


def test_rebuild_rejects_missing_repository(tmp_path):
    missing_repository = tmp_path / "missing-repo"

    with pytest.raises(FileNotFoundError):
        keyword_index.rebuild_keyword_index(
            missing_repository
        )
