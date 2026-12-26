
import pytest

from backend.app.retrieval import evaluation


def make_results(*evidence_ids):
    return [
        {"evidence_id": evidence_id}
        for evidence_id in evidence_ids
    ]


def test_recall_at_k():
    results = make_results("A", "B", "C", "D")
    relevant = {"A", "C", "E"}

    score = evaluation.recall_at_k(results, relevant, k=3)

    assert score == pytest.approx(2 / 3)


def test_precision_at_k():
    results = make_results("A", "B", "C", "D")
    relevant = {"A", "C", "E"}

    score = evaluation.precision_at_k(results, relevant, k=5)

    assert score == pytest.approx(2 / 5)


def test_precision_at_k_counts_missing_positions_as_irrelevant():
    results = make_results("A")
    relevant = {"A"}

    score = evaluation.precision_at_k(results, relevant, k=5)

    assert score == pytest.approx(1 / 5)


def test_recall_at_k_returns_zero_when_no_relevant_result_is_found():
    results = make_results("A", "B")
    relevant = {"C", "D"}

    score = evaluation.recall_at_k(results, relevant, k=2)

    assert score == 0.0


def test_mrr_returns_reciprocal_of_first_relevant_rank():
    results = make_results("A", "B", "C", "D")
    relevant = {"C", "D"}

    score = evaluation.mean_reciprocal_rank(results, relevant)

    assert score == pytest.approx(1 / 3)


def test_mrr_returns_zero_when_no_relevant_result_is_found():
    results = make_results("A", "B")
    relevant = {"C"}

    score = evaluation.mean_reciprocal_rank(results, relevant)

    assert score == 0.0


def test_evaluate_retrieval_returns_all_metrics():
    results = make_results("A", "B", "C", "D")
    relevant = {"B", "C", "E"}

    metrics = evaluation.evaluate_retrieval(
        results,
        relevant,
        k=3,
    )

    assert metrics["recall@3"] == pytest.approx(2 / 3)
    assert metrics["precision@3"] == pytest.approx(2 / 3)
    assert metrics["mrr"] == pytest.approx(1 / 2)


@pytest.mark.parametrize("k", [0, -1, True, 1.5])
def test_recall_rejects_invalid_k(k):
    with pytest.raises(ValueError, match="positive integer"):
        evaluation.recall_at_k(make_results("A"), {"A"}, k)


@pytest.mark.parametrize("k", [0, -1, True, 1.5])
def test_precision_rejects_invalid_k(k):
    with pytest.raises(ValueError, match="positive integer"):
        evaluation.precision_at_k(make_results("A"), {"A"}, k)


def test_recall_rejects_empty_relevant_ids():
    with pytest.raises(ValueError, match="At least one"):
        evaluation.recall_at_k(make_results("A"), set())


def test_precision_rejects_empty_relevant_ids():
    with pytest.raises(ValueError, match="At least one"):
        evaluation.precision_at_k(make_results("A"), set())


def test_mrr_rejects_empty_relevant_ids():
    with pytest.raises(ValueError, match="At least one"):
        evaluation.mean_reciprocal_rank(make_results("A"), set())


def test_evaluation_rejects_invalid_results():
    with pytest.raises(ValueError, match="dictionary"):
        evaluation.recall_at_k(["A"], {"A"})


def test_evaluation_rejects_missing_evidence_id():
    with pytest.raises(ValueError, match="evidence_id"):
        evaluation.recall_at_k([{"content": "test"}], {"A"})


def test_evaluation_rejects_invalid_relevant_ids():
    with pytest.raises(ValueError, match="non-empty strings"):
        evaluation.recall_at_k(make_results("A"), {""})


def test_recall_does_not_count_duplicate_results_twice():
    results = make_results("A", "A", "B")
    relevant = {"A", "B"}

    score = evaluation.recall_at_k(results, relevant, k=3)

    assert score == 1.0
