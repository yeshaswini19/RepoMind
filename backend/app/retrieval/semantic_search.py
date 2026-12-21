
from pathlib import Path

import numpy as np

from backend.app.retrieval import embedding_store
from backend.app.retrieval import keyword_index
from backend.app.retrieval import semantic_index
from backend.app.storage.database import get_connection


DEFAULT_SEARCH_LIMIT = 10


def search_semantic_index(
    repository_path: str | Path,
    query: str,
    limit: int = DEFAULT_SEARCH_LIMIT,
    model_name: str = embedding_store.DEFAULT_MODEL_NAME,
) -> list[dict]:
    """
    Search repository evidence using semantic similarity.

    Returns the most relevant evidence records with provenance
    and cosine similarity scores.
    """

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Query must be a non-empty string.")

    if (
        not isinstance(limit, int)
        or isinstance(limit, bool)
        or limit <= 0
    ):
        raise ValueError("Limit must be a positive integer.")

    if not isinstance(model_name, str) or not model_name.strip():
        raise ValueError("Model name cannot be empty.")

    path = Path(repository_path).expanduser().resolve()

    if not path.exists() or not path.is_dir():
        raise ValueError(f"Repository directory does not exist: {path}")

    # Ensure the required database tables exist.
    keyword_index.initialize_keyword_index()
    embedding_store.initialize_embedding_store()

    with get_connection() as connection:
        repository = connection.execute(
            """
            SELECT repository_id
            FROM repositories
            WHERE local_path = ?
            """,
            (str(path),),
        ).fetchone()

        if repository is None:
            raise ValueError(f"Repository is not registered: {path}")

        repository_id = repository["repository_id"]

        rows = connection.execute(
            """
            SELECT
                evidence.evidence_id,
                evidence.source_type,
                evidence.source_id,
                evidence.content,
                evidence.search_context,
                embeddings.dimensions,
                embeddings.embedding
            FROM evidence_embeddings AS embeddings
            JOIN evidence_fts AS evidence
                ON evidence.repository_id = embeddings.repository_id
                AND evidence.evidence_id = embeddings.evidence_id
            WHERE embeddings.repository_id = ?
                AND embeddings.model_name = ?
            """,
            (repository_id, model_name),
        ).fetchall()

    # No indexed embeddings: return an empty result.
    if not rows:
        return []

    query_embeddings = semantic_index.generate_embeddings(
        [query.strip()],
        model_name=model_name,
    )

    query_vector = np.asarray(
        query_embeddings[0],
        dtype=np.float32,
    )

    if query_vector.ndim != 1 or query_vector.size == 0:
        raise ValueError("Query embedding must be a non-empty vector.")

    if not np.isfinite(query_vector).all():
        raise ValueError("Query embedding contains invalid values.")

    query_norm = np.linalg.norm(query_vector)

    if query_norm == 0:
        raise ValueError("Query embedding cannot be a zero vector.")

    evidence_vectors = []
    evidence_records = []

    for row in rows:
        dimensions = row["dimensions"]
        embedding_blob = row["embedding"]

        expected_bytes = (
            dimensions * np.dtype(np.float32).itemsize
        )

        if len(embedding_blob) != expected_bytes:
            raise ValueError(
                f"Invalid stored embedding size for "
                f"{row['evidence_id']}."
            )

        vector = np.frombuffer(
            embedding_blob,
            dtype=np.float32,
        ).copy()

        if vector.size != query_vector.size:
            raise ValueError(
                "Embedding dimension mismatch. "
                "Ensure query and stored embeddings use "
                "the same model."
            )

        if not np.isfinite(vector).all():
            raise ValueError(
                f"Stored embedding contains invalid values: "
                f"{row['evidence_id']}"
            )

        evidence_vectors.append(vector)
        evidence_records.append(row)

    matrix = np.vstack(evidence_vectors)
    vector_norms = np.linalg.norm(matrix, axis=1)

    valid_vectors = vector_norms > 0
    similarities = np.zeros(len(matrix), dtype=np.float32)

    similarities[valid_vectors] = (
        matrix[valid_vectors] @ query_vector
    ) / (
        vector_norms[valid_vectors] * query_norm
    )

    results = []

    for row, score in zip(evidence_records, similarities):
        if not np.isfinite(score):
            continue

        results.append(
            {
                "evidence_id": row["evidence_id"],
                "source_type": row["source_type"],
                "source_id": row["source_id"],
                "content": row["content"],
                "search_context": row["search_context"],
                "similarity_score": float(score),
            }
        )

    results.sort(
        key=lambda item: (
            -item["similarity_score"],
            item["evidence_id"],
        )
    )

    return results[:limit]
