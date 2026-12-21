
import sqlite3
from pathlib import Path
from typing import Any

import numpy as np

from backend.app.storage.database import get_connection


DEFAULT_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_DIMENSIONS = 384


def initialize_embedding_store() -> None:
    """Create the embedding storage table if it does not exist."""

    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS evidence_embeddings (
                repository_id INTEGER NOT NULL,
                evidence_id TEXT NOT NULL,
                model_name TEXT NOT NULL,
                dimensions INTEGER NOT NULL,
                embedding BLOB NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                PRIMARY KEY (
                    repository_id,
                    evidence_id,
                    model_name
                ),

                FOREIGN KEY (repository_id)
                    REFERENCES repositories(repository_id)
                    ON DELETE CASCADE,

                CHECK (dimensions > 0)
            )
            """
        )


def _get_repository_id(
    repository_path: str | Path,
) -> int:
    """Resolve a registered repository to its database ID."""

    path = Path(repository_path).expanduser().resolve()

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT repository_id
            FROM repositories
            WHERE local_path = ?
            """,
            (str(path),),
        ).fetchone()

    if row is None:
        raise ValueError(
            f"Repository is not registered: {path}"
        )

    return row["repository_id"]


def _serialize_embedding(
    embedding: np.ndarray,
) -> tuple[bytes, int]:
    """Convert an embedding into a compact float32 BLOB."""

    vector = np.asarray(embedding, dtype=np.float32)

    if vector.ndim != 1:
        raise ValueError(
            "Embedding must be a one-dimensional vector."
        )

    if vector.size == 0:
        raise ValueError("Embedding cannot be empty.")

    if not np.isfinite(vector).all():
        raise ValueError(
            "Embedding contains non-finite values."
        )

    return vector.tobytes(), int(vector.size)


def _deserialize_embedding(
    embedding_blob: bytes,
    dimensions: int,
) -> np.ndarray:
    """Convert a stored BLOB back into a NumPy vector."""

    if dimensions <= 0:
        raise ValueError("Dimensions must be positive.")

    expected_bytes = dimensions * np.dtype(np.float32).itemsize

    if len(embedding_blob) != expected_bytes:
        raise ValueError(
            "Stored embedding size does not match dimensions."
        )

    return np.frombuffer(
        embedding_blob,
        dtype=np.float32,
    ).copy()


def save_embedding(
    repository_path: str | Path,
    evidence_id: str,
    embedding: np.ndarray,
    model_name: str = DEFAULT_MODEL_NAME,
) -> None:
    """Save or update an evidence embedding."""

    if not isinstance(evidence_id, str) or not evidence_id.strip():
        raise ValueError("Evidence ID cannot be empty.")

    if not isinstance(model_name, str) or not model_name.strip():
        raise ValueError("Model name cannot be empty.")

    repository_id = _get_repository_id(repository_path)
    embedding_blob, dimensions = _serialize_embedding(embedding)

    initialize_embedding_store()

    with get_connection() as connection:
        evidence_exists = connection.execute(
            """
            SELECT 1
            FROM evidence_fts
            WHERE repository_id = ?
              AND evidence_id = ?
            LIMIT 1
            """,
            (repository_id, evidence_id),
        ).fetchone()

        if evidence_exists is None:
            raise ValueError(
                f"Evidence does not exist in keyword index: {evidence_id}"
            )

        connection.execute(
            """
            INSERT INTO evidence_embeddings (
                repository_id,
                evidence_id,
                model_name,
                dimensions,
                embedding
            )
            VALUES (?, ?, ?, ?, ?)

            ON CONFLICT (
                repository_id,
                evidence_id,
                model_name
            )
            DO UPDATE SET
                dimensions = excluded.dimensions,
                embedding = excluded.embedding,
                created_at = CURRENT_TIMESTAMP
            """,
            (
                repository_id,
                evidence_id,
                model_name,
                dimensions,
                sqlite3.Binary(embedding_blob),
            ),
        )


def get_embedding(
    repository_path: str | Path,
    evidence_id: str,
    model_name: str = DEFAULT_MODEL_NAME,
) -> np.ndarray | None:
    """Retrieve an evidence embedding by its identity."""

    if not isinstance(evidence_id, str) or not evidence_id.strip():
        raise ValueError("Evidence ID cannot be empty.")

    repository_id = _get_repository_id(repository_path)

    initialize_embedding_store()

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT dimensions, embedding
            FROM evidence_embeddings
            WHERE repository_id = ?
              AND evidence_id = ?
              AND model_name = ?
            """,
            (repository_id, evidence_id, model_name),
        ).fetchone()

    if row is None:
        return None

    return _deserialize_embedding(
        row["embedding"],
        row["dimensions"],
    )


def delete_repository_embeddings(
    repository_path: str | Path,
    model_name: str | None = None,
) -> int:
    """Delete embeddings for one repository.

    If model_name is supplied, only that model's embeddings
    are deleted. Returns the number of deleted records.
    """

    repository_id = _get_repository_id(repository_path)

    initialize_embedding_store()

    with get_connection() as connection:
        if model_name is None:
            cursor = connection.execute(
                """
                DELETE FROM evidence_embeddings
                WHERE repository_id = ?
                """,
                (repository_id,),
            )
        else:
            cursor = connection.execute(
                """
                DELETE FROM evidence_embeddings
                WHERE repository_id = ?
                  AND model_name = ?
                """,
                (repository_id, model_name),
            )

        return cursor.rowcount
