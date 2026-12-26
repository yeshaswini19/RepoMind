
import pytest

from backend.app.retrieval import hybrid_search


def make_result(evidence_id, source_id=None, **extra):
    return {
        "evidence_id": evidence_id,
        "source_type": "git_commit",
        "source_id": source_id or evidence_id,
        "content": f"Evidence content for {evidence_id}",
        "search_context": "test context",
        **extra,
    }


def test_rrf_combines_keyword_and_semantic_results():
    keyword_results = [
        make_result("A", relevance_score=-2.0),
        make_result("B", relevance_score=-1.0),
    ]

    semantic_results = [
        make_result("B", similarity_score=0.95),
        make_result("A", similarity_score=0.80),
    ]

    results = hybrid_search.reciprocal_rank_fusion(
        keyword_results,
        semantic_results,
    )

    assert len(results) == 2

    assert results[0]["evidence_id"] == "A"
    assert results[1]["evidence_id"] == "B"

    assert results[0]["keyword_rank"] == 1
    assert results[0]["semantic_rank"] == 2
    assert results[1]["keyword_rank"] == 2
    assert results[1]["semantic_rank"] == 1

    assert results[0]["keyword_score"] == -2.0
    assert results[1]["similarity_score"] == 0.95

    assert results[0]["rrf_score"] == pytest.approx(
        results[1]["rrf_score"]
    )


def test_rrf_calculates_scores_correctly():
    keyword_results = [
        make_result("A", relevance_score=-2.0),
    ]

    semantic_results = [
        make_result("A", similarity_score=0.9),
    ]

    results = hybrid_search.reciprocal_rank_fusion(
        keyword_results,
        semantic_results,
        k=60,
    )

    expected_score = (1 / 61) + (1 / 61)

    assert results[0]["rrf_score"] == pytest.approx(expected_score)


def test_rrf_preserves_evidence_provenance():
    keyword_results = [
        {
            "evidence_id": "ev_123",
            "source_type": "github_pull_request",
            "source_id": "PR-42",
            "content": "Added authentication",
            "search_context": "PR #42",
            "relevance_score": -1.5,
        }
    ]

    results = hybrid_search.reciprocal_rank_fusion(
        keyword_results,
        [],
    )

    assert results[0]["evidence_id"] == "ev_123"
    assert results[0]["source_type"] == "github_pull_request"
    assert results[0]["source_id"] == "PR-42"
    assert results[0]["content"] == "Added authentication"


def test_rrf_keeps_keyword_only_results():
    keyword_results = [
        make_result("A", relevance_score=-2.0),
    ]

    results = hybrid_search.reciprocal_rank_fusion(
        keyword_results,
        [],
    )

    assert len(results) == 1
    assert results[0]["evidence_id"] == "A"
    assert results[0]["keyword_rank"] == 1
    assert results[0]["semantic_rank"] is None
    assert results[0]["similarity_score"] is None


def test_rrf_keeps_semantic_only_results():
    semantic_results = [
        make_result("A", similarity_score=0.9),
    ]

    results = hybrid_search.reciprocal_rank_fusion(
        [],
        semantic_results,
    )

    assert len(results) == 1
    assert results[0]["evidence_id"] == "A"
    assert results[0]["semantic_rank"] == 1
    assert results[0]["keyword_rank"] is None
    assert results[0]["keyword_score"] is None


def test_rrf_rejects_duplicate_keyword_evidence_ids():
    results = [
        make_result("A"),
        make_result("A"),
    ]

    with pytest.raises(ValueError, match="Duplicate evidence_id"):
        hybrid_search.reciprocal_rank_fusion(results, [])


def test_rrf_rejects_duplicate_semantic_evidence_ids():
    results = [
        make_result("A"),
        make_result("A"),
    ]

    with pytest.raises(ValueError, match="Duplicate evidence_id"):
        hybrid_search.reciprocal_rank_fusion([], results)


@pytest.mark.parametrize(
    "keyword_results, semantic_results",
    [
        (None, []),
        ([], None),
        ("invalid", []),
        ([], "invalid"),
    ],
)
def test_rrf_rejects_non_list_results(
    keyword_results,
    semantic_results,
):
    with pytest.raises(ValueError):
        hybrid_search.reciprocal_rank_fusion(
            keyword_results,
            semantic_results,
        )


def test_rrf_rejects_invalid_result():
    with pytest.raises(ValueError, match="dictionary"):
        hybrid_search.reciprocal_rank_fusion(
            ["invalid"],
            [],
        )


def test_rrf_rejects_missing_evidence_id():
    with pytest.raises(ValueError, match="valid evidence_id"):
        hybrid_search.reciprocal_rank_fusion(
            [{"content": "Missing ID"}],
            [],
        )


@pytest.mark.parametrize("k", [0, -1, True, 1.5])
def test_rrf_rejects_invalid_k(k):
    with pytest.raises(ValueError, match="positive integer"):
        hybrid_search.reciprocal_rank_fusion(
            [],
            [],
            k=k,
        )


# Weighted RRF tests


def test_weighted_rrf_equal_weights_match_standard_rrf():
    keyword_results = [make_result("A")]
    semantic_results = [make_result("A")]

    standard = hybrid_search.reciprocal_rank_fusion(
        keyword_results,
        semantic_results,
        k=60,
    )

    weighted = hybrid_search.reciprocal_rank_fusion(
        keyword_results,
        semantic_results,
        k=60,
        keyword_weight=1.0,
        semantic_weight=1.0,
    )

    assert weighted[0]["rrf_score"] == pytest.approx(
        standard[0]["rrf_score"]
    )


def test_weighted_rrf_applies_keyword_weight_correctly():
    keyword_results = [make_result("A")]
    semantic_results = [make_result("A")]

    results = hybrid_search.reciprocal_rank_fusion(
        keyword_results,
        semantic_results,
        k=60,
        keyword_weight=2.0,
        semantic_weight=1.0,
    )

    expected_keyword = 2.0 / 61
    expected_semantic = 1.0 / 61

    assert results[0]["keyword_contribution"] == pytest.approx(
        expected_keyword
    )

    assert results[0]["semantic_contribution"] == pytest.approx(
        expected_semantic
    )

    assert results[0]["rrf_score"] == pytest.approx(
        expected_keyword + expected_semantic
    )


def test_weighted_rrf_applies_semantic_weight_correctly():
    keyword_results = [make_result("A")]
    semantic_results = [make_result("A")]

    results = hybrid_search.reciprocal_rank_fusion(
        keyword_results,
        semantic_results,
        k=60,
        keyword_weight=1.0,
        semantic_weight=2.0,
    )

    assert results[0]["keyword_contribution"] == pytest.approx(
        1.0 / 61
    )

    assert results[0]["semantic_contribution"] == pytest.approx(
        2.0 / 61
    )

    assert results[0]["rrf_score"] == pytest.approx(
        3.0 / 61
    )


def test_weighted_rrf_zero_keyword_weight_disables_keyword_contribution():
    results = hybrid_search.reciprocal_rank_fusion(
        [make_result("A")],
        [make_result("A")],
        keyword_weight=0.0,
        semantic_weight=1.0,
    )

    assert results[0]["keyword_contribution"] == 0.0
    assert results[0]["semantic_contribution"] == pytest.approx(1 / 61)
    assert results[0]["rrf_score"] == pytest.approx(1 / 61)


def test_weighted_rrf_zero_semantic_weight_disables_semantic_contribution():
    results = hybrid_search.reciprocal_rank_fusion(
        [make_result("A")],
        [make_result("A")],
        keyword_weight=1.0,
        semantic_weight=0.0,
    )

    assert results[0]["keyword_contribution"] == pytest.approx(1 / 61)
    assert results[0]["semantic_contribution"] == 0.0
    assert results[0]["rrf_score"] == pytest.approx(1 / 61)


@pytest.mark.parametrize(
    "weight",
    [-1.0, float("inf"), float("-inf"), float("nan"), True, "invalid"],
)
def test_rrf_rejects_invalid_keyword_weight(weight):
    with pytest.raises(ValueError, match="Keyword weight"):
        hybrid_search.reciprocal_rank_fusion(
            [],
            [],
            keyword_weight=weight,
        )


@pytest.mark.parametrize(
    "weight",
    [-1.0, float("inf"), float("-inf"), float("nan"), True, "invalid"],
)
def test_rrf_rejects_invalid_semantic_weight(weight):
    with pytest.raises(ValueError, match="Semantic weight"):
        hybrid_search.reciprocal_rank_fusion(
            [],
            [],
            semantic_weight=weight,
        )


def test_rrf_rejects_both_weights_zero():
    with pytest.raises(ValueError, match="At least one retrieval weight"):
        hybrid_search.reciprocal_rank_fusion(
            [],
            [],
            keyword_weight=0.0,
            semantic_weight=0.0,
        )


def test_weighted_rrf_preserves_original_scores():
    results = hybrid_search.reciprocal_rank_fusion(
        [make_result("A", relevance_score=-2.0)],
        [make_result("A", similarity_score=0.95)],
        keyword_weight=1.5,
        semantic_weight=2.0,
    )

    assert results[0]["keyword_score"] == -2.0
    assert results[0]["similarity_score"] == 0.95


# Hybrid search integration tests


def test_hybrid_search_combines_both_retrievers(
    tmp_path,
    monkeypatch,
):
    repository_path = tmp_path / "repository"
    repository_path.mkdir()

    keyword_results = [
        make_result("A", relevance_score=-2.0),
        make_result("B", relevance_score=-1.0),
    ]

    semantic_results = [
        make_result("B", similarity_score=0.95),
        make_result("C", similarity_score=0.85),
    ]

    calls = {}

    def fake_keyword_search(**kwargs):
        calls["keyword"] = kwargs
        return keyword_results

    def fake_semantic_search(**kwargs):
        calls["semantic"] = kwargs
        return semantic_results

    monkeypatch.setattr(
        hybrid_search.keyword_index,
        "search_keyword_index",
        fake_keyword_search,
    )

    monkeypatch.setattr(
        hybrid_search.semantic_search,
        "search_semantic_index",
        fake_semantic_search,
    )

    results = hybrid_search.search_hybrid_index(
        repository_path,
        "authentication changes",
        limit=5,
        keyword_limit=10,
        semantic_limit=10,
        rrf_k=60,
    )

    assert len(results) == 3
    assert results[0]["evidence_id"] == "B"

    assert calls["keyword"]["query"] == "authentication changes"
    assert calls["keyword"]["limit"] == 10

    assert calls["semantic"]["query"] == "authentication changes"
    assert calls["semantic"]["limit"] == 10


def test_hybrid_search_forwards_model_name(
    tmp_path,
    monkeypatch,
):
    repository_path = tmp_path / "repository"
    repository_path.mkdir()

    monkeypatch.setattr(
        hybrid_search.keyword_index,
        "search_keyword_index",
        lambda **kwargs: [],
    )

    captured = {}

    def fake_semantic_search(**kwargs):
        captured.update(kwargs)
        return []

    monkeypatch.setattr(
        hybrid_search.semantic_search,
        "search_semantic_index",
        fake_semantic_search,
    )

    hybrid_search.search_hybrid_index(
        repository_path,
        "authentication",
        model_name="test-model",
    )

    assert captured["model_name"] == "test-model"


def test_hybrid_search_forwards_weights(
    tmp_path,
    monkeypatch,
):
    repository_path = tmp_path / "repository"
    repository_path.mkdir()

    monkeypatch.setattr(
        hybrid_search.keyword_index,
        "search_keyword_index",
        lambda **kwargs: [],
    )

    monkeypatch.setattr(
        hybrid_search.semantic_search,
        "search_semantic_index",
        lambda **kwargs: [],
    )

    results = hybrid_search.search_hybrid_index(
        repository_path,
        "authentication",
        keyword_weight=1.5,
        semantic_weight=2.0,
    )

    assert results == []


def test_hybrid_search_returns_empty_when_both_retrievers_return_empty(
    tmp_path,
    monkeypatch,
):
    repository_path = tmp_path / "repository"
    repository_path.mkdir()

    monkeypatch.setattr(
        hybrid_search.keyword_index,
        "search_keyword_index",
        lambda **kwargs: [],
    )

    monkeypatch.setattr(
        hybrid_search.semantic_search,
        "search_semantic_index",
        lambda **kwargs: [],
    )

    results = hybrid_search.search_hybrid_index(
        repository_path,
        "authentication",
    )

    assert results == []


@pytest.mark.parametrize("limit", [0, -1, True, 1.5])
def test_hybrid_search_rejects_invalid_limit(
    tmp_path,
    limit,
):
    repository_path = tmp_path / "repository"
    repository_path.mkdir()

    with pytest.raises(ValueError, match="positive integer"):
        hybrid_search.search_hybrid_index(
            repository_path,
            "authentication",
            limit=limit,
        )


def test_hybrid_search_rejects_empty_query(tmp_path):
    repository_path = tmp_path / "repository"
    repository_path.mkdir()

    with pytest.raises(ValueError, match="cannot be empty"):
        hybrid_search.search_hybrid_index(
            repository_path,
            " ",
        )


def test_hybrid_search_rejects_missing_repository(tmp_path):
    with pytest.raises(ValueError, match="does not exist"):
        hybrid_search.search_hybrid_index(
            tmp_path / "missing",
            "authentication",
        )


def test_hybrid_search_rejects_invalid_model_name(tmp_path):
    repository_path = tmp_path / "repository"
    repository_path.mkdir()

    with pytest.raises(ValueError, match="Model name cannot be empty"):
        hybrid_search.search_hybrid_index(
            repository_path,
            "authentication",
            model_name=" ",
        )


@pytest.mark.parametrize(
    "keyword_weight, semantic_weight",
    [
        (-1.0, 1.0),
        (1.0, -1.0),
        (float("inf"), 1.0),
        (1.0, float("nan")),
        (True, 1.0),
        (0.0, 0.0),
    ],
)
def test_hybrid_search_rejects_invalid_weights(
    tmp_path,
    keyword_weight,
    semantic_weight,
):
    repository_path = tmp_path / "repository"
    repository_path.mkdir()

    with pytest.raises(ValueError):
        hybrid_search.search_hybrid_index(
            repository_path,
            "authentication",
            keyword_weight=keyword_weight,
            semantic_weight=semantic_weight,
        )
