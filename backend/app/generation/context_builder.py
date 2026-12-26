from pathlib import Path
from typing import Any

from backend.app.processing.evidence import EvidenceRecord
from backend.app.processing.evidence_collector import (
    collect_repository_evidence,
)


RETRIEVAL_METADATA_FIELDS = (
    "keyword_rank",
    "semantic_rank",
    "keyword_score",
    "similarity_score",
    "relevance_score",
    "keyword_contribution",
    "semantic_contribution",
    "rrf_score",
)


def _validate_max_evidence(max_evidence: int) -> None:
    """Validate the maximum number of evidence records."""

    if (
        isinstance(max_evidence, bool)
        or not isinstance(max_evidence, int)
        or max_evidence <= 0
    ):
        raise ValueError("max_evidence must be a positive integer.")


def _extract_evidence_id(result: dict[str, Any]) -> str:
    """Extract and validate an evidence ID from a retrieval result."""

    evidence_id = result.get("evidence_id")

    if not isinstance(evidence_id, str) or not evidence_id.strip():
        raise ValueError(
            "Every retrieval result must contain a valid evidence_id."
        )

    return evidence_id


def _extract_retrieval_metadata(
    result: dict[str, Any],
) -> dict[str, Any]:
    """Keep retrieval scores separate from the original evidence."""

    return {
        field: result[field]
        for field in RETRIEVAL_METADATA_FIELDS
        if field in result
    }


def build_evidence_context(
    repository_path: str | Path,
    retrieval_results: list[dict[str, Any]],
    max_evidence: int = 10,
    include_github: bool = True,
) -> dict[str, Any]:
    """
    Build a structured, provenance-preserving context from retrieval results.

    Retrieval results determine relevance and ordering.
    Complete EvidenceRecords provide the original source content and metadata.

    Missing evidence IDs are reported rather than reconstructed.
    """

    _validate_max_evidence(max_evidence)

    if not isinstance(retrieval_results, list):
        raise TypeError("retrieval_results must be a list.")

    if not isinstance(include_github, bool):
        raise TypeError("include_github must be a boolean.")

    if not retrieval_results:
        return {
            "schema_version": "1.0",
            "evidence_count": 0,
            "evidence": [],
            "missing_evidence_ids": [],
            "truncated_count": 0,
        }

    # Validate retrieval results before collecting source evidence.
    validated_results: list[tuple[str, dict[str, Any]]] = []
    seen_ids: set[str] = set()

    for result in retrieval_results:
        if not isinstance(result, dict):
            raise TypeError(
                "Every retrieval result must be a dictionary."
            )

        evidence_id = _extract_evidence_id(result)

        if evidence_id in seen_ids:
            continue

        seen_ids.add(evidence_id)
        validated_results.append((evidence_id, result))

    # Rehydrate complete evidence records from the original storage.
    complete_evidence = collect_repository_evidence(
        repository_path=repository_path,
        limit_per_source=None,
        include_github=include_github,
    )

    evidence_by_id: dict[str, EvidenceRecord] = {
        record.evidence_id: record
        for record in complete_evidence
    }

    context_evidence: list[dict[str, Any]] = []
    missing_evidence_ids: list[str] = []
    truncated_count = 0

    # Preserve the ranking order returned by hybrid retrieval.
    for evidence_id, result in validated_results:
        record = evidence_by_id.get(evidence_id)

        if record is None:
            missing_evidence_ids.append(evidence_id)
            continue

        if len(context_evidence) >= max_evidence:
            truncated_count += 1
            continue

        context_evidence.append(
            {
                "evidence": record.model_dump(mode="json"),
                "retrieval": _extract_retrieval_metadata(result),
            }
        )

    return {
        "schema_version": "1.0",
        "evidence_count": len(context_evidence),
        "evidence": context_evidence,
        "missing_evidence_ids": missing_evidence_ids,
        "truncated_count": truncated_count,
    }