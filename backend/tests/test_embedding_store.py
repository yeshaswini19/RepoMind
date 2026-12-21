
import numpy as np
import pytest

from backend.app.processing.evidence_collector import (
    collect_repository_evidence,
)
from backend.app.retrieval import embedding_store
from backend.app.retrieval import keyword_index
from backend.app.storage import database
from backend.app.storage.sqlite_store import save_commits


@pytest.fixture
def setup_embedding_database(tmp_path, monkeypatch):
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

    keyword_index.rebuild_keyword_index(repository_path)

    evidence = collect_repository_evidence(
        repository_path,
        include_github=False,
    )

    assert evidence, "Test repository should contain evidence."

    return {
        "repository_path": repository_path,
        "evidence_id": evidence[0].evidence_id,
    }


def test_initialize_embedding_store(setup_embedding_database):
    embedding_store.initialize_embedding_store()

    with database.get_connection() as connection:
        row = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
              AND name = 'evidence_embeddings'
            """
        ).fetchone()

    assert row is not None


def test_save_and_get_embedding(setup_embedding_database):
    repository_path = setup_embedding_database["repository_path"]
    evidence_id = setup_embedding_database["evidence_id"]

    vector = np.array([0.1, 0.2, 0.3], dtype=np.float32)

    embedding_store.save_embedding(
        repository_path,
        evidence_id,
        vector,
    )

    result = embedding_store.get_embedding(
        repository_path,
        evidence_id,
    )

    np.testing.assert_allclose(result, vector)


def test_get_missing_embedding_returns_none(setup_embedding_database):
    repository_path = setup_embedding_database["repository_path"]

    result = embedding_store.get_embedding(
        repository_path,
        "ev_missing",
    )

    assert result is None


def test_save_embedding_updates_existing_embedding(
    setup_embedding_database,
):
    repository_path = setup_embedding_database["repository_path"]
    evidence_id = setup_embedding_database["evidence_id"]

    first_vector = np.array([0.1, 0.2, 0.3], dtype=np.float32)
    second_vector = np.array([0.4, 0.5, 0.6], dtype=np.float32)

    embedding_store.save_embedding(
        repository_path,
        evidence_id,
        first_vector,
    )

    embedding_store.save_embedding(
        repository_path,
        evidence_id,
        second_vector,
    )

    result = embedding_store.get_embedding(
        repository_path,
        evidence_id,
    )

    np.testing.assert_allclose(result, second_vector)


def test_save_embedding_rejects_empty_evidence_id(
    setup_embedding_database,
):
    repository_path = setup_embedding_database["repository_path"]

    with pytest.raises(ValueError, match="Evidence ID cannot be empty"):
        embedding_store.save_embedding(
            repository_path,
            "",
            np.array([0.1, 0.2], dtype=np.float32),
        )


def test_save_embedding_rejects_empty_model_name(
    setup_embedding_database,
):
    repository_path = setup_embedding_database["repository_path"]
    evidence_id = setup_embedding_database["evidence_id"]

    with pytest.raises(ValueError, match="Model name cannot be empty"):
        embedding_store.save_embedding(
            repository_path,
            evidence_id,
            np.array([0.1, 0.2], dtype=np.float32),
            model_name=" ",
        )


def test_save_embedding_rejects_unknown_evidence(
    setup_embedding_database,
):
    repository_path = setup_embedding_database["repository_path"]

    with pytest.raises(ValueError, match="Evidence does not exist"):
        embedding_store.save_embedding(
            repository_path,
            "ev_missing",
            np.array([0.1, 0.2], dtype=np.float32),
        )


def test_save_embedding_rejects_invalid_dimensions(
    setup_embedding_database,
):
    repository_path = setup_embedding_database["repository_path"]
    evidence_id = setup_embedding_database["evidence_id"]

    with pytest.raises(ValueError, match="one-dimensional"):
        embedding_store.save_embedding(
            repository_path,
            evidence_id,
            np.array([[0.1, 0.2], [0.3, 0.4]], dtype=np.float32),
        )


def test_save_embedding_rejects_empty_vector(
    setup_embedding_database,
):
    repository_path = setup_embedding_database["repository_path"]
    evidence_id = setup_embedding_database["evidence_id"]

    with pytest.raises(ValueError, match="cannot be empty"):
        embedding_store.save_embedding(
            repository_path,
            evidence_id,
            np.array([], dtype=np.float32),
        )


def test_save_embedding_rejects_non_finite_values(
    setup_embedding_database,
):
    repository_path = setup_embedding_database["repository_path"]
    evidence_id = setup_embedding_database["evidence_id"]

    with pytest.raises(ValueError, match="non-finite"):
        embedding_store.save_embedding(
            repository_path,
            evidence_id,
            np.array([0.1, np.nan], dtype=np.float32),
        )


def test_delete_repository_embeddings(setup_embedding_database):
    repository_path = setup_embedding_database["repository_path"]
    evidence_id = setup_embedding_database["evidence_id"]

    embedding_store.save_embedding(
        repository_path,
        evidence_id,
        np.array([0.1, 0.2, 0.3], dtype=np.float32),
    )

    deleted_count = embedding_store.delete_repository_embeddings(
        repository_path,
    )

    assert deleted_count == 1

    result = embedding_store.get_embedding(
        repository_path,
        evidence_id,
    )

    assert result is None


def test_delete_embeddings_for_specific_model(
    setup_embedding_database,
):
    repository_path = setup_embedding_database["repository_path"]
    evidence_id = setup_embedding_database["evidence_id"]

    embedding_store.save_embedding(
        repository_path,
        evidence_id,
        np.array([0.1, 0.2], dtype=np.float32),
        model_name="model-a",
    )

    embedding_store.save_embedding(
        repository_path,
        evidence_id,
        np.array([0.3, 0.4], dtype=np.float32),
        model_name="model-b",
    )

    deleted_count = embedding_store.delete_repository_embeddings(
        repository_path,
        model_name="model-a",
    )

    assert deleted_count == 1

    assert embedding_store.get_embedding(
        repository_path,
        evidence_id,
        model_name="model-a",
    ) is None

    result = embedding_store.get_embedding(
        repository_path,
        evidence_id,
        model_name="model-b",
    )

    np.testing.assert_allclose(
        result,
        np.array([0.3, 0.4], dtype=np.float32),
    )


def test_deserialize_embedding_rejects_invalid_blob_size():
    with pytest.raises(ValueError, match="does not match dimensions"):
        embedding_store._deserialize_embedding(
            b"\x00\x01",
            dimensions=3,
        )


def test_deserialize_embedding_rejects_invalid_dimensions():
    with pytest.raises(ValueError, match="positive"):
        embedding_store._deserialize_embedding(
            b"",
            dimensions=0,
        )
