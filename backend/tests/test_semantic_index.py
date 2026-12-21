
import numpy as np
import pytest

from backend.app.processing.evidence_collector import (
    collect_repository_evidence,
)
from backend.app.retrieval import semantic_index
from backend.app.retrieval import embedding_store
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
            [
                [1.0, 0.0, 0.0]
                for _ in texts
            ],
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


def test_generate_embeddings_returns_numpy_array(
    mock_semantic_dependencies,
):
    result = semantic_index.generate_embeddings(
        ["Add authentication", "Fix database connection"]
    )

    assert isinstance(result, np.ndarray)
    assert result.shape == (2, 3)
    assert result.dtype == np.float32


def test_generate_embeddings_rejects_empty_texts():
    with pytest.raises(ValueError, match="non-empty list"):
        semantic_index.generate_embeddings([])


def test_generate_embeddings_rejects_invalid_text():
    with pytest.raises(ValueError, match="non-empty string"):
        semantic_index.generate_embeddings(
            ["valid text", " "]
        )


def test_generate_embeddings_rejects_invalid_batch_size():
    with pytest.raises(ValueError, match="positive integer"):
        semantic_index.generate_embeddings(
            ["valid text"],
            batch_size=0,
        )


def test_index_repository_embeddings_rejects_missing_directory(
    tmp_path,
):
    missing_path = tmp_path / "missing-repository"

    with pytest.raises(ValueError, match="does not exist"):
        semantic_index.index_repository_embeddings(missing_path)


def test_index_repository_embeddings_rejects_invalid_batch_size(
    tmp_path,
):
    repository_path = tmp_path / "sample-repo"
    repository_path.mkdir()

    with pytest.raises(ValueError, match="positive integer"):
        semantic_index.index_repository_embeddings(
            repository_path,
            batch_size=0,
        )


def test_index_repository_embeddings_rejects_empty_model_name(
    tmp_path,
):
    repository_path = tmp_path / "sample-repo"
    repository_path.mkdir()

    with pytest.raises(ValueError, match="Model name cannot be empty"):
        semantic_index.index_repository_embeddings(
            repository_path,
            model_name=" ",
        )


def test_generate_embeddings_rejects_non_list_input():
    with pytest.raises(ValueError, match="non-empty list"):
        semantic_index.generate_embeddings("not a list")


def test_generate_embeddings_rejects_non_string_input():
    with pytest.raises(ValueError, match="non-empty string"):
        semantic_index.generate_embeddings([123])


def test_generate_embeddings_accepts_custom_batch_size(
    mock_semantic_dependencies,
):
    result = semantic_index.generate_embeddings(
        ["Add authentication"],
        batch_size=8,
    )

    assert result.shape == (1, 3)


def test_index_repository_embeddings_generates_and_stores_embeddings(
    setup_semantic_repository,
    mock_semantic_dependencies,
):
    repository_path = setup_semantic_repository

    result = semantic_index.index_repository_embeddings(
        repository_path,
        include_github=False,
    )

    assert result["total_evidence"] > 0
    assert result["generated"] == result["total_evidence"]
    assert result["skipped"] == 0

    evidence = collect_repository_evidence(
        repository_path,
        include_github=False,
    )

    for record in evidence:
        stored = embedding_store.get_embedding(
            repository_path,
            record.evidence_id,
        )

        assert stored is not None
        assert stored.shape == (3,)
        np.testing.assert_allclose(
            stored,
            np.array([1.0, 0.0, 0.0], dtype=np.float32),
        )


def test_index_repository_embeddings_skips_existing_embeddings(
    setup_semantic_repository,
    mock_semantic_dependencies,
):
    repository_path = setup_semantic_repository

    first_result = semantic_index.index_repository_embeddings(
        repository_path,
        include_github=False,
    )

    second_result = semantic_index.index_repository_embeddings(
        repository_path,
        include_github=False,
    )

    assert first_result["generated"] > 0
    assert second_result["generated"] == 0
    assert second_result["skipped"] == second_result["total_evidence"]


def test_force_rebuild_regenerates_existing_embeddings(
    setup_semantic_repository,
    mock_semantic_dependencies,
    monkeypatch,
):
    repository_path = setup_semantic_repository

    original_generate = semantic_index.generate_embeddings
    generation_calls = []

    def tracked_generate(*args, **kwargs):
        generation_calls.append(1)
        return original_generate(*args, **kwargs)

    monkeypatch.setattr(
        semantic_index,
        "generate_embeddings",
        tracked_generate,
    )

    semantic_index.index_repository_embeddings(
        repository_path,
        include_github=False,
    )

    result = semantic_index.index_repository_embeddings(
        repository_path,
        include_github=False,
        force_rebuild=True,
    )

    assert len(generation_calls) == 2
    assert result["generated"] == result["total_evidence"]
    assert result["skipped"] == 0
