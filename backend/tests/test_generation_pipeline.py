
import pytest

from backend.app.generation import pipeline
from backend.app.generation.claim_verifier import (
    ClaimVerificationResult,
    ClaimVerificationStatus,
)
from backend.app.generation.schemas import (
    AnswerClaim,
    AnswerStatus,
    ClaimType,
    EvidenceCitation,
    GeneratedAnswer,
)


EVIDENCE_ID = "ev_test_123"
SOURCE_ID = "commit_123"


def make_answer():
    citation = EvidenceCitation(
        evidence_id=EVIDENCE_ID,
        source_type="git_commit",
        source_id=SOURCE_ID,
    )

    return GeneratedAnswer(
        status=AnswerStatus.ANSWERED,
        summary="Authentication was introduced.",
        claims=[
            AnswerClaim(
                text="Authentication support was introduced.",
                claim_type=ClaimType.DOCUMENTED_FACT,
                citations=[citation],
            )
        ],
        limitations=[],
    )


def make_context():
    return {
        "schema_version": 1,
        "evidence_count": 1,
        "evidence": [
            {
                "evidence_id": EVIDENCE_ID,
                "source_type": "git_commit",
                "source_id": SOURCE_ID,
                "content": "feat: add authentication support",
                "metadata": {},
            }
        ],
        "missing_evidence_ids": [],
        "truncated_count": 0,
    }


def make_supported_verification():
    return ClaimVerificationResult(
        claim="Authentication support was introduced.",
        status=ClaimVerificationStatus.SUPPORTED,
        explanation="The commit explicitly documents authentication support.",
        supporting_evidence_ids=[EVIDENCE_ID],
        contradicting_evidence_ids=[],
    )


def make_pipeline_mocks(monkeypatch):
    context = make_context()
    answer = make_answer()

    def fake_retriever(**kwargs):
        assert kwargs["query"] == "Why was authentication introduced?"
        return [{"evidence_id": EVIDENCE_ID}]

    def fake_context_builder(**kwargs):
        return context

    def fake_generator(**kwargs):
        return answer

    def fake_citation_validator(**kwargs):
        return {
            "is_valid": True,
            "validated_citation_count": 1,
            "total_citation_count": 1,
            "errors": [],
        }

    def fake_claim_verifier(**kwargs):
        return [make_supported_verification()]

    monkeypatch.setattr(
        pipeline,
        "build_evidence_context",
        fake_context_builder,
    )
    monkeypatch.setattr(
        pipeline,
        "generate_answer",
        fake_generator,
    )
    monkeypatch.setattr(
        pipeline,
        "validate_answer_citations",
        fake_citation_validator,
    )
    monkeypatch.setattr(
        pipeline,
        "verify_answer_claims",
        fake_claim_verifier,
    )

    return fake_retriever


def test_pipeline_returns_verified_answer(monkeypatch, tmp_path):
    retriever = make_pipeline_mocks(monkeypatch)

    result = pipeline.run_generation_pipeline(
        repository_path=tmp_path,
        question="Why was authentication introduced?",
        provider=lambda prompt: "{}",
        judge=lambda claim, evidence: {},
        retriever=retriever,
    )

    assert result["retrieval_count"] == 1
    assert result["evidence_count"] == 1
    assert result["citation_validation"]["is_valid"] is True
    assert result["rejected_claims"] == []
    assert result["final_answer"]["status"] == "answered"
    assert len(result["final_answer"]["claims"]) == 1
    assert (
        result["final_answer"]["claims"][0]["claim_type"]
        == "documented_fact"
    )


def test_pipeline_rejects_invalid_citations(monkeypatch, tmp_path):
    retriever = make_pipeline_mocks(monkeypatch)

    monkeypatch.setattr(
        pipeline,
        "validate_answer_citations",
        lambda **kwargs: {
            "is_valid": False,
            "validated_citation_count": 0,
            "total_citation_count": 1,
            "errors": ["Unknown evidence ID."],
        },
    )

    with pytest.raises(
        pipeline.GenerationPipelineError,
        match="invalid citations",
    ):
        pipeline.run_generation_pipeline(
            repository_path=tmp_path,
            question="Why was authentication introduced?",
            provider=lambda prompt: "{}",
            judge=lambda claim, evidence: {},
            retriever=retriever,
        )


def test_pipeline_excludes_unsupported_claims(monkeypatch, tmp_path):
    retriever = make_pipeline_mocks(monkeypatch)

    contradicted = ClaimVerificationResult(
        claim="Authentication support was introduced.",
        status=ClaimVerificationStatus.CONTRADICTED,
        explanation="The evidence contradicts this claim.",
        supporting_evidence_ids=[],
        contradicting_evidence_ids=[EVIDENCE_ID],
    )

    monkeypatch.setattr(
        pipeline,
        "verify_answer_claims",
        lambda **kwargs: [contradicted],
    )

    result = pipeline.run_generation_pipeline(
        repository_path=tmp_path,
        question="Why was authentication introduced?",
        provider=lambda prompt: "{}",
        judge=lambda claim, evidence: {},
        retriever=retriever,
    )

    assert result["final_answer"]["status"] == "insufficient_evidence"
    assert result["final_answer"]["claims"] == []
    assert len(result["rejected_claims"]) == 1


def test_pipeline_rejects_invalid_question(tmp_path):
    with pytest.raises(ValueError, match="question"):
        pipeline.run_generation_pipeline(
            repository_path=tmp_path,
            question=" ",
            provider=lambda prompt: "{}",
            judge=lambda claim, evidence: {},
        )


def test_pipeline_rejects_invalid_limit(tmp_path):
    with pytest.raises(ValueError, match="limit"):
        pipeline.run_generation_pipeline(
            repository_path=tmp_path,
            question="Test question",
            provider=lambda prompt: "{}",
            judge=lambda claim, evidence: {},
            limit=0,
        )


def test_pipeline_rejects_non_list_retrieval_results(
    monkeypatch,
    tmp_path,
):
    def fake_retriever(**kwargs):
        return None

    with pytest.raises(
        pipeline.GenerationPipelineError,
        match="must return a list",
    ):
        pipeline.run_generation_pipeline(
            repository_path=tmp_path,
            question="Test question",
            provider=lambda prompt: "{}",
            judge=lambda claim, evidence: {},
            retriever=fake_retriever,
        )
