
import numpy as np
import pytest

from backend.app.processing.evidence_collector import (
    collect_repository_evidence,
)
from backend.app.retrieval import embedding_store
from backend.app.retrieval import semantic_index
from backend.app.retrieval import semantic_search
from backend.app.storage import database
from backend.app.storage.sqlite_store import save_commits


class FakeEmbeddingModel:
    def encode(
        self,
        texts,
        batch_size,
        convert_to_numpy,
        normalize_embeddings,
        show_progress_bar,
    ):
        return np.array(
            [[1.0, 0.0, 0.0] for _ in texts],
            dtype=np.float32,
        )


@pytest.fixture
def mock_semantic_dependencies(monkeypatch):
    monkeypatch.setattr(
        semantic_index,
        "load_embedding_model",
        lambda model_name: FakeEmbeddingModel(),
    )


@pytest.fixture
def setup_semantic_repository(tmp_path, monkeypatch):
    db_path = tmp_path / "test.db"

    monkeypatch.setattr(
        database,
        "DATABASE_PATH",
        db_path,
    )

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


def add_second_commit(repository_path):
    save_commits(
        repository_path,
        [
            {
                "commit_sha": "def456",
                "author_name": "Another Developer",
                "author_email": "another@example.com",
                "message": "Improve database performance",
                "committed_at": "2026-12-21T10:00:00+00:00",
                "parent_shas": ["abc123"],
                "file_changes": [],
            }
        ],
    )


def index_test_repository(repository_path):
    semantic_index.index_repository_embeddings(
        repository_path,
        include_github=False,
    )


def mock_query_embedding(monkeypatch, vector):
    monkeypatch.setattr(
        semantic_index,
        "generate_embeddings",
        lambda texts, model_name=embedding_store.DEFAULT_MODEL_NAME: (
            np.array([vector], dtype=np.float32)
        ),
    )


def test_semantic_search_returns_ranked_evidence(
    setup_semantic_repository,
    mock_semantic_dependencies,
    monkeypatch,
):
    repository_path = setup_semantic_repository
    add_second_commit(repository_path)

    index_test_repository(repository_path)

    records = collect_repository_evidence(
        repository_path,
        include_github=False,
    )

    assert len(records) == 2

    for record in records:
        vector = (
            [1.0, 0.0, 0.0]
            if record.source_id == "def456"
            else [0.0, 1.0, 0.0]
        )

        embedding_store.save_embedding(
            repository_path,
            record.evidence_id,
            vector,
        )

    mock_query_embedding(
        monkeypatch,
        [1.0, 0.0, 0.0],
    )

    results = semantic_search.search_semantic_index(
        repository_path,
        "Why was authentication added?",
    )

    assert len(results) == 2
    assert results[0]["source_id"] == "def456"
    assert results[0]["similarity_score"] == pytest.approx(1.0)
    assert results[1]["similarity_score"] == pytest.approx(0.0)


def test_semantic_search_returns_evidence_provenance(
    setup_semantic_repository,
    mock_semantic_dependencies,
    monkeypatch,
):
    repository_path = setup_semantic_repository

    index_test_repository(repository_path)

    mock_query_embedding(
        monkeypatch,
        [1.0, 0.0, 0.0],
    )

    results = semantic_search.search_semantic_index(
        repository_path,
        "authentication changes",
    )

    assert len(results) > 0

    result = results[0]

    assert "evidence_id" in result
    assert "source_type" in result
    assert "source_id" in result
    assert "content" in result
    assert "search_context" in result
    assert "similarity_score" in result


def test_semantic_search_respects_limit(
    setup_semantic_repository,
    mock_semantic_dependencies,
    monkeypatch,
):
    repository_path = setup_semantic_repository
    add_second_commit(repository_path)

    index_test_repository(repository_path)

    mock_query_embedding(
        monkeypatch,
        [1.0, 0.0, 0.0],
    )

    results = semantic_search.search_semantic_index(
        repository_path,
        "database changes",
        limit=1,
    )

    assert len(results) == 1


def test_semantic_search_returns_empty_when_no_embeddings(
    setup_semantic_repository,
):
    results = semantic_search.search_semantic_index(
        setup_semantic_repository,
        "authentication changes",
    )

    assert results == []


def test_semantic_search_rejects_empty_query(
    setup_semantic_repository,
):
    with pytest.raises(ValueError, match="non-empty string"):
        semantic_search.search_semantic_index(
            setup_semantic_repository,
            " ",
        )


@pytest.mark.parametrize("limit", [0, -1, True, 1.5])
def test_semantic_search_rejects_invalid_limit(
    setup_semantic_repository,
    limit,
):
    with pytest.raises(ValueError, match="positive integer"):
        semantic_search.search_semantic_index(
            setup_semantic_repository,
            "authentication",
            limit=limit,
        )


def test_semantic_search_rejects_empty_model_name(
    setup_semantic_repository,
):
    with pytest.raises(ValueError, match="Model name cannot be empty"):
        semantic_search.search_semantic_index(
            setup_semantic_repository,
            "authentication",
            model_name=" ",
        )


def test_semantic_search_rejects_missing_repository_directory(
    tmp_path,
):
    missing_path = tmp_path / "missing-repository"

    with pytest.raises(ValueError, match="does not exist"):
        semantic_search.search_semantic_index(
            missing_path,
            "authentication",
        )


def test_semantic_search_rejects_unregistered_repository(
    tmp_path,
    setup_semantic_repository,
):
    unregistered_path = tmp_path / "unregistered-repo"
    unregistered_path.mkdir()

    with pytest.raises(ValueError, match="not registered"):
        semantic_search.search_semantic_index(
            unregistered_path,
            "authentication",
        )


def test_semantic_search_rejects_zero_query_embedding(
    setup_semantic_repository,
    mock_semantic_dependencies,
    monkeypatch,
):
    repository_path = setup_semantic_repository

    index_test_repository(repository_path)

    mock_query_embedding(
        monkeypatch,
        [0.0, 0.0, 0.0],
    )

    with pytest.raises(ValueError, match="zero vector"):
        semantic_search.search_semantic_index(
            repository_path,
            "authentication",
        )


def test_semantic_search_rejects_embedding_dimension_mismatch(
    setup_semantic_repository,
    mock_semantic_dependencies,
    monkeypatch,
):
    repository_path = setup_semantic_repository

    index_test_repository(repository_path)

    records = collect_repository_evidence(
        repository_path,
        include_github=False,
    )

    embedding_store.save_embedding(
        repository_path,
        records[0].evidence_id,
        [1.0, 0.0],
    )

    mock_query_embedding(
        monkeypatch,
        [1.0, 0.0, 0.0],
    )

    with pytest.raises(ValueError, match="dimension mismatch"):
        semantic_search.search_semantic_index(
            repository_path,
            "authentication",
        )
