
import pytest
from pydantic import ValidationError

from backend.app.generation.claim_verifier import (
    ClaimVerificationResult,
    ClaimVerificationStatus,
    verify_answer_claims,
)
from backend.app.generation.schemas import (
    AnswerClaim,
    AnswerStatus,
    ClaimType,
    EvidenceCitation,
    GeneratedAnswer,
)


@pytest.fixture
def evidence_context():
    return {
        "schema_version": "1.0",
        "evidence_count": 2,
        "evidence": [
            {
                "evidence": {
                    "evidence_id": "ev_commit001",
                    "repository": "C:/RepoMind",
                    "source_type": "git_commit",
                    "source_id": "commit-001",
                    "content": "Implemented Git commit ingestion.",
                    "created_at": "2026-01-01",
                    "metadata": {"author_name": "Developer A"},
                },
                "retrieval": {"rrf_score": 0.03},
            },
            {
                "evidence": {
                    "evidence_id": "ev_file001",
                    "repository": "C:/RepoMind",
                    "source_type": "git_file_change",
                    "source_id": "change-001",
                    "content": "Added backend/app/ingestion.py.",
                    "created_at": "2026-01-02",
                    "metadata": {"change_type": "added"},
                },
                "retrieval": {"rrf_score": 0.02},
            },
        ],
        "missing_evidence_ids": [],
        "truncated_count": 0,
    }


@pytest.fixture
def answer():
    return GeneratedAnswer(
        status=AnswerStatus.ANSWERED,
        summary="Git ingestion was implemented.",
        claims=[
            AnswerClaim(
                text="The project implemented Git commit ingestion.",
                claim_type=ClaimType.DOCUMENTED_FACT,
                citations=[
                    EvidenceCitation(
                        evidence_id="ev_commit001",
                        source_type="git_commit",
                        source_id="commit-001",
                    )
                ],
            )
        ],
    )


def supported_judge(claim, evidence):
    """Mock judge that supports the claim."""

    return {
        "status": "supported",
        "explanation": "The commit explicitly describes Git ingestion.",
        "supporting_evidence_ids": ["ev_commit001"],
        "contradicting_evidence_ids": [],
    }


def test_supported_claim_returns_supported_result(
    answer,
    evidence_context,
):
    results = verify_answer_claims(
        answer,
        evidence_context,
        supported_judge,
    )

    assert len(results) == 1
    assert results[0].status == ClaimVerificationStatus.SUPPORTED
    assert results[0].supporting_evidence_ids == ["ev_commit001"]


def test_contradicted_claim_returns_contradicted_result(
    answer,
    evidence_context,
):
    def judge(claim, evidence):
        return {
            "status": "contradicted",
            "explanation": "The cited evidence conflicts with the claim.",
            "supporting_evidence_ids": [],
            "contradicting_evidence_ids": ["ev_commit001"],
        }

    results = verify_answer_claims(
        answer,
        evidence_context,
        judge,
    )

    assert results[0].status == ClaimVerificationStatus.CONTRADICTED
    assert results[0].contradicting_evidence_ids == ["ev_commit001"]


def test_insufficient_evidence_returns_insufficient_status(
    answer,
    evidence_context,
):
    def judge(claim, evidence):
        return {
            "status": "insufficient_evidence",
            "explanation": "The commit does not explain the motivation.",
            "supporting_evidence_ids": [],
            "contradicting_evidence_ids": [],
        }

    results = verify_answer_claims(
        answer,
        evidence_context,
        judge,
    )

    assert (
        results[0].status
        == ClaimVerificationStatus.INSUFFICIENT_EVIDENCE
    )
    assert results[0].supporting_evidence_ids == []
    assert results[0].contradicting_evidence_ids == []


def test_judge_receives_claim_and_only_its_cited_evidence(
    answer,
    evidence_context,
):
    received = {}

    def judge(claim, evidence):
        received["claim"] = claim
        received["evidence"] = evidence

        return supported_judge(claim, evidence)

    verify_answer_claims(answer, evidence_context, judge)

    assert received["claim"] == answer.claims[0].text
    assert len(received["evidence"]) == 1
    assert received["evidence"][0]["evidence_id"] == "ev_commit001"


def test_uncited_context_evidence_is_not_sent_to_judge(
    answer,
    evidence_context,
):
    received_ids = []

    def judge(claim, evidence):
        received_ids.extend(
            item["evidence_id"] for item in evidence
        )
        return supported_judge(claim, evidence)

    verify_answer_claims(answer, evidence_context, judge)

    assert received_ids == ["ev_commit001"]
    assert "ev_file001" not in received_ids


def test_multiple_claims_are_verified_independently(
    evidence_context,
):
    answer = GeneratedAnswer(
        status=AnswerStatus.ANSWERED,
        summary="Git ingestion was implemented and a file was added.",
        claims=[
            AnswerClaim(
                text="Git ingestion was implemented.",
                claim_type=ClaimType.DOCUMENTED_FACT,
                citations=[
                    EvidenceCitation(
                        evidence_id="ev_commit001",
                        source_type="git_commit",
                        source_id="commit-001",
                    )
                ],
            ),
            AnswerClaim(
                text="An ingestion file was added.",
                claim_type=ClaimType.DOCUMENTED_FACT,
                citations=[
                    EvidenceCitation(
                        evidence_id="ev_file001",
                        source_type="git_file_change",
                        source_id="change-001",
                    )
                ],
            ),
        ],
    )

    calls = []

    def judge(claim, evidence):
        calls.append(claim)

        if "file" in claim:
            return {
                "status": "supported",
                "explanation": "The file change records the addition.",
                "supporting_evidence_ids": ["ev_file001"],
                "contradicting_evidence_ids": [],
            }

        return supported_judge(claim, evidence)

    results = verify_answer_claims(
        answer,
        evidence_context,
        judge,
    )

    assert len(results) == 2
    assert len(calls) == 2
    assert all(
        result.status == ClaimVerificationStatus.SUPPORTED
        for result in results
    )


def test_invalid_citations_prevent_claim_verification(
    answer,
    evidence_context,
):
    answer_with_invalid_citation = GeneratedAnswer(
        status=AnswerStatus.ANSWERED,
        summary="Git ingestion was implemented.",
        claims=[
            AnswerClaim(
                text="Git ingestion was implemented.",
                claim_type=ClaimType.DOCUMENTED_FACT,
                citations=[
                    EvidenceCitation(
                        evidence_id="ev_unknown",
                        source_type="git_commit",
                        source_id="unknown-commit",
                    )
                ],
            )
        ],
    )

    def judge(claim, evidence):
        pytest.fail("Judge must not run with invalid citations.")

    with pytest.raises(ValueError, match="citation validation failed"):
        verify_answer_claims(
            answer_with_invalid_citation,
            evidence_context,
            judge,
        )


def test_judge_cannot_reference_uncited_evidence(
    answer,
    evidence_context,
):
    def judge(claim, evidence):
        return {
            "status": "supported",
            "explanation": "Claim supported by another record.",
            "supporting_evidence_ids": ["ev_file001"],
            "contradicting_evidence_ids": [],
        }

    with pytest.raises(ValueError, match="not cited"):
        verify_answer_claims(
            answer,
            evidence_context,
            judge,
        )


def test_judge_must_return_dictionary(answer, evidence_context):
    def judge(claim, evidence):
        return "supported"

    with pytest.raises(TypeError, match="dictionary"):
        verify_answer_claims(answer, evidence_context, judge)


def test_judge_must_return_valid_verification_result(
    answer,
    evidence_context,
):
    def judge(claim, evidence):
        return {
            "status": "unknown_status",
            "explanation": "Invalid verdict.",
            "supporting_evidence_ids": [],
            "contradicting_evidence_ids": [],
        }

    with pytest.raises(ValidationError):
        verify_answer_claims(
            answer,
            evidence_context,
            judge,
        )


def test_non_callable_judge_raises_error(answer, evidence_context):
    with pytest.raises(TypeError, match="callable"):
        verify_answer_claims(
            answer,
            evidence_context,
            judge=None,
        )


def test_invalid_answer_type_raises_error(evidence_context):
    with pytest.raises(TypeError, match="GeneratedAnswer"):
        verify_answer_claims(
            {"summary": "Invalid"},
            evidence_context,
            supported_judge,
        )


def test_invalid_context_type_raises_error(answer):
    with pytest.raises(TypeError, match="dictionary"):
        verify_answer_claims(
            answer,
            [],
            supported_judge,
        )


def test_insufficient_evidence_answer_returns_empty_results(
    evidence_context,
):
    answer = GeneratedAnswer(
        status=AnswerStatus.INSUFFICIENT_EVIDENCE,
        summary="There is insufficient historical evidence.",
        claims=[],
        limitations=["No relevant evidence was found."],
    )

    results = verify_answer_claims(
        answer,
        evidence_context,
        supported_judge,
    )

    assert results == []


def test_supported_result_requires_supporting_evidence():
    with pytest.raises(ValidationError):
        ClaimVerificationResult(
            claim="Git ingestion was implemented.",
            status=ClaimVerificationStatus.SUPPORTED,
            explanation="The claim is supported.",
            supporting_evidence_ids=[],
            contradicting_evidence_ids=[],
        )


def test_contradicted_result_requires_contradicting_evidence():
    with pytest.raises(ValidationError):
        ClaimVerificationResult(
            claim="Git ingestion was implemented.",
            status=ClaimVerificationStatus.CONTRADICTED,
            explanation="The claim is contradicted.",
            supporting_evidence_ids=[],
            contradicting_evidence_ids=[],
        )


def test_insufficient_result_cannot_contain_supporting_evidence():
    with pytest.raises(ValidationError):
        ClaimVerificationResult(
            claim="The developer's motivation is known.",
            status=ClaimVerificationStatus.INSUFFICIENT_EVIDENCE,
            explanation="The available evidence is inconclusive.",
            supporting_evidence_ids=["ev_commit001"],
            contradicting_evidence_ids=[],
        )


def test_evidence_cannot_be_both_supporting_and_contradicting():
    with pytest.raises(ValidationError):
        ClaimVerificationResult(
            claim="Git ingestion was implemented.",
            status=ClaimVerificationStatus.SUPPORTED,
            explanation="Conflicting evidence classification.",
            supporting_evidence_ids=["ev_commit001"],
            contradicting_evidence_ids=["ev_commit001"],
        )


def test_duplicate_supporting_evidence_ids_are_rejected():
    with pytest.raises(ValidationError):
        ClaimVerificationResult(
            claim="Git ingestion was implemented.",
            status=ClaimVerificationStatus.SUPPORTED,
            explanation="The evidence supports the claim.",
            supporting_evidence_ids=[
                "ev_commit001",
                "ev_commit001",
            ],
            contradicting_evidence_ids=[],
        )


def test_empty_claim_text_is_rejected():
    with pytest.raises(ValidationError):
        ClaimVerificationResult(
            claim="",
            status=ClaimVerificationStatus.INSUFFICIENT_EVIDENCE,
            explanation="No evidence is available.",
            supporting_evidence_ids=[],
            contradicting_evidence_ids=[],
        )
