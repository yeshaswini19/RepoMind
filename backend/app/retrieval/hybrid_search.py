
from math import isfinite
from pathlib import Path
from typing import Any

from backend.app.retrieval import keyword_index
from backend.app.retrieval import semantic_search


DEFAULT_SEARCH_LIMIT = 10
DEFAULT_RRF_K = 60
DEFAULT_KEYWORD_WEIGHT = 1.0
DEFAULT_SEMANTIC_WEIGHT = 1.0


def _validate_weight(name: str, value: float) -> None:
    """Validate a non-negative finite retrieval weight."""

    if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
        or not isfinite(value)
        or value < 0
    ):
        raise ValueError(f"{name} must be a finite, non-negative number.")


def reciprocal_rank_fusion(
    keyword_results: list[dict[str, Any]],
    semantic_results: list[dict[str, Any]],
    k: int = DEFAULT_RRF_K,
    keyword_weight: float = DEFAULT_KEYWORD_WEIGHT,
    semantic_weight: float = DEFAULT_SEMANTIC_WEIGHT,
) -> list[dict[str, Any]]:
    """
    Combine keyword and semantic rankings using weighted RRF.

    Documents are identified and merged using evidence_id.
    Original retrieval scores, ranks, and fusion contributions
    are preserved.
    """

    if not isinstance(keyword_results, list):
        raise ValueError("Keyword results must be a list.")

    if not isinstance(semantic_results, list):
        raise ValueError("Semantic results must be a list.")

    if not isinstance(k, int) or isinstance(k, bool) or k <= 0:
        raise ValueError("RRF k must be a positive integer.")

    _validate_weight("Keyword weight", keyword_weight)
    _validate_weight("Semantic weight", semantic_weight)

    if keyword_weight == 0 and semantic_weight == 0:
        raise ValueError("At least one retrieval weight must be greater than zero.")

    fused_results: dict[str, dict[str, Any]] = {}

    retrieval_sources = (
        ("keyword", keyword_results),
        ("semantic", semantic_results),
    )

    for source_name, source_results in retrieval_sources:
        seen_ids = set()

        for rank, result in enumerate(source_results, start=1):
            if not isinstance(result, dict):
                raise ValueError("Every retrieval result must be a dictionary.")

            evidence_id = result.get("evidence_id")

            if not isinstance(evidence_id, str) or not evidence_id.strip():
                raise ValueError(
                    "Every retrieval result must have a valid evidence_id."
                )

            if evidence_id in seen_ids:
                raise ValueError(
                    f"Duplicate evidence_id in {source_name} results: "
                    f"{evidence_id}"
                )

            seen_ids.add(evidence_id)

            if evidence_id not in fused_results:
                fused_results[evidence_id] = {
                    key: value
                    for key, value in result.items()
                    if key not in ("relevance_score", "similarity_score")
                }

                fused_results[evidence_id]["keyword_rank"] = None
                fused_results[evidence_id]["semantic_rank"] = None
                fused_results[evidence_id]["keyword_score"] = None
                fused_results[evidence_id]["similarity_score"] = None
                fused_results[evidence_id]["keyword_contribution"] = 0.0
                fused_results[evidence_id]["semantic_contribution"] = 0.0
                fused_results[evidence_id]["rrf_score"] = 0.0

            fused = fused_results[evidence_id]

            if source_name == "keyword":
                fused["keyword_rank"] = rank
                fused["keyword_score"] = result.get("relevance_score")

                contribution = keyword_weight / (k + rank)
                fused["keyword_contribution"] = contribution

            else:
                fused["semantic_rank"] = rank
                fused["similarity_score"] = result.get("similarity_score")

                contribution = semantic_weight / (k + rank)
                fused["semantic_contribution"] = contribution

            fused["rrf_score"] += contribution

    results = list(fused_results.values())

    results.sort(
        key=lambda item: (
            -item["rrf_score"],
            item["evidence_id"],
        )
    )

    return results


def search_hybrid_index(
    repository_path: str | Path,
    query: str,
    limit: int = DEFAULT_SEARCH_LIMIT,
    keyword_limit: int | None = None,
    semantic_limit: int | None = None,
    model_name: str | None = None,
    rrf_k: int = DEFAULT_RRF_K,
    keyword_weight: float = DEFAULT_KEYWORD_WEIGHT,
    semantic_weight: float = DEFAULT_SEMANTIC_WEIGHT,
) -> list[dict[str, Any]]:
    """
    Retrieve evidence using keyword and semantic search,
    then combine their rankings using weighted RRF.
    """

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Search query cannot be empty.")

    if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
        raise ValueError("Limit must be a positive integer.")

    if keyword_limit is None:
        keyword_limit = limit

    if semantic_limit is None:
        semantic_limit = limit

    if (
        not isinstance(keyword_limit, int)
        or isinstance(keyword_limit, bool)
        or keyword_limit <= 0
    ):
        raise ValueError("Keyword limit must be a positive integer.")

    if (
        not isinstance(semantic_limit, int)
        or isinstance(semantic_limit, bool)
        or semantic_limit <= 0
    ):
        raise ValueError("Semantic limit must be a positive integer.")

    if not isinstance(rrf_k, int) or isinstance(rrf_k, bool) or rrf_k <= 0:
        raise ValueError("RRF k must be a positive integer.")

    if model_name is not None and (
        not isinstance(model_name, str) or not model_name.strip()
    ):
        raise ValueError("Model name cannot be empty.")

    _validate_weight("Keyword weight", keyword_weight)
    _validate_weight("Semantic weight", semantic_weight)

    if keyword_weight == 0 and semantic_weight == 0:
        raise ValueError("At least one retrieval weight must be greater than zero.")

    path = Path(repository_path).expanduser().resolve()

    if not path.exists() or not path.is_dir():
        raise ValueError(f"Repository directory does not exist: {path}")

    keyword_results = keyword_index.search_keyword_index(
        repository_path=path,
        query=query.strip(),
        limit=keyword_limit,
    )

    semantic_kwargs = {
        "repository_path": path,
        "query": query.strip(),
        "limit": semantic_limit,
    }

    if model_name is not None:
        semantic_kwargs["model_name"] = model_name

    semantic_results = semantic_search.search_semantic_index(
        **semantic_kwargs
    )

    fused_results = reciprocal_rank_fusion(
        keyword_results=keyword_results,
        semantic_results=semantic_results,
        k=rrf_k,
        keyword_weight=keyword_weight,
        semantic_weight=semantic_weight,
    )

    return fused_results[:limit]
