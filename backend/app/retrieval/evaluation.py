
from typing import Any


def _validate_k(k: int) -> None:
    if (
        not isinstance(k, int)
        or isinstance(k, bool)
        or k <= 0
    ):
        raise ValueError("k must be a positive integer.")


def _extract_evidence_ids(
    results: list[dict[str, Any]],
) -> list[str]:
    if not isinstance(results, list):
        raise ValueError("Results must be a list.")

    evidence_ids = []

    for result in results:
        if not isinstance(result, dict):
            raise ValueError("Every result must be a dictionary.")

        evidence_id = result.get("evidence_id")

        if not isinstance(evidence_id, str) or not evidence_id.strip():
            raise ValueError(
                "Every result must contain a valid evidence_id."
            )

        evidence_ids.append(evidence_id)

    return evidence_ids


def _validate_relevant_ids(
    relevant_evidence_ids: set[str],
) -> set[str]:
    if not isinstance(relevant_evidence_ids, (set, list, tuple)):
        raise ValueError(
            "Relevant evidence IDs must be a set, list, or tuple."
        )

    relevant_ids = set(relevant_evidence_ids)

    if not relevant_ids:
        raise ValueError(
            "At least one relevant evidence ID is required."
        )

    if any(
        not isinstance(evidence_id, str) or not evidence_id.strip()
        for evidence_id in relevant_ids
    ):
        raise ValueError(
            "Relevant evidence IDs must be non-empty strings."
        )

    return relevant_ids


def recall_at_k(
    results: list[dict[str, Any]],
    relevant_evidence_ids: set[str],
    k: int = 5,
) -> float:
    """
    Calculate Recall@k.

    Measures the fraction of all known relevant evidence
    retrieved within the first k results.
    """

    _validate_k(k)
    relevant_ids = _validate_relevant_ids(relevant_evidence_ids)
    retrieved_ids = _extract_evidence_ids(results)[:k]

    retrieved_relevant = set(retrieved_ids) & relevant_ids

    return len(retrieved_relevant) / len(relevant_ids)


def precision_at_k(
    results: list[dict[str, Any]],
    relevant_evidence_ids: set[str],
    k: int = 5,
) -> float:
    """
    Calculate Precision@k.

    Measures the fraction of the first k result positions
    containing relevant evidence.

    Missing result positions count as non-relevant.
    """

    _validate_k(k)
    relevant_ids = _validate_relevant_ids(relevant_evidence_ids)
    retrieved_ids = _extract_evidence_ids(results)[:k]

    relevant_count = sum(
        evidence_id in relevant_ids
        for evidence_id in retrieved_ids
    )

    return relevant_count / k


def mean_reciprocal_rank(
    results: list[dict[str, Any]],
    relevant_evidence_ids: set[str],
) -> float:
    """
    Calculate Reciprocal Rank for one query.

    Returns the reciprocal of the rank of the first
    relevant retrieved result, or zero if none is found.
    """

    relevant_ids = _validate_relevant_ids(relevant_evidence_ids)
    retrieved_ids = _extract_evidence_ids(results)

    for rank, evidence_id in enumerate(retrieved_ids, start=1):
        if evidence_id in relevant_ids:
            return 1.0 / rank

    return 0.0


def evaluate_retrieval(
    results: list[dict[str, Any]],
    relevant_evidence_ids: set[str],
    k: int = 5,
) -> dict[str, float]:
    """
    Calculate retrieval quality metrics for one query.
    """

    _validate_k(k)
    relevant_ids = _validate_relevant_ids(relevant_evidence_ids)

    return {
        f"recall@{k}": recall_at_k(
            results,
            relevant_ids,
            k,
        ),
        f"precision@{k}": precision_at_k(
            results,
            relevant_ids,
            k,
        ),
        "mrr": mean_reciprocal_rank(
            results,
            relevant_ids,
        ),
    }
