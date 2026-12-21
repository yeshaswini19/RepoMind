
from functools import lru_cache
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

from backend.app.processing.evidence_collector import (
    collect_repository_evidence,
)
from backend.app.retrieval import embedding_store
from backend.app.retrieval import keyword_index


DEFAULT_BATCH_SIZE = 32


@lru_cache(maxsize=2)
def load_embedding_model(
    model_name: str = embedding_store.DEFAULT_MODEL_NAME,
) -> SentenceTransformer:
    """Load and cache a sentence-transformer model."""

    return SentenceTransformer(model_name)


def generate_embeddings(
    texts: list[str],
    model_name: str = embedding_store.DEFAULT_MODEL_NAME,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> np.ndarray:
    """Generate normalized embeddings for a batch of texts."""

    if not isinstance(texts, list) or not texts:
        raise ValueError("Texts must be a non-empty list.")

    if any(not isinstance(text, str) or not text.strip() for text in texts):
        raise ValueError("Every text must be a non-empty string.")

    if not isinstance(batch_size, int) or batch_size <= 0:
        raise ValueError("Batch size must be a positive integer.")

    model = load_embedding_model(model_name)

    embeddings = model.encode(
        texts,
        batch_size=batch_size,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )

    return np.asarray(embeddings, dtype=np.float32)


def index_repository_embeddings(
    repository_path: str | Path,
    model_name: str = embedding_store.DEFAULT_MODEL_NAME,
    batch_size: int = DEFAULT_BATCH_SIZE,
    include_github: bool = True,
    force_rebuild: bool = False,
) -> dict[str, int]:
    """Generate and persist embeddings for repository evidence."""

    repository_path = Path(repository_path).expanduser().resolve()

    if not repository_path.exists() or not repository_path.is_dir():
        raise ValueError(
            f"Repository directory does not exist: {repository_path}"
        )

    if not isinstance(batch_size, int) or batch_size <= 0:
        raise ValueError("Batch size must be a positive integer.")

    if not isinstance(model_name, str) or not model_name.strip():
        raise ValueError("Model name cannot be empty.")

    # Ensure evidence is available in the keyword index.
    keyword_index.rebuild_keyword_index(
        repository_path,
        include_github=include_github,
    )

    # Collect the same normalized evidence records.
    evidence_records = collect_repository_evidence(
        repository_path,
        include_github=include_github,
    )

    if not evidence_records:
        embedding_store.initialize_embedding_store()

        return {
            "total_evidence": 0,
            "generated": 0,
            "skipped": 0,
        }

    records_to_embed = []
    skipped = 0

    for record in evidence_records:
        existing = embedding_store.get_embedding(
            repository_path,
            record.evidence_id,
            model_name=model_name,
        )

        if existing is not None and not force_rebuild:
            skipped += 1
            continue

        records_to_embed.append(record)

    if not records_to_embed:
        return {
            "total_evidence": len(evidence_records),
            "generated": 0,
            "skipped": skipped,
        }

    texts = [record.content for record in records_to_embed]

    vectors = generate_embeddings(
        texts,
        model_name=model_name,
        batch_size=batch_size,
    )

    if len(vectors) != len(records_to_embed):
        raise RuntimeError(
            "Generated embedding count does not match evidence count."
        )

    generated = 0

    for record, vector in zip(records_to_embed, vectors):
        embedding_store.save_embedding(
            repository_path,
            record.evidence_id,
            vector,
            model_name=model_name,
        )
        generated += 1

    return {
        "total_evidence": len(evidence_records),
        "generated": generated,
        "skipped": skipped,
    }
