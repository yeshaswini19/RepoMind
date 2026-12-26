
import pytest

from backend.app.generation import context_builder
from backend.app.processing.evidence import EvidenceRecord


@pytest.fixture
def evidence_records():
    """Create realistic evidence records for testing."""

    repository = "C:/Users/tyesh/RepoMind"

    return [
        EvidenceRecord.from_source(
            repository=repository,
            source_type="git_commit",
            source_id="commit-001",
            content="Implemented Git commit ingestion.",
            created_at="2026-01-01T10:00:00",
            metadata={
                "author_name": "Developer A",
                "commit_message": "feat: implement Git ingestion",
            },
        ),
        EvidenceRecord.from_source(
            repository=repository,
            source_type="git_file_change",
            source_id="commit-001:added::backend/app/ingestion.py",
            content="File added at backend/app/ingestion.py.",
            created_at="2026-01-02T10:00:00",
            metadata={
                "change_type": "added",
                "new_path": "backend/app/ingestion.py",
            },
        ),
        EvidenceRecord.from_source(
            repository=repository,
            source_type="github_pull_request",
            source_id="pr-101",
            content="Added GitHub integration.",
            created_at="2026-01-03T10:00:00",
            metadata={
                "pr_number": 101,
                "state": "merged",
            },
        ),
    ]


def retrieval_result(record, **extra):
    """Build a retrieval result for an evidence record."""

    result = {
        "evidence_id": record.evidence_id,
        "source_type": record.source_type,
        "source_id": record.source_id,
        "content": record.content,
    }

    result.update(extra)
    return result


def mock_collector(monkeypatch, records):
    """Replace evidence collection with controlled test records."""

    monkeypatch.setattr(
        context_builder,
        "collect_repository_evidence",
        lambda **kwargs: records,
    )


def test_build_context_preserves_complete_evidence(
    monkeypatch,
    evidence_records,
):
    mock_collector(monkeypatch, evidence_records)

    record = evidence_records[0]

    result = context_builder.build_evidence_context(
        repository_path="C:/Users/tyesh/RepoMind",
        retrieval_results=[retrieval_result(record)],
    )

    assert result["evidence_count"] == 1

    actual = result["evidence"][0]["evidence"]

    assert actual["evidence_id"] == record.evidence_id
    assert actual["repository"] == record.repository
    assert actual["source_type"] == record.source_type
    assert actual["source_id"] == record.source_id
    assert actual["content"] == record.content
    assert actual["created_at"] == record.created_at
    assert actual["metadata"] == record.metadata


def test_context_preserves_retrieval_order(
    monkeypatch,
    evidence_records,
):
    mock_collector(monkeypatch, evidence_records)

    retrieval_results = [
        retrieval_result(evidence_records[2]),
        retrieval_result(evidence_records[0]),
        retrieval_result(evidence_records[1]),
    ]

    result = context_builder.build_evidence_context(
        repository_path="C:/Users/tyesh/RepoMind",
        retrieval_results=retrieval_results,
    )

    actual_ids = [
        item["evidence"]["evidence_id"]
        for item in result["evidence"]
    ]

    expected_ids = [
        evidence_records[2].evidence_id,
        evidence_records[0].evidence_id,
        evidence_records[1].evidence_id,
    ]

    assert actual_ids == expected_ids


def test_context_preserves_retrieval_metadata(
    monkeypatch,
    evidence_records,
):
    mock_collector(monkeypatch, evidence_records)

    record = evidence_records[0]

    result = context_builder.build_evidence_context(
        repository_path="C:/Users/tyesh/RepoMind",
        retrieval_results=[
            retrieval_result(
                record,
                keyword_rank=1,
                semantic_rank=2,
                keyword_score=-4.5,
                similarity_score=0.91,
                keyword_contribution=0.0164,
                semantic_contribution=0.0161,
                rrf_score=0.0325,
                unrelated_field="ignored",
            )
        ],
    )

    item = result["evidence"][0]

    assert item["retrieval"] == {
        "keyword_rank": 1,
        "semantic_rank": 2,
        "keyword_score": -4.5,
        "similarity_score": 0.91,
        "keyword_contribution": 0.0164,
        "semantic_contribution": 0.0161,
        "rrf_score": 0.0325,
    }

    assert "unrelated_field" not in item["retrieval"]

    assert item["evidence"]["metadata"] == record.metadata


def test_context_reports_missing_evidence_ids(
    monkeypatch,
    evidence_records,
):
    mock_collector(monkeypatch, evidence_records)

    missing_id = "ev_nonexistent"

    result = context_builder.build_evidence_context(
        repository_path="C:/Users/tyesh/RepoMind",
        retrieval_results=[
            retrieval_result(evidence_records[0]),
            {"evidence_id": missing_id},
        ],
    )

    assert result["evidence_count"] == 1
    assert result["missing_evidence_ids"] == [missing_id]


def test_context_removes_duplicate_evidence_ids(
    monkeypatch,
    evidence_records,
):
    mock_collector(monkeypatch, evidence_records)

    record = evidence_records[0]

    result = context_builder.build_evidence_context(
        repository_path="C:/Users/tyesh/RepoMind",
        retrieval_results=[
            retrieval_result(record, rrf_score=0.9),
            retrieval_result(record, rrf_score=0.5),
        ],
    )

    assert result["evidence_count"] == 1
    assert result["evidence"][0]["retrieval"]["rrf_score"] == 0.9


def test_context_respects_max_evidence_limit(
    monkeypatch,
    evidence_records,
):
    mock_collector(monkeypatch, evidence_records)

    retrieval_results = [
        retrieval_result(record)
        for record in evidence_records
    ]

    result = context_builder.build_evidence_context(
        repository_path="C:/Users/tyesh/RepoMind",
        retrieval_results=retrieval_results,
        max_evidence=2,
    )

    assert result["evidence_count"] == 2
    assert result["truncated_count"] == 1


def test_empty_retrieval_results_return_empty_context(
    monkeypatch,
):
    def fail_if_called(**kwargs):
        pytest.fail("Evidence collector should not be called.")

    monkeypatch.setattr(
        context_builder,
        "collect_repository_evidence",
        fail_if_called,
    )

    result = context_builder.build_evidence_context(
        repository_path="C:/Users/tyesh/RepoMind",
        retrieval_results=[],
    )

    assert result == {
        "schema_version": "1.0",
        "evidence_count": 0,
        "evidence": [],
        "missing_evidence_ids": [],
        "truncated_count": 0,
    }


@pytest.mark.parametrize(
    "invalid_limit",
    [0, -1, 1.5, True, "10", None],
)
def test_invalid_max_evidence_raises_error(invalid_limit):
    with pytest.raises(ValueError):
        context_builder.build_evidence_context(
            repository_path="C:/Users/tyesh/RepoMind",
            retrieval_results=[],
            max_evidence=invalid_limit,
        )


def test_invalid_retrieval_result_raises_error():
    with pytest.raises(TypeError):
        context_builder.build_evidence_context(
            repository_path="C:/Users/tyesh/RepoMind",
            retrieval_results=["invalid"],
        )


def test_retrieval_result_requires_evidence_id():
    with pytest.raises(ValueError):
        context_builder.build_evidence_context(
            repository_path="C:/Users/tyesh/RepoMind",
            retrieval_results=[{"content": "Missing evidence ID"}],
        )


def test_invalid_include_github_raises_error():
    with pytest.raises(TypeError):
        context_builder.build_evidence_context(
            repository_path="C:/Users/tyesh/RepoMind",
            retrieval_results=[],
            include_github="yes",
        )
